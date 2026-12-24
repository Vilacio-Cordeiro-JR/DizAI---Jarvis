"""GUIA — a lista única do que o Jarvis usa de fora: contas, chaves e programas. A página Primeiros passos do painel
(ilha/telas/PaginaGuia.qml) e o manual saem daqui.

Cada serviço diz para que serve, o que falta sem ele, o preço, os passos, onde se preenche, onde o segredo fica e o que sai do PC.
O estado é conferido sem gastar cota, sem abrir login e sem mostrar o valor de um segredo: só se há um guardado.
A tela nunca manda um endereço: manda o serviço e o número do link, e quem abre é abrir(), só com o que está nesta lista.

O manual em Markdown:  python -m model.guia"""
import os
import platform
import sys
import time
import urllib.parse
import webbrowser
from pathlib import Path
from types import SimpleNamespace

from model.pc import fps, sensores
from model.ia import modelo_local, modelos

CONFERIDO = "2026-12-24"          # quando os links foram conferidos
ESPERA_CLAUDE = 20                # segundos esperando o Claude dizer se há conta
# só estes, inteiros: um subdomínio ou um nome parecido não passa
DOMINIOS = frozenset({
    "www.python.org", "ollama.com", "console.groq.com", "aistudio.google.com", "claude.com", "code.claude.com", "git-scm.com",
    "myaccount.google.com", "support.google.com", "entra.microsoft.com", "learn.microsoft.com", "login.yahoo.com", "help.yahoo.com",
    "account.apple.com", "support.apple.com", "developers.cloudflare.com", "github.com", "docs.github.com", "www.spotify.com",
    "web.whatsapp.com", "faq.whatsapp.com", "www.ffmpeg.org"})
# como cada link foi conferido
ABRIU = "a página abriu e é a certa"
LOGIN = "pede login; o endereço está na ajuda oficial"
FECHADO = "não abriu daqui, porque o site recusa programas"

NO_CONFIG = "Em config_agente.json, na pasta do Jarvis, em texto puro. Não mande esse arquivo (nem a cópia .bak) a ninguém."
NO_COFRE = "com a proteção do Windows (DPAPI): só abre neste PC e neste usuário."
NADA = "Não há segredo para guardar."

GRUPOS = [("cerebro", "Cérebro", "Quem pensa e responde. Um destes basta para começar."),
          ("contas", "Contas", "Cada uma liga uma parte do Jarvis. Nenhuma é obrigatória."),
          ("programas", "Voz e programas", "Peças que se baixam uma vez.")]
CEREBROS = ("ollama", "groq", "gemini", "claude")
# sem nenhum cérebro, os três grátis aparecem como o que falta. O resto é sempre opcional
FALTAM_SEM_CEREBRO = ("ollama", "groq", "gemini")

