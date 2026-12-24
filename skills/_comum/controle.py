# BASE DE SEGURANÇA DO CONTROLE DO PC — usada pelas skills teclado, mouse, tela, aplicativos, navegar e visao.
#
# Regras (config em _AgenteIA/dados/controle_pc.json, editável pelo painel):
#   1. Desligado por padrão: nada acontece até alguém ligar "Permitir controle do PC" no painel.
#   2. Pelo servidor, só os usuários da lista "usuariosPermitidos" podem pedir (lista vazia = ninguém).
#      Quem escreve na ilha está neste PC e não precisa estar na lista.
#   3. Ações perigosas (atalhos como Alt+F4, digitar num terminal...) pedem confirmação
#      no próprio PC: na ilha ou, sem ela, numa caixa do Windows. Sem resposta, são recusadas.
#   4. Failsafe do pyautogui: jogar o mouse num canto da tela interrompe a ação.
#   5. Esc duas vezes, ou a pessoa mexer o mouse enquanto o agente está usando o PC, para o pedido (ver Vigia).
#   6. Tudo fica registrado em _AgenteIA/dados/controle_pc.log (e no controle_pc.1.log, o anterior). Do que é digitado, só quantas letras.

import ctypes
import re
import sys
import threading
import time
from ctypes import wintypes
from datetime import datetime

from model import arquivo
from model.apps import navegador

from . import cidades

ARQUIVO_CONFIG = cidades.PASTA_DADOS / "controle_pc.json"
ARQUIVO_LOG = cidades.PASTA_DADOS / "controle_pc.log"
LIMITE_LOG = 500_000          # bytes: ao passar disto, o registro vira controle_pc.1.log, no lugar do anterior, e começa outro
PADRAO = {"ativo": False, "usuariosPermitidos": [], "confirmarPerigosas": True,
          "visaoAtiva": False, "pastasPermitidas": []}

MAX_TEXTO = 2000
_confirmador = None          # função(texto) -> bool, registrada pelo painel
_pausa = None                # função() -> bool, registrada pelo painel (ver definirPausa)
_gui = None                  # pyautogui (ou um falso, nos testes)
_trava = threading.Lock()
_travaAcao = threading.Lock()   # a conversa e uma tarefa não mexem no teclado e no mouse ao mesmo tempo
INTERROMPIDO = ("Não fiz: a pessoa interrompeu o controle do PC ({motivo}). Ela quer usar o PC agora: não tente de novo "
                "neste pedido; diga que parou e espere ela pedir outra vez.")


class Pergunta(str):
    """Texto da confirmação, com as partes separadas para a ilha montar o cartão."""
    autor = descricao = motivo = titulo = ""


class Envio(str):
    """Motivo de confirmação de uma ação que manda uma mensagem a alguém. Pergunta sempre, mesmo com
    "Confirmar ações perigosas" desligado: a pessoa quer ver toda mensagem antes de ela sair."""


class MudancaDeMemoria(str):
    """Motivo de confirmação de uma mudança na memória. Pergunta sempre."""


# Apps em que Enter costuma enviar a mensagem
MENSAGEIROS = re.compile(r"whatsapp|discord|telegram|slack|teams|messenger|instagram|outlook|gmail|e-?mail|skype|signal"
                         r"|claude|chatgpt|gemini|copilot", re.I)


def ehMensageiro(titulo):
    return bool(MENSAGEIROS.search(titulo or ""))


def confirmarEnvio(descricao, detalhe):
    """Para quem envia sem passar por executar (ex.: tarefa para outro agente). Levanta Bloqueado se não confirmarem."""
    _confirmar(descricao, Envio("envia uma mensagem"), detalhe)


class Bloqueado(Exception):
    """A ação não foi feita. A mensagem vai para a IA explicar ao usuário."""


# ---------- configuração ----------
def config():
    """Se o arquivo está travado, vale o padrão, que é tudo desligado."""
    try:
        return _lerConfig()
    except OSError:
        return dict(PADRAO)


