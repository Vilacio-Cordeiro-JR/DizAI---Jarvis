# Mídia e Escritório

Os dois usam o Claude Code deste PC, com a conta da pessoa, e têm limites de gasto impostos pelo código.

```mermaid
flowchart LR
    p["cria um cartaz"] --> c{"Cartão com a estimativa"}
    c -->|"não"| f["Nada é gasto"]
    c -->|"sim"| cl["Claude escreve SVG ou JSON"]
    cl --> v["model/criacao/midia_validar.py confere"]
    v -->|"erro: uma correção"| cl
    v --> d["ilha/desenhar_midia.py desenha, noutro processo"]
    d --> pr{"Prévia"}
    pr -->|"já serve"| ok["Pasta Jarvis em Imagens ou Vídeos"]
    pr -->|"fazer a final"| cl
    d -->|"final"| ok
```

## Criar mídia

Peça **"cria uma imagem de um gato astronauta"**, **"faz um vídeo de 6 segundos com o título Bom dia"** ou **"modela uma mesa em 3D"**. O Jarvis abre o Claude Code só para aquilo, e a janela **Mídia** aparece à direita da ilha aberta, abaixo do Escritório, com o pedido, o gasto, o processo e o resultado.

1. **O cartão do sim** mostra o que vai ser feito e a **estimativa** de tokens. Sem a ilha para responder, a resposta é não.
2. **A prévia** é barata. Escolha **Aprovar e fazer a final** ou **Já serve**, que entrega a prévia sem gastar mais. Para mudar algo na final, diga **"faz a final com o fundo azul"**.
3. **A final** só começa com essa aprovação. O resultado vai para `Imagens\Jarvis` ou `Vídeos\Jarvis`.

O Claude só escreve um arquivo de texto (SVG, um roteiro ou um modelo). Quem confere e desenha é o programa daqui, em outro processo. Se o arquivo vier com erro, o Claude corrige uma vez por fase; depois disso o Jarvis diz o que falhou. Uma criação por vez.

| Pedido | O que sai | Estimativa, prévia + final |
|---|---|---|
| imagem | PNG e SVG (ilustração, logo, cartaz) | 5.500 + 11.000 tokens |
| vídeo | MP4 de até 30 s, com texto, formas e movimento | 6.500 + 11.500 |
| 3D | OBJ, MTL, PNG e um MP4 girando | 4.500 + 7.500 |

São estimativas, e não medidas: quem manda é o número que a ilha mostra. Ele soma os tokens novos (entrada, gravação no cache e saída); a leitura do cache aparece no relatório.

**Limite.** Ao passar de `limiteTokens` (20.000), a criação para e a ilha pergunta: **Acabar logo**, que termina gastando o mínimo, ou **Continuar** até 40.000, 60.000... Sem resposta, fica pausada. No meio de uma resposta a conta é aproximada, e o gasto pode passar um pouco do limite.

**Modo supervisor.** Diga **"cria um cartaz da festa no modo supervisor"**. Ele não para no limite, vale só para aquela criação e termina com um relatório do gasto. Só a sua frase liga: o modelo não consegue ligar sozinho.

"Mostra a mídia" reabre a janela, e "cancela a mídia" para tudo e apaga os rascunhos.

### Configuração

| Chave | Padrão | |
|---|---|---|
| `ativo` | `true` | `false` tira a criação de mídia |
| `limiteTokens` | `20000` | o limite, para todos os tipos |
| `limites` | `{"imagem": 0, "video": 0, "3d": 0}` | um limite por tipo; 0 usa o de cima |
| `limiteAcabar` | `8000` | quanto o "Acabar logo" ainda pode gastar |
| `modelo`, `esforco` | `"sonnet"`, `"low"` | do Claude, só nestas criações |
| `pasta` | `""` | onde guardar; vazio usa a pasta Jarvis em Imagens e em Vídeos |
| `plugins` | `[]` | pastas de outros plugins de mídia do Claude Code |
| `ffmpeg` | `""` | caminho do ffmpeg, para a narração; vazio procura no PATH |
| `duracaoMaxima` | `30` | segundos de um vídeo |
| `imagem` | `{"ferramenta": "svg", ...}` | quem faz a imagem (abaixo) |