# links: (o que é, endereço, como foi conferido). O primeiro é o do botão "Abrir site oficial".
# destino: onde aquilo se preenche. aba (e, dentro dela, pagina ou fim) = no painel; app = um app da ilha; ilha = a aba da ilha.
SERVICOS = [
    {"id": "ollama", "grupo": "cerebro", "nome": "Ollama (o modelo deste PC)",
     "para": "Conversar, usar as skills e ver a tela com um modelo que roda aqui, sem internet e sem mandar nada para fora.",
     "sem": "A conversa precisa da Groq, do Gemini ou do Claude. Ver a tela, ler janelas e os assuntos Local Only (WhatsApp, sensores) ficam fora.",
     "custo": "Grátis. O modelo ocupa uns 7,6 GB no disco e pede uma placa de vídeo de 8 GB.",
     "passos": ["Baixe e instale o Ollama. Ele não pede conta.",
                "Abra o Terminal do Windows e rode: ollama pull qwen3.5:9b",
                "No painel, em Modelos, no cartão Neste PC, ligue Usar o modelo deste PC."],
     "links": [("Baixar o Ollama", "https://ollama.com/download/windows", ABRIU), ("Ver o modelo", "https://ollama.com/library/qwen3.5:9b", ABRIU)],
     "onde": "Painel, Modelos, cartão Neste PC.", "segredo": NADA, "sai": "Nada. Só o download do modelo.", "destino": {"aba": "modelos"}},
    {"id": "groq", "grupo": "cerebro", "nome": "Groq (nuvem)",
     "para": "Pesquisar na internet, e conversar quando não há modelo neste PC ou quando um jogo está usando a placa de vídeo.",
     "sem": "O Jarvis perde a pesquisa rápida na internet. Nos jogos, quem conversa é o Gemini, se houver a chave dele. Sem os dois, ele fica em pausa.",
     "custo": "Grátis, com limites por minuto e por dia.",
     "passos": ["Entre no site da Groq e crie a conta.", "Em API Keys, aperte Create API Key e copie a chave. Ela aparece uma vez só.",
                "No painel, em Modelos, no cartão Nuvem, cole em Chave da API e aperte Salvar conexões."],
     "links": [("Criar a chave", "https://console.groq.com/keys", ABRIU), ("Ver os limites", "https://console.groq.com/docs/rate-limits", ABRIU)],
     "onde": "Painel, Modelos, cartão Nuvem.", "segredo": NO_CONFIG,
     "sai": "As pesquisas e as conversas feitas por ela. Senhas, chaves e cartões saem do texto antes.", "destino": {"aba": "modelos"}},
    {"id": "gemini", "grupo": "cerebro", "nome": "Gemini (Google AI Studio)",
     "para": "Fazer as tarefas em segundo plano e, se você escolher, conversar.",
     "sem": "As tarefas vão para a Groq ou para o modelo deste PC.",
     "custo": "Grátis, com limites por minuto e por dia. No plano grátis, o Google usa o que recebe para melhorar os produtos dele.",
     "passos": ["Entre no Google AI Studio com a sua conta Google.", "Aperte Create API key e copie a chave.",
                "No painel, em Modelos, no cartão Gemini (o último), cole em Chave da API e aperte Salvar o Gemini.",
                "Para conversar com ele, escolha Gemini em Conversa, no alto da mesma página."],
     "links": [("Criar a chave", "https://aistudio.google.com/apikey", LOGIN), ("Ver a ajuda", "https://aistudio.google.com/docs/api-key", ABRIU)],
     "onde": "Painel, Modelos, cartão Gemini.", "segredo": NO_CONFIG,
     "sai": "As tarefas e as conversas feitas por ele. A tela, os arquivos e as lembranças particulares não vão.",
     "destino": {"aba": "modelos", "fim": True}},
    {"id": "claude", "grupo": "cerebro", "nome": "Claude Code",
     "para": "Programar, criar imagens, vídeos e 3D, chefiar o Escritório e conversar com o Claude na ilha.",
     "sem": "Codar e criar mídia não funcionam. As outras tarefas vão para o Gemini, a Groq ou o modelo deste PC.",
     "custo": "Pago: pede um plano Pro, Max, Ultra, Team ou Enterprise, ou uma conta do Claude Console. O plano grátis não inclui.",
     "passos": ["Instale o Claude Code pela página oficial. O que vem com o app do Claude também serve.",
                "Abra a ilha, escolha Claude na aba Conversa e aperte Entrar.", "Faça o login na página que abrir no navegador."],
     "links": [("Conhecer e baixar", "https://claude.com/product/claude-code", ABRIU), ("Ver como instalar", "https://code.claude.com/docs/en/setup", ABRIU),
               ("Git para Windows (opcional)", "https://git-scm.com/install/windows", ABRIU)],
     "onde": "Na ilha, aba Conversa, com Claude escolhido.", "segredo": "O login fica com o próprio Claude Code. O Jarvis não lê nem guarda.",
     "sai": "O que você pede a ele e os arquivos que ele abrir na pasta do trabalho.", "destino": {"ilha": "Conversa"}},

    {"id": "gmail", "grupo": "contas", "nome": "Gmail",
     "para": "Ver, buscar, responder e arrumar os e-mails do Gmail no app E-mail.",
     "sem": "O app E-mail funciona só com as outras contas.", "custo": "Grátis.",
     "passos": ["Na conta Google, ligue a verificação em duas etapas.", "Abra a página Senhas de app, crie uma com o nome Jarvis e copie as 16 letras.",
                "No app E-mail, em Adicionar conta, escolha Gmail e cole a senha de app. Não use a sua senha normal."],
     "links": [("Criar a senha de app", "https://myaccount.google.com/apppasswords", LOGIN),
               ("Ver a ajuda", "https://support.google.com/accounts/answer/185833?hl=pt-BR", ABRIU)],
     "onde": "App E-mail, Adicionar conta, Gmail.", "segredo": "Em dados/contas_email.json, " + NO_COFRE,
     "sai": "O app fala direto com o Google. O texto dos e-mails só vai para um modelo da nuvem se você ligar isso na conta.",
     "destino": {"app": "email"}},
    {"id": "outlook", "grupo": "contas", "nome": "Outlook, Hotmail e Microsoft 365",
     "para": "Ver, buscar, responder e arrumar os e-mails da Microsoft no app E-mail.",
     "sem": "O app E-mail funciona só com as outras contas.",
     "custo": "O registro é grátis, mas a Microsoft pede uma conta do Azure, que pode pedir um cartão no cadastro.",
     "passos": ["No site do Entra, abra App registrations (Registros de aplicativo) e aperte New registration.",
                "Nome: Jarvis. Em tipos de conta, escolha a opção que inclui qualquer diretório e as contas pessoais da Microsoft. Aperte Register.",
                "Em Authentication (Autenticação), ligue Allow public client flows (Permitir fluxos de cliente público) e salve.",
                "Copie o Application (client) ID e cole no app E-mail, em Adicionar conta, Outlook.",
                "O app mostra um código: digite-o na página da Microsoft e entre na sua conta."],
     "links": [("Registrar o aplicativo", "https://entra.microsoft.com/", LOGIN),
               ("Ver a ajuda (em inglês)", "https://learn.microsoft.com/en-us/entra/identity-platform/quickstart-register-app", ABRIU)],
     "onde": "App E-mail, Adicionar conta, Outlook.", "segredo": "A autorização fica em dados/contas_email.json, " + NO_COFRE + " O Jarvis nunca vê a sua senha.",
     "sai": "O app fala direto com a Microsoft. O texto dos e-mails só vai para um modelo da nuvem se você ligar isso na conta.",
     "destino": {"app": "email"}},
    {"id": "outros_emails", "grupo": "contas", "nome": "Yahoo, iCloud e outros e-mails",
     "para": "Ligar ao app E-mail uma conta do Yahoo, do iCloud ou de qualquer serviço com IMAP e SMTP.",
     "sem": "O app E-mail funciona só com as outras contas.", "custo": "Grátis.",
     "passos": ["Yahoo: em Segurança da conta, crie uma senha de app.",
                "iCloud: na conta Apple, com a autenticação de dois fatores ligada, abra Senhas específicas de apps e gere uma.",
                "Outro serviço: procure na ajuda dele os servidores IMAP e SMTP.", "No app E-mail, em Adicionar conta, escolha o serviço e cole a senha."],
     "links": [("Yahoo: criar a senha", "https://login.yahoo.com/account/security", FECHADO), ("Yahoo: ajuda", "https://help.yahoo.com/kb/SLN15241.html", ABRIU),
               ("iCloud: criar a senha", "https://account.apple.com/", LOGIN), ("iCloud: ajuda", "https://support.apple.com/en-us/102654", ABRIU)],
     "onde": "App E-mail, Adicionar conta.", "segredo": "Em dados/contas_email.json, " + NO_COFRE,
     "sai": "O app fala direto com o serviço de e-mail. O texto só vai para um modelo da nuvem se você ligar isso na conta.",
     "destino": {"app": "email"}},
    {"id": "cloudflare", "grupo": "contas", "nome": "E-mail do seu domínio (Cloudflare)",
     "para": "Dar ao Jarvis uma caixa de e-mail própria, num domínio que é seu.",
     "sem": "Nada muda para quem usa Gmail, Outlook ou outro serviço.",
     "custo": "A conta da Cloudflare é grátis e o domínio é pago. Mandar e-mail para qualquer pessoa pede o plano pago dos Workers.",
     "passos": ["Tenha um domínio com o DNS na Cloudflare e sem outro serviço de e-mail nele.",
                "Publique o Worker de e-mail do Jarvis (email_worker) e guarde nele um token. O código dele ainda não vem junto com o Jarvis.",
                "No app E-mail, em Adicionar conta, escolha Domínio próprio e preencha o endereço do Worker e o token."],
     "links": [("Ver como funciona (em inglês)", "https://developers.cloudflare.com/email-service/get-started/route-emails/", ABRIU)],
     "onde": "App E-mail, Adicionar conta, Domínio próprio.", "segredo": "O token fica em dados/contas_email.json, " + NO_COFRE,
     "sai": "Os e-mails dessa caixa ficam na sua conta da Cloudflare.", "destino": {"app": "email"}},
    {"id": "github", "grupo": "contas", "nome": "GitHub",
     "para": "Ver as suas notificações e deixar o Jarvis ler e mexer nos repositórios que você liberar.",
     "sem": "O app GitHub fica vazio.", "custo": "Grátis.",
     "passos": ["Repositórios: abra a página do token, escolha Only select repositories, marque os repositórios e aperte Generate token.",
                "Notificações: é outro token. Na página dele, marque só notifications e aperte Generate token.",
                "No app GitHub, em Ajustes, cole cada um no seu campo. Dá para usar só um dos dois."],
     "links": [("Token de repositórios", "https://github.com/settings/personal-access-tokens/new?name=Jarvis&expires_in=90&contents=write&issues=write&pull_requests=write", FECHADO),
               ("Token de notificações", "https://github.com/settings/tokens/new?scopes=notifications&description=Jarvis", FECHADO),
               ("Criar uma conta", "https://github.com/signup", ABRIU),
               ("Ver a ajuda (em inglês)", "https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens", ABRIU)],
     "onde": "App GitHub, Ajustes.", "segredo": "Em dados/github.json, " + NO_COFRE,
     "sai": "Os pedidos vão direto ao GitHub. Um modelo da nuvem só lê arquivos, issues e PRs se você ligar isso nos Ajustes.",
     "destino": {"app": "github"}},
    {"id": "whatsapp", "grupo": "contas", "nome": "WhatsApp",
     "para": "Usar o WhatsApp Web numa janela do Jarvis e ouvir quem escreveu.",
     "sem": "O Jarvis não avisa das mensagens.",
     "custo": "Grátis. O navegador é o do Jarvis, que o WhatsApp não considera oficial: ele pode mostrar um alerta ou restringir a conta.",
     "passos": ["Abra o app WhatsApp do Jarvis.", "No celular, em Aparelhos conectados, aperte Conectar um aparelho e leia o código da tela."],
     "links": [("Ver a ajuda (em inglês)", "https://faq.whatsapp.com/668538004658079", ABRIU), ("WhatsApp Web no navegador", "https://web.whatsapp.com/", FECHADO)],
     "onde": "App WhatsApp.", "segredo": "O login fica em .dizai/whatsapp, na sua pasta de usuário. Não mande essa pasta a ninguém.",
     "sai": "Nomes e textos não vão para modelos da nuvem. Com uma voz do Edge, ele só diz que chegou mensagem.", "destino": {"app": "whatsapp"}},
    {"id": "spotify", "grupo": "contas", "nome": "Spotify",
     "para": "Tocar uma música, um artista ou uma playlist quando você pede.",
     "sem": "Os pedidos de música pelo nome não funcionam. Pausar, pular e o volume continuam.",
     "custo": "Tem plano grátis.",
     "passos": ["Instale o app do Spotify e entre na sua conta nele. Não há chave nem login no Jarvis.",
                "No painel, em Permissões, ligue Permitir que o agente controle o PC."],
     "links": [("Baixar o Spotify", "https://www.spotify.com/br-pt/download/windows/", ABRIU)],
     "onde": "No próprio app do Spotify, e no painel, em Permissões.", "segredo": "O login fica com o app do Spotify.",
     "sai": "O nome da música vai para a busca do Spotify.", "destino": {"aba": "permissoes"}},

    {"id": "voz", "grupo": "programas", "nome": "Voz",
     "para": "Falar com o Jarvis e ouvir a resposta. A transcrição roda neste PC.",
     "sem": "A conversa é só por escrito.", "custo": "Grátis. São uns 530 MB, uma vez, e mais 26 MB para reconhecer só a sua voz.",
     "passos": ["Abra a ilha, na aba Voz, e aperte Baixar voz.", "Ligue a voz e chame pelo nome.", "Se quiser, aperte Ensinar minha voz, para ele atender só você."],
     "links": [("Ver de onde vêm os arquivos", "https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models", ABRIU)],
     "onde": "Na ilha, aba Voz.", "segredo": "Não há senha. A marca da sua voz fica em .dizai/voz, na sua pasta de usuário.",
     "sai": "O som não sai. Com as vozes Antonio, Francisca e Thalita, o texto falado passa pela Microsoft. Com a Faber, nada sai.",
     "destino": {"ilha": "Voz"}},
    {"id": "memoria", "grupo": "programas", "nome": "Busca na memória (EmbeddingGemma)",
     "para": "Achar as lembranças pelo sentido, e não só pelas palavras.",
     "sem": "O Jarvis conversa normal, mas não usa as lembranças.", "custo": "Grátis. São 622 MB, e precisa do Ollama.",
     "passos": ["Instale o Ollama (o primeiro cartão desta página).", "No Terminal do Windows, rode: ollama pull embeddinggemma:300m"],
     "links": [("Ver o modelo", "https://ollama.com/library/embeddinggemma:300m", ABRIU)],
     "onde": "Nada a preencher. A aba Memória do painel mostra o resultado.", "segredo": NADA, "sai": "Nada. Só o download do modelo.",
     "destino": {"aba": "memoria"}},
    {"id": "lhm", "grupo": "programas", "nome": "LibreHardwareMonitor",
     "para": "Mostrar a temperatura e a voltagem do processador e a velocidade dos coolers no Monitor do PC.",
     "sem": "O Monitor mostra o resto: uso, memória, disco, rede e a placa NVIDIA.", "custo": "Grátis, de código aberto.",
     "passos": ["Baixe o zip da versão mais nova, na página de Releases, e extraia numa pasta.",
                "Abra o programa como administrador. Ele pede para instalar o driver PawnIO.",
                "Em Options, Remote Web Server, use o endereço 127.0.0.1 e a porta 8085, e ligue o servidor.",
                "No painel, em Apps, Monitor do PC, Configurar, aperte Salvar e testar."],
     "links": [("Baixar", "https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases", ABRIU)],
     "onde": "Painel, Apps, Monitor do PC, Configurar, Endereço dos sensores.", "segredo": NADA, "sai": "Nada.",
     "destino": {"aba": "apps", "pagina": "monitor"}},
    {"id": "presentmon", "grupo": "programas", "nome": "PresentMon (FPS dos jogos)",
     "para": "Mostrar o FPS e o tempo de quadro do jogo no Monitor do PC.",
     "sem": "O Monitor funciona, sem o FPS.", "custo": "Grátis, de código aberto, da Intel.",
     "passos": ["Em Releases, baixe o programa de linha de comando, PresentMon-(versão)-x64.exe. Não é o instalador .msi.",
                "Ponha o arquivo na pasta ferramentas, dentro da pasta do Jarvis. Se ela não existir, crie.",
                "Ponha o seu usuário no grupo Usuários de log de desempenho do Windows, saia da conta e entre de novo.",
                "No painel, em Apps, Monitor do PC, marque o item FPS."],
     "links": [("Baixar", "https://github.com/GameTechDev/PresentMon/releases", ABRIU)],
     "onde": "Na pasta ferramentas do Jarvis.", "segredo": NADA, "sai": "Nada.", "destino": {"aba": "apps", "pagina": "monitor"}},
    {"id": "ffmpeg", "grupo": "programas", "nome": "FFmpeg",
     "para": "Pôr a narração nos vídeos que o Jarvis cria.", "sem": "Os vídeos saem sem som.", "custo": "Grátis, de código aberto.",
     "passos": ["Na página oficial, em Windows, siga para gyan.dev e baixe o ffmpeg-release-essentials.zip.",
                "Extraia numa pasta fixa.", "Ponha a pasta bin dele no PATH do Windows, ou escreva o caminho do ffmpeg.exe em config_agente.json, em midia, ffmpeg.",
                "Feche e abra o Jarvis."],
     "links": [("Baixar", "https://www.ffmpeg.org/download.html", ABRIU)],
     "onde": "No PATH do Windows ou em config_agente.json.", "segredo": NADA, "sai": "Nada.", "destino": None},
    {"id": "python", "grupo": "programas", "nome": "Python",
     "para": "Rodar o Jarvis. O ABRIR_AGENTE.bat cria um Python só dele e instala o que falta.",
     "sem": "O Jarvis não abre.", "custo": "Grátis.",
     "passos": ["Baixe o Python 3.11.9, Windows installer (64-bit).", "No instalador, marque Add python.exe to PATH.", "Abra o ABRIR_AGENTE.bat."],
     "links": [("Baixar o Python 3.11", "https://www.python.org/downloads/release/python-3119/", ABRIU)],
     "onde": "Nada a preencher.", "segredo": NADA, "sai": "Nada. Só o download dos pacotes, do pypi.org.", "destino": None},
]
POR_ID = {s["id"]: s for s in SERVICOS}


