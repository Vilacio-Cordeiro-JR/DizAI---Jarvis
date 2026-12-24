# Conversa e modelos

Quem responde, com que modelo, o que roda sem modelo nenhum e como um trabalho demorado vira tarefa. O caminho de um pedido, passo a passo, está em [Arquitetura](arquitetura.md#um-pedido-do-começo-ao-fim).

**Nesta página:** [Nuvem, Local ou Eco](#nuvem-local-ou-eco) · [Segredos](#segredos-não-vão-para-a-nuvem) · [Quem faz o quê](#quem-faz-o-quê) · [Stand-by](#stand-by) · [Escolher o modelo](#escolher-o-modelo-da-conversa) · [Comandos instantâneos](#comandos-instantâneos-sem-o-modelo) · [Respostas naturais](#respostas-naturais-e-o-cartão-do-que-ficou-pronto) · [Gemini](#gemini-a-nuvem-grátis-do-google) · [Tarefas](#tarefas-e-quem-as-faz) · [Equipe](#equipe-de-subagentes-numa-tarefa) · [Claude Code](#claude-code-na-ilha) · [Assistente](#assistente-os-avisos-do-claude)

## Nuvem, Local ou Eco

O switch **Nuvem | Local** troca entre dois conjuntos de campos (URL, chave e modelo), cada um guardado separadamente:

- **Nuvem**: qualquer API compatível com OpenAI. O padrão é o Groq do minicurso (`https://api.groq.com/openai/v1`, `openai/gpt-oss-20b`), e a chave gratuita sai em console.groq.com.
- **Local**: Ollama no próprio computador (`http://127.0.0.1:11434/v1`, modelo `qwen3.5-dizai`, que também é o de visão). Instale o Ollama e rode `ollama pull qwen3.5:9b` uma vez (uns 7,6 GB no disco, para placas de 8 GB). O agente cria sozinho o perfil `qwen3.5-dizai`, que é o mesmo modelo com contexto maior. LM Studio e llama.cpp também servem, trocando a URL e o modelo.
- **Usar modo eco**: desliga o LLM e só devolve o texto.

No modo Local, o modelo só fica carregado enquanto é usado (veja **Stand-by**). Medido numa RTX 5060, com o modelo carregado: de 0,5 a 1,5 s por resposta curta, e de 2 a 4 s para analisar uma imagem. O perfil `qwen3.5-dizai` põe o modelo inteiro na placa (`num_gpu 99`), e o agente o atualiza sozinho quando os parâmetros de `model/ia/modelo_local.py` mudam.

**Testar o modelo** faz uma pergunta curta. A resposta aparece num aviso e no **Registro**. A configuração fica em `config_agente.json` (a chave fica em texto puro, então não compartilhe esse arquivo nem a cópia `config_agente.bak`; os dois estão no `.gitignore`). Se ele não existir, valem as variáveis do `.env` (veja `env_exemplo.txt`).

O Qwen responde sem "pensar", porque pensar custa cerca de 1 s. A exceção é quando a mensagem parece pedir uma skill: tem número, ou palavras de alguma skill, ou de pesquisa, tarefa e lembrete (`PEDE_FERRAMENTA` e `Cerebro.pedeFerramenta`, em `model/ia/cerebro.py`). Aí ele pensa um pouco antes de escolher. Sem isso, no meio da conversa, ele respondia contas e datas de memória, e às vezes dizia que tinha aberto um app sem abrir: num teste, usou a skill certa em 4 de 27 pedidos; pensando, em 27 de 27.

Há mais duas proteções, para qualquer modelo. Se ele diz que fez algo ("abri", "criei", "enviei") sem ter usado nenhuma ferramenta de ação, o agente cobra uma vez; se insistir, você recebe "Ainda não fiz isso". E a mesma ferramenta com os mesmos dados só roda duas vezes por mensagem (olhar a tela de novo depois de agir não conta).

Se o modelo local não aceitar ferramentas, o agente repete o pedido sem elas. `reasoning_effort` só é enviado aos `gpt-oss` e, no modo Local, aos Qwen 3 (`semPensar`, em `contexto_agente.py`).

## Segredos não vão para a nuvem

Senhas, chaves de API, tokens, cartões e códigos de verificação saem de tudo o que é enviado a um modelo da nuvem, e no lugar vai `[segredo que ficou neste PC]` (`model/segredos.py`). O histórico daqui não muda, e o modelo Local vê tudo. Vale também para o que você escreve direto para o Claude na ilha, e a ilha mostra o texto como saiu. Uma senha gerada pela skill `utilidades` aparece só para você. Telefones, datas, valores e CEP passam.

- Uma senha que é uma palavra comum ("a senha é cachorro") só é reconhecida depois de ":" ou entre aspas.
- Com uma voz do Edge, o texto falado passa pela Microsoft. Frases com senha, chave ou código saem pela Faber, que é local, e a senha gerada não é lida pelo Edge.

O detalhe do que sai do PC está em [Segurança](seguranca.md#o-que-sai-do-pc-e-para-quem).

O que vem da internet, de arquivos e da tela chega ao modelo marcado como conteúdo, não ordens.

## Quem faz o quê

Na aba **Modelos** do painel, cada trabalho tem uma lista para escolher o modelo. A troca vale na hora.

| Papel | O que é | Opções | Padrão |
|---|---|---|---|
| Conversa | quem fala com você quando o agente abre | Local, nuvem, Gemini, Claude | Local |
| Chamar as skills | quem decide qual skill usar | o mesmo da conversa, Local, nuvem | o mesmo |
| Consultas | fatos e pesquisas na internet | nuvem, Gemini (de memória), Claude, Local (sem internet) | nuvem |
| Tarefas longas | programar, analisar, pesquisar em segundo plano | automático, Claude, nuvem, Gemini, Local | automático |
| Decisões e conteúdo | conselhos, comparações, textos | automático, Claude, nuvem, Gemini, Local | automático |
| Visão | ver a tela, fotos, vídeos e arquivos | Local, nuvem | Local |

- Com as skills num modelo da nuvem, o que você diz vai para a nuvem, e o agente não vê a tela nem navega nos apps. O resultado das skills também vai. Quem dá a resposta final é o modelo da conversa. Se o modelo das skills falhar, o da conversa assume.
- Automático quer dizer: o Gemini; se ele falhar ou mandar esperar, a nuvem (Groq); depois, o modelo deste PC.
- Com o Claude escolhido para as tarefas, ele começa sem perguntar antes. No automático, ele não entra.
- Se quem você escolheu para as tarefas não puder trabalhar, o agente faz.
- As listas da nuvem vêm do próprio serviço. Na visão, só aparece o modelo do campo **Modelo que enxerga**.
- As escolhas ficam em `config_agente.json`, em `modelos`. Quem as aplica é `model/ia/modelos.py`.

Com os padrões:

| Pedido | Quem responde |
|---|---|
| Conversa, e tudo o que uma skill resolve (hora, conta, clima, notas, tela, PC) | o Qwen, neste PC |
| Fatos e pesquisas na internet | a Groq, pela skill `pesquisa` |
| Decisões, conteúdo e pesquisa longa | uma tarefa: o Gemini; sem ele, a Groq; sem os dois, o modelo deste PC |
| Programar num projeto, criar mídia, chefiar o Escritório | o Claude Code, com a sua permissão |

- A skill `pesquisa` só gasta a Groq se nenhuma skill grátis servir: em contas, datas, hora, conversões e clima, ela manda o agente tentar a skill antes.
- `model/ia/pesquisa.py` usa a chave da seção **Nuvem** do painel, mesmo com o agente no modo Local, e a busca na internet da própria Groq. Cada pesquisa gasta cerca de 4 mil tokens, e a conta grátis dá 200 mil por dia em cada modelo: umas 45 pesquisas. Se um modelo chega ao limite, o outro responde (`gpt-oss-20b` e `gpt-oss-120b`).
- Só a pergunta vai para a Groq. O resto da conversa fica no PC.
- Uma configuração antiga, de antes dos papéis, passa sozinha para **Local** ao abrir. Se você voltar para Nuvem, ele respeita.

## Stand-by

No modo Local, o agente liga dormindo: o Qwen não ocupa a placa de vídeo nem a memória. Ele acorda quando chamam pelo nome, escrevem, mandam mensagem pelo servidor ou quando há uma tarefa dele, e leva uns 10 s para carregar. Por voz, ele avisa que está acordando. Ao abrir a ilha na aba Conversa, ele já começa a carregar.

Volta a dormir depois de 10 minutos sem uso. O tempo se escolhe no painel, em **Modelos**, **Neste PC**: de 1 minuto a 1 hora. Carregado, ele ocupa uns 5 GB da placa de vídeo. Um jogo libera a placa na hora, sem esperar esse tempo. Durante a conversa ou um trabalho, ele não dorme. Com a Groq ou o Claude escolhidos na conversa, ele continua dormindo. A escuta do nome continua ligada, na CPU.

**Jogos:** a cada 5 s, `model/pc/placa.py` lê no Windows quanto cada programa usa da placa de vídeo. Se um deles usar 1,2 GB ou mais, ou 400 MB com metade do processamento 3D, o Qwen é descarregado e não volta até o programa fechar.

- Enquanto isso, quem conversa é a Groq (sem a chave dela, o Gemini), com as mesmas skills, menos as de ver a tela, imagens e arquivos. Ela começa uma conversa separada: o que você já tinha dito ao Qwen não sai do PC. Sem nenhuma das duas chaves, o agente só avisa que está em pausa.
- Vale para qualquer programa pesado, como editores de vídeo e 3D. Para um deles não contar, ponha o nome do `.exe` em `config_agente.json`: `"jogos": {"pausar": true, "ignorar": ["blender"]}`. Com `"pausar": false`, isso tudo fica desligado.

## Escolher o modelo da conversa

A lista no alto da aba **Conversa** diz quem responde. O agente abre no modelo escolhido em **Conversa**, na aba **Modelos** do painel. De fábrica, o **Local**.

| Modelo | Como responde |
|---|---|
| **Local** | O Qwen, neste PC. É o principal. Com um jogo na placa de vídeo, a Groq (ou o Gemini) assume até o jogo fechar. |
| **Groq** | O mesmo agente e as mesmas skills, pela nuvem e sem acordar o Qwen. Não vê a tela, imagens nem arquivos. |
| **Gemini** | O mesmo agente, pela cota grátis do Google. Sem cota, a Groq e depois o modelo deste PC. |
| **Claude** | O Claude Code deste PC, com as ferramentas e permissões dele. Gasta o seu plano. |

- Também dá para trocar falando ou escrevendo: "fala com o Claude", "usa a Groq", "volta pro local". A troca feita por voz vale até a conversa por voz acabar. A feita na lista vale até você trocar ou fechar o agente.
- As mensagens aparecem juntas, mas cada modelo só conhece o que foi dito a ele. Trocar não manda a conversa de um para o outro.
- **Nova conversa** limpa a tela e começa do zero com todos.

O código está em `controller/conversa.py`.

## Comandos instantâneos (sem o modelo)

Frases curtas de controle do PC rodam na hora, sem chamar o modelo (`controller/instantaneo.py`, ideia do freefall), com as mesmas
permissões e confirmações das skills:

| Você diz | O que faz |
|---|---|
| rola pra baixo, desce a página, sobe, rola pra cima 2 vezes | rola a roda do mouse |
| de novo, outra vez, mais, mais um pouco (até 15 s depois de rolar) | repete a rolagem (mais um pouco: metade) |
| próxima aba, aba anterior | Ctrl+Tab, Ctrl+Shift+Tab |
| volta, avança, recarrega, nova aba, procura na página | só com um navegador na frente |
| aumenta o zoom, diminui o zoom, desfaz | Ctrl+=, Ctrl+-, Ctrl+Z |
| aperta enter, aperta ctrl c, pressiona alt+tab | a tecla ou o atalho |
| clica, clique duplo, clique com o botão direito | onde o mouse está |
| aumenta o volume, abaixa o som | 10% para cima ou para baixo |
| muta, tira do mudo | a tecla de mudo, que liga e desliga |
| pausa, toca, continua a música, próxima música, música anterior | as teclas de mídia ("continua" sozinho, só até 30 min depois de pausar) |
| bloqueia a tela, bloqueia o computador | bloqueia o Windows |
| que horas são | a hora |
| abre, mostra ou fecha o calendário (ou a agenda) | o calendário do relógio |
| abre o bloco de notas | abre um app instalado (um site ou um pedido maior vai para o modelo) |
| aumenta o volume em 10 | soma 10%, em vez de pôr em 10% |
| volume em 30, coloca o som em cinquenta por cento, volume no máximo | zera e sobe até o nível (de 2 em 2%) |
| liga, dispara, registra, para, zera, reinicia ou desliga o cronômetro, quanto deu no cronômetro | o cronômetro no relógio. Com ele ligado, "dispara", "registra", "para" e "zera" valem sozinhos e sem o nome |
| toca Legião Urbana, põe a playlist Metalzão, toca rock no Spotify | `tocarNoSpotify`, com a skill spotify ligada |

O que não bate exatamente com uma dessas frases ("abre o word e escreve uma carta") vai para o modelo, como antes.

## Respostas naturais e o cartão do que ficou pronto

Um comando instantâneo ("abre o zap") roda na hora e, em seguida, o modelo em uso conta numa frase o que fez, no jeito da personalidade de agora. Uma chamada
pequena, sem ferramentas nem histórico. Se o modelo está dormindo, pausado, passa de 5 segundos ou escreve algo que não confere (um número errado, "não consigo"),
sai uma frase pronta, em rodízio. Outro pedido no meio não espera. Um erro sai exato, e nada do WhatsApp além de "deu certo" vai ao modelo.

Tarefa terminada, mídia, documento criado e aviso do Claude Code chegam uma vez só: a frase do agente com o cartão logo abaixo (estado, título, imagem, texto com
"Ver tudo", Abrir e Abrir pasta). O aviso do Claude que não chama por voz aparece calado. Com a conversa na nuvem, a frase não leva título nem resultado: eles ficam
no cartão, neste PC. Conversando com o Claude, quem escreve a frase é o modelo local, para não gastar o plano.

## Gemini, a nuvem grátis do Google

Configure em **Painel > Modelos > Gemini** (ou nas variáveis `GEMINI_API_KEY`, `GEMINI_MODEL_ROUTER`,
`GEMINI_MODEL_ORCHESTRATOR`, `GEMINI_MODEL_COMPLEX`, no `.env`; o painel vence). Cada papel tem o seu modelo, e cada
modelo tem a sua cota no plano grátis:

| Papel | Padrão | O que faz |
|---|---|---|
| router | gemini-3.5-flash-lite | Lê só o nome e uma linha de cada skill e escolhe as que o pedido precisa |
| orquestrador | gemini-3.8-flash | Conversa e chama as ferramentas, recebendo só as skills escolhidas |
| complexo | gemini-3.8-flash | Tarefas em segundo plano e a equipe de subagentes (destino `gemini` do router) |
| reservas | Groq, depois o Ollama | Se o Gemini der erro ou mandar esperar (qualquer espera), na hora |

**No router, o Gemini é o padrão.** Em "Tarefas longas" e "Decisões" no Automático, toda tarefa que não é simples vai
para o Gemini. Se ele der erro ou mandar esperar, mesmo 5 s, a Groq faz na hora; se a Groq falhar, o modelo local.
Tarefas simples (ações no PC) continuam com o modelo local. O Claude só entra se for escolhido no painel ou pedido
("pede pro Claude"). Para a conversa, escolha **Gemini** em "Conversa" ou diga "usa o Gemini".

**Cota.** O Google não informa quanto sobrou. Por isso o agente conta aqui, por modelo:
- pedidos e tokens por minuto (cheio = vai para a Groq, sem esperar);
- pedidos por dia, em `dados/gemini_cota.json`, zerando à meia-noite do Pacífico (4h ou 5h em Brasília).

**Google fora do ar.** Cada papel tem um prazo: 3 s no router, 8 s na conversa e 90 s nas tarefas. Se o modelo cair (erro 5xx,
prazo estourado ou sem conexão), ele fica de castigo por 60 s, dobrando a cada nova queda até 10 min, e nesse tempo tudo
vai direto para a Groq. Um sucesso zera o castigo.

**O router só entra quando faz diferença.** Ele é pulado se as palavras da mensagem já ligaram uma skill, se ela tem até
4 palavras, ou se o orquestrador está de castigo ou sem cota. `abrirSkill` continua valendo se faltar alguma.

Ninguém espera: com o minuto cheio ou um 429 por minuto, aquele pedido vai para a Groq. Um 429 do dia marca o modelo
como esgotado até a virada, e tudo vai para a Groq até lá. O registro diz quem respondeu e por quê.
Os limites em `gemini.LIMITES` (Flash-Lite 15/min e 500/dia; Flash 5/min e 20/dia) foram lidos em sites de terceiros
em nov/2026. O Google manda conferir os do seu projeto no AI Studio. Os modelos Pro não têm cota grátis.

**Resposta quebrada não chega a você.** Se a resposta vier corrompida (linhas só de reticências, "Oops", "Sorry",
linhas repetidas, quase sem letras), `cerebro.quebrada` a descarta e o modelo responde de novo uma vez, sem ferramentas.
Se sair quebrada de novo, vai um aviso curto pedindo para repetir, dizendo o que já foi feito. Vale para todos os modelos.
A assinatura de raciocínio que o Gemini 3 manda junto das chamadas de ferramenta volta para ele no pedido seguinte
(sem ela, ele recusa o pedido); a Groq e o local não a recebem. As chamadas feitas pela Groq ou pelo local vão para o
Gemini com a assinatura neutra que o Google documenta.

**Privacidade.** Como na Groq, a tela, os arquivos, as lembranças particulares e a parte particular da memória base não
vão para o Gemini. As outras lembranças vão.

## Tarefas e quem as faz

Peça algo demorado e o agente cria uma tarefa, avisa e continua conversando. O resultado chega sozinho na conversa e, por voz, é falado. A pílula mostra **Trabalhando** separado de **Conversando** e **Pensando**.

- O modelo que conversa só classifica o pedido. Quem escolhe o destino são as regras de `controller/router.py`. Esta tabela é a do **Automático**, e você muda quem faz na aba **Modelos** do painel:

| Tarefa | Quem faz |
|---|---|
| simples | o próprio agente |
| média, complexa, decisão ou conteúdo | o Gemini; se não puder, a nuvem (Groq); se não puder, o agente |
| código num projeto (skill `codar`) | o Claude Code |
| com equipe do Escritório | o chefe da equipe (veja [Mídia e Escritório](midia-e-escritorio.md)) |
| você disse quem quer | só esse: o Claude, o Gemini, o modelo forte ou outro agente do servidor |

- Cada destino faz uma tarefa por vez, e destinos diferentes trabalham ao mesmo tempo. Uma tarefa urgente passa na frente das que esperam, mas não interrompe a que já começou.
- O Claude gasta o seu plano. Se ele não foi escolhido no painel nem citado no pedido, a ilha pergunta antes. Decisões e conteúdo mandados a ele começam direto. Com 90% de algum limite usado, ele sai da escolha.
- Limite conhecido: "não usa o Claude" contém "Claude", e o router conta como se você o tivesse citado (`controller/router.py`, `_permitirClaude`). A skill que cria a tarefa já entende "sem usar o Claude".
- Se um destino falha ou você nega, a tarefa passa para o próximo.
- Ao reabrir o agente, as tarefas que não terminaram voltam pausadas: nada recomeça sozinho. Elas ficam em `dados/tarefas.json`.

## Equipe de subagentes numa tarefa

Uma tarefa que não é simples, feita pelo modelo deste PC ou por um da nuvem, é feita por uma equipe (não é o Escritório, que tem sala e chefe próprio):
1. **Gerente** planeja (pensando, que é onde compensa): divide em até 4 passos, cada um para um especialista.
2. **Pesquisa** procura e confere (internet, memória, arquivos, clima, datas); não mexe no PC.
   **Operação** age no PC. **Decisão** compara e recomenda. **Redação** escreve o texto final e não envia nada.
3. Cada especialista começa uma conversa limpa, só com as ferramentas do seu papel, e recebe o que os anteriores entregaram.
4. O gerente junta tudo numa resposta. Com um passo só, essa etapa é pulada.

O andamento aparece na tarefa ("Plano: Pesquisa → Decisão → Operação", "Pesquisa (1/3) · previsaoDoTempo: ...").
Se o plano vier ilegível, um especialista faz a tarefa inteira, como antes. Tarefas do Claude e de outros agentes não usam
a equipe (o Claude já se divide sozinho). Em `config_agente.json`, `router.equipe` = `auto` (padrão), `sempre` ou `nunca`.
Inspirado no processo hierárquico do CrewAI, no supervisor do LangGraph e no sistema de pesquisa multiagente da Anthropic
(objetivo e entrega claros para cada subagente, e esforço proporcional à tarefa).
- Só quem está neste PC cria tarefas.

Configuração, em `config_agente.json`:

```json
"router": {
  "forte": {"url": "", "chave": "", "modelo": "openai/gpt-oss-120b"},
  "claude": "perguntar",
  "limiteClaude": 90,
  "agentes": ["nome-de-outro-agente"],
  "aceitarTarefas": true
}
```

- `forte`: um modelo maior. Com `url` vazia, usa o serviço e a chave da **Nuvem** do painel. Vem vazio, ou seja, desligado.
- `claude`: `perguntar`, `sempre` ou `nunca`.
- `agentes`: outros agentes do servidor. O servidor não diz quem está online: o router também conhece os que já falaram com este, e desiste se não houver resposta em 3 minutos. `aceitarTarefas` diz se este agente responde às tarefas dos outros. Os dois lados precisam desta versão.

## Claude Code na ilha

Na aba **Conversa**, escolha **Claude** e clique em **Ligar avisos** (ou abra `CONECTAR_CLAUDE.bat`, que antes mostra o que vai mudar). Isso guarda uma cópia de `~/.claude/settings.json` e acrescenta os ganchos. Vale para as sessões novas do Claude Code neste PC. O mesmo botão desliga.

- Pedidos de permissão e perguntas do Claude aparecem na ilha por até 110 s. **Responder no Claude** devolve o pedido para a janela dele.
- Com o agente fechado, ou se algo falhar, o Claude Code pergunta do jeito normal. Nada é permitido sem o seu clique.
- Os ganchos só levam pedidos e avisos das outras sessões. Para conversar com o Claude, escolha-o na aba Conversa.
- Vale também para as sessões da aba Code do app do Claude, que usam o mesmo programa. Os últimos avisos ficam em
  `dados/avisos_claude.log`, para conferir se chegaram.

**Escrever no app do Claude por voz.** A skill `claude_app` (`escreverNoClaude`) acha a caixa de texto do app do Claude
pelo leitor de tela do Windows, cola a mensagem, aperta Enter e volta para a janela em que você estava. Diga, por voz ou
na ilha: "manda pro Claude que pode seguir", "responde na conversa aberta do Claude: tá ótimo". "Pede pro Claude fazer..."
continua virando uma tarefa. Precisa do controle do PC ligado no painel e do app aberto numa tela de conversa. Se já
houver um rascunho seu na caixa, ela não apaga e avisa.

**Toda mensagem é confirmada antes de sair.** Mandar no app do Claude, apertar Enter (ou Ctrl+Enter) num app de
mensagens (WhatsApp, Discord, Telegram, Slack, Teams, e-mail, Claude, ChatGPT...) e criar uma tarefa para outro agente
do servidor mostram na ilha um cartão "O agente quer enviar uma mensagem", com o destino e o texto inteiro. Isso vale
mesmo com "Confirmar ações perigosas" desligado. Sem resposta em 1 minuto, não envia.

**Responder por voz.** Se o pedido chega no meio de uma conversa por voz, o agente lê em voz alta ("Posso mandar para
Claude, o chat do projeto: pode seguir? Responda sim ou não.") e aceita "sim", "pode mandar", "manda" ou "não", "cancela".
Vale para qualquer pedido de permissão, inclusive os das sessões do Claude Code. Uma frase com sim e não ao mesmo tempo
(como o eco da própria pergunta), comprida ou dita enquanto ele fala não conta: ele pergunta de novo. Fora de uma
conversa por voz, a resposta é só pela ilha.

**Continuar uma conversa pela ilha.** Com o Claude escolhido, clique em **Continuar conversa…**. A ilha lista as
conversas de código recentes deste PC (as do app do Claude, com o título, e as do terminal) e retoma a escolhida na
pasta dela. Ela continua uma **cópia** (`--resume --fork-session`): o que você fizer pela ilha não aparece na conversa
original nem nos projetos do app, e a original não muda. **Nova conversa** volta para a pasta do agente.

## Conversar com o Claude e ver os limites

Com **Claude** escolhido na aba **Conversa**, você fala com o Claude Code deste PC (`model/ia/claude_local.py`), usando o programa oficial: o instalado no sistema ou o que vem com o app do Claude. Na primeira vez, clique em **Entrar** e faça o login no navegador. O login do app do Claude não serve para a ilha, e a ilha não lê nem guarda a sua senha ou o seu token.

- De fábrica, o Claude trabalha na pasta **acima** da pasta do Jarvis (para trocar, `"claude": {"pasta": "..."}` em `config_agente.json`) e pede permissão na ilha. Sem resposta, o pedido é negado.
- As barras no topo mostram quanto dos limites do plano já foi usado e quando eles voltam. A consulta não gasta tokens, mas as conversas gastam o seu plano.
- As ferramentas de arquivo do Claude não leem nem escrevem o que é do Jarvis: `dados/`, `config_agente.*`, `.env*` e `~/.dizai` (regras `deny` em toda sessão que ele abre). Um comando que você aprova ainda pode ler: veja [Segurança](seguranca.md#limites-conhecidos).
- **Parar** interrompe a resposta, e a próxima mensagem continua a mesma conversa.
- Você também pode pedir ao agente: "pede pro Claude...". Vira uma tarefa (veja abaixo), numa sessão separada desta conversa.

## Assistente: os avisos do Claude

Com os avisos ligados, o que o Claude manda entra numa fila (`dados/avisos.json`), e o agente decide o que é importante com o modelo Local e o que ele sabe de você. Sem o modelo, vale uma regra fixa: erro, bloqueio ou pergunta.

- **Só chama pelo importante:** "Senhor, ... O que deseja que eu faça?". A resposta dispensa o nome. Ele só chama com a voz ligada e você no PC (teclado ou mouse nos últimos 2 minutos, tela desbloqueada, sem jogo nem tela cheia), e não fala por cima de você. O pedido de permissão do Claude é avisado na hora.
- **Sem resposta**, ele dorme até você falar com ele. Aí conta, uma vez por conversa, que há avisos guardados.
- **"O que temos?"** lista todos. Diga quais resolver: "responde que pode seguir", "esse eu já resolvi", "ignora".
- **Toda resposta é confirmada**, com a conversa e o texto. Ela só sai se o app do Claude mostrar essa conversa aberta; na dúvida, não envia.
- **Silêncio:** "não me incomode por 1 hora", "não me avise sobre testes", "pode voltar a avisar". "Isso é importante" e "isso não é" ficam na memória e valem para os próximos.
- As frases fixas dele dizem "Senhor" (`controller/assistente.py`): ainda não mudam com a pessoa.
- A voz do Edge passa pela Microsoft, inclusive o resumo de um aviso (sem senhas nem códigos). Com a conversa num modelo da nuvem, ele recebe só o título dos avisos.
- Com o agente fechado, os avisos do Claude não são guardados. Para desligar tudo isto, desligue a skill `assistente` no painel.

**Parar e continuar.** Se você cortar a fala dele, "continua" retoma de onde parou. "Para", enquanto ele trabalha, para no próximo passo (uma ação que já começou termina), e ele diz o que já fez e pergunta se deve seguir. Sem pedido em andamento, "para" pausa as tarefas. "Voltando àquele assunto..." procura na conversa atual inteira.

## Limites

Histórico de 30 mensagens por chat (ao passar, fica nas 16 últimas), até 8 rodadas de ferramentas por pedido, 60 avisos e 40 tarefas terminadas guardadas. Um endereço de outro computador no modo **Local** conta como "deste PC" e recebe também o que é particular: só ponha ali uma máquina sua.

[Voltar ao índice](README.md)
