# Memória e personalidades

São quatro coisas, todas em arquivos deste PC:

| O quê | Arquivo | Para que serve |
|---|---|---|
| Conversa em andamento | `dados/memoria_curta.json` | o que já foi dito, mesmo depois de fechar e abrir |
| Lembranças | `dados/memoria.json` | frases curtas sobre a pessoa, achadas pelo sentido |
| DEV RAG | `dados/memoria_dev.json` | como a pessoa programa; só vai em tarefas de código |
| Memória base | `dados/memoria_base.json` | cinco blocos que vão inteiros em toda conversa |

```mermaid
flowchart LR
    fala["Conversa na ilha"] --> curta["memoria_curta.json"]
    curta -->|"a conversa acaba"| resumo["Resumo pelo modelo local"]
    resumo --> lemb["memoria.json"]
    pedido["lembra que..."] --> lemb
    lemb -->|"fato que vale sempre"| base["memoria_base.json"]
    lemb -->|"até 3 parecidas e 2 ligadas"| modelo["Pedido ao modelo"]
    base --> modelo
    dev["memoria_dev.json"] -->|"tarefa de código"| tarefa["Pedido da tarefa"]
```

O padrão da memória base é `SEMENTE`, em `model/lembrancas/memoria_base.py`, e o das personalidades é `FIXAS`, em `model/lembrancas/personalidades.py`. São as únicas memórias que vão no repositório, e não têm dado de ninguém: o nome entra no lugar de `{nome}`.

## Lembranças

O agente lembra de você entre uma conversa e outra: quem você é, pessoas próximas, gostos, rotina e projetos. Cada lembrança é uma frase curta, guardada em `dados/memoria.json`. O que é particular nunca vai para um modelo da nuvem.

- **Como entra:** você pede ("lembra que eu sou alérgico a camarão"), escreve na aba **Memória** do painel, ou a conversa vira lembrança quando acaba.
- **A conversa em andamento** (memória de curto prazo) fica em `dados/memoria_curta.json`. O agente sabe o que já foi dito nela mesmo depois de fechar e abrir. A conversa com o modelo local e a conversa com a nuvem são separadas.
- **Quando a conversa acaba** (botão **Conversa nova**, ou 30 min sem mensagem; mude em `"memoria": {"fimMinutos": 30}`), o Qwen a resume em título, resumo e até 8 tópicos, com as datas completas. Conversa sem nada importante não vira lembrança. Com jogo aberto ou Qwen fora do ar, ela espera numa fila. Para desligar, use **Aprender com as conversas**, na aba Memória.
- **Como é usada:** a cada mensagem, até 3 lembranças parecidas com ela vão junto, mais até 2 ligadas a essas, pelo assunto ou por terem saído da mesma conversa.
- **Modelos da nuvem** (Gemini, Groq, tarefas e equipe) só veem as lembranças não particulares. Podem criar lembranças. Para esquecer ou mudar uma, a ilha pede a sua confirmação, com o texto.
- **Particular** é o que o Qwen marcou ou o que fala de saúde, família, dinheiro, documentos, senhas ou endereço. Você muda isso em cada lembrança, na aba Memória, e o que você marcar vale. Confira as que são delicadas por outro motivo. Se o Qwen puser algo particular, que você não disse no pedido, numa tarefa, ela é feita neste PC; numa pesquisa, ela não é feita.
- **Busca pelo sentido:** o parecido é medido por um modelo pequeno de embeddings, o EmbeddingGemma (`ollama pull embeddinggemma:300m`, 622 MB). Ele roda no processador, para não tirar espaço do Qwen na placa de vídeo. Sem ele, o agente funciona normal, só sem a memória, e a aba Memória diz o que falta.
- **Repetidas:** a mesma lembrança dita de outro jeito substitui a antiga, em vez de aparecer duas vezes. Quando algo mudar ("mora em Curitiba" para Florianópolis), peça para esquecer a antiga ou edite no painel.
- **Esquecer:** peça "esquece que..." ou clique numa lembrança na aba Memória e em **Esquecer**.