# ---------- abrir ----------
def validar(url):
    """O endereço, se é https, de um domínio do guia e está na lista. Senão, ValueError."""
    u = urllib.parse.urlsplit(str(url))
    if u.scheme != "https" or u.netloc not in DOMINIOS or not any(url == link for s in SERVICOS for _, link, _ in s["links"]):
        raise ValueError("esse endereço não está na lista do guia")
    return url


def abrir(id, n=0, abridor=None):
    """Abre o link n do serviço no navegador da pessoa, onde estão os logins dela. Devolve False se nenhum navegador abriu."""
    servico = POR_ID.get(id) if isinstance(id, str) else None
    if servico is None or type(n) is not int or not 0 <= n < len(servico["links"]):
        raise ValueError("esse link não está na lista do guia")
    return bool((abridor or webbrowser.open)(validar(servico["links"][n][1])))


# ---------- o estado de agora: cada um devolve (pronto?, detalhe). None = ainda conferindo ----------
def _ollama(c):
    local, nomes = c.config["llm"]["local"], (c.visto or {}).get("ollama")
    if c.visto is None:
        return None, "Conferindo o Ollama."
    if nomes is None:
        return False, "O Ollama não respondeu. Ele está instalado e aberto?"
    modelo = local["modelo"]
    if modelo in nomes or modelo == modelo_local.PERFIL and modelo_local.BASE in nomes:
        return True, "O Ollama está aberto e o modelo está no PC."
    return False, f"O Ollama está aberto, mas falta o modelo. Rode: ollama pull {modelo_local.BASE if modelo == modelo_local.PERFIL else modelo}"


