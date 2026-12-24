"""NAVEGADOR DO JARVIS — o Edge deste PC com um perfil só do Jarvis, separado do navegador da pessoa.

O perfil fica em ~/.dizai/navegador, fora do OneDrive, porque guarda os logins. Aqui só se abre a página: as skills não leem nem
clicam nas janelas dele (processos(), usado por skills/_comum e por voz/olhos.py)."""
import ctypes
import os
import re
import subprocess
import sys
import webbrowser
from ctypes import wintypes
from pathlib import Path

from model.email.correio_base import Falhou

PERFIL = Path.home() / ".dizai" / "navegador"
INICIO = "https://github.com/"
# sem usuário e senha, e sem a barra invertida, que o navegador lê como barra comum
ENDERECO = re.compile(r"https?://[^\s/?#@:\\-][^\s/?#@:\\]*\.[^\s/?#@:\\]+(:\d{1,5})?([/?#][^\s\\]*)?", re.I)
# sem isto, o Edge entra sozinho com a conta do Windows e traz para cá as senhas e o histórico da pessoa
naIlha = lambda url: False           # controller/caixa_navegador.py põe aqui quem mostra a página no navegador de dentro da ilha
SEM_CONTA = ("--disable-features=msImplicitSignin", "--disable-sync")
CHAVE = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe"


def validar(url):
    url = str(url)
    if len(url) > 2000 or not url.isprintable() or not ENDERECO.fullmatch(url):
        raise Falhou("o endereço deve ser de um site, com http ou https, e sem usuário nem senha")
    return url


def _edge():
    """O caminho do msedge.exe, ou None."""
    if sys.platform != "win32":
        return None
    import winreg
    achados = []
    for raiz in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            achados.append(winreg.QueryValue(raiz, CHAVE).strip('"'))
        except OSError:
            pass
    achados += [os.path.join(os.environ[v], r"Microsoft\Edge\Application\msedge.exe")
                for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA") if v in os.environ]
    return next((a for a in achados if os.path.isfile(a)), None)


def abrir(url=""):
    """No navegador de dentro da ilha, se ele pode aparecer; senão, no Edge. Devolve um aviso, ou "" se deu certo."""
    if url:
        validar(url)
    return "" if naIlha(url) else noEdge(url)


def noEdge(url=""):
    """Com url, só a página, numa janela sem abas. Sem url, uma janela normal, no GitHub. Devolve um aviso, ou "" se deu certo."""
    pagina = validar(url or INICIO)
    edge = _edge()
    if edge:
        try:
            subprocess.Popen([edge, f"--user-data-dir={PERFIL}", "--no-first-run", "--no-default-browser-check", *SEM_CONTA,
                              *([f"--app={pagina}"] if url else ["--new-window", pagina])], cwd=os.path.dirname(edge),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return ""
        except OSError:
            pass
    if webbrowser.open(pagina, new=2):
        return "Não consegui usar o Edge neste PC, então abri no seu navegador."
    return "Não consegui abrir nenhum navegador."


def processos():
    """O processo dono das janelas deste perfil, num conjunto. O Edge o anuncia numa janela invisível com o caminho do perfil."""
    if sys.platform != "win32":
        return set()
    u, pid = ctypes.WinDLL("user32"), wintypes.DWORD()
    u.FindWindowExW.argtypes, u.FindWindowExW.restype = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR], wintypes.HWND
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    janela = u.FindWindowExW(wintypes.HWND(-3), None, "Chrome_MessageWindow", str(PERFIL))       # -3: só as invisíveis
    if janela:
        u.GetWindowThreadProcessId(janela, ctypes.byref(pid))
    return {pid.value} if pid.value else set()
