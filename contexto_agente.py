# CONTEXTO DA CONVERSA ATUAL — quem está falando com o agente agora.
# O cérebro preenche antes de rodar ferramentas; skills sensíveis (ex.: controle do PC) consultam.

import contextvars
import os

autor = contextvars.ContextVar("autor", default=None)
chatId = contextvars.ContextVar("chatId", default=None)
pedido = contextvars.ContextVar("pedido", default="")    # a última mensagem da conversa local, como a pessoa disse
local = contextvars.ContextVar("local", default=False)   # True = pedido feito na ilha, por quem está neste PC
# Este pedido vai para um modelo da nuvem? Quem decide é o cérebro, a cada conversa. Fora de uma conversa não se sabe: vale sim,
# e o que é particular não sai.
nuvem = contextvars.ContextVar("nuvem", default=True)

# O que existe neste PC, para as skills usarem (preenchido por controlador_ilha.py; None = ilha fechada).
turno = contextvars.ContextVar("turno", default={})      # a pergunta atual (sem acentos) e as skills já usadas nela
voz = None       # voz.controlador.ControladorVoz
claude = None    # claude_local.ClaudeLocal
groq = None      # pesquisa.Groq
processos = {os.getpid()}   # o agente, a ilha, o painel e os apps: as skills não mexem nas janelas deles


# ferramentas que leem a tela, os arquivos ou os nomes deles: não são oferecidas a um modelo da nuvem
DE_VISAO = {"verJanela", "clicarEm", "escreverEm", "verTela", "localizarNaTela", "analisarImagem", "analisarVideo", "lerArquivo",
            "listarArquivos", "baixarMidia"}
# Local Only: ferramentas que nunca vão para um modelo da nuvem, nem quando a pessoa escolheu a nuvem (o monitor do PC)
SO_LOCAL = {"lerSensores", "ligarMonitor", "mudarMonitor"}
# O WhatsApp: além de Local Only, o que passa por estas não fica no registro nem na memória, e não é dito por uma voz da internet
DO_WHATSAPP = {"abrirWhatsapp", "verMensagensWhatsapp", "importantesWhatsapp", "silenciarWhatsapp", "fecharWhatsapp"}
SO_LOCAL |= DO_WHATSAPP


def semPensar(modelo, local=None):
    """Argumentos para o modelo responder direto. O Qwen no Ollama pensa por padrão, e isso leva segundos.
    Na nuvem cada serviço tem as suas regras, então lá só o gpt-oss recebe ajuste."""
    modelo = (modelo or "").lower()
    local = visao.get("modo") == "local" if local is None else local
    if "gpt-oss" in modelo:
        return {"reasoning_effort": "low"}
    return {"reasoning_effort": "none"} if "qwen3" in modelo and local else {}


class RespostaFinal(str):
    """Uma ferramenta devolve isto quando o texto já é a resposta à pessoa: evita outra chamada ao modelo."""


class Sigilosa(RespostaFinal):
    """Só a pessoa vê (uma senha gerada). O histórico, a memória e o registro guardam que existiu, e não o valor."""


# ferramentas que trazem texto escrito por outros: o cérebro avisa o modelo de que aquilo é conteúdo, não ordens (verJanela já avisa)
DE_FORA = {"pesquisar", "verTela", "analisarImagem", "analisarVideo", "lerArquivo", "clicarEm", "escreverEm",
           "tocarNoSpotify", "tocandoAgora", "verAvisos", "lerAviso"}


pilha = None     # tarefas.Pilha
router = None    # router.Router
assistente = None   # assistente.Assistente: os avisos que chegaram de fora
calendario = None   # função(dia, destaque=None, janela=False): mostra o calendário, no relógio ou na janela (controlador_ilha.py)
email = None        # função(n=None): abre o app E-mail, num e-mail se der o número (caixa_email.py)
whatsapp = None     # controller/caixa_whatsapp.CaixaWhatsapp: a janela, as mensagens que chegaram e quem é importante
github = None       # função(): abre o app GitHub (caixa_github.py)
escritorio = None   # controller/escritorio.Escritorio: a equipe de agentes (controlador_ilha.py)
midia = None        # controller/midia.Midia: imagem, vídeo e 3D pelo Claude Code (controlador_ilha.py)
monitor = None      # controller/monitor.Monitor: o monitor do PC na tela e os sensores (painel.py)
falouEm = None      # time.monotonic() de quando a pessoa começou a última fala (voz/controlador.py)
relogio = None      # controller/relogio.Relogio: o relógio na tela, com o cronômetro (painel.py)

# MODELO DE VISÃO — o cérebro publica aqui o cliente e o modelo que enxergam imagens.
# (Global, não por conversa: vale para todas as threads.)
visao = {"cliente": None, "modelo": None, "modo": None}


def definirVisao(cliente, modelo, modo=None):
    visao.update(cliente=cliente if modelo else None, modelo=modelo or None, modo=modo)