def _groq(c):
    if c.ilha.groq.problema():
        return False, "Falta a chave."
    casa = urllib.parse.urlsplit(c.config["llm"]["nuvem"]["url"]).hostname or ""
    if casa != "groq.com" and not casa.endswith(".groq.com"):
        return True, f"A Nuvem está ligada a outro serviço: {casa}."
    return True, "Há uma chave guardada. Para saber se ela vale, use Testar o modelo, em Modelos."


def _gemini(c):
    if not c.ilha.gemini.resumo()["temChave"]:
        return False, "Falta a chave."
    problema = c.ilha.gemini.problema()
    return True, f"Há uma chave guardada, mas {problema}." if problema else "Há uma chave guardada."


def _claude(c):
    claude = c.ilha.claude
    if not claude.comando():
        return False, "O Claude Code não está neste PC."
    if claude.logado:
        return True, "Instalado e com a sua conta."
    if claude.logado is None:
        return (None, "Conferindo a conta.") if c.visto is None or c.visto.get("claude") == "conferindo" else (False, "Instalado, mas não consegui conferir a conta.")
    return False, "Instalado. Falta entrar na sua conta, na ilha."


def _emails(*quais):
    def conferir(c):
        n = sum((conta.get("servico") or conta["tipo"]) in quais for conta in c.ilha.email.correio.contas())
        return bool(n), f"{n} conta{'s' * (n > 1)} no app E-mail." if n else "Nenhuma conta ainda."
    return conferir


