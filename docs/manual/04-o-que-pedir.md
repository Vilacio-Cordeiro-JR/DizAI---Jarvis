# O que pedir

Fale do seu jeito. Os exemplos são só ideias.

Na tabela, **Precisa** diz o que ligar antes:

- **controle:** *Permitir que o agente controle o PC* (painel, aba **Permissões**);
- **visão:** *Permitir que o agente veja*, na mesma aba.

## Dia a dia

| Para | Diga | Precisa |
|---|---|---|
| Contas | "quanto é 12 vezes 8?", "15% de 340" | nada |
| Medidas | "10 milhas em km", "2 xícaras em ml" | nada |
| Datas e feriados | "quantos dias faltam pro Natal?", "que dia cai 7/9?" | nada |
| Hora em outro lugar | "que horas são em Tóquio?" | nada |
| Cidade e distância | "minha cidade é Curitiba", "distância de Recife a Natal" | nada |
| Tempo | "vai chover amanhã?" | internet (sem ela, só o clima típico do mês) |
| Sorteios e senhas | "sorteia de 1 a 10", "gera uma senha" | nada |
| Textos | "quantas letras tem essa frase?", "põe em maiúsculas" | nada |
| Pesquisa na internet | "quem ganhou a copa de 94?" | chave da Groq |

A cidade de fábrica é Santos. Diga a sua uma vez.

## Agenda e notas

| Para | Diga | Precisa |
|---|---|---|
| Marcar | "marca dentista sexta às 15h" | nada |
| Ver | "o que tenho na semana?" | nada |
| Desmarcar | "desmarca o dentista" | nada |
| Notas | "anota: comprar café", "o que eu anotei?" | nada |

O compromisso avisa 15 minutos antes, ou o tempo que você pedir. **Desmarcar e apagar nota não pedem confirmação.** A agenda e as notas só atendem quem está neste PC, e não quem fala pelo servidor.

## Memória

| Para | Diga |
|---|---|
| Guardar | "lembra que eu gosto de rock" |
| Consultar | "o que você sabe de mim?" |
| Apagar | "esquece que eu gosto de rock" |
| Como te tratar | "a partir de agora me chama de chefe" |
| Como você programa | "guarda no DEV que eu prefiro funções curtas" |

Veja o [capítulo 7](07-memoria-e-privacidade.md).

## Mexer no PC

| Para | Diga | Precisa | Pede confirmação |
|---|---|---|---|
| Abrir e fechar apps | "abre a calculadora", "fecha o bloco de notas" | controle | fechar apps; abrir terminais e ferramentas do sistema |
| Sites | "abre youtube.com" | controle | não |
| Botões e campos | "clica em Salvar", "escreve bom dia no campo de busca" | controle e visão, só com o modelo Local | botões como Enviar, Comprar, Excluir, Instalar |
| Teclado | "aumenta o volume", "aperta enter", "bloqueia a tela" | controle | atalhos perigosos, digitar em terminal, Enter em app de mensagem |
| Mouse | "rola pra baixo", "clique duplo" | controle | não |
| Tela | "tira um print", "quais janelas estão abertas?" | controle | tirar print |
| Música | "toca Legião Urbana", "que música é essa?" | controle e o app do Spotify, em português | não |
| Documentos | "escreve uma carta pedindo férias, em PDF" | controle | não |
| Ver | "o que tem na minha tela?", "lê o contrato.pdf" | visão. Para arquivos, também a pasta liberada | não |
| Linha de comando | "git status do projeto" | controle, pasta liberada e o programa instalado | o que muda algo ou sai da pasta |

Quando escreve num campo pelo nome, o Jarvis recusa os de senha e de cartão. O documento vai para **Documentos\Jarvis** e nunca passa por cima de outro. Ele faz PDF, txt e md, não faz Word.

Para liberar uma pasta, abra **Permissões** e aperte **Liberar uma pasta**.

Há **Pedir confirmação nas ações perigosas**, na aba Permissões. Deixe ligado. Mensagens a enviar perguntam mesmo se você desligar.

## E-mail, GitHub, WhatsApp

| Para | Diga | Pede confirmação |
|---|---|---|
| E-mail | "tem e-mail novo?", "responde a Ana que sim" | enviar, marcar, arquivar e lixeira |
| Limpeza | "limpa meus e-mails", "organiza meu e-mail" | limpar e desfazer |
| GitHub | "tem notificação no GitHub?", "cria uma issue no repositório casa" | tudo o que muda |
| WhatsApp | "abre o zap", "tem mensagem?", "a Bia é importante" | ele não escreve nem envia |

No WhatsApp, só "abre o zap" vale com qualquer modelo. O resto pede o modelo Local.

Os detalhes estão no [capítulo 5](05-apps.md).

## Trabalhos grandes e Claude

| Para | Diga | Precisa | Pede confirmação |
|---|---|---|---|
| Tarefa em segundo plano | "pesquisa a fundo e me avisa" | ilha e um cérebro | antes de gastar o plano do Claude, se você não falou "Claude" |
| Escolher quem faz | "pede pro Claude resumir isso" | Claude Code | não |
| Ver tarefas | "pausa a tarefa 3" | ilha | não |
| Programar | "corrige o bug do login no projeto X" | Claude Code | cada edição e comando |
| Equipe de agentes | "monta uma equipe para planejar o site" | Claude Code, Gemini ou o modelo do PC. Para arquivos, só o Claude Code | um cartão antes de começar, e cada edição |
| Imagem, vídeo, 3D | "cria um logo de café" | Claude Code | mostra a estimativa antes |
| Guias de código | "ativa o guia de Python" | nada | sim |
| App do Claude | "manda pro Claude que pode seguir" | app do Claude aberto e controle | sempre |
| Avisos do Claude | "o que chegou?", "não me incomode por uma hora" | avisos ligados | a resposta |

**Avisos do Claude:** para ligar, abra a ilha, aba **Conversa**, escolha **Claude** e aperte **Ligar avisos**. O botão aparece depois que você entra na conta. Outro jeito é dar dois cliques em **CONECTAR_CLAUDE.bat**.

No [modo Ultron](06-relogio-e-personalidades.md), alguns desses começam só com um aviso.

## Outros

| Para | Diga |
|---|---|
| Cronômetro | "liga o cronômetro", "dispara" |
| Monitor do PC | "liga o monitor", "como está a temperatura da placa?" (só com o modelo Local) |
| Voz | para começar, escreva "vamos conversar por voz". Para acabar, diga "era só isso, valeu" |
| Trocar quem responde | "fala com o Claude", "usa a Groq", "usa o Gemini", "volta pro local" |

## Ligar e desligar o que ele sabe fazer

Cada conjunto de habilidades se chama **skill**. No painel, aba **Skills**, a chave liga ou desliga cada uma. Desligada, o Jarvis não sabe que ela existe.

Dá para importar skills, com **Importar pasta** ou **Importar arquivo**. Uma skill é um programa e roda com as mesmas permissões do Jarvis. **Só importe de quem você confia.**

[Voltar ao índice](README.md) · Próximo: [Apps](05-apps.md)
