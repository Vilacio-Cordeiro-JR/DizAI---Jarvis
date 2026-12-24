# ILHA — janela no topo do monitor para conversar com o agente, ver o servidor e responder pedidos.
# Aberta pelo agente (controlador_ilha.py), em processo próprio:  python ilha.py <dados/ponte_local.json>
# Sozinha ela não entra na ponte: a chave vem do agente, no ambiente (JARVIS_CHAVE_DA_JANELA).
# Aqui fica só a ligação com a ponte e com o Windows; a tela está em telas/Ilha.qml.

import ctypes
import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QRect, QRectF, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication, QRegion
from PySide6.QtNetwork import QHostAddress, QTcpSocket
from PySide6.QtQml import QQmlApplicationEngine
import PySide6.QtQuick  # noqa: F401  (no Python da Microsoft Store, o QML só acha o Qt6Quick.dll se ele já estiver carregado)

PASTA = Path(__file__).resolve().parent
MAX_LINHA = 2 * 1024 * 1024          # o mesmo de controller/ponte_local.py: acima disso o agente corta a ligação, e a janela se fecha
# a chave desta janela na ponte, que vale uma vez. Sai do ambiente já aqui: os processos do Chromium (WhatsApp, navegador) não a recebem
CHAVE = os.environ.pop("JARVIS_CHAVE_DA_JANELA", "")
GWL_EXSTYLE, WS_EX_NOACTIVATE = -20, 0x08000000


