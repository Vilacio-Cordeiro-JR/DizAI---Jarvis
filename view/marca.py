# MARCA — onde estão os ícones do agente (recursos/marca, feitos por ferramentas/gerar_icones.py) e como cada janela pega o seu.
# Sem o arquivo, tudo continua abrindo, com o desenho antigo da bandeja ou o ícone padrão. O painel avisa no registro o que falta.

from pathlib import Path

PASTA = Path(__file__).resolve().parents[1] / "recursos" / "marca"
# o nome do app é o nome do arquivo. "jarvis" é a ilha, o atalho e o que não tiver ícone próprio
APPS = ("jarvis", "painel", "calendario", "email", "github", "whatsapp", "navegador", "escritorio", "monitor")


def caminho(app):
    """O .ico de um app, que pode não existir no disco."""
    app = app.lower()
    return PASTA / f"{app if app in APPS else APPS[0]}.ico"


def bandeja(estado):
    """A imagem do ícone ao lado do relógio em cada estado."""
    return PASTA / f"bandeja_{estado}.png"


def faltando(estados=()):
    """Os nomes dos arquivos de ícone que não estão no disco."""
    return [c.name for c in [*map(caminho, APPS), *map(bandeja, estados)] if not c.is_file()]


def icone(app):
    """O QIcon de um app. Sem o arquivo, ou se ele não abrir, vem um QIcon vazio. Só para os processos com Qt."""
    from PySide6.QtGui import QIcon
    arquivo = caminho(app)
    lido = QIcon(str(arquivo)) if arquivo.is_file() else QIcon()
    return lido if lido.availableSizes() else QIcon()