def _github(c):
    tem = c.ilha.github.github.estado()["contas"]
    if not any(tem.values()):
        return False, "Nenhum token ainda."
    if all(tem.values()):
        return True, "Os dois tokens estão ligados."
    return True, "Só o token de repositórios está ligado." if tem["repos"] else "Só o token de notificações está ligado."


def _whatsapp(c):
    if c.ilha.whatsapp.falta():
        return False, "Falta o PySide6-WebEngine. Feche o Jarvis e abra pelo ABRIR_AGENTE.bat, que instala."
    return False, "A janela está pronta para usar. O login só se vê nela: o Jarvis não confere daqui."


def _spotify(c):
    lugares = [Path(os.environ[v]) / p for v, p in (("APPDATA", "Spotify/Spotify.exe"), ("LOCALAPPDATA", "Microsoft/WindowsApps/Spotify.exe")) if os.environ.get(v)]
    if any(os.path.lexists(p) for p in lugares):          # o da Microsoft Store é um atalho que não se deixa abrir
        return True, "O app está instalado. A conta se vê nele."
    return False, "Não achei o app do Spotify neste PC."


def _voz(c):
    voz = c.ilha.voz.resumo()
    if voz["faltam"]:
        return False, f"Falta instalar: {', '.join(voz['faltam'])}. Feche o Jarvis e abra pelo ABRIR_AGENTE.bat."
    if voz["baixando"] is not None:
        return False, f"Baixando: {voz['baixando']}%."
    return (True, "Ligada." if voz["ligada"] else "Baixada, e desligada agora.") if voz["instalada"] else (False, "Falta baixar os arquivos de voz.")


