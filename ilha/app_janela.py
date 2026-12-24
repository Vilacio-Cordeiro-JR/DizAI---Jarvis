# JANELA DE UM APP — os apps do agente (o calendário, o e-mail e o GitHub), cada um na sua janela. Aberta pelo agente (controlador_ilha.py):
#   python app_janela.py <dados/ponte_local.json> <app>
# A tela do app "calendario" está em telas/AppCalendario.qml, a do "email" em AppEmail.qml, a do "github" em AppGithub.qml e a do "escritorio" em
# AppEscritorio.qml. O "whatsapp" e o "navegador" têm arquivo próprio (janela_whatsapp.py e janela_navegador.py). Com "sem-foco" depois do app, a janela aparece sem tirar o teclado de quem está digitando.
# Com "dentro", ela espera a ilha dizer o lugar (APP_ENCAIXE) e aparece ali, sem moldura, por cima do painel. É a mesma janela nos dois casos:
# ir da ilha para uma janela solta e voltar não perde nada.

import ctypes
import os
import sys

from PySide6.QtCore import QEvent, QRect, Qt, QTimer, Slot
from PySide6.QtGui import QGuiApplication

import painel_janela
from ilha import Ponte


ENCAIXADA = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.NoDropShadowWindowHint
SEM_ILHA = 8 * 1000                 # aberta "dentro" e a ilha não disse onde: aparece numa janela
ESQUECIDA = 10 * 60 * 1000          # escondida há tanto tempo, a janela se encerra para devolver a memória


class PonteApp(Ponte):
    encerraEscondida = True          # o WhatsApp não: escondido, ele continua avisando

    def __init__(self, arquivo):
        super().__init__(arquivo)
        self.app, self.mostrarAoAbrir, self.encaixada, self._mexendo = "", True, False, False
        self._espera, self._ociosa = QTimer(self, singleShot=True), QTimer(self, singleShot=True)
        self._espera.timeout.connect(self._soltar)
        self._ociosa.timeout.connect(self._encerrarSeLivre)
        self.recebido.connect(self._daIlha)          # antes do QML: ele já encontra a janela no lugar

    def preparar(self, app, janela, dentro=False):
        self.app, self.janela, self.mostrarAoAbrir = app, janela, not dentro
        self._solta = (janela.flags(), janela.size(), None)       # como ela é fora da ilha: jeito, tamanho e lugar
        janela.installEventFilter(self)
        if dentro:
            self._espera.start(SEM_ILHA)

    # ---- por cima do painel da ilha ----
    def _daIlha(self, acao, d):
        if self.janela is None:
            return
        if acao == "APP_ENCAIXE":
            if d.get("app") == self.app and d.get("visivel"):
                self._encaixar(d)
            elif d.get("app") == self.app or d.get("visivel"):    # a ilha fechou, ou mostra outro app
                self._espera.stop()
                self._esconder()
        elif acao == "FRENTE" and d.get("app") == self.app or acao == "ILHA_SAIU" and self.encaixada and self.janela.isVisible():
            self._soltar()

    def _encaixar(self, d):
        j = self.janela
        self._espera.stop(), self._ociosa.stop()
        self._mexendo = True
        if not self.encaixada:
            if j.isVisible():
                j.showNormal()
                self._solta = (self._solta[0], j.size(), j.position())
                j.hide()
            j.setFlags(ENCAIXADA)
            self.encaixada = True
            j.setProperty("encaixada", True)
        j.setGeometry(QRect(*(int(d[k]) for k in ("x", "y", "largura", "altura"))))
        self.enviar("APP_PRONTO", {"app": self.app, "pid": os.getpid()})
        ativar = bool(d.get("ativar"))
        if not j.isVisible():
            j.setProperty("_q_showWithoutActivating", not ativar)
            j.show()
        if ativar:
            j.raise_(), j.requestActivate()
        self._mexendo = False

    def _esconder(self):
        if self.encaixada and self.janela.isVisible():
            self._mexendo = True
            self.janela.hide()
            self._mexendo = False
            if self.encerraEscondida:
                self._ociosa.start(ESQUECIDA)

    def _soltar(self):
        """Vai para uma janela comum, na frente. Quem já está numa não muda (o QML dela trata o FRENTE)."""
        j = self.janela
        self._espera.stop(), self._ociosa.stop()
        if self.encaixada:
            jeito, tamanho, lugar = self._solta
            self._mexendo = True
            j.hide()
            self.encaixada = False
            j.setFlags(jeito)
            j.setProperty("encaixada", False)
            j.resize(tamanho)
            livre = QGuiApplication.primaryScreen().availableGeometry()
            j.setPosition(lugar or livre.center() - QRect(0, 0, tamanho.width(), tamanho.height()).center())
            painel_janela._barraEscura(j)
            self._mexendo = False
        if not j.isVisible():
            j.setProperty("_q_showWithoutActivating", False)
            j.show()
            j.raise_(), j.requestActivate()

    def _encerrarSeLivre(self):
        if self.janela.property("ocupada"):          # um e-mail pela metade, por exemplo
            return self._ociosa.start(ESQUECIDA)
        QGuiApplication.quit()

    def eventFilter(self, janela, evento):
        if self.encaixada and not self._mexendo and evento.type() == QEvent.Type.Hide:       # a pessoa fechou (Alt+F4): a ilha volta ao painel
            self.enviar("APP_ESCONDEU", {"app": self.app})
            if self.encerraEscondida:                # fechar uma janela destas encerra o app, como fora da ilha. O Qt não faz isso com as do tipo Tool
                QTimer.singleShot(0, QGuiApplication.quit)
        return False

    @Slot(result=bool)
    def semAnimacao(self):
        """A pessoa desligou os efeitos de animação do Windows?"""
        ligada = ctypes.c_int(1)
        if sys.platform == "win32":
            ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(ligada), 0)        # SPI_GETCLIENTAREAANIMATION
        return not ligada.value


def criar(arquivo, app, semFoco=False, dentro=False):
    """Monta a janela. Devolve (motor, ponte, janela). Usado também pelos testes."""
    motor, ponte, janela = painel_janela.criar(arquivo, f"App{app.capitalize()}.qml", PonteApp)
    if semFoco:
        janela.setProperty("_q_showWithoutActivating", True)          # o Qt lê esta propriedade ao mostrar a janela
    ponte.preparar(app, janela, dentro)
    return motor, ponte, janela


if __name__ == "__main__":
    arquivo, app = sys.argv[1:3]
    if app == "whatsapp":            # o WebEngine tem de ser preparado antes do QApplication, e só neste processo
        import janela_whatsapp
        janela_whatsapp.abrir(arquivo, "sem-foco" in sys.argv[3:], "dentro" in sys.argv[3:])
    if app == "navegador":
        import janela_navegador
        janela_navegador.abrir(arquivo, "dentro" in sys.argv[3:])
    painel_janela.abrir(app.capitalize(), arquivo, app, "sem-foco" in sys.argv[3:], "dentro" in sys.argv[3:], criar=criar)