def _lerConfig():
    dados = {**PADRAO, **arquivo.ler(ARQUIVO_CONFIG, {})}
    dados["usuariosPermitidos"] = [str(u).strip() for u in dados.get("usuariosPermitidos") or [] if str(u).strip()]
    dados["pastasPermitidas"] = [str(p).strip() for p in dados.get("pastasPermitidas") or [] if str(p).strip()]
    return dados


def salvarConfig(dados):
    atual = _lerConfig()             # travado: OSError, para não trocar as permissões salvas pelo padrão
    atual.update({k: v for k, v in dados.items() if k in PADRAO})
    # a cópia fica igual: um arquivo quebrado não pode trazer de volta uma permissão que a pessoa tirou
    arquivo.gravar(ARQUIVO_CONFIG, atual, indent=2, esquecer=True)
    return atual


def definirConfirmador(funcao):
    """O painel registra aqui a função que mostra a pergunta no PC e devolve True/False."""
    global _confirmador
    _confirmador = funcao


def definirPausa(funcao):
    """funcao() -> True enquanto há um pedido esperando resposta na ilha. Nesse tempo o agente não mexe
    no teclado nem no mouse, para não conseguir clicar em "Permitir" no lugar da pessoa."""
    global _pausa
    _pausa = funcao


# ---------- pyautogui ----------
def gui():
    global _gui
    if _gui is None:
        try:
            import pyautogui
        except Exception as erro:
            raise Bloqueado(f"pyautogui não está instalado neste Python ({type(erro).__name__}). "
                            "Rode: python -m pip install pyautogui") from erro
        pyautogui.FAILSAFE = True   # mouse num canto da tela = parar
        pyautogui.PAUSE = 0.15
        _gui = pyautogui
    return _gui


def usarGui(modulo):
    """Para testes: troca o pyautogui por um falso."""
    global _gui
    _gui = modulo


