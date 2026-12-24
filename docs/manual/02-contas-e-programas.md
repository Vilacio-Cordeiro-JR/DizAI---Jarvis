# Contas e programas

Para começar você precisa de duas coisas: o **Python** e **um cérebro** (Ollama, Groq, Gemini ou Claude). O resto é opcional.

No próprio Jarvis esta lista está no painel, na aba **Guia**. Ela mostra o que já está pronto. O botão **Configurar** leva ao lugar certo.

![Aba Guia do painel](../imagens/painel-guia.png)

## Resumo

| Serviço | Para que serve | Preço | Precisa? |
|---|---|---|---|
| [Ollama](#ollama-o-modelo-deste-pc) | Conversar sem internet e ver a tela | Grátis | Um cérebro basta |
| [Groq](#groq-nuvem) | Conversar na nuvem e pesquisar | Grátis, com limites | Um cérebro basta |
| [Gemini](#gemini-google-ai-studio) | Tarefas e conversa na nuvem | Grátis, com limites | Um cérebro basta |
| [Claude Code](#claude-code) | Programar, criar imagens e vídeos | Pago | Um cérebro basta |
| [Gmail](#gmail) | E-mail | Grátis | Não |
| [Outlook e Microsoft 365](#outlook-hotmail-e-microsoft-365) | E-mail | Grátis (o Azure pode pedir cartão) | Não |
| [Yahoo, iCloud e outros](#yahoo-icloud-e-outros-e-mails) | E-mail | Grátis | Não |
| [E-mail do seu domínio](#e-mail-do-seu-domínio-cloudflare) | Caixa própria do Jarvis | Domínio pago | Não |
| [GitHub](#github) | Notificações e repositórios | Grátis | Não |
| [WhatsApp](#whatsapp) | Avisos de mensagem | Grátis | Não |
| [Spotify](#spotify) | Tocar música pelo nome | Tem plano grátis | Não |
| [Voz](#voz) | Falar e ouvir | Grátis (530 MB) | Não |
| [Busca na memória](#busca-na-memória-embeddinggemma) | Lembrar pelo sentido | Grátis (622 MB) | Não |
| [LibreHardwareMonitor](#librehardwaremonitor) | Temperaturas no monitor | Grátis | Não |
| [PresentMon](#presentmon-fps-dos-jogos) | FPS dos jogos | Grátis | Não |
| [FFmpeg](#ffmpeg) | Narração nos vídeos | Grátis | Não |
| [Python](#python) | Rodar o Jarvis | Grátis | **Sim** |

## Cérebro

### Ollama (o modelo deste PC)

Conversar, usar as skills e ver a tela com um modelo que roda aqui, sem internet e sem mandar nada para fora.

- **Preço:** Grátis. O modelo ocupa uns 7,6 GB no disco e pede uma placa de vídeo de 8 GB.
- **Sem ele:** A conversa precisa da Groq, do Gemini ou do Claude. Os assuntos Local Only (WhatsApp, sensores) ficam fora. Se você ligar a visão sem ele, as imagens vão para a nuvem.
- **Onde preencher:** Painel, Modelos, cartão Neste PC.
- **Onde o segredo fica:** Não há segredo para guardar.
- **O que sai do PC:** Nada. Só o download do modelo.

**Passos:**

1. Baixe e instale o Ollama. Ele não pede conta.
2. Abra o Terminal do Windows e rode: ollama pull qwen3.5:9b
3. No painel, em Modelos, no cartão Neste PC, ligue Usar o modelo deste PC.

**Links oficiais:** [Baixar o Ollama](https://ollama.com/download/windows) · [Ver o modelo](https://ollama.com/library/qwen3.5:9b)

### Groq (nuvem)

Pesquisar na internet, e conversar quando não há modelo neste PC ou quando um jogo está usando a placa de vídeo.

- **Preço:** Grátis, com limites por minuto e por dia.
- **Sem ele:** O Jarvis perde a pesquisa rápida na internet. Nos jogos, quem conversa é o Gemini, se houver a chave dele. Sem os dois, ele fica em pausa.
- **Onde preencher:** Painel, Modelos, cartão Nuvem.
- **Onde o segredo fica:** Em config_agente.json, na pasta do Jarvis, em texto puro. Não mande esse arquivo (nem a cópia .bak) a ninguém.
- **O que sai do PC:** As pesquisas e as conversas feitas por ela. Senhas, chaves e cartões saem do texto antes.

**Passos:**

1. Entre no site da Groq e crie a conta.
2. Em API Keys, aperte Create API Key e copie a chave. Ela aparece uma vez só.
3. No painel, em Modelos, no cartão Nuvem, cole em Chave da API e aperte Salvar conexões.

**Links oficiais:** [Criar a chave](https://console.groq.com/keys) · [Ver os limites](https://console.groq.com/docs/rate-limits)

### Gemini (Google AI Studio)

Fazer as tarefas em segundo plano e, se você escolher, conversar.

- **Preço:** Grátis, com limites por minuto e por dia. No plano grátis, o Google usa o que recebe para melhorar os produtos dele.
- **Sem ele:** As tarefas vão para a Groq ou para o modelo deste PC.
- **Onde preencher:** Painel, Modelos, cartão Gemini.
- **Onde o segredo fica:** Em config_agente.json, na pasta do Jarvis, em texto puro. Não mande esse arquivo (nem a cópia .bak) a ninguém.
- **O que sai do PC:** As tarefas e as conversas feitas por ele. A tela, os arquivos e as lembranças particulares não vão.

**Passos:**

1. Entre no Google AI Studio com a sua conta Google.
2. Aperte Create API key e copie a chave.
3. No painel, em Modelos, no cartão Gemini (o último), cole em Chave da API e aperte Salvar o Gemini.
4. Para conversar com ele, escolha Gemini em Conversa, no alto da mesma página.

**Links oficiais:** [Criar a chave](https://aistudio.google.com/apikey) · [Ver a ajuda](https://aistudio.google.com/docs/api-key)

### Claude Code

Programar, criar imagens, vídeos e 3D, chefiar o Escritório e conversar com o Claude na ilha.

- **Preço:** Pago: pede um plano Pro, Max, Ultra, Team ou Enterprise, ou uma conta do Claude Console. O plano grátis não inclui.
- **Sem ele:** Codar e criar mídia não funcionam. As outras tarefas vão para o Gemini, a Groq ou o modelo deste PC.
- **Onde preencher:** Na ilha, aba Conversa, com Claude escolhido.
- **Onde o segredo fica:** O login fica com o próprio Claude Code. O Jarvis não lê nem guarda.
- **O que sai do PC:** O que você pede a ele e os arquivos que ele abrir na pasta do trabalho.

**Passos:**

1. Instale o Claude Code pela página oficial. O que vem com o app do Claude também serve.
2. Abra a ilha, escolha Claude na aba Conversa e aperte Entrar.
3. Faça o login na página que abrir no navegador.

**Links oficiais:** [Conhecer e baixar](https://claude.com/product/claude-code) · [Ver como instalar](https://code.claude.com/docs/en/setup) · [Git para Windows (opcional)](https://git-scm.com/install/windows)

## Contas

### Gmail

Ver, buscar, responder e arrumar os e-mails do Gmail no app E-mail.

- **Preço:** Grátis.
- **Sem ele:** O app E-mail funciona só com as outras contas.
- **Onde preencher:** App E-mail, Adicionar conta, Gmail.
- **Onde o segredo fica:** Em dados/contas_email.json, com a proteção do Windows (DPAPI): só abre neste PC e neste usuário.
- **O que sai do PC:** O app fala direto com o Google. O texto dos e-mails só vai para um modelo da nuvem se você ligar isso na conta.

**Passos:**

1. Na conta Google, ligue a verificação em duas etapas.
2. Abra a página Senhas de app, crie uma com o nome Jarvis e copie as 16 letras.
3. No app E-mail, em Adicionar conta, escolha Gmail. Escreva o seu endereço, cole a senha de app e aperte Ligar conta. Não use a sua senha normal.

**Links oficiais:** [Criar a senha de app](https://myaccount.google.com/apppasswords) · [Ver a ajuda](https://support.google.com/accounts/answer/185833?hl=pt-BR)

### Outlook, Hotmail e Microsoft 365

Ver, buscar, responder e arrumar os e-mails da Microsoft no app E-mail.

- **Preço:** O registro é grátis, mas a Microsoft pede uma conta do Azure, que pode pedir um cartão no cadastro.
- **Sem ele:** O app E-mail funciona só com as outras contas.
- **Onde preencher:** App E-mail, Adicionar conta, Outlook.
- **Onde o segredo fica:** A autorização fica em dados/contas_email.json, com a proteção do Windows (DPAPI): só abre neste PC e neste usuário. O Jarvis nunca vê a sua senha.
- **O que sai do PC:** O app fala direto com a Microsoft. O texto dos e-mails só vai para um modelo da nuvem se você ligar isso na conta.

**Passos:**

1. No site do Entra, abra App registrations (Registros de aplicativo) e aperte New registration.
2. Nome: Jarvis. Em tipos de conta, escolha a opção que inclui qualquer diretório e as contas pessoais da Microsoft. Aperte Register.
3. Em Authentication (Autenticação), ligue Allow public client flows (Permitir fluxos de cliente público) e salve.
4. Copie o Application (client) ID. No app E-mail, em Adicionar conta, Outlook, cole em ID do aplicativo (cliente) e aperte Ligar conta.
5. O app mostra um código: digite-o na página da Microsoft e entre na sua conta.

**Links oficiais:** [Registrar o aplicativo](https://entra.microsoft.com/) · [Ver a ajuda (em inglês)](https://learn.microsoft.com/en-us/entra/identity-platform/quickstart-register-app)

### Yahoo, iCloud e outros e-mails

Ligar ao app E-mail uma conta do Yahoo, do iCloud ou de qualquer serviço com IMAP e SMTP.

- **Preço:** Grátis.
- **Sem ele:** O app E-mail funciona só com as outras contas.
- **Onde preencher:** App E-mail, Adicionar conta.
- **Onde o segredo fica:** Em dados/contas_email.json, com a proteção do Windows (DPAPI): só abre neste PC e neste usuário.
- **O que sai do PC:** O app fala direto com o serviço de e-mail. O texto só vai para um modelo da nuvem se você ligar isso na conta.

**Passos:**

1. Yahoo: em Segurança da conta, crie uma senha de app.
2. iCloud: na conta Apple, com a autenticação de dois fatores ligada, abra Senhas específicas de apps e gere uma.
3. Outro serviço: procure na ajuda dele os servidores IMAP e SMTP.
4. No app E-mail, em Adicionar conta, escolha o serviço. Escreva o seu endereço, cole a senha e aperte Ligar conta.

**Links oficiais:** [Yahoo: criar a senha](https://login.yahoo.com/account/security) · [Yahoo: ajuda](https://help.yahoo.com/kb/SLN15241.html) · [iCloud: criar a senha](https://account.apple.com/) · [iCloud: ajuda](https://support.apple.com/en-us/102654)

### E-mail do seu domínio (Cloudflare)

Dar ao Jarvis uma caixa de e-mail própria, num domínio que é seu.

- **Preço:** A conta da Cloudflare é grátis e o domínio é pago. Mandar e-mail para qualquer pessoa pede o plano pago dos Workers.
- **Sem ele:** Nada muda para quem usa Gmail, Outlook ou outro serviço.
- **Onde preencher:** App E-mail, Adicionar conta, Domínio próprio.
- **Onde o segredo fica:** O token fica em dados/contas_email.json, com a proteção do Windows (DPAPI): só abre neste PC e neste usuário.
- **O que sai do PC:** Os e-mails dessa caixa ficam na sua conta da Cloudflare.

**Passos:**

1. Tenha um domínio com o DNS na Cloudflare e sem outro serviço de e-mail nele.
2. Publique o Worker de e-mail do Jarvis (email_worker) e guarde nele um token. O código dele ainda não vem junto com o Jarvis.
3. No app E-mail, em Adicionar conta, escolha Domínio próprio e preencha o endereço do Worker e o token.

**Links oficiais:** [Ver como funciona (em inglês)](https://developers.cloudflare.com/email-service/get-started/route-emails/)

### GitHub

Ver as suas notificações e deixar o Jarvis ler e mexer nos repositórios que você liberar.

- **Preço:** Grátis.
- **Sem ele:** O app GitHub fica vazio.
- **Onde preencher:** App GitHub, Ajustes.
- **Onde o segredo fica:** Em dados/github.json, com a proteção do Windows (DPAPI): só abre neste PC e neste usuário.
- **O que sai do PC:** Os pedidos vão direto ao GitHub. Um modelo da nuvem só lê arquivos, issues e PRs se você ligar isso nos Ajustes.

**Passos:**

1. Repositórios: abra a página do token, escolha Only select repositories, marque os repositórios e aperte Generate token.
2. Notificações: é outro token. Na página dele, marque só notifications e aperte Generate token.
3. No app GitHub, em Ajustes, cole cada um no seu campo e aperte Ligar token. Dá para usar só um dos dois.

**Links oficiais:** [Token de repositórios](https://github.com/settings/personal-access-tokens/new?name=Jarvis&expires_in=90&contents=write&issues=write&pull_requests=write) · [Token de notificações](https://github.com/settings/tokens/new?scopes=notifications&description=Jarvis) · [Criar uma conta](https://github.com/signup) · [Ver a ajuda (em inglês)](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)

### WhatsApp

Usar o WhatsApp Web numa janela do Jarvis e ouvir quem escreveu.

- **Preço:** Grátis. O navegador é o do Jarvis, que o WhatsApp não considera oficial: ele pode mostrar um alerta ou restringir a conta.
- **Sem ele:** O Jarvis não avisa das mensagens.
- **Onde preencher:** App WhatsApp.
- **Onde o segredo fica:** O login fica em .dizai/whatsapp, na sua pasta de usuário. Não mande essa pasta a ninguém.
- **O que sai do PC:** Nomes e textos não vão para modelos da nuvem. Com uma voz do Edge, ele só diz que chegou mensagem.

**Passos:**

1. Abra o app WhatsApp do Jarvis.
2. No celular, em Aparelhos conectados, aperte Conectar um aparelho e leia o código da tela.

**Links oficiais:** [Ver a ajuda (em inglês)](https://faq.whatsapp.com/668538004658079) · [WhatsApp Web no navegador](https://web.whatsapp.com/)

### Spotify

Tocar uma música, um artista ou uma playlist quando você pede.

- **Preço:** Tem plano grátis.
- **Sem ele:** Os pedidos de música pelo nome não funcionam. Pausar, pular e o volume continuam.
- **Onde preencher:** No próprio app do Spotify, e no painel, em Permissões.
- **Onde o segredo fica:** O login fica com o app do Spotify.
- **O que sai do PC:** O nome da música vai para a busca do Spotify.

**Passos:**

1. Instale o app do Spotify e entre na sua conta nele. Não há chave nem login no Jarvis.
2. No painel, em Permissões, ligue Permitir que o agente controle o PC.

**Links oficiais:** [Baixar o Spotify](https://www.spotify.com/br-pt/download/windows/)

## Voz e programas

### Voz

Falar com o Jarvis e ouvir a resposta. A transcrição roda neste PC.

- **Preço:** Grátis. São uns 530 MB, uma vez, e mais 26 MB para reconhecer só a sua voz.
- **Sem ele:** A conversa é só por escrito.
- **Onde preencher:** Na ilha, aba Voz.
- **Onde o segredo fica:** Não há senha. A marca da sua voz fica em .dizai/voz, na sua pasta de usuário.
- **O que sai do PC:** O som não sai. Com as vozes Antonio, Francisca e Thalita, o texto falado passa pela Microsoft. Com a Faber, nada sai.

**Passos:**

1. Abra a ilha, na aba Voz, e aperte Baixar voz.
2. Ligue a voz e chame pelo nome.
3. Se quiser, aperte Ensinar minha voz, para ele atender só você.

**Links oficiais:** [Ver de onde vêm os arquivos](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models)

### Busca na memória (EmbeddingGemma)

Achar as lembranças pelo sentido, e não só pelas palavras.

- **Preço:** Grátis. São 622 MB, e precisa do Ollama.
- **Sem ele:** O Jarvis conversa normal, mas não usa as lembranças.
- **Onde preencher:** Nada a preencher. A aba Memória do painel mostra o resultado.
- **Onde o segredo fica:** Não há segredo para guardar.
- **O que sai do PC:** Nada. Só o download do modelo.

**Passos:**

1. Instale o Ollama (o primeiro cartão desta página).
2. No Terminal do Windows, rode: ollama pull embeddinggemma:300m

**Links oficiais:** [Ver o modelo](https://ollama.com/library/embeddinggemma:300m)

### LibreHardwareMonitor

Mostrar a temperatura e a voltagem do processador e a velocidade dos coolers no Monitor do PC.

- **Preço:** Grátis, de código aberto.
- **Sem ele:** O Monitor mostra o resto: uso, memória, disco, rede e a placa NVIDIA.
- **Onde preencher:** Painel, Apps, Monitor do PC, Configurar, Endereço dos sensores.
- **Onde o segredo fica:** Não há segredo para guardar.
- **O que sai do PC:** Nada.

**Passos:**

1. Baixe o zip da versão mais nova, na página de Releases, e extraia numa pasta.
2. Abra o programa como administrador. Ele pede para instalar o driver PawnIO.
3. Em Options, Remote Web Server, use o endereço 127.0.0.1 e a porta 8085, e ligue o servidor.
4. No painel, em Apps, Monitor do PC, Configurar, aperte Salvar e testar.

**Links oficiais:** [Baixar](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases)

### PresentMon (FPS dos jogos)

Mostrar o FPS e o tempo de quadro do jogo no Monitor do PC.

- **Preço:** Grátis, de código aberto, da Intel.
- **Sem ele:** O Monitor funciona, sem o FPS.
- **Onde preencher:** Na pasta ferramentas do Jarvis.
- **Onde o segredo fica:** Não há segredo para guardar.
- **O que sai do PC:** Nada.

**Passos:**

1. Em Releases, baixe o programa de linha de comando, PresentMon-(versão)-x64.exe. Não é o instalador .msi.
2. Ponha o arquivo na pasta ferramentas, dentro da pasta do Jarvis. Se ela não existir, crie.
3. Ponha o seu usuário no grupo Usuários de log de desempenho do Windows, saia da conta e entre de novo.
4. No painel, em Apps, Monitor do PC, marque o item FPS.

**Links oficiais:** [Baixar](https://github.com/GameTechDev/PresentMon/releases)

### FFmpeg

Pôr a narração nos vídeos que o Jarvis cria.

- **Preço:** Grátis, de código aberto.
- **Sem ele:** Os vídeos saem sem som.
- **Onde preencher:** No PATH do Windows ou em config_agente.json.
- **Onde o segredo fica:** Não há segredo para guardar.
- **O que sai do PC:** Nada.

**Passos:**

1. Na página oficial, em Windows, siga para gyan.dev e baixe o ffmpeg-release-essentials.zip.
2. Extraia numa pasta fixa.
3. Ponha a pasta bin dele no PATH do Windows, ou escreva o caminho do ffmpeg.exe em config_agente.json, em midia, ffmpeg.
4. Feche e abra o Jarvis.

**Links oficiais:** [Baixar](https://www.ffmpeg.org/download.html)

### Python

Rodar o Jarvis. O ABRIR_AGENTE.bat cria um Python só dele e instala o que falta.

- **Preço:** Grátis.
- **Sem ele:** O Jarvis não abre.
- **Onde preencher:** Nada a preencher.
- **Onde o segredo fica:** Não há segredo para guardar.
- **O que sai do PC:** Nada. Só o download dos pacotes, do pypi.org.

**Passos:**

1. Baixe o Python 3.11.9, Windows installer (64-bit).
2. No instalador, marque Add python.exe to PATH.
3. Abra o ABRIR_AGENTE.bat.

**Links oficiais:** [Baixar o Python 3.11](https://www.python.org/downloads/release/python-3119/)

## O que não pede cadastro

| O quê | Para que serve | O que sai do PC |
|---|---|---|
| Open-Meteo | Previsão do tempo e busca de cidades | O nome da cidade e as coordenadas |
| Vozes do Microsoft Edge | Vozes Antonio, Francisca e Thalita | O texto falado, para a Microsoft |
| Microsoft Edge (já vem no Windows) | O navegador do Jarvis fora da ilha | O que você fizer nos sites |
| Driver da NVIDIA | Uso e temperatura da placa de vídeo | Nada |

Há ainda dois extras, para quem quiser:

- **Servidor DizAI** (outro programa): deixa falar com o agente de fora deste PC. Preencha em **Painel > Geral > Servidor**. A API key fica em `config_agente.json`, sem proteção. As mensagens dos chats vão para esse servidor.
- **Ferramenta de foto realista de fora:** nenhuma vem ligada. Quase sempre é paga. O pedido da imagem vai para o serviço que você escolher.

Preços e limites mudam. Confira no site do serviço antes de decidir.

[Voltar ao índice](README.md) · Próximo: [Primeiros passos](03-primeiros-passos.md)
