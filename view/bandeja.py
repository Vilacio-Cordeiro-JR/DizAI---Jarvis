# BANDEJA — o ícone do agente ao lado do relógio, e a garantia de que só um agente fica aberto.
# Um clique abre o painel; o menu (botão direito) também desliga o agente. Sem o pystray, o painel abre junto, e fechá-lo desliga o agente.

import ctypes
import sys

from view import marca

CORES = {"desconectado": "#8a90a0", "conectando": "#e5a93b", "conectado": "#4cc38a", "pensando": "#5aa9ff"}
NOME = "Agente DizAI"


def _imagem(estado):
    """A marca com o núcleo na cor do estado. Sem o arquivo (ou travado pelo OneDrive), o desenho simples."""
    from PIL import Image
    try:
        with Image.open(marca.bandeja(estado)) as img:
            return img.convert("RGBA")
    except OSError:
        return _desenho(CORES[estado])


def _desenho(cor):
    """O ícone de reserva: uma pílula escura com a bolinha do estado."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 14, 62, 50), 18, fill="#0b0c0f", outline="#d8dbe2", width=3)
    d.ellipse((22, 22, 42, 42), fill=cor)
    return img


class Bandeja:
    def __init__(self, pedir):
        """pedir("mostrar" | "ilha" | "sair"): chamado na thread do ícone."""
        self.pedir = pedir
        self.icone = None
        self._estado = self._titulo = None

    def abrir(self):
        """Devolve None ou o motivo de não ter aberto."""
        try:
            import pystray
            item = pystray.MenuItem
            self.icone = pystray.Icon("dizai", _imagem("desconectado"), NOME, pystray.Menu(
                item("Abrir o painel", lambda: self.pedir("mostrar"), default=True),
                item("Abrir a ilha", lambda: self.pedir("ilha")),
                pystray.Menu.SEPARATOR,
                item("Desligar o agente", lambda: self.pedir("sair"))))
            self.icone.run_detached()
        except Exception as erro:
            self.icone = None
            return f"{type(erro).__name__}: {erro}"
        return None

    def estado(self, estado, texto):
        estado = estado if estado in CORES else "desconectado"
        titulo = f"{NOME}: {texto}"[:120]
        if self.icone and estado != self._estado:
            self._estado = estado
            self.icone.icon = _imagem(estado)
        if self.icone and titulo != self._titulo:       # o texto muda também com a mesma cor ("pensando", na ilha ou num chat)
            self._titulo = titulo
            self.icone.title = titulo

    def avisar(self, texto):
        if self.icone:
            self.icone.notify(texto, NOME)

    def fechar(self):
        if self.icone:
            self.icone.stop()
            self.icone = None


class InstanciaUnica:
    """Abrir o agente de novo mostra o que já está aberto, em vez de ligar um segundo."""
    def __init__(self, nome="Local\\DizAI_AgenteIA_mostrar"):
        self.primeira, self._evento = True, None
        if sys.platform != "win32":
            return
        self._k = ctypes.WinDLL("kernel32", use_last_error=True)
        self._k.CreateEventW.restype = ctypes.c_void_p
        self._k.SetEvent.argtypes = [ctypes.c_void_p]
        self._k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        self._k.CloseHandle.argtypes = [ctypes.c_void_p]
        self._evento = self._k.CreateEventW(None, False, False, nome)
        self.primeira = ctypes.get_last_error() != 183       # ERROR_ALREADY_EXISTS
        if not self.primeira:
            self._k.SetEvent(self._evento)

    def chamada(self):
        """True se alguém tentou abrir o agente de novo desde a última vez."""
        return bool(self._evento) and self._k.WaitForSingleObject(self._evento, 0) == 0

    def fechar(self):
        if self._evento:
            self._k.CloseHandle(self._evento)
            self._evento = None