# ---------- parar na hora: a pessoa pegar o mouse ou o teclado (ideias do OpenUltron e do freefall) ----------
class Vigia:
    """Enquanto o agente usa o PC (e até ATIVO segundos depois da última ação), vê o mouse e o teclado da pessoa.

    No Windows, por ganchos de baixo nível que só escutam (WH_MOUSE_LL e WH_KEYBOARD_LL, como o freefall, MIT): eles
    nunca seguram nem mudam um evento, e o que o próprio agente digita e clica vem marcado como "injetado" pelo Windows e
    não conta. Qualquer tecla, clique ou rolagem da pessoa, ou o mouse andar mais de MEXEU px, para o agente.
    Os ganchos só ficam instalados nessa janela de tempo; fora dela, o PC não tem gancho nenhum.

    Sem os ganchos, olha a cada 30 ms (como o OpenUltron): Esc duas vezes em 1 s, ou o mouse longe de onde a última
    ação do agente o deixou.
    Parado, o pedido em andamento não mexe mais no PC. Um pedido novo pode (ver interrompido)."""
    MEXEU = 40            # pixels
    ATIVO = 45            # segundos depois da última ação em que ainda vigia (o modelo pensa entre um passo e outro)
    PASSO = 0.03

    def __init__(self, cursor=None, esc=None, relogio=time.monotonic):
        self._cursor, self._esc, self.relogio = cursor or _posicaoDoCursor, esc or _escApertado, relogio
        self.agindo = False
        self.marca = None            # onde a última ação deixou o mouse
        self.ultima = -1e9           # quando foi a última ação do agente
        self.silencio = 0.0          # até quando o Esc não conta (o agente pode ter apertado)
        self.parouEm = -1e9
        self.motivo = ""
        self._apertos, self._estava = [], False
        self._thread = None
        self.ganchos = False         # True enquanto os ganchos do Windows estão instalados (e a olhada fica dispensada)
        self._inicioMouse = None     # onde o mouse da pessoa começou a andar (com os ganchos)
        self._acordar = threading.Event()
        self.esperando = 0           # pedidos de permissão abertos: responder na ilha com o mouse não para o agente

    def ativo(self):
        return self.agindo or self.relogio() - self.ultima < self.ATIVO

    def comecou(self):
        self.agindo = True
        self._ligar()
        self._acordar.set()

    def terminou(self):
        self.marca = self._lerCursor()
        self.agindo, self.ultima = False, self.relogio()
        self.silencio = self.ultima + 0.3

    def parar(self, motivo):
        registrar(f"INTERROMPIDO pela pessoa: {motivo}")
        self.motivo, self.parouEm, self.marca, self._inicioMouse = motivo, self.relogio(), None, None
        self.ultima = -1e9           # já parou: só volta a vigiar na próxima ação, senão o mouse andando barraria o pedido seguinte

    def _respondendo(self):
        """A pessoa está respondendo a um pedido de permissão (o mouse e o teclado vão para a ilha)."""
        return self.esperando > 0 or (_pausa is not None and _pausa())

    def perguntando(self, sim):
        """controle._confirmar avisa aqui quando abre e fecha uma pergunta."""
        self.esperando = max(0, self.esperando + (1 if sim else -1))
        if not sim:
            self.marca, self._inicioMouse, self._apertos = self._lerCursor(), None, []

    def evento(self, tipo, injetado, x=0, y=0):
        """Um evento dos ganchos: tipo "tecla", "clique", "roda" ou "mouse" (andou). injetado = veio de um programa
        (o próprio agente), e não da pessoa."""
        if injetado or not self.ativo() or self._respondendo():
            self._inicioMouse = None
            return
        if tipo == "mouse":
            if self._inicioMouse is None:
                self._inicioMouse = (x, y)
            elif abs(x - self._inicioMouse[0]) + abs(y - self._inicioMouse[1]) > self.MEXEU:
                self.parar("mexeu no mouse")
        elif tipo in ("tecla", "clique", "roda"):
            self.parar({"tecla": "usou o teclado", "clique": "clicou com o mouse", "roda": "rolou o mouse"}[tipo])

    def olhar(self):
        """Uma olhada. A thread chama isto a cada PASSO (só sem os ganchos); os testes chamam direto."""
        agora = self.relogio()
        if not self.ativo():
            self.marca, self._apertos, self._inicioMouse = None, [], None
            return
        if self.ganchos:
            return
        if self._respondendo():
            self.marca, self._apertos = self._lerCursor(), []
            return
        apertado = self._lerEsc()
        if apertado and not self._estava and not self.agindo and agora > self.silencio:
            self._apertos = [t for t in self._apertos if agora - t < 1.0] + [agora]
            if len(self._apertos) >= 2:
                self._apertos = []
                self.parar("apertou Esc duas vezes")
        self._estava = apertado
        if not self.agindo and self.marca:
            x, y = self._lerCursor() or self.marca
            if abs(x - self.marca[0]) + abs(y - self.marca[1]) > self.MEXEU:
                self.parar("mexeu no mouse")

    def interrompido(self, desde):
        """Motivo, se a pessoa parou o agente depois de 'desde' (o começo do pedido); senão ''."""
        return self.motivo if self.parouEm >= desde else ""

    def _lerCursor(self):
        try:
            return self._cursor()
        except Exception:
            return None

    def _lerEsc(self):
        try:
            return bool(self._esc())
        except Exception:
            return False

    def _ligar(self):
        if self._thread or sys.platform != "win32":
            return
        self._thread = threading.Thread(target=self._rodar, daemon=True, name="vigia-do-controle")
        self._thread.start()

    def _rodar(self):
        while True:
            self._acordar.wait()
            self._acordar.clear()
            try:
                _ganchos(self)                   # volta quando o agente para de usar o PC por ATIVO segundos
            except Exception as erro:
                self.ganchos = False
                registrar(f"Sem ganchos de teclado e mouse ({type(erro).__name__}: {erro}); olhando a cada 30 ms")
                while self.ativo():
                    time.sleep(self.PASSO)
                    self.olhar()