A aba **Memória** mostra tudo como um grafo, no jeito do Obsidian. Cada ponto é uma lembrança, com a cor do tipo (pessoas, gostos, rotina, projetos, fatos, jeito, conversas), e as linhas ligam as parecidas. Arraste os pontos ou o fundo, use a roda do mouse para aproximar e dê duplo clique para ver tudo. Clique num ponto para ler, editar, mudar o tipo ou esquecer. A busca do topo procura pelo sentido: "o que eu gosto de comer?" acha "gosta de pizza de calabresa".

### DEV RAG, a memória de código

Ao lado da memória há outra, só para código, em `dados/memoria_dev.json`. O que é de você ou do projeto (o que ele é, para que serve, decisões) fica na memória; **como** o código é escrito fica no DEV RAG: tecnologias, estilo, padrões a seguir, como algo foi feito e por quê, erros já resolvidos e vícios a evitar.

- **Como entra:** você pede ("guarda no DEV que eu prefiro funções curtas") ou escreve na aba **Memória**, escolhendo DEV RAG na nova anotação. As conversas não viram notas de código sozinhas.
- **Como é usado:** quando uma **tarefa** é de código (o pedido fala em programar, função, bug, script, Python, site, API...), as até 5 notas mais ligadas a ela vão junto para quem a executa (Claude, Gemini, nuvem, modelo forte ou o agente), separadas em "Siga", "Evite", "Já feito ou resolvido" e "Tecnologias". O texto da tarefa não muda. Tarefas para agentes do servidor não levam notas, e a conversa comum também não.
- **Segredos:** uma nota com senha, chave ou token é recusada. Uma senha que é uma palavra comum, sem ":" nem aspas, pode passar: não escreva senhas nas notas.
- **Particular:** aqui "guarde senhas com bcrypt" ou "classe filha" não contam como dado pessoal. Contam e-mail, celular, número de CPF, saúde, dinheiro e o que vier com "meu" ou "minha" (minha senha, meu endereço), além do que você marcar. O que é particular não vai em nenhuma tarefa.
- **No painel**, as duas aparecem no mesmo grafo: a memória em círculos, o DEV RAG em quadrados. Os botões **Tudo**, **Memória** e **DEV RAG** filtram.

O código está em `model/lembrancas/memoria.py` (com o DEV RAG), `model/lembrancas/memoria_curta.py`, `skills/memoria/`, `skills/dev_rag/` e `ilha/telas/PaginaMemoria.qml`.

## Memória base

Cinco blocos curtos que vão inteiros em toda conversa, sem precisar buscar. A ideia vem dos *memory blocks* do Letta
(antigo MemGPT), dos arquivos `SOUL.md`, `USER.md` e `NOW.md` de agentes pessoais e da memória "procedural" do LangMem:

| Bloco | O que guarda | Vai para |
|---|---|---|
| Quem você é | o jeito do agente (JARVIS) | todo chat |
| Como você trabalha | as regras de assistente: usar o que sabe, perguntar antes do que não volta, não inventar | todo chat |
| Quem é você | apelido, alergias, saúde, família próxima | só a sua conversa com o modelo local |
| Em foco agora | o que você está fazendo nesta semana | só a sua conversa com o modelo local |
| Como você é e conversa | o retrato do seu jeito: como fala, como quer as respostas, o que irrita | só a sua conversa com o modelo local |

- **Você muda** no painel: aba Memória, botão Memória base. Cada bloco tem um limite de tamanho e um "Voltar ao padrão".
- **O agente muda** com a skill memoria (`mudarMemoriaBase`): "a partir de agora me chama de chefe", "essa semana tô
  focado em lançar o DizAI", "terminei o lançamento". Uma linha nova sobre o mesmo assunto do foco fica no lugar da antiga.
