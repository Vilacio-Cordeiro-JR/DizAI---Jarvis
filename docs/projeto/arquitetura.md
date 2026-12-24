# Arquitetura

O Jarvis é um programa em Python que fica aberto no Windows, com as janelas em Qt Quick (QML). Ele tem um processo principal, o agente, e cada janela é outro processo. Se uma janela trava, o agente continua.

**Nesta página:** [Processos](#os-processos) · [Ponte local](#a-ponte-local) · [Um pedido](#um-pedido-do-começo-ao-fim) · [Threads](#as-threads) · [Camadas](#as-camadas-do-código) · [Sessões do Claude](#as-sessões-do-claude) · [Servidor](#o-servidor-de-conversas) · [Sem painel](#usar-o-cérebro-sem-o-painel)

## Os processos

```mermaid
flowchart TB
    subgraph PC["Este PC"]
        agente["agente.py: o agente, a voz e o ícone"]
        ilha["ilha/ilha.py: a ilha"]
        painel["ilha/painel_janela.py: o painel"]
        apps["ilha/app_janela.py: um processo por app"]
        relogio["ilha/overlay_relogio.py: o relógio"]
        monitor["ilha/overlay_monitor.py: números do PC"]
        desenho["ilha/desenhar_midia.py: desenha a mídia"]
        claude["claude: o Claude Code"]
        gancho["ilha/gancho_claude.py"]
        mcp["ilha/mcp_escritorio.py"]
        ollama["Ollama"]
        dados[("dados/ e config_agente.json")]
    end
    ilha <-->|"ponte local"| agente
    painel <-->|"ponte local"| agente
    apps <-->|"ponte local"| agente
    agente -->|"ponte local"| relogio
    agente -->|"dados/monitor.json"| monitor
    agente --> desenho
    agente --> claude
    claude --> gancho
    claude --> mcp
    gancho -->|"ponte local"| agente
    mcp <-->|"ponte local"| agente
    agente <--> ollama
    agente <--> dados
    agente <--> nuvem["Groq, Gemini, e-mail, GitHub"]
    claude <--> anthropic["Anthropic"]
```

| Processo | Vive enquanto | Observação |
|---|---|---|
| Agente (`agente.py`) | o Jarvis está ligado | um só por vez: abrir de novo mostra o painel do que já está aberto |
| Ilha | **Mostrar a ilha** está ligado | se o agente cai, ela se fecha |
| Painel | a janela está aberta | fechar não desliga o agente |
| Apps (calendário, e-mail, GitHub, WhatsApp, navegador, Escritório) | abertos, ou escondidos por até 10 minutos | o WhatsApp continua escondido, para avisar |
| Relógio e monitor | ligados | não recebem cliques |
| Desenhista de mídia | um desenho | um erro do Qt ali não derruba o agente |
| Claude Code | uma conversa, tarefa ou criação | o programa oficial, com a conta da pessoa |

## A ponte local

`controller/ponte_local.py` abre um canal TCP só em `127.0.0.1`, numa porta sorteada. Cada linha é um envelope `{"action": ..., "data": {...}}`, de até 2 MB. A primeira tem de ser `ENTRAR` com uma chave, em até 5 s.

Quem é quem se decide **pela chave**, e não pelo que o cliente diz:

| Papel | De onde vem a chave | O que pode |
|---|---|---|
| ilha | variável de ambiente `JARVIS_CHAVE_DA_JANELA`, dada pelo agente ao abrir a janela | conversar e responder aos pedidos de permissão (`ACOES_DA_ILHA`) |
| painel | igual | as ações do painel (`Painel.ACOES`) |
| app | igual, com o nome do app | só as ações daquele app (`ACOES_POR_APP`). Também só recebe o que é dele |
| relogio | igual | só recebe |
| gancho | `dados/ponte_local.json` | pedir permissão e avisar, sempre como "claude". Nunca responde a um pedido |
| escritorio | `dados/ponte_local.json` e o segredo daquela tarefa | chamar as ferramentas da equipe |

A chave de uma janela vale uma vez, e a janela a tira do próprio ambiente ao abrir. O arquivo é apagado ao fechar o agente. Rodar `python ilha/ilha.py` à mão não entra: ela diz por quê e fecha.

```mermaid
sequenceDiagram
    participant A as Agente
    participant J as Janela
    A->>A: sorteia a chave da janela
    A->>J: abre o processo com a chave no ambiente
    J->>A: ENTRAR com a chave
    A->>A: apaga a chave e fixa o papel
    A->>J: OK e o estado de agora
    J->>A: ação permitida ao papel
    A->>J: avisos de mudança
    Note over A,J: ação fora da lista do papel é ignorada
```

O que isso segura e o que não segura está em [Segurança](seguranca.md#limites-conhecidos).

## Um pedido, do começo ao fim

```mermaid
flowchart TD
    p["Pedido na ilha ou por voz"] --> i{"Comando instantâneo?"}
    i -->|"sim"| acao["Ação na hora"]
    acao --> f["Uma frase conta o que foi feito"]
    i -->|"não"| s["Skills ligadas pelas palavras"]
    s --> m["Memória base e lembranças parecidas"]
    m --> mod["Modelo da conversa"]
    mod --> t{"Pediu uma ferramenta?"}
    t -->|"sim"| perm{"Precisa de permissão?"}
    perm -->|"sim"| cartao["Cartão na ilha"]
    cartao -->|"não"| mod
    cartao -->|"sim"| roda["Roda a skill"]
    perm -->|"não"| roda
    roda -->|"até 8 rodadas"| mod
    t -->|"não"| c["Confere: quebrada? disse que fez sem fazer?"]
    c --> r["Tela e voz"]
    r --> h["Histórico e memória curta"]
```

Um trabalho demorado vira [tarefa](conversa-e-modelos.md#tarefas-e-quem-as-faz) e sai deste caminho: a conversa continua livre.

## As threads

O agente não tem laço do Qt. Usa threads, todas marcadas para morrer com o processo:

| Thread | Onde | O que faz |
|---|---|---|
| Conversa da ilha | `controller/nucleo.py`, `_trabalhadorLocal` | um pedido por vez |
| Conversa do servidor | `controller/nucleo.py`, `_trabalhador` | as mensagens dos chats, na ordem. Não espera pela ilha |
| Sinal de vida | `controller/nucleo.py`, `_pingar` | `PING` a cada 30 s |
| Distribuidor de tarefas | `model/tarefas.py`, `_distribuir` | uma thread por tarefa em andamento, uma tarefa por destino |
| Ponte | `controller/ponte_local.py` | uma que aceita, e uma de leitura e outra de escrita por janela |
| Escuta e fala | `voz/escuta.py`, `voz/fala.py` | o microfone e a fila da fala |
| Vigias | `repouso`, `assistente`, `memoria_curta`, agenda, processos das janelas | olham de tempos em tempos |
| Uma por ação lenta | `controller/caixa_*.py`, `controller/painel.py` | uma conta de e-mail lenta não segura as outras |

Quem está falando, e se o pedido vai para a nuvem, fica em `contextvars` (`contexto_agente.py`): cada thread enxerga o seu. **Uma thread nova começa sem esse contexto**, e nele o padrão é o seguro: não é a pessoa deste PC, e o destino é a nuvem.

Para mexer sem travar: não chame `aoEntrar` nem espere uma resposta com a trava da ponte na mão, e não deixe um erro escapar de um laço que atende uma fila.

## As camadas do código

O código segue o MVC, e a dependência vai de `controller/` para `model/` e `view/`, nunca ao contrário:

- `model/`: dados, memória e modelos de IA, em pacotes por assunto;
- `view/`: o ícone ao lado do relógio e a marca. As janelas, em QML, ficam em `ilha/telas/`;
- `controller/`: liga tudo, a conversa, as tarefas, o painel e o servidor;
- na raiz ficam `agente.py` e `contexto_agente.py` (as skills importadas o usam), ao lado de `skills/`, `voz/`, `ilha/`, `testes/` e, criados no uso, `dados/` e `config_agente.json`.

Importe sempre pelo caminho completo (`from model.lembrancas import memoria`). Por outro caminho, o módulo carrega de novo, com outro estado.

A lista de cada arquivo está em [Módulos](modulos.md).

## As sessões do Claude

O agente abre o programa `claude` em sessões separadas, sempre com as regras `deny` dos dados do Jarvis e, menos a de mídia, com os ganchos da ilha:

| Sessão | Para que serve |
|---|---|
| Conversa | falar com o Claude na aba Conversa |
| Tarefas | uma tarefa por vez, sem ver a conversa. É também a da skill `codar`, em que toda edição e todo comando perguntam |
| Consultas | uma pergunta de fatos, se o Claude for o escolhido no painel |
| Escritório | o chefe e os agentes Claude da equipe, com ferramentas limitadas pelo papel |
| Mídia | uma criação, só com escrever e editar na pasta dela (com guias de fora ativados, também lê); sem ganchos: o que não foi liberado é negado |

## O servidor de conversas

Opcional. É outro programa, o futuro ServerDizAI: um roteador de mensagens em TCP, com um envelope JSON por linha. O agente entra nele como um usuário comum e responde nos chats de que participa:

```
Usuário -> Servidor -> Agente -> Servidor -> Usuário
```

A pessoa também entra, com o **seu** nome, pela aba **Servidor** da ilha (`controller/usuario_servidor.py`). São duas ligações separadas. Sem servidor, tudo o que é deste PC funciona igual.

Regras do agente nos chats:

- Em chats com mais de duas pessoas, ele só responde quando alguém escreve `@` e o nome dele, como `@Jarvis` (muda na aba **Geral** do painel).
- Ignora as próprias mensagens e as que trazem `meta.agente` (de outros agentes), para não entrar em laço. A exceção é uma tarefa (`meta.tarefa`): responde uma vez, com `meta.resposta`, e essa resposta nunca é respondida.
- Ignora arquivos e outros `contentType` que não sejam `text` (só registra no log).
- Responde às mensagens do servidor uma por vez, na ordem em que chegaram. A conversa da ilha tem fila própria e não espera por elas nem pelas tarefas.
- Responde com `SEND_MESSAGE`, com `replyTo` e `meta.agente`.
- Quem fala pelo servidor não usa a memória, os sensores, o e-mail, o GitHub, o WhatsApp, as anotações nem a agenda. O controle do PC, só com o nome na lista do painel.

Teste rápido, com o servidor aberto e o cliente de teste dele:

```
MessageRouter.ClienteTeste.exe 127.0.0.1 9060 ana
/criar conversa agente
/chat 1
oi agente, que horas são?
```

## Usar o cérebro sem o painel

O ciclo de `model/ia/cerebro.py` nasceu do molde de um minicurso de agentes: `.env`, cliente compatível com a OpenAI, lista de ferramentas e o laço que as executa. A diferença é um histórico por chat. Bom para testes:

```python
from model.ia.cerebro import Cerebro
from controller.nucleo import Agente

c = Cerebro()                       # lê o .env; sem chave = eco
c.configurar("local", "http://127.0.0.1:11434/v1", "", "qwen3.5-dizai")   # modos: "nuvem", "local", "eco"
c = Cerebro(cliente=falso)          # ou injete um cliente falso com chat.completions.create(**kw)
ag = Agente(cerebro=c); ag.conectar("127.0.0.1", 9060, "agente")
```

[Voltar ao índice](README.md)