# Ganchos adaptados de src/freefall/act/interrupt_win.py do freefall: Copyright (c) 2026 Freefall contributors,
# licença MIT (texto em licencas/freefall.txt).
class _KBD(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _MOUSE(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


_TIPOS_MOUSE = {0x0200: "mouse", 0x0201: "clique", 0x0204: "clique", 0x0207: "clique", 0x020B: "clique",
                0x020A: "roda", 0x020E: "roda"}


def _ganchos(vigia):
    """Instala os ganchos que só escutam, nesta thread, e trata as mensagens até o agente parar de usar o PC.
    Levanta OSError se o Windows não deixar instalar (aí vale a olhada a cada 30 ms)."""
    if sys.platform != "win32":
        raise OSError("só no Windows")
    u = ctypes.WinDLL("user32", use_last_error=True)
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    LRESULT = ctypes.c_ssize_t
    PROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    u.SetWindowsHookExW.argtypes = [ctypes.c_int, PROC, wintypes.HINSTANCE, wintypes.DWORD]
    u.SetWindowsHookExW.restype = wintypes.HANDLE
    u.UnhookWindowsHookEx.argtypes = [wintypes.HANDLE]
    u.CallNextHookEx.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
    u.CallNextHookEx.restype = LRESULT
    u.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    u.MsgWaitForMultipleObjects.argtypes = [wintypes.DWORD, ctypes.c_void_p, wintypes.BOOL, wintypes.DWORD, wintypes.DWORD]
    k.GetModuleHandleW.restype = wintypes.HMODULE

    def teclado(codigo, wparam, lparam):
        if codigo >= 0 and wparam in (0x0100, 0x0104):          # tecla descendo
            try:
                info = _KBD.from_address(lparam)
                vigia.evento("tecla", bool(info.flags & 0x10))      # LLKHF_INJECTED
            except Exception:
                pass
        return u.CallNextHookEx(None, codigo, wparam, lparam)

    def mouse(codigo, wparam, lparam):
        tipo = _TIPOS_MOUSE.get(wparam) if codigo >= 0 else None
        if tipo:
            try:
                info = _MOUSE.from_address(lparam)
                vigia.evento(tipo, bool(info.flags & 0x01), info.pt.x, info.pt.y)      # LLMHF_INJECTED
            except Exception:
                pass
        return u.CallNextHookEx(None, codigo, wparam, lparam)

    procTeclado, procMouse = PROC(teclado), PROC(mouse)      # ficam vivos neste quadro até desinstalar
    modulo = k.GetModuleHandleW(None)
    hTeclado = u.SetWindowsHookExW(13, procTeclado, modulo, 0)     # WH_KEYBOARD_LL
    if not hTeclado:
        raise OSError(f"erro {ctypes.get_last_error()} ao instalar o gancho do teclado")
    hMouse = u.SetWindowsHookExW(14, procMouse, modulo, 0)         # WH_MOUSE_LL
    if not hMouse:
        u.UnhookWindowsHookEx(hTeclado)
        raise OSError(f"erro {ctypes.get_last_error()} ao instalar o gancho do mouse")
    vigia.ganchos = True
    msg = wintypes.MSG()
    try:
        while vigia.ativo():
            # acorda a cada evento (os ganchos chegam como mensagens desta thread) ou a cada 200 ms
            u.MsgWaitForMultipleObjects(0, None, False, 200, 0x04FF)        # QS_ALLINPUT
            while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):         # PM_REMOVE
                pass
    finally:
        vigia.ganchos = False
        u.UnhookWindowsHookEx(hTeclado)
        u.UnhookWindowsHookEx(hMouse)


def _posicaoDoCursor():
    ponto = wintypes.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(ponto))
    return ponto.x, ponto.y