def _memoria(c):
    nomes = (c.visto or {}).get("ollama")
    if c.visto is None:
        return None, "Conferindo o Ollama."
    if nomes is None:
        return False, "O Ollama não respondeu."
    modelo = c.ilha.memoria.embutir.modelo
    return (True, "O modelo está no PC.") if modelo in nomes else (False, f"Falta o modelo. Rode: ollama pull {modelo}")


def _lhm(c):
    if c.visto is None:
        return None, "Conferindo os sensores."
    return (True, "Respondendo.") if c.visto["lhm"] else (False, "Não respondeu. Ele está aberto, com o Remote Web Server ligado?")


def _presentmon(c):
    return (True, "O programa está na pasta ferramentas.") if fps.acharPresentMon() else (False, "Não está na pasta ferramentas.")


CONFERIR = {"ollama": _ollama, "groq": _groq, "gemini": _gemini, "claude": _claude, "gmail": _emails("gmail"), "outlook": _emails("microsoft"),
            "outros_emails": _emails("yahoo", "icloud", "outro"), "cloudflare": _emails("jarvis"), "github": _github, "whatsapp": _whatsapp,
            "spotify": _spotify, "voz": _voz, "memoria": _memoria, "lhm": _lhm, "presentmon": _presentmon,
            "ffmpeg": lambda c: (True, "Encontrado.") if c.ilha.midia._ffmpeg() else (False, "Não encontrei no PATH nem na configuração."),
            "python": lambda c: (True, f"Rodando no Python {platform.python_version()}.")}