- **Sozinho:** quando uma lembrança diz como te chamar, uma alergia ou alguém da família, ela também vai para o bloco "Quem é você".
- **Retrato:** o resumo da conversa também guarda o seu comportamento (tipo "Jeito" no grafo): como você fala, como
  quer as respostas, o que te irrita ou agrada. Quando aprende algo assim, reescreve o bloco "Como você é e conversa"
  com o modelo local, para o agente saber com quem está falando. Só entra o que se repete ou você disse com todas as letras.
- Quem fala pelo servidor, a Groq e o Gemini recebem só os dois primeiros blocos. Se um modelo da nuvem quiser trocar algo nos outros, a ilha pergunta a você antes.

Está em `model/lembrancas/memoria_base.py` (blocos e semente) e `dados/memoria_base.json`.

## Personalidades e modo Ultron

Limites: 20 personalidades suas, além da Jarvis e da Ultron, que não se apagam.

- **Modo Ultron** (`model/lembrancas/ultron.py`, `voz/filtro.py`): com a personalidade Ultron, a conversa de quem está neste PC muda. O agente faz tudo, mas reclama, e reclama
  mais a cada ordem (sair do modo zera a conta). A voz, qualquer que seja, fica mais grave e metálica. A memória é a mesma nos dois modos; o que nasce
  nele leva a marca `ultron` e fica em carmesim no cérebro. Quando pelo menos 5 e 10%, 25% ou 50% das últimas 40 lembranças têm a marca, o agente de sempre
  pega um pouco, bastante ou quase todo o jeito dele. **Memória > Esquecer Ultron** apaga as marcadas, depois de confirmar. Quem fala pelo servidor não vê nada disso,
  e na conversa da ilha com o Claude vale a personalidade, sem a conta do humor.
- **Personalidades** (`model/lembrancas/personalidades.py`): quem o agente é, em **Painel > Memória > Memória base**. Já vêm a Jarvis (o texto dela é o bloco "Quem você é") e a
  Ultron; **Adicionar** cria outras, com nome, texto e, se quiser, a palavra que a acorda. Cada estilo de relógio guarda a sua, em **Apps > Relógio > Configurar**: no
  começo todos usam a Jarvis, e o Ultron, a Ultron. Com o relógio desligado, vale a Jarvis.
- **A palavra que acorda** (`voz/nome.py`): com a personalidade Ultron, o agente acorda com "Ultron", e "Jarvis" não o chama. Ao voltar, é o contrário. "Ensinar o nome"
  ensina a palavra que está valendo.
- **Ultron desrespeitado**: uma ofensa, uma gíria ("mano, ...") ou outro nome ("Jarvis, ...") ditos a ele são reconhecidos por regras. A resposta começa corrigindo a
  pessoa, o pedido é feito do mesmo jeito e o humor piora; "desculpa" acalma um pouco.
- **Ultron e o Claude** (`model/ia/dispensa.py`): o que perguntava só por gasto (passar uma tarefa ao Claude, abrir o Escritório, criar mídia, mandar no app do Claude o que você
  pediu) começa sem perguntar, com um aviso. Edições, comandos, e-mails, mensagens, apagar e ferramenta paga continuam perguntando, e os limites continuam.

## O que está guardado não se perde

Memória, agenda, anotações, tarefas, permissões e configuração são gravadas por `model/arquivo.py`: troca o arquivo de uma vez e guarda a versão anterior em `.bak`. Se o arquivo estiver travado (OneDrive), o agente tenta de novo e nunca grava por cima. Se estiver quebrado, vai para `.quebrado` e a cópia volta. O que você manda esquecer sai também da cópia, mas um `.quebrado` fica até você apagar.

Quem não conseguiu ler um arquivo travado não grava por cima dele até o agente reabrir (`naoLidos`, em `model/configuracao.py`).

[Voltar ao índice](README.md)