def _escApertado():
    return ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000


vigia = Vigia()
ESPERA_SEM_PEDIDO = 15    # segundos: uma ação fora de um pedido (sem turno) espera isso depois de uma interrupção


def _inicioDoPedido():
    """Quando este pedido começou a mexer no PC. O turno é um dict novo a cada pedido (cerebro.py)."""
    try:
        import contexto_agente
        turno = contexto_agente.turno.get()
    except ImportError:
        turno = {}
    if "pedido" not in turno:
        return vigia.relogio() - ESPERA_SEM_PEDIDO
    return turno.setdefault("controleDesde", vigia.relogio())


# ---------- verificação ----------
def _autorAtual():
    try:
        import contexto_agente
        return contexto_agente.autor.get()
    except ImportError:
        return None


def _pedidoLocal():
    try:
        import contexto_agente
        return contexto_agente.local.get()
    except ImportError:
        return False


def _parado():
    """A pessoa parou este pedido enquanto ele esperava? Um "sim" que chegue junto não vale."""
    try:
        import contexto_agente
        return contexto_agente.turno.get().get("cancelado", lambda: False)()
    except ImportError:
        return False


def registrar(texto):
    try:
        cidades.PASTA_DADOS.mkdir(parents=True, exist_ok=True)
        with _trava:
            try:
                if ARQUIVO_LOG.stat().st_size > LIMITE_LOG:
                    ARQUIVO_LOG.replace(ARQUIVO_LOG.with_suffix(".1.log"))
            except OSError:                  # ainda não existe, ou o OneDrive o segura: fica para a próxima linha
                pass
            with open(ARQUIVO_LOG, "a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} [{_autorAtual() or '?'}] {texto}\n")
    except OSError:
        pass


RECURSOS = {
    "controle": ("ativo", "O controle do PC está desligado. Quem estiver no computador precisa ligar "
                          "'Permitir que o agente controle o PC' no painel do agente."),
    "visao": ("visaoAtiva", "A visão do agente está desligada. Quem estiver no computador precisa ligar "
                            "'Permitir que o agente veja' no painel do agente."),
}


def confirmarMudanca(descricao, motivo, detalhe):
    """Uma mudança fora deste PC (ex.: mover um e-mail). Pergunta sempre. Levanta Bloqueado se não confirmarem."""
    _confirmar(descricao, motivo, detalhe)


def confirmarMemoria(acao, detalhe):
    """Um modelo da nuvem quer mudar o que já está na memória. Levanta Bloqueado se a pessoa não confirmar.
    O texto (detalhe) só aparece para ela: no registro fica a ação."""
    _confirmar(acao, MudancaDeMemoria("a conversa está num modelo da nuvem"), detalhe)


def _permissao(descricao, recurso="controle"):
    c = config()
    chave, mensagem = RECURSOS[recurso]
    if not c[chave]:
        raise Bloqueado(mensagem)
    if _pedidoLocal():
        return c
    autor = _autorAtual()
    permitidos = [u.lower() for u in c["usuariosPermitidos"]]
    if not permitidos:
        raise Bloqueado("Nenhum usuário está autorizado a controlar o PC. Configure a lista no painel do agente.")
    if not autor or autor.lower() not in permitidos:
        registrar(f"RECUSADO (sem permissão): {descricao}")
        raise Bloqueado(f"O usuário '{autor or 'desconhecido'}' não tem permissão para controlar este PC.")
    return c