def olhar(ilha, monitor, config, avisar=lambda visto: None):
    """O que leva alguns segundos: o Ollama, os sensores e a conta do Claude. Rode numa thread. avisar(visto): há novidade.
    Não carrega modelo, não gasta cota e não abre login."""
    try:
        nomes = modelos.locais(config["llm"]["local"]["url"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):       # fora do ar, ou outro programa no lugar do Ollama
        nomes = None
    visto = {"ollama": nomes, "lhm": sensores.testarLhm(monitor.c["lhm"])[0], "claude": ""}
    claude = ilha.claude
    if claude.comando() and not claude.logado:       # quem já entrou não precisa ser conferido de novo
        avisar({**visto, "claude": "conferindo"})
        claude.atualizar()
        fim = time.monotonic() + ESPERA_CLAUDE
        while claude._consultando and not claude.logado and time.monotonic() < fim:
            time.sleep(0.2)
    avisar(visto)
    return visto


def estados(ilha, monitor, config, visto=None):
    """{id: {"estado": "pronto", "falta", "opcional" ou "conferindo", "detalhe"}}. visto: o que olhar() trouxe; None = ainda não olhei."""
    c, r = SimpleNamespace(ilha=ilha, monitor=monitor, config=config, visto=visto), {}
    for id, conferir in CONFERIR.items():
        try:
            r[id] = conferir(c)
        except Exception as erro:                    # um arquivo travado não esconde os outros
            r[id] = False, f"Não consegui conferir ({type(erro).__name__})."
    temCerebro = any(r[id][0] for id in CEREBROS)
    return {id: {"estado": "pronto" if pronto else "conferindo" if pronto is None else
                 "falta" if id in FALTAM_SEM_CEREBRO and not temCerebro else "opcional", "detalhe": detalhe} for id, (pronto, detalhe) in r.items()}


def paraTela(ilha, monitor, config, agente, visto=None):
    """Tudo o que a página mostra. grupos é sempre igual; o que muda vem separado, para a tela não se refazer."""
    e = estados(ilha, monitor, config, visto)
    prontos, cerebro = sum(x["estado"] == "pronto" for x in e.values()), any(e[id]["estado"] == "pronto" for id in CEREBROS)
    conferindo = not cerebro and any(e[id]["estado"] == "conferindo" for id in CEREBROS)
    if conferindo:
        resumo = "Conferindo o que já está pronto."
    elif not cerebro:
        resumo = "Falta um cérebro para o Jarvis pensar. Escolha um: Ollama, Groq ou Gemini."
    elif agente.cerebro.modoEco and agente.modeloPrincipal == "local":
        resumo = "Um cérebro está pronto, mas a conversa ainda não usa nenhum. Em Modelos, escolha quem faz a Conversa ou ligue Usar o modelo deste PC."
    else:
        resumo = "O essencial está pronto. O resto é opcional: ligue só o que for usar."
    return {"grupos": [{"nome": nome, "texto": texto, "servicos": [_paraTela(s) for s in SERVICOS if s["grupo"] == g]} for g, nome, texto in GRUPOS],
            "estados": e, "prontos": prontos, "total": len(SERVICOS), "resumo": resumo, "cerebro": cerebro,
            "novo": visto is not None and not cerebro and not conferindo}


def _paraTela(s):
    campos = ("id", "nome", "para", "sem", "custo", "passos", "onde", "segredo", "sai", "destino")
    return {**{k: s[k] for k in campos}, "links": [{"nome": nome, "site": urllib.parse.urlsplit(url).netloc} for nome, url, _ in s["links"]]}


# ---------- o manual ----------
def markdown():
    linhas = []
    for g, nome, texto in GRUPOS:
        linhas += [f"## {nome}", "", texto, ""]
        for s in (s for s in SERVICOS if s["grupo"] == g):
            linhas += [f"### {s['nome']}", "", s["para"], "", f"- **Sem ele:** {s['sem']}", f"- **Preço:** {s['custo']}", f"- **Onde se preenche:** {s['onde']}",
                       f"- **Onde o segredo fica:** {s['segredo']}", f"- **O que sai do PC:** {s['sai']}", "",
                       *(f"{i}. {p}" for i, p in enumerate(s["passos"], 1)), "",
                       *(f"- [{rotulo}]({url}) (conferido em {CONFERIDO}: {como})" for rotulo, url, como in s["links"]), ""]
    return "\n".join(linhas)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(markdown())