A sessão usa só o plugin de `skills/midia/plugin`: não carrega suas skills, seus MCPs nem suas configurações, e só escreve na pasta da criação. Cada plugin a mais aumenta o gasto e pode trazer os próprios hooks, então só ponha os que você conhece.

A **narração** usa a voz Faber do Jarvis e precisa do ffmpeg. Sem ele, o vídeo sai mudo, e o Jarvis avisa.

### Foto realista

O SVG não faz foto. Para isso é preciso ligar uma ferramenta de fora, quase sempre paga. Nenhuma vem ligada:

```json
"midia": {"imagem": {"ferramenta": "externa", "externa": {
  "nome": "Minha ferramenta", "custo": "R$ 0,20 por imagem",
  "comando": ["C:/ferramentas/gerar.exe", "--prompt", "{pedido}", "--saida", "{saida}", "--tamanho", "{largura}x{altura}"],
  "chave": "gerador", "variavel": "GERADOR_API_KEY"}}}
```

A chave não vai na configuração: rode `python -m model.criacao.midia_externa guardar gerador` na pasta do Jarvis, e ela fica presa a este Windows. No lugar de `comando`, dá para usar um servidor MCP local com `mcp` e `ferramentaMcp`. O cartão do sim mostra o nome e o custo antes de cada imagem.

O programa de fora tem de ser um `.exe` direto: `.bat` e `.cmd` em `comando` são recusados, porque um `&` do pedido viraria um comando.

### Local

"Cria uma imagem **com a ferramenta local**" responde que ela está em stand by. Por enquanto, só o Claude cria.

## Escritório

Uma equipe para uma tarefa: um chefe divide o trabalho e até 3 agentes fazem as partes. Diga "abre o escritório para..." ou "monta uma equipe para...".
A ilha mostra **um** cartão com a tarefa, a pasta, o chefe, os provedores e os limites; sem o seu "sim", nada é criado nem aberto. No modo Ultron, a equipe começa com um aviso, sem o cartão. Dizer só "abre o
escritório", ou clicar no app, mostra a sala.

- **Chefe:** o Claude sempre que possível. Sem ele, o Gemini ou o modelo local coordenam só tarefas sem arquivos, e o cartão avisa. Se o chefe cair no meio, a
  equipe para e o que já foi entregue fica no resultado da tarefa.
- **Agentes:** Claude "ler" não edita nem executa; Claude "mexer" pede permissão a cada edição e comando, e só um mexe por vez. Gemini e Groq só escrevem,
  pesquisam e fazem contas. Se o modelo principal do Gemini não responder ou ficar sem cota no dia, o agente segue no Flash-Lite, e a sala avisa. No limite por minuto eles esperam; no do dia, param e dizem quando volta. Parte da cota do dia fica guardada para a conversa.
- **Limites:** todos são constantes no começo de `controller/escritorio.py`, e quem os impõe é o código, não o texto dos modelos:

| Limite | Valor |
|---|---|
| Agentes ao mesmo tempo, fora o chefe | 3 |
| Trocas de quem falhou ou foi parado | 2 |
| Tokens por agente (padrão e teto) | Claude 80 e 200 mil, Gemini 30 e 60 mil, Groq 12 e 24 mil |
| Tokens de todos os agentes | 350 mil |
| Tokens do chefe | 150 mil |
| Pedidos do dia guardados para a conversa | Gemini 5, Groq 10 |

- **MCP:** `ilha/mcp_escritorio.py` dá ao chefe Claude as ferramentas da equipe. Só ele recebe, com um segredo que vale só para aquela tarefa.
- **Sala:** `ilha/telas/AppEscritorio.qml`. **Parar tudo** cancela a tarefa e fecha os processos; fechar a janela não para ninguém. Desligue em **Painel > Apps**.

[Voltar ao índice](README.md)