def _confirmar(descricao, motivo, detalhe=None):
    if _confirmador is None:
        registrar(f"RECUSADO (sem ninguém para confirmar): {descricao}")
        raise Bloqueado("Esta ação precisa de confirmação no PC, mas o painel do agente não está aberto.")
    pergunta = Pergunta(f"{_autorAtual()} pediu ao agente:\n\n{detalhe or descricao}\n\nMotivo do alerta: {motivo}\n\nPermitir?")
    pergunta.autor, pergunta.descricao, pergunta.motivo = _autorAtual(), detalhe or descricao, motivo
    pergunta.titulo = "O agente quer enviar uma mensagem" if isinstance(motivo, Envio) else \
        "O agente quer mudar a sua memória" if isinstance(motivo, MudancaDeMemoria) else ""
    vigia.perguntando(True)
    try:
        sim = _confirmador(pergunta)
    finally:
        vigia.perguntando(False)
    if not sim or _parado():
        registrar(f"RECUSADO no PC: {descricao}")
        raise Bloqueado("A ação foi recusada (ou não confirmada a tempo) por quem está no PC.")


def executar(descricao, acao, perigosa=None, recurso="controle", precisaGui=True, sempreConfirmar=False, detalhe=None):
    """Confere permissão, pede confirmação se for perigosa, roda a ação e devolve texto para a IA.
    perigosa: None, um texto com o motivo, ou função(gui) -> motivo|None (ex.: olhar a janela ativa).
    sempreConfirmar: pede confirmação mesmo com "Confirmar ações perigosas" desligado (ex.: salvar fotos).
    detalhe: texto completo para quem vai aprovar, quando a descricao (que vai para o registro) é um resumo."""
    try:
        c = _permissao(descricao, recurso)
        g = gui() if precisaGui else None
        motivo = perigosa(g) if callable(perigosa) else perigosa
        if motivo and (c["confirmarPerigosas"] or sempreConfirmar or isinstance(motivo, Envio)):
            _confirmar(descricao, motivo, detalhe)
        if recurso == "controle" and _pausa is not None and _pausa():
            raise Bloqueado("há um pedido de permissão esperando resposta na ilha. Responda a ele e peça de novo.")
        if recurso != "controle":
            registrar(descricao)
            return acao(g)
        desde = _inicioDoPedido()
        with _travaAcao:
            motivo = vigia.interrompido(desde)
            if motivo:
                return INTERROMPIDO.format(motivo=motivo)
            registrar(descricao)
            vigia.comecou()
            try:
                return acao(g)
            finally:
                vigia.terminou()
    except Bloqueado as erro:
        return f"Não fiz: {erro}"
    except Exception as erro:
        if type(erro).__name__ == "FailSafeException":
            registrar(f"INTERROMPIDO pelo failsafe: {descricao}")
            return "Interrompido: alguém jogou o mouse num canto da tela (failsafe)."
        registrar(f"ERRO {type(erro).__name__}: {descricao}")
        return f"Erro ao executar: {erro}"


# ---------- utilidades ----------
def janelaAtiva(g=None):
    try:
        janela = (g or gui()).getActiveWindow()
        return (janela.title or "") if janela else ""
    except Exception:
        return ""


def naoMexerEmMim(ponto=None):
    """As janelas do agente (painel e ilha) são da pessoa: por elas, ele poderia mudar as próprias permissões. No navegador dele
    estão os logins da pessoa: ele só abre a página.
    ponto: onde vai clicar. Sem ponto, confere a janela que está recebendo o teclado."""
    if sys.platform != "win32":
        return
    try:
        import contexto_agente
    except ImportError:
        return
    u, pid = ctypes.WinDLL("user32"), wintypes.DWORD()
    u.WindowFromPoint.argtypes, u.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
    u.GetForegroundWindow.restype = wintypes.HWND
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    janela = u.WindowFromPoint(wintypes.POINT(int(ponto[0]), int(ponto[1]))) if ponto else u.GetForegroundWindow()
    u.GetWindowThreadProcessId(janela, ctypes.byref(pid))
    if pid.value in contexto_agente.processos | navegador.processos():
        raise Bloqueado("esse lugar é o painel, a ilha ou o navegador do agente, e neles só a pessoa mexe")


