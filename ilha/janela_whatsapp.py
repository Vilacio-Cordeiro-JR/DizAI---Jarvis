# JANELA DO WHATSAPP — a página oficial (web.whatsapp.com) numa janela do agente. Aberta por app_janela.py, num processo só dela:
#   python app_janela.py <dados/ponte_local.json> whatsapp [sem-foco]        (sem-foco: começa escondida, só para avisar)
#
# O agente só fica sabendo das NOTIFICAÇÕES que a própria página emite (quem e o começo da mensagem). Aqui não há JavaScript posto na página,
# leitura do que está nela, nem código que escreva, cole ou aperte Enter: quem usa a página é a pessoa.
# A página é o Chromium do Qt (PySide6-WebEngine). Sem ele, a janela abre e diz o que falta.
# O login fica em ~/.dizai/whatsapp, fora do OneDrive, como o do navegador do Jarvis (model/apps/navegador.py).

import ctypes
import importlib.util
import os
import re
import sys
import uuid
from pathlib import Path

from PySide6.QtCore import Property, QObject, QStandardPaths, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtNetwork import QTcpSocket

import painel_janela
from app_janela import PonteApp

ENDERECO = "https://web.whatsapp.com/"
PERFIL = Path.home() / ".dizai" / "whatsapp"
MAX_NOTIFICACOES = 60                # vivas ao mesmo tempo: se o Python solta uma, a página perde o clique nela
PROGRAMAS = {".exe", ".msi", ".bat", ".cmd", ".com", ".scr", ".pif", ".msp", ".scf", ".xll", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta", ".lnk", ".url", ".cpl", ".msc", ".chm", ".jar", ".reg", ".dll", ".msix", ".appx"}


def temWebEngine():
    try:
        return importlib.util.find_spec("PySide6.QtWebEngineQuick") is not None
    except (ImportError, ValueError):
        return False


def preparar():
    """Tem de rodar antes de existir um QApplication. Devolve False se o WebEngine não está instalado ou não carrega."""
    os.environ.pop("QTWEBENGINE_REMOTE_DEBUGGING", None)          # ninguém de fora se liga a esta página
    if not temWebEngine():
        return False
    try:
        from PySide6.QtWebEngineQuick import QtWebEngineQuick
        QtWebEngineQuick.initialize()
        return True
    except (ImportError, RuntimeError) as erro:
        print(f"O WebEngine não carregou: {erro}", file=sys.stderr)
        return False


def semQt(agente):
    """O WhatsApp Web recusa navegadores que não reconhece pelo nome. Este é mesmo o Chromium: só sai o "QtWebEngine/x"."""
    return re.sub(r"\s*QtWebEngine/\S+", "", agente)


class PonteWhatsapp(PonteApp):
    avisar = Signal(str, str)                  # (texto, nivel) para a pessoa, na janela
    encerraEscondida = False

    def __init__(self, arquivo, endereco=ENDERECO, pasta=PERFIL, webEngine=None):
        super().__init__(arquivo)
        self._endereco, self._pasta = endereco, Path(pasta)
        self._tem = temWebEngine() if webEngine is None else webEngine
        self.perfil, self._notas, self._marca = None, {}, uuid.uuid4().hex[:8]
        if self._tem:
            self._criarPerfil()

    temWebEngine = Property(bool, lambda self: self._tem, constant=True)
    endereco = Property(str, lambda self: self._endereco, constant=True)
    perfilDaPagina = Property(QObject, lambda self: self.perfil, constant=True)

    @Slot(str, "QVariant")
    def enviar(self, acao, dados=None):
        """A janela aparece antes de a ligação existir. A primeira mensagem tem de ser o ENTRAR, ou a ponte corta e a janela fecha sozinha.
        Nada se perde: ao entrar, chega o WHATSAPP_ESTADO, e a janela conta de novo como está."""
        if self.socket.state() == QTcpSocket.SocketState.ConnectedState:
            super().enviar(acao, dados)

    def _criarPerfil(self):
        from PySide6.QtWebEngineCore import QWebEnginePermission
        from PySide6.QtWebEngineQuick import QQuickWebEngineProfile
        self._pasta.mkdir(parents=True, exist_ok=True)
        self.perfil = p = QQuickWebEngineProfile("whatsapp")
        p.setPersistentStoragePath(str(self._pasta / "login"))
        p.setCachePath(str(self._pasta / "cache"))
        p.setOffTheRecord(False)
        p.setHttpUserAgent(semQt(p.httpUserAgent()))
        p.setHttpAcceptLanguage("pt-BR,pt;q=0.9")
        # câmera, microfone e o resto valem só até fechar: a página pergunta de novo na próxima vez
        p.setPersistentPermissionsPolicy(QQuickWebEngineProfile.PersistentPermissionsPolicy.StoreInMemory)
        p.queryPermission(QUrl(self._endereco), QWebEnginePermission.PermissionType.Notifications).grant()
        p.presentNotification.connect(self._chegou)
        p.downloadRequested.connect(self._baixar)

    # ---- notificações ----
    def _chegou(self, nota):
        if not self.daPagina(nota.origin()):
            return
        id = f"{self._marca}-{uuid.uuid4().hex[:8]}"
        self._notas[id] = nota
        nota.closed.connect(lambda: self._notas.pop(id, None))
        while len(self._notas) > MAX_NOTIFICACOES:
            self._notas.pop(next(iter(self._notas)))
        nota.show()                            # diz à página que a notificação apareceu
        self.enviar("WHATSAPP_MENSAGEM", {"id": id, "quem": nota.title(), "texto": nota.message()})

    # ---- a página ----
    @Slot(QUrl, result=bool)
    def daPagina(self, url):
        certa = QUrl(self._endereco)
        return (url.scheme(), url.host(), url.port()) == (certa.scheme(), certa.host(), certa.port())

    @Slot(QUrl)
    def abrirFora(self, url):
        """Um link de fora abre no navegador da pessoa."""
        if url.scheme() not in ("http", "https", "mailto"):
            self.avisar.emit("Não abri esse link: só abro endereços da internet.", "erro")
        elif not QDesktopServices.openUrl(url):
            self.avisar.emit("O Windows não conseguiu abrir o link.", "erro")

    def _baixar(self, pedido):
        nome = pedido.downloadFileName()
        if Path(nome.rstrip(". ")).suffix.lower() in PROGRAMAS:          # o Windows tira o ponto e o espaço do fim
            pedido.cancel()
            return self.avisar.emit(f"Não baixei “{nome}”: é um programa. Se confia em quem mandou, baixe pelo navegador.", "erro")
        pedido.setDownloadDirectory(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation))

        def acabou():
            if pedido.isFinished():
                certo = pedido.state() == pedido.DownloadState.DownloadCompleted
                self.avisar.emit(f"Salvei “{pedido.downloadFileName()}” em Downloads." if certo else f"Não consegui baixar “{nome}”.", "ok" if certo else "erro")
        pedido.isFinishedChanged.connect(acabou)
        pedido.accept()

    # ---- a janela ----
    @Slot(bool, result=bool)
    def proteger(self, sim):
        """Tira a janela das capturas de tela (as do agente também, que podem ir para a nuvem). Devolve se ela ficou protegida."""
        if sys.platform != "win32" or QGuiApplication.platformName() != "windows" or self.janela is None:
            return False
        u, h = ctypes.windll.user32, ctypes.c_void_p(int(self.janela.winId()))
        if not sim:
            u.SetWindowDisplayAffinity(h, 0)
            return False
        # 0x11: some da captura (Windows 10 de 2020 em diante). 1: aparece preta, nos mais antigos
        return bool(u.SetWindowDisplayAffinity(h, 0x11) or u.SetWindowDisplayAffinity(h, 1))

    @Slot()
    def encerrar(self):
        QGuiApplication.quit()

    def soltar(self):
        """Antes de sair do processo: sem isto, o login pode não ser gravado."""
        self._notas.clear()
        if self.perfil is not None:
            import shiboken6
            perfil, self.perfil = self.perfil, None
            shiboken6.delete(perfil)


