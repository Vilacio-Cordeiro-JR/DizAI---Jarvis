# JANELA DO NAVEGADOR — um navegador simples, com abas, dentro da ilha. Aberta por app_janela.py, num processo só dela:
#   python app_janela.py <dados/ponte_local.json> navegador [dentro]
#
# É o mesmo Chromium do WhatsApp (PySide6-WebEngine), com outra pasta de login: ~/.dizai/navegador_ilha, fora do OneDrive. Os logins do Edge do
# Jarvis (model/apps/navegador.py) não vêm para cá. O agente só manda abrir um endereço (NAVEGADOR_ABRIR): nada aqui lê a página, clica nela ou põe
# JavaScript nela, e o que a pessoa visita não vai para o agente.

import re
from pathlib import Path
from urllib.parse import quote_plus

from PySide6.QtCore import QUrl, Slot

import janela_whatsapp
import painel_janela

PERFIL = Path.home() / ".dizai" / "navegador_ilha"
BUSCA = "https://www.google.com/search?q="
SITE = re.compile(r"(?:localhost|\d{1,3}(?:\.\d{1,3}){3}|[^\s/?#@:]+\.[a-z]{2,24})(?::\d{1,5})?(?:[/?#]\S*)?", re.I)


class PonteNavegador(janela_whatsapp.PonteWhatsapp):
    """Do WhatsApp vêm o perfil, os downloads, os links de fora e o cuidado de só falar com o agente depois de ligada."""
    encerraEscondida = True

    def _criarPerfil(self):
        from PySide6.QtWebEngineQuick import QQuickWebEngineProfile
        self._pasta.mkdir(parents=True, exist_ok=True)
        self.perfil = p = QQuickWebEngineProfile("navegador")
        p.setPersistentStoragePath(str(self._pasta / "login"))
        p.setCachePath(str(self._pasta / "cache"))
        p.setOffTheRecord(False)
        p.setHttpUserAgent(janela_whatsapp.semQt(p.httpUserAgent()))
        p.setHttpAcceptLanguage("pt-BR,pt;q=0.9,en;q=0.7")
        p.setPersistentPermissionsPolicy(QQuickWebEngineProfile.PersistentPermissionsPolicy.StoreInMemory)
        p.downloadRequested.connect(self._baixar)

    def _entrar(self):
        super()._entrar()
        self.enviar("NAVEGADOR_PRONTO", {})          # o agente pode ter páginas esperando

    @Slot(str, result=QUrl)
    def paraEndereco(self, texto):
        """O que foi escrito na barra: um endereço ou uma busca. Só http e https."""
        texto = " ".join(texto.split())
        if re.match(r"https?://\S+$", texto, re.I):
            return QUrl(texto)
        if SITE.fullmatch(texto):
            return QUrl(("http://" if re.match(r"(?:localhost|\d+(?:\.\d+){3})(?:[:/?#]|$)", texto, re.I) else "https://") + texto)
        return QUrl(BUSCA + quote_plus(texto))

    @Slot(QUrl, result=bool)
    def daWeb(self, url):
        return url.scheme() in ("http", "https", "blob") or url.toString() in ("", "about:blank")


def criar(arquivo, webEngine=None, dentro=False, pasta=PERFIL):
    """Monta a janela. Devolve (motor, ponte, janela). pasta só muda nos testes."""
    motor, ponte, janela = painel_janela.criar(arquivo, "AppNavegador.qml", lambda a: PonteNavegador(a, pasta=pasta, webEngine=webEngine))
    ponte.preparar("navegador", janela, dentro)
    return motor, ponte, janela


def abrir(arquivo, dentro=False):
    janela_whatsapp.abrir(arquivo, dentro=dentro, nome="Navegador", montar=criar)