def telaLivre():
    """Antes de capturar a tela: a janela do WhatsApp do agente some das capturas (ilha/janela_whatsapp.py). Se ela não conseguiu se
    proteger, ou a pessoa desligou isso, a tela não é capturada, porque a imagem pode ir para um modelo da nuvem."""
    import contexto_agente
    if contexto_agente.whatsapp is not None and contexto_agente.whatsapp.semCaptura():
        raise Bloqueado("a janela do WhatsApp está aberta e sem proteção contra captura. Feche a janela, ou ligue a proteção nos Ajustes dela")


def escrever(g, texto):
    """Digita na janela em foco. O pyautogui.write só digita ASCII: com acentos, usa a área de transferência."""
    if texto.isascii():
        g.write(texto, interval=0.02)
        return ""
    try:
        return colar(g, texto)
    except Bloqueado:
        g.write(texto.encode("ascii", "ignore").decode(), interval=0.02)
        return " (sem pyperclip: os acentos foram removidos)"


def colar(g, texto):
    """Cola pela área de transferência e devolve o que estava nela. As quebras de linha não viram Enter, que num app de
    mensagens enviaria um pedaço de cada vez."""
    try:
        import pyperclip
    except ImportError:
        raise Bloqueado("falta o pyperclip para escrever este texto. Rode: python -m pip install pyperclip") from None
    anterior = None
    try:
        anterior = pyperclip.paste()
    except Exception:
        pass
    pyperclip.copy(texto)
    g.hotkey("ctrl", "v")
    time.sleep(0.2)
    if anterior is not None:
        try:
            pyperclip.copy(anterior)
        except Exception:
            pass
    return ""


# "executar" e "run" são a janela Executar. Palavras inteiras: "Bruno" tem "run". Um terminal pode ter só a pasta no título (MINGW64:/c/x)
TERMINAIS = re.compile(r"\b(?:cmd|prompt de comando|command prompt|\w*powershell\w*|pwsh|(?:windows)?terminal|bash|wsl|mingw\d*|mintty|executar|run)\b", re.I)


def janelaEhTerminal(titulo):
    """titulo: o título da janela, com o nome do .exe se der."""
    return bool(TERMINAIS.search(titulo or ""))


# ---------- pastas liberadas (visão e leitura de arquivos) ----------
def caminhoLiberado(caminho):
    """Devolve o Path resolvido se estiver dentro de uma pasta liberada no painel; senão levanta Bloqueado.
    Da pasta dados do agente só valem as capturas e as mídias baixadas. O resto são contas, chaves, memória e e-mails, que têm regras
    próprias de quem pode ver, e continuam fechados mesmo que a pessoa libere uma pasta acima dela."""
    from pathlib import Path
    dele = cidades.PASTA_DADOS.resolve()
    abertas = [dele / "capturas", dele / "midias"]
    pastas = config()["pastasPermitidas"] + abertas
    alvo = Path(str(caminho).strip().strip('"')).expanduser()
    try:
        alvo = alvo.resolve(strict=True)
    except (OSError, RuntimeError):
        raise Bloqueado(f"não encontrei o arquivo ou pasta '{caminho}'")
    if (alvo == dele or dele in alvo.parents) and not any(alvo == a or a in alvo.parents for a in abertas) \
            or alvo.parent == dele.parent and re.match(r"config_agente\.|\.env", alvo.name, re.I):
        raise Bloqueado("ali o agente guarda as contas, as chaves e a memória da pessoa, e isso não se lê como arquivo")
    for pasta in pastas:
        try:
            base = Path(pasta).expanduser().resolve()
        except (OSError, RuntimeError):
            continue
        if alvo == base or base in alvo.parents:
            return alvo
    raise Bloqueado(f"'{alvo}' não está numa pasta liberada. Quem estiver no PC pode liberar a pasta no painel "
                    "do agente (Pastas liberadas).")
