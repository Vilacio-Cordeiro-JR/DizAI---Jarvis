# Skills

Uma skill é uma pasta em `skills/` com ferramentas que o modelo pode chamar. Vêm 38 skills, com 140 ferramentas. O modelo só recebe as que a conversa pede.

**Nesta página:** [Tabela](#tabela-completa) · [Ferramentas](#ferramentas-de-cada-uma) · [Como entram na conversa](#como-uma-skill-entra-na-conversa) · [Criar uma](#criar-uma-skill) · [Confirmações](#confirmações) · [Controle do PC](#controle-do-pc-teclado-mouse-e-tela) · [Apps](#abrir-apps-e-navegar-por-eles) · [Visão](#visão-tela-fotos-vídeos-e-arquivos) · [Linha de comando](#linha-de-comando-cli) · [Codar](#codar)

## Tabela completa

"Controle" é *Permitir que o agente controle o PC*. "Visão" é *Permitir que o agente veja*. Os dois vêm desligados. Com a conversa num modelo da nuvem, o que você diz e o que a ferramenta responde vão para ele. A última coluna diz o que sai **além** disso.

| Skill | O que faz | Exemplos de fala | Precisa de | Sai do PC |
|---|---|---|---|---|
| `agent_router` | Cria tarefas em segundo plano e escolhe quem faz | "pede pro Claude resumir isso", "pesquisa a fundo e me avisa" | Ilha aberta; o destino configurado | O texto da tarefa, para quem a faz (Gemini, Groq, Claude ou outro agente do servidor, este com cartão) |
| `anotacoes` | Notas e lembretes, sem aviso na hora. Só para quem está neste PC | "anota: comprar café", "o que eu anotei?" | Nada | Nada |
| `aplicativos` | Abre, traz para a frente e fecha apps; abre sites | "abre a calculadora", "fecha o bloco de notas", "abre youtube.com" | Controle | O endereço do site, pelo navegador |
| `assistente` | Lê, responde e fecha os avisos do Claude Code; não perturbe | "o que chegou?", "não me incomode por uma hora", "responde que pode seguir" | Ilha; para responder, app do Claude e Controle | A resposta, para o Claude, com cartão |
| `calculadora` | Contas e porcentagens | "quanto é 12 vezes 8?", "15% de 340" | Nada | Nada |
| `calendario` | Agenda, com aviso, e feriados. Só para quem está neste PC | "marca dentista sexta às 15h", "minha semana" | Nada | Nada |
| `catalogo_ecc` | Procura e ativa guias de programação | "o que o ecc tem para testes?", "ativa o guia de python" | Nada (vem no pacote) | Nada. Um guia ativado é lido pelo Claude Code nas tarefas de código |
| `claude_app` | Escreve e envia no app do Claude | "manda pro Claude que pode seguir" | App do Claude para desktop aberto; Controle | A mensagem, para o Claude. Cartão sempre, salvo no modo Ultron e sem dúvida da caixa |
| `cli` | Roda git, dotnet, python, py, node, npm, winget, wrangler e gh | "git status do projeto", "roda os testes" | Controle; uma pasta liberada; o programa instalado | O que o comando fizer. Com modelo da nuvem, a saída, com cartão até para ler |
| `codar` | Passa um trabalho de código ao Claude Code | "corrige o bug do login no projeto X" | Claude Code instalado e com a conta ligada | O pedido e os arquivos do projeto que ele ler, para o Claude |
| `conversor_unidades` | Converte medidas | "10 milhas em km", "2 xícaras em ml" | Nada | Nada |
| `cronometro` | Cronômetro no relógio da tela | "liga o cronômetro", "dispara", "registra", "quanto deu?" | Painel aberto | Nada |
| `datas` | Dias, idade e feriados nacionais | "quantos dias faltam pro Natal?", "que dia cai 7/9?" | Nada | Nada |
| `dev_rag` | Memória de como você programa | "guarda no DEV que eu prefiro funções curtas" | Memória ligada | As notas ligadas à tarefa de código, para quem a executa |
| `documentos` | Cria PDF, txt ou md em Documentos\Jarvis | "escreve uma carta pedindo férias, em PDF" | Controle; PySide6 (já vem) | Nada |
| `email` | Lista, lê, escreve, organiza e envia | "tem e-mail novo?", "responde a Ana que sim" | Conta ligada em Apps > E-mail e liberada para o Jarvis | Os pedidos ao seu provedor. O texto só vai a um modelo da nuvem se a conta permitir. Enviar, arquivar e lixeira mostram cartão |
| `escritorio` | Equipe de agentes numa tarefa | "monta uma equipe para planejar o site" | Claude Code; Gemini e Groq são opcionais | O pedido, para os agentes da equipe; os arquivos, só para o Claude |
| `fim_de_conversa` | Encerra a conversa por voz | "era só isso, valeu" | Conversa por voz aberta | Nada |
| `github` | Vê e mexe nos repositórios liberados | "tem notificação no GitHub?", "cria uma issue em ana/casa" | Token no app GitHub e o repositório liberado | Os pedidos ao GitHub. Tudo o que muda mostra cartão |
| `horario` | Hora em outras cidades e fusos | "que horas são em Tóquio?" | `tzdata` (já vem) | Nome da cidade, ao Open-Meteo, só se ela não está na base |
| `limpeza_email` | Regras e categorias para arrumar a caixa | "limpa minhas propagandas", "organiza meu e-mail" | O mesmo de `email` | Os pedidos ao provedor. Limpar e desfazer mostram cartão |
| `localidade` | Cidade do agente, dados de cidades e distâncias | "minha cidade é Curitiba", "distância de Recife a Natal" | Nada | Nome da cidade, ao Open-Meteo, só se ela não está na base |
| `memoria` | Guarda, procura e esquece o que sabe de você | "lembra que eu gosto de rock", "o que você sabe de mim?" | Memória ligada | Nada por si. A nuvem não recebe o que é particular |
| `midia` | Cria imagem, vídeo curto e 3D | "cria um logo de café", "faz um vídeo de bom dia" | Claude Code com conta; ferramenta de fora é opcional | O pedido, para o Claude (ou para a ferramenta que você ligou) |
| `monitor_pc` | Uso, temperaturas e FPS | "quanto está a temperatura da placa?" | Painel aberto; LibreHardwareMonitor para temperaturas | Nada, nunca (só modelo local) |
| `mouse` | Mover, clicar, arrastar e rolar | "rola pra baixo", "clique duplo" | Controle | Nada |
| `navegar` | Lê os botões da janela, clica pelo nome, escreve; abre páginas do GitHub | "clica em Salvar", "escreve bom dia no campo de busca" | Controle; Visão para ler a janela | Nada. Não é oferecida à nuvem, só `abrirNoNavegador` é |
| `pesquisa` | Fatos com pesquisa na internet | "quem ganhou a copa de 94?" | Chave da Groq | A pergunta, para a Groq |
| `pilha_de_tarefas` | Vê, pausa, retoma e cancela tarefas | "pausa a tarefa 3" | Ilha aberta | Nada |
| `previsao_do_tempo` | Previsão até 7 dias; clima típico sem internet | "vai chover amanhã?" | Internet (opcional) | As coordenadas da cidade, ao Open-Meteo |
| `spotify` | Toca pelo nome e diz o que toca | "toca Legião Urbana" | App do Spotify em português, com conta; Controle | A busca, para o Spotify |
| `teclado` | Digita, teclas, atalhos, volume e bloqueio | "aumenta o volume", "aperta enter", "bloqueia a tela" | Controle | Nada. Enter num app de mensagens envia a mensagem, com cartão sempre |
| `tela` | Captura, janelas abertas e cor de um ponto | "tira um print", "quais janelas estão abertas?" | Controle | Nada. A captura fica em `dados/capturas`, com cartão |
| `texto` | Conta e transforma textos | "quantas letras tem...?", "põe em maiúsculas" | Nada | Nada |
| `utilidades` | Sorteios, dados, senhas | "sorteia de 1 a 10", "gera uma senha" | Nada | Nada. A senha não vai para o histórico |
| `visao` | Vê a tela; analisa fotos, vídeos e arquivos; baixa mídia | "o que tem na minha tela?", "lê o contrato.pdf" | Visão; pasta liberada; modelo de visão. OpenCV, pypdf, python-docx e openpyxl conforme o arquivo | A imagem, **se o modelo de visão for da nuvem**. O texto de `lerArquivo` fica no PC |
| `wakeUpAndTalk` | Abre a conversa por voz | "vamos conversar por voz" | Microfone; ilha | Depende da [voz escolhida](voz.md) |
| `whatsapp` | Abre o WhatsApp Web, conta mensagens, importantes | "tem mensagem?", "a Ana é importante" | Celular para o QR; modelo local | Nada para modelos da nuvem. Ele não escreve nem envia |

## Ferramentas de cada uma

Fora das skills só há duas: `obterHoraAtual` e `abrirSkill`, em `model/ia/cerebro.py`.

| Skill | Quando entra | Ferramentas |
|---|---|---|
| `agent_router` | sempre | `criarTarefa` |
| `anotacoes` | pelo assunto | `salvarNota`, `criarLembrete`, `listarAnotacoes`, `lembretesVencidos`, `apagarAnotacao` |
| `aplicativos` | pelo assunto | `abrirApp`, `fecharApp`, `abrirSite`, `listarApps` |
| `assistente` | pelo assunto | `verAvisos`, `lerAviso`, `fecharAviso`, `responderAviso`, `naoPerturbe`, `naoAvisarSobre` |
| `calculadora` | pelo assunto | `calcular`, `porcentagem` |
| `calendario` | pelo assunto | `marcarEvento`, `verAgenda`, `fecharCalendario`, `mudarEvento`, `apagarEvento` |
| `catalogo_ecc` | pelo assunto | `buscarNoEcc`, `verItemDoEcc`, `ativarItemDoEcc`, `desativarItemDoEcc`, `guiasAtivosDoEcc` |
| `claude_app` | pelo assunto | `escreverNoClaude` |
| `cli` | pelo assunto | `rodarComando`, `verComandosCli` |
| `codar` | pelo assunto | `codar` |
| `conversor_unidades` | pelo assunto | `converterUnidade` |
| `cronometro` | pelo assunto | `cronometro` |
| `datas` | pelo assunto | `hoje`, `diaDaSemana`, `diferencaEntreDatas`, `somarDias`, `calcularIdade`, `feriadosDoAno`, `proximoFeriado` |
| `dev_rag` | pelo assunto | `guardarNoDev`, `buscarNoDev`, `esquecerDoDev` |
| `documentos` | pelo assunto | `criarDocumento` |
| `email` | pelo assunto | `listarEmails`, `listarPastas`, `lerEmail`, `abrirEmail`, `baixarAnexo`, `organizarEmails`, `redigirEmail`, `verRascunhos`, `enviarEmail` |
| `escritorio` | pelo assunto | `montarEquipe`, `abrirEscritorio` |
| `fim_de_conversa` | sempre | `encerrarConversa` |
| `github` | pelo assunto | `verNotificacoesGithub`, `verRepositorio`, `verIssues`, `abrirGithub`, `criarIssue`, `comentarIssue`, `salvarNoGithub`, `criarBranch`, `abrirPR`, `fazerMerge` |
| `horario` | pelo assunto | `horaEmCidade`, `diferencaDeFuso`, `converterHorario` |
| `limpeza_email` | pelo assunto | `verRegrasLimpeza`, `mudarRegraLimpeza`, `mudarAprendizado`, `protegerDaLimpeza`, `sugerirCategorias`, `criarCategorias`, `simularLimpeza`, `executarLimpeza`, `desfazerLimpeza` |
| `localidade` | pelo assunto | `minhaLocalidade`, `definirMinhaCidade`, `buscarCidade`, `distanciaEntreCidades` |
| `memoria` | pelo assunto | `guardarNaMemoria`, `buscarNaMemoria`, `buscarNaConversa`, `esquecer`, `mudarMemoriaBase` |
| `midia` | pelo assunto | `criarMidia`, `mudarMidia` |
| `monitor_pc` | pelo assunto | `lerSensores`, `ligarMonitor`, `mudarMonitor` |
| `mouse` | pelo assunto | `posicaoDoMouse`, `moverMouse`, `clicar`, `arrastar`, `rolar` |
| `navegar` | pelo assunto | `verJanela`, `clicarEm`, `escreverEm`, `abrirNoNavegador` |
| `pesquisa` | sempre | `pesquisar` |
| `pilha_de_tarefas` | pelo assunto | `mudarTarefa`, `verTarefa` |
| `previsao_do_tempo` | pelo assunto | `previsaoDoTempo`, `climaTipico` |
| `spotify` | pelo assunto | `tocarNoSpotify`, `tocandoAgora` |
| `teclado` | pelo assunto | `digitarTexto`, `pressionarTecla`, `atalho`, `bloquearTela` |
| `tela` | pelo assunto | `tamanhoDaTela`, `capturarTela`, `corDoPixel`, `listarJanelas`, `focarJanela` |
| `texto` | pelo assunto | `contarTexto`, `transformarTexto`, `ehPalindromo` |
| `utilidades` | pelo assunto | `sortearNumero`, `rolarDados`, `caraOuCoroa`, `escolherOpcao`, `gerarSenha`, `gerarId` |
| `visao` | pelo assunto | `verTela`, `localizarNaTela`, `analisarImagem`, `analisarVideo`, `lerArquivo`, `listarArquivos`, `baixarMidia` |
| `wakeUpAndTalk` | sempre | `iniciarConversa` |
| `whatsapp` | pelo assunto | `abrirWhatsapp`, `verMensagensWhatsapp`, `silenciarWhatsapp`, `importantesWhatsapp`, `fecharWhatsapp` |

## Como uma skill entra na conversa

1. `model/ia/skills.py` carrega cada pasta de `skills/`. As que começam com `_` ou `.` não contam. Uma com erro aparece em vermelho no painel e não derruba as outras.
2. A cada mensagem vão ao modelo as skills sem `QUANDO` e as que o `QUANDO` ligou pelas palavras. Se faltar uma, o modelo a abre com `abrirSkill`. Mandar todas gastaria milhares de tokens por chamada, boa parte dos 8.000 por minuto do plano grátis da Groq.
3. O cérebro chama a função. O resultado das ferramentas de `contexto_agente.DE_FORA` vai marcado como conteúdo, e não ordem.
4. O que mexe no PC passa por `controle.executar`: permissão ligada no painel, quem pediu, cartão se for perigoso, ação, registro.
5. Um modelo da nuvem não recebe as ferramentas de `DE_VISAO` (tela e arquivos) nem de `SO_LOCAL` (sensores e WhatsApp).

A aba **Skills** do painel mostra todas: o que cada uma faz, quantas ferramentas tem e se entra **Sempre** ou **Pelo assunto**. A chave liga e desliga: desligada, o agente não sabe que ela existe. **Recarregar** relê a pasta.

## Criar uma skill

```
skills/<nome>/skill.py   as ferramentas (opcional)
skills/<nome>/SKILL.md   instruções extras para o modelo (opcional)
```

Basta um dos dois. Um exemplo inteiro, em `skills/moeda/skill.py`:

```python
# SKILL — moeda: diz quantas notas cabem num valor.
QUANDO = r"\bnotas? de\b|troco"          # palavras que ligam a skill, sem acentos. Sem isto, ela vai sempre
INSTRUCOES = "Para troco e notas, use contarNotas. Não faça a conta de cabeça."      # opcional

def contarNotas(valor, nota):
    if nota <= 0:
        return "Não fiz: a nota tem de valer mais que zero."
    return f"Cabem {int(valor // nota)} notas de {nota} em {valor}."

FERRAMENTAS = [{
    "type": "function",
    "function": {
        "name": "contarNotas",
        "description": "Quantas notas de um valor cabem numa quantia.",
        "parameters": {
            "type": "object",
            "properties": {"valor": {"type": "number", "description": "A quantia"},
                           "nota": {"type": "number", "description": "O valor da nota"}},
            "required": ["valor", "nota"],
            "additionalProperties": False}}}]
```

Depois, **Recarregar** na aba Skills.

### O contrato

`testes/test_skills_contrato.py` confere tudo isto:

- A primeira linha é `# SKILL — nome: o que faz`. Ela vira a descrição do painel.
- Cada ferramenta tem uma função com o mesmo nome, e nenhum nome se repete entre skills.
- Os parâmetros descritos são os da função, com tipo conhecido, `additionalProperties: False` e descrição.
- Toda ferramenta ou skill citada num texto existe. Um modelo pequeno segue o texto ao pé da letra.

O que o teste não vê, e você precisa cuidar:

- Devolva texto curto. Se não deu, comece com "Não fiz:" e o motivo: é assim que o modelo sabe que nada aconteceu.
- Só a pessoa deste PC pode usar? Termine o arquivo com `acesso.soDaqui(globals(), FERRAMENTAS, "a recusa")`, de `skills/_comum/acesso.py`.
- Mexe no teclado, no mouse, em arquivos ou em programas? Passe por `controle.executar`, e nunca pelo `pyautogui` direto.
- Traz texto de fora (site, arquivo, mensagem)? Ponha o nome em `contexto_agente.DE_FORA`. Lê a tela ou arquivos? Em `DE_VISAO`. Nunca pode ir para a nuvem? Em `SO_LOCAL`.
- Uma skill nova sempre pergunta no modo Ultron: a lista das que dispensam (`DAQUI`, em `model/ia/dispensa.py`) é das que podem, e não das proibidas.
- Guarde dados em `dados/`, com `model/arquivo.py`, e não dentro de `skills/`.

### Importar

**Importar arquivo** aceita `.zip`, `.py` (vira `skill.py`) ou `.md` (vira `SKILL.md`). **Importar pasta** aceita uma pasta. A skill é copiada para `skills/` e já fica ativa, sem reiniciar. Um zip com caminhos como `../` é recusado.

**Uma skill é código Python e roda com as permissões do agente.** Só importe de quem você confia. A importada fica junto das do projeto, e o `.gitignore` não sabe qual é qual: veja [Publicar sem levar segredos](instalar-e-atualizar.md#publicar-sem-levar-segredos).

## Confirmações

| Ação | Pergunta quando |
|---|---|
| Enviar e-mail, marcar, arquivar, lixeira, limpar, desfazer limpeza | sempre |
| Qualquer mudança no GitHub | sempre |
| Enter num app de mensagens, texto com quebra de linha nele, tarefa para outro agente | sempre |
| Mandar no app do Claude | sempre, salvo no modo Ultron |
| Guardar captura, baixar foto ou vídeo | sempre |
| Comando da `cli` que muda algo ou aponta para fora da pasta; com modelo da nuvem, todos | sempre |
| Um modelo da nuvem quer esquecer ou mudar uma lembrança | sempre |
| Ativar um guia do catálogo | sempre |
| Atalho perigoso, digitar num terminal, fechar app, abrir ferramenta do sistema, clicar em Enviar, Comprar, Excluir, Instalar ou Permitir | com "Pedir confirmação nas ações perigosas" ligado (de fábrica) |
| Passar tarefa ao Claude, abrir o Escritório, criar mídia | por causa do gasto; no modo Ultron vira um aviso |
| Cada edição e cada comando do Claude Code numa tarefa de código | sempre |
| Apagar evento da agenda ou nota | **não pergunta** |

Sem resposta em 60 s (110 s nos pedidos do Claude Code), a resposta é não.

## Internet, cidades e fusos

As skills básicas só usam a internet com o Open-Meteo, aberto e sem chave, para a previsão e para achar cidades. Sem rede, a previsão devolve o **clima típico do mês**, com médias aproximadas embutidas, e avisa que não é previsão. A base offline tem 49 cidades, em `skills/_comum/cidades.py`. A de fábrica é São Paulo: diga a sua ("minha cidade é Curitiba") ou use `definirMinhaCidade`. O pacote `tzdata` deixa exatos os fusos com horário de verão no Windows.

## Controle do PC: teclado, mouse e tela

As skills `teclado`, `mouse` e `tela` deixam o agente usar o computador onde ele roda, com o `pyautogui` (`python -m pip install -r requirements.txt`).

| Skill | Ferramentas |
|---|---|
| `teclado` | digitarTexto (aceita acentos), pressionarTecla, atalho, bloquearTela |
| `mouse` | posicaoDoMouse, moverMouse, clicar, arrastar, rolar |
| `tela` | tamanhoDaTela, capturarTela, corDoPixel, listarJanelas, focarJanela |

Proteções (em `skills/_comum/controle.py`):

1. **Desligado por padrão.** Nada acontece até você ligar **Permitir que o agente controle o PC** na aba **Permissões** do painel.
2. **Só usuários autorizados.** Quem escreve na ilha está no próprio PC e não precisa estar na lista. Para quem vem pelo servidor: na aba **Permissões**, liste quem pode pedir, separando por vírgula. Com a lista vazia, ninguém pode. Quem não está na lista recebe "não tem permissão", mesmo estando no chat.
3. **Confirmação no PC.** Atalhos perigosos (Alt+F4, Ctrl+Alt+Del, Win+R, Win+L, Shift+Delete, Ctrl+W...) e qualquer texto ou Enter num terminal (cmd, PowerShell...) abrem uma pergunta na ilha ou, sem ela, numa caixa do Windows. Se ninguém responder em 60 s, a ação é recusada.
4. **Failsafe.** Jogar o mouse num canto da tela interrompe a ação. O agente nunca move o mouse até os cantos.
5. **Parar na hora.** Enquanto o agente usa o PC (e até 45 s depois da última ação dele), qualquer tecla, clique ou rolagem sua, ou o mouse andar mais de 40 px, para o agente. O pedido em andamento não mexe mais no teclado nem no mouse, e o agente avisa que parou. Um pedido novo pode usar o PC de novo. Responder a um pedido de permissão na ilha não conta. Isso usa ganchos do Windows que só escutam (não seguram nem mudam nada) e ignoram o que o próprio agente digita e clica, porque o Windows marca esses eventos como injetados. Os ganchos só ficam instalados nesses 45 s. Se o Windows não deixar instalar, vale o plano B: **Esc duas vezes** ou o mouse longe de onde o agente o deixou, olhando a cada 30 ms. Ideias do Pilot do [OpenUltron](https://github.com/codeWithNitish01/OpenUltron) (Apache 2.0) e do [freefall](https://github.com/walidboulanouar/freefall) (MIT).
6. **Texto com quebra de linha num app de mensagens** pede confirmação sempre, mesmo sem Enter no fim: cada quebra de linha é um Enter, que envia um pedaço da mensagem (regra do freefall).
7. **Registro.** Tudo, inclusive as recusas e as interrupções, fica em `dados/controle_pc.log`, com o nome de quem pediu. Do texto digitado fica só o número de letras. Acima de 500 KB ele vira `controle_pc.1.log`, no lugar do anterior: no máximo cerca de 1 MB.

A skill `mouse` clica em coordenadas. Para clicar pelo nome do botão, veja [Abrir apps](#abrir-apps-e-navegar-por-eles). `capturarTela` pede confirmação e só salva o arquivo em `dados/capturas/` (as 30 últimas) para você olhar.

## Abrir apps e navegar por eles

| Skill | Ferramentas |
|---|---|
| `aplicativos` | abrirApp, fecharApp, abrirSite (numa aba nova), listarApps |
| `navegar` | verJanela, clicarEm (um nome ou vários em sequência), escreverEm, abrirNoNavegador (veja [Navegador](apps.md#navegador)) |

Peça do seu jeito: "abre a calculadora e faz 12 vezes 8", "abre as configurações e procura teclado", "fecha o bloco de notas". Os apps são os do menu Iniciar, com os jogos. Se houver mais de um parecido, ele pergunta qual.

Os nomes dos botões e campos vêm da acessibilidade do Windows, a mesma dos leitores de tela (`skills/_comum/janelas.py`, com o `comtypes`). O `pyautogui` clica e digita. Se a ilha ou outra janela cobrir o botão, ele é acionado sem o mouse.

- **Pedem confirmação na ilha:** fechar apps, abrir terminais e ferramentas do sistema, clicar em botões como Enviar, Comprar, Excluir, Instalar e Permitir, e apertar Enter em apps de mensagem.
- **Nunca faz:** escrever em campos de senha ou de cartão, e mexer no painel e na ilha do próprio agente.
- `navegar` lê o que está na janela, então precisa de **Permitir visão** e só funciona com o modelo **Local**. Pela Groq, o agente abre e fecha apps, mas não navega neles.
- Jogos e alguns apps não dizem os nomes dos botões. Neles, o agente procura pela imagem da tela, o que é mais lento e menos exato.

## Spotify

"Toca Legião Urbana", "põe a playlist Metalzão", "que música é essa?". O agente procura no app do Spotify instalado e aperta tocar, sem chave nem login: o app só precisa estar com a sua conta. Se o nome for igual ao de algo na sua biblioteca, toca de lá; senão, o primeiro resultado da busca. Ele só diz "Tocando" depois de conferir na barra do player.

- Precisa de **Permitir que o agente controle o PC**. Não precisa de **Permitir visão** e funciona com qualquer modelo: dele só saem os nomes da música e do artista.
- Na busca, a janela do Spotify vem para a frente. O mouse não é usado.
- Pausar, pular e volume continuam nos comandos instantâneos e na skill `teclado`.
- Os botões são achados pelos nomes em português. Se trocar o idioma do Spotify, ajuste `skills/spotify/skill.py`.

## Documentos

"Faz um relatório sobre... em PDF", "escreve uma carta e salva". O agente escreve o texto, salva em `Documentos\Jarvis` e abre. O PDF é A4 e feito com o Qt (`PySide6-Essentials`), sem Word. Sem ele, dá para salvar em txt ou md.

- Nunca grava por cima: se o nome já existe, cria "Nome (2).pdf".
- Imagens e HTML no texto não entram: o documento não puxa nada do PC nem da internet.
- Precisa de **Permitir que o agente controle o PC**.

## Visão: tela, fotos, vídeos e arquivos

A skill `visao` usa um **modelo de visão**, que se configura em **Modelo que enxerga**, na aba **Modelos** do painel. Ele usa o mesmo endereço e a mesma chave da conexão. Os padrões são `qwen/qwen3.8-27b` no Groq e `qwen3.5-dizai` no Ollama. Com o campo vazio, a visão fica desligada.

| Ferramenta | O que faz |
|---|---|
| verTela | Olha a tela agora e responde à pergunta. Não salva nada. |
| localizarNaTela | Acha um botão, campo ou texto e devolve (x, y) para a skill mouse clicar. A posição é aproximada. |
| analisarImagem | Analisa uma foto de uma pasta liberada. |
| analisarVideo | Junta de 2 a 12 quadros espalhados num mosaico com o tempo de cada um e analisa. O som não é analisado. |
| lerArquivo | Lê texto e código, CSV, JSON, PDF, Word (.docx) e Excel (.xlsx), e devolve o conteúdo para o agente analisar. |
| listarArquivos | Mostra as pastas liberadas e o que há dentro delas. |
| baixarMidia | Baixa uma foto ou vídeo da internet para `dados/midias`. |

Proteções:
- **Permitir que o agente veja** vem desligado e é separado do controle do PC. Vale a mesma lista de quem pode pedir pelo servidor.
- Os arquivos só são lidos dentro das pastas liberadas no painel, e os do próprio agente (`dados/`, `config_agente.*`, `.env`) nunca, mesmo liberando a pasta de cima. Só `dados/capturas` e `dados/midias` se abrem. Caminhos com `..` que saem da pasta são recusados.
- **Ver e analisar não guarda nada.** Guardar ou baixar fotos e vídeos sempre pede permissão na tela do PC, mesmo com a confirmação das ações perigosas desligada. Isso vale para `baixarMidia` e para `capturarTela` da skill tela.
- `lerArquivo` mostra até 40.000 letras e não tem como pedir a parte seguinte.
- Com a visão na **nuvem**, as imagens são enviadas ao provedor (Groq). Com a visão **Local** (Ollama), elas não saem do PC.

## Linha de comando (`cli`)

Roda git, dotnet, python, py, node, npm, winget, wrangler e gh, um programa e uma lista de argumentos por vez. Nunca há shell: `|`, `&&` e `>` não funcionam.

- A pasta precisa estar nas **Pastas liberadas**. Os comandos que só leem (`git status`, `npm ls`) rodam direto. Os outros pedem permissão. Alguns nunca rodam: apagar, forçar push, desinstalar, mexer na configuração global, mostrar tokens.
- A lista fica em `dados/cli.json`, criada no primeiro uso: `leitura`, `leituraExata` e `proibidos` de cada programa, `tempoMaximo` (120 s) e `manterVariaveis`. As variáveis de ambiente com cara de chave são tiradas antes de o programa rodar.
- A saída volta com até 6.000 letras.
- O `git` obedece ao `.git/config` da pasta (`core.fsmonitor`, `diff.external`), que pode rodar programas. Só libere pastas que são suas.

Ideias do [CLI-Anything](https://github.com/HKUDS/CLI-Anything), sem usar o código dele.

## Codar

"Jarvis, coda um filtro de data no projeto X" vira uma tarefa para o Claude Code deste PC, na pasta do projeto. A skill olha a pasta, descobre as linguagens e manda junto os guias que servem: só eles são lidos.

- **Permissão:** antes de gastar o plano, a ilha pergunta (a não ser que você tenha dito "Claude" no pedido). Depois, cada edição, comando e ferramenta externa mostra um cartão, mesmo que você já tenha liberado aquilo para sempre no Claude Code. Sem resposta em 110 s, vale não.
- **Pasta:** diga o nome ou o caminho. Sem pasta, o agente pergunta. A raiz do disco, a sua pasta de usuário e as pastas do Windows são recusadas. Uma pasta nova só é criada com o seu sim.
- **Guias:** `guias/FLUXO.md` (como trabalhar), `guias/nossos/` (QML, MAUI e Blazor, .bat e PowerShell, Cloudflare Workers) e `guias/ecc/`, cópias sem alteração do [ecc](https://github.com/affaan-m/ecc) 2.2.3 (MIT). Só os textos vieram: nenhum hook, script ou instalador de lá. `guias/indice.json` diz qual guia serve para quê.
- **Guias seus:** ponha arquivos `.md` em `dados/guias_codigo/`. Eles ficam fora de `skills/` e não somem ao reinstalar.

## Catálogo do ecc

`skills/catalogo_ecc` tem o índice em português (`catalogo.json`) e os textos originais (`textos.zip`, conferidos por SHA256) do [ecc](https://github.com/affaan-m/ecc) 2.2.3, MIT. "O que o ecc tem para testes?" procura; "ativa o guia de Python" abre um cartão e copia aquele guia para `dados/guias_codigo/`, de onde a skill `codar` o usa. Hooks e servidores MCP aparecem só para consulta: não podem ser ativados.

## Limites conhecidos

- `spotify` depende dos nomes do app em português. `navegar` depende de a janela dizer os nomes.
- Ao colar um texto, a área de transferência volta 0,2 s depois. Num app lento pode sair o texto antigo, e uma imagem copiada se perde (suspeita, sem prova).
- `teclado` reconhece um terminal pelo título da janela. Um título trocado passa. `navegar` olha também o programa.
- Não há documento de Word: só PDF, txt e md.

[Voltar ao índice](README.md)