def criar(arquivo, endereco=ENDERECO, pasta=PERFIL, webEngine=None, dentro=False):
    """Monta a janela. Devolve (motor, ponte, janela). endereco e pasta só mudam nos testes."""
    motor, ponte, janela = painel_janela.criar(arquivo, "AppWhatsapp.qml", lambda a: PonteWhatsapp(a, endereco, pasta, webEngine))
    ponte.preparar("whatsapp", janela, dentro)
    return motor, ponte, janela


def fechar(motor, ponte):
    """A página primeiro, e só depois o perfil dela."""
    import shiboken6
    ponte.janela = None
    shiboken6.delete(motor)
    ponte.soltar()


def abrir(arquivo, escondida=False, dentro=False, nome="Whatsapp", montar=None):
    """Mostra a janela até a pessoa encerrar ou o agente fechar. nome e montar: a do navegador (janela_navegador.py) abre do mesmo jeito."""
    tem = preparar()
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"DizAI.Agente.{nome}")
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv[:1])
    app.setWindowIcon(painel_janela._icone(nome))
    app.setQuitOnLastWindowClosed(False)       # fechar pode só esconder. Quem encerra é AppWhatsapp.qml
    motor, ponte, janela = (montar or criar)(arquivo, webEngine=tem, dentro=dentro)
    ponte.ligar()
    if not escondida and not dentro:
        janela.show()
    codigo = app.exec()
    if sys.platform == "win32":
        ctypes.windll.ole32.OleFlushClipboard()        # o que foi copiado aqui continua copiado depois de fechar
    fechar(motor, ponte)
    app.processEvents()
    sys.stderr.flush()
    os._exit(codigo)
