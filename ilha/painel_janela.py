# JANELA DO PAINEL — configuração do agente, no estilo da ilha. Aberta pelo agente (painel.py), em processo próprio:
#   python painel_janela.py <dados/ponte_local.json>
# A tela está em telas/Painel.qml e nas páginas telas/Pagina*.qml.

import ctypes
import os
import sys
from pathlib import Path

from PySide6.QtCore import QUrl, Slot
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtSvg import QSvgRenderer  # noqa: F401  carrega a Qt6Svg.dll: sem ela o Qt não abre .svg no Image do QML
from PySide6.QtWidgets import QApplication, QFileDialog

from ilha import Ponte

PASTA = Path(__file__).resolve().parent


class PontePainel(Ponte):
    # as janelas de escolher arquivo são as do Windows
    @Slot(result=str)
    def escolherArquivo(self):
        return QFileDialog.getOpenFileName(None, "Importar skill", "", "Skill (*.zip *.py *.md);;Todos os arquivos (*)")[0]

    @Slot(str, result=str)
    def escolherPasta(self, titulo):
        return QFileDialog.getExistingDirectory(None, titulo)


def _barraEscura(janela):
    """A barra de título do Windows na cor do painel (Windows 11; nos outros, só o modo escuro)."""
    if sys.platform != "win32" or QApplication.platformName() != "windows":
        return
    for atributo, valor in ((20, 1), (35, 0x0F0C0B), (34, 0x382E2A)):        # modo escuro, fundo e borda, em BGR
        v = ctypes.c_int(valor)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(janela.winId())), atributo, ctypes.byref(v), 4)


def _icone(app="painel"):
    """O ícone da janela de um app. Sem o arquivo dele, o desenho simples da bandeja."""
    sys.path.insert(0, str(PASTA.parent))
    from view import marca
    icone = marca.icone(app)
    if not icone.isNull():
        return icone
    try:
        import io

        from view.bandeja import CORES, _desenho
        b = io.BytesIO()
        _desenho(CORES["conectado"]).save(b, "PNG")
        p = QPixmap()
        p.loadFromData(b.getvalue())
        return QIcon(p)
    except ImportError:
        return QIcon()


def criar(arquivo, tela="Painel.qml", classe=PontePainel):
    """Monta a janela. Devolve (motor, ponte, janela). Usado também pelos testes."""
    ponte = classe(arquivo)
    motor = QQmlApplicationEngine()
    problemas = []
    motor.warnings.connect(lambda lista: problemas.extend(a.toString() for a in lista))
    motor.rootContext().setContextProperty("ponte", ponte)
    motor.load(QUrl.fromLocalFile(str(PASTA / "telas" / tela)))
    if not motor.rootObjects():
        raise RuntimeError(f"{tela} não carregou: " + " | ".join(problemas))
    ponte.janela = motor.rootObjects()[0]
    _barraEscura(ponte.janela)
    return motor, ponte, ponte.janela


def abrir(nome, *montagem, criar=criar):
    """Mostra a janela de criar(*montagem) até a pessoa fechar. nome: como a barra de tarefas a separa das outras."""
    if sys.platform == "win32":          # ícone próprio na barra de tarefas, e não o do Python
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"DizAI.Agente.{nome}")
    app = QApplication(sys.argv)
    app.setWindowIcon(_icone(nome))
    motor, ponte, janela = criar(*montagem)
    ponte.ligar()
    if getattr(ponte, "mostrarAoAbrir", True):       # dentro da ilha, quem mostra é ela (app_janela.py)
        janela.show()
    codigo = app.exec()
    del motor
    sys.stderr.flush()
    os._exit(codigo)                     # a thread do ícone e as do Qt não seguram o processo


def main():
    abrir("Painel", sys.argv[1] if len(sys.argv) > 1 else PASTA.parent / "dados" / "ponte_local.json")


if __name__ == "__main__":
    main()