class Ponte(QObject):
    recebido = Signal(str, "QVariant")

    def __init__(self, arquivo):
        super().__init__()
        self.chave = CHAVE                   # é ela que diz ao agente que janela é esta
        self.arquivo = Path(arquivo)
        self._posicao = self.arquivo.with_name("ilha_posicao.json")
        self.janela = None
        self._resto = b""
        self.socket = QTcpSocket(self)
        self.socket.connected.connect(self._entrar)
        self.socket.readyRead.connect(self._ler)
        # sem agente não há ilha: fecha junto
        self.socket.disconnected.connect(QGuiApplication.quit)
        self.socket.errorOccurred.connect(lambda *_: QGuiApplication.quit())

    # ---- posição: quanto a pessoa arrastou a ilha para o lado ----
    @Slot(result=float)
    def lerDesvio(self):
        try:
            return float(json.loads(self._posicao.read_text(encoding="utf-8"))["desvio"])
        except (OSError, ValueError, KeyError, TypeError):
            return 0.0

    @Slot(float)
    def guardarDesvio(self, desvio):
        self._posicao.write_text(json.dumps({"desvio": round(desvio)}), encoding="utf-8")

    def ligar(self):
        if not self.chave:
            print("Esta janela é aberta pelo Jarvis, e não sozinha: sem a chave dele, ela se fecha.", file=sys.stderr)
        self.socket.connectToHost(QHostAddress("127.0.0.1"), int(json.loads(self.arquivo.read_text(encoding="utf-8"))["porta"]))

    def _entrar(self):
        self.enviar("ENTRAR", {"chave": self.chave, "pid": os.getpid()})

    def _ler(self):
        *linhas, self._resto = (self._resto + bytes(self.socket.readAll().data())).split(b"\n")
        for linha in linhas:
            if not linha.strip():
                continue
            env = json.loads(linha.decode("utf-8"))
            if env["action"] == "FECHAR":
                QGuiApplication.quit()
            self.recebido.emit(env["action"], env.get("data") or {})

    @Slot(str, "QVariant")
    def enviar(self, acao, dados=None):
        if acao in ("APP_ABRIR", "APP_ENCAIXE", "APP_SOLTAR", "GITHUB_ABRIR", "MIDIA_ABRIR", "MIDIA_PASTA", "CARTAO_ABRIR", "CARTAO_PASTA") and sys.platform == "win32":      # só quem está na frente pode deixar outra janela passar
            ctypes.windll.user32.AllowSetForegroundWindow(-1)
        if hasattr(dados, "toVariant"):      # objeto vindo do QML
            dados = dados.toVariant()
        linha = (json.dumps({"action": acao, "data": dados or {}}, ensure_ascii=False) + "\n").encode("utf-8")
        if len(linha) > MAX_LINHA:
            texto = "O texto é grande demais para mandar de uma vez. Salve num arquivo e peça para eu ler."
            self.recebido.emit("FERRAMENTA", {"nome": "Não enviei", "resultado": texto})       # na conversa da ilha
            self.recebido.emit("AVISO", {"origem": "agente", "titulo": "Não enviei", "texto": texto, "nivel": "erro"})
            return
        self.socket.write(linha)

    # ---- Windows ----
    @Slot("QVariantList")
    def recortar(self, areas):
        """Fora destes retângulos [x, y, largura, altura] a janela não existe: os cliques passam para o que está atrás."""
        if self.janela:
            regiao = QRegion()
            for area in areas:
                regiao += QRect(*map(int, area))
            self.janela.setMask(regiao)

    @Slot(result=QRectF)
    def areaLivre(self):
        """A tela sem a barra de tarefas, a mesma conta do relógio (overlay_relogio.py)."""
        return QRectF(QGuiApplication.primaryScreen().availableGeometry())

    @Slot(int, result=bool)
    def naFrente(self, pid):
        """A janela em uso é a da ilha ou a deste processo (o app que está por cima do painel)? Sem janela nenhuma na frente, vale como sim:
        o Windows passa por isso ao trocar de uma para a outra."""
        if sys.platform != "win32" or QGuiApplication.platformName() != "windows":
            return self.janela is not None and self.janela.isActive()
        u, dono = ctypes.windll.user32, ctypes.c_ulong(0)
        u.GetForegroundWindow.restype = ctypes.c_void_p
        h = u.GetForegroundWindow()
        u.GetWindowThreadProcessId(ctypes.c_void_p(h), ctypes.byref(dono))
        return not h or dono.value in (os.getpid(), pid)

    @Slot(bool)
    def aceitarTeclado(self, sim):
        """Só recebe o teclado com a conversa aberta. Um pedido nunca rouba o foco do que você está digitando."""
        if not self.janela:
            return
        if sys.platform == "win32" and QGuiApplication.platformName() == "windows":
            u = ctypes.windll.user32
            u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
            u.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
            u.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
            h = int(self.janela.winId())
            estilo = u.GetWindowLongPtrW(h, GWL_EXSTYLE)
            u.SetWindowLongPtrW(h, GWL_EXSTYLE,
                                estilo & ~WS_EX_NOACTIVATE if sim else estilo | WS_EX_NOACTIVATE)
        if sim:
            self.janela.requestActivate()


def criar(arquivo):
    """Monta a janela. Devolve (motor, ponte, janela). Usado também pelos testes."""
    ponte = Ponte(arquivo)
    motor = QQmlApplicationEngine()
    problemas = []
    motor.warnings.connect(lambda lista: problemas.extend(a.toString() for a in lista))
    motor.rootContext().setContextProperty("ponte", ponte)
    motor.load(QUrl.fromLocalFile(str(PASTA / "telas" / "Ilha.qml")))
    if not motor.rootObjects():
        raise RuntimeError("Ilha.qml não carregou: " + " | ".join(problemas))
    ponte.janela = motor.rootObjects()[0]
    ponte.janela.preparar()
    return motor, ponte, ponte.janela


def main():
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("DizAI.Agente.Ilha")
    app = QGuiApplication(sys.argv)
    sys.path.insert(0, str(PASTA.parent))
    from view import marca
    app.setWindowIcon(marca.icone("jarvis"))
    app.setQuitOnLastWindowClosed(True)
    motor, ponte, _ = criar(sys.argv[1] if len(sys.argv) > 1 else PASTA.parent / "dados" / "ponte_local.json")
    ponte.ligar()
    codigo = app.exec()
    del motor
    return codigo


if __name__ == "__main__":
    sys.exit(main())
