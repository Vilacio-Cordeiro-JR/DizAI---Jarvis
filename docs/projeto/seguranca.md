# Segurança e privacidade

O que o Jarvis protege, o que ele não protege, o que sai do PC e onde cada segredo fica. Para avisar de uma falha, veja [SECURITY.md](../../SECURITY.md).

## Contra o que ele protege

| Ameaça | O que existe |
|---|---|
| O modelo erra ou é enganado por um texto (site, e-mail, arquivo, tela) | texto de fora vai marcado como conteúdo; enviar uma mensagem ou um e-mail, mudar algo no GitHub ou por um comando e passar tarefa a outro agente mostram um cartão; sem resposta, é não. Cliques em Enviar, Comprar, Excluir e afins e atalhos perigosos só perguntam com **Pedir confirmação nas ações perigosas** ligado (de fábrica). As exceções estão nos [Limites conhecidos](#limites-conhecidos) |
| Uma pessoa que fala pelo servidor | não alcança memória, e-mail, GitHub, WhatsApp, sensores, notas nem agenda; controla o PC só se estiver na lista, que vem vazia |
| Um segredo colado na conversa | senhas, chaves, cartões e códigos saem do texto antes de ir para a nuvem (`model/segredos.py`) |
| Dado particular indo para a nuvem | lembranças particulares, três dos cinco blocos da memória base, a imagem da tela, o conteúdo de arquivos, os sensores e o WhatsApp não vão para a Groq nem para o Gemini (imagens vão só se você escolher a **Visão** na nuvem; títulos de janelas e o que um comando ou o GitHub devolvem podem ir: veja a tabela abaixo) |
| Outro usuário do Windows, ou a cópia do OneDrive | senhas de e-mail e tokens do GitHub fechados pelo Windows (DPAPI): só abrem neste PC e neste usuário |
| Outro aparelho da rede | a ponte só escuta em `127.0.0.1` |
| Um programa que lê `dados/ponte_local.json` | com aquela chave só se pede permissão e se avisa. Não dá para virar a ilha nem responder a um pedido. Enquanto uma equipe do Escritório trabalha, o segredo dela também está em `dados/`, e com os dois dá para chamar as ferramentas da equipe |
| O agente mudar as próprias permissões | ele não clica nem digita no painel, na ilha e nos apps |
| Uma sessão do Claude lendo os dados do Jarvis | regras `deny` de leitura e escrita em `dados/`, `config_agente.*`, `.env*` e `~/.dizai` |
| Ficar sem o controle do PC | qualquer tecla, clique ou movimento seu para o agente; mouse num canto da tela também |

## O que ele não protege

**Um programa malicioso na sua conta do Windows.** Ele pode ler os arquivos em texto puro, pedir ao Windows para abrir o que o DPAPI fechou, ler a memória das janelas, trocar o código do Jarvis e clicar em **Permitir**. As chaves separadas da ponte fecham só o caminho fácil. Isso vale para qualquer programa deste tipo, e não há parede ali.

**Uma skill importada.** É código Python com as permissões do agente. Só importe de quem você confia.

**O que você aprova.** Um comando aprovado numa sessão do Claude (`python`, `node`, um `.bat`) pode abrir por dentro um arquivo que a regra `deny` fecha às ferramentas dele.

## O que sai do PC, e para quem

Com o modelo deste PC, a voz Faber, sem chave da nuvem nem do Gemini, sem o Claude e com o servidor de conversas desligado, a conversa não vai para nenhum modelo de fora. O clima, as cidades, o Spotify, o navegador e os apps ligados continuam usando a internet (veja a tabela). Com uma chave guardada, mesmo no modo Local, as pesquisas e as tarefas vão para a nuvem.

| Quando | O que sai | Para quem |
|---|---|---|
| Conversa, skills ou tarefa na Groq ou no Gemini | as mensagens daquele histórico (separado do local), sem segredos; os blocos "Quem você é" e "Como você trabalha"; as lembranças não particulares; a hora; os títulos das tarefas abertas e dos avisos; o nome do app da frente; o que as skills respondem, inclusive títulos de janelas | Groq ou Google |
| Pesquisa na internet | só a pergunta | Groq (ou quem estiver em **Consultas**) |
| Claude na ilha, tarefa ou código | o texto, sem segredos, as instruções (personalidade, notas do DEV RAG, guias) e os arquivos que ele abrir na pasta do trabalho | Anthropic |
| Mídia | o pedido | Anthropic, ou a ferramenta de fora que você ligou |
| Escritório | a tarefa, conforme o cartão. Gemini e Groq não leem arquivos | Anthropic, Google, Groq |
| Voz Antonio, Francisca ou Thalita | o texto falado, sem segredos e sem mensagens do WhatsApp. Num pedido de permissão, o texto, o destinatário e o assunto de mensagens e e-mails ficam de fora; dos outros pedidos, o começo é falado, e pode ter o caminho de uma pasta | Microsoft |
| Visão escolhida na nuvem | as imagens | o serviço escolhido |
| E-mail | os pedidos da conta. O texto só vai a um modelo da nuvem se a conta permitir, e vem desligado | o seu provedor |
| GitHub | os pedidos. O conteúdo só vai a um modelo da nuvem se você ligar | GitHub |
| WhatsApp | a página oficial fala com o WhatsApp. O agente não envia nada | WhatsApp (Meta) |
| Navegador | o que você visita, e as buscas no Google | os sites |
| Clima e cidades | nome ou coordenadas da cidade | Open-Meteo |
| Spotify | o nome procurado | Spotify |
| Servidor de conversas, se ligado | as respostas nos chats e as tarefas a outros agentes | o servidor que você configurou |
| Instalação | só downloads | pypi.org, GitHub (modelos de voz), Ollama |

Não há telemetria nem servidor do projeto.

No plano grátis do Gemini, o Google usa o que recebe para melhorar os produtos dele.

O som do microfone nunca sai nem é gravado.

## Onde cada segredo fica

| Segredo | Onde | Proteção |
|---|---|---|
| Chaves da nuvem, do Gemini, do modelo forte e do servidor | `config_agente.json` e a cópia `config_agente.bak` | **nenhuma: texto puro** |
| As mesmas, se você preferir o `.env` | `.env` | **nenhuma: texto puro** |
| Senhas de app e autorizações de e-mail | `dados/contas_email.json` | DPAPI |
| Tokens do GitHub | `dados/github.json` | DPAPI |
| Chave da ferramenta de imagem de fora | `dados/midia_chaves.json` | DPAPI |
| Login do WhatsApp e dos navegadores | `~/.dizai/whatsapp`, `navegador_ilha` e `navegador` | a do próprio Chromium ou Edge |
| Marca da sua voz (dado biométrico) | `~/.dizai/voz/minha_voz.npy` | nenhuma |
| Conta do Claude e do Spotify | com os programas deles | o Jarvis não lê |
| Chave da ponte | `dados/ponte_local.json`, só com o agente aberto | trocada a cada abertura |

O painel nunca recebe o valor de uma chave guardada: só sabe se há uma. A lista de todos os arquivos está em [Dados](dados.md).

## Limites conhecidos

- **As chaves em texto puro** em `config_agente.json` são o ponto mais fraco. Não mande esse arquivo a ninguém nem o deixe numa pasta compartilhada.
- **O filtro de segredos não é perfeito.** Uma senha que é uma palavra comum só é reconhecida depois de ":" ou entre aspas.
- **O que é "particular" é um palpite** do modelo local e de uma lista de palavras. Confira na aba Memória.
- **A ligação com o servidor de conversas não é cifrada** (TCP comum, em `controller/conexao.py`), e a API key vai nela. Use no próprio PC ou numa rede em que você confia.
- **No modo Local, um endereço de outro computador** recebe tudo o que é particular, como se fosse este.
- **Títulos de tarefas** criadas na conversa local vão junto quando a conversa passa para a nuvem.
- **O que o modelo local leu** (um e-mail, um arquivo, a tela) pode ir dentro de uma tarefa, pesquisa ou criação que ele passa para a nuvem, mesmo de uma conta de e-mail sem essa permissão. Só é barrado o que a lista de palavras particulares reconhece (senha, CPF, endereço, salário e afins) e você não disse no pedido.
- **O Claude trabalha, de fábrica, na pasta acima da pasta do Jarvis**, e lê o que está nela sem perguntar (fora o que as regras `deny` fecham). Se ali há coisa sua, aponte `"claude": {"pasta": "..."}` para outra pasta.
- **Sem cartão:** clicar por coordenadas (skill `mouse`) não pergunta, e no modo Ultron uma mensagem que você pediu vai ao app do Claude sem perguntar, se não houver dúvida sobre a caixa.
- **Rascunhos de e-mail** ficam em texto puro e continuam no disco depois de remover a conta.
- **O registro** `dados/controle_pc.log` não guarda o texto digitado, só o número de letras, mas guarda comandos, endereços, buscas do Spotify e títulos de janelas.
- **Os avisos "Senhor, ..." e o e-mail pela voz:** o resumo de um aviso, sem senhas, é falado. Com voz do Edge, passa pela Microsoft.
- **Um pedido falso na ilha:** um programa na sua conta pode mostrar um pedido com a cara dos do Claude. O sim volta só para ele.
- **Anexos:** programas são recusados, mas `.docm` e outros do Office com macros ainda passam, e o arquivo salvo não leva a marca "veio da internet".
- **Agenda e notas:** o × de um evento apaga sem perguntar, e o agente também apaga eventos e notas sem cartão.
- **Skills do projeto e `git`:** uma pasta com `.git` de outra pessoa pode ter configuração que roda programas.
- **Regras de limpeza antigas** com "com.br" continuam valendo até serem salvas de novo.
- Fechar o Claude Code, o WhatsApp Web e as vozes do Edge por dentro não é possível: valem os termos e a disponibilidade de cada serviço.

[Voltar ao índice](README.md)
