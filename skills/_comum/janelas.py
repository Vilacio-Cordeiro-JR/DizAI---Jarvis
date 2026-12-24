# JANELAS E CONTROLES — acha janelas, apps instalados e os botões e campos de cada janela, pelos nomes.
#
# Os nomes vêm da acessibilidade do Windows (UI Automation), a mesma que os leitores de tela usam: é rápido, exato
# e não gasta modelo de visão. Quem clica e digita é o pyautogui (ver skills/navegar).
# As janelas do próprio agente (painel e ilha) ficam de fora: ele não pode apertar "Permitir" no lugar da pessoa.

import contextlib
import ctypes
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as Demorou
from ctypes import wintypes
from difflib import SequenceMatcher
from pathlib import Path
from typing import NamedTuple

import contexto_agente
from model.apps import navegador
from model.texto import semAcento

from .controle import Bloqueado

ESPERA = 10                 # segundos para uma janela responder quais são os seus controles
VALIDADE_APPS = 600
TIPOS = {50000: "botão", 50031: "botão", 50011: "menu", 50019: "aba", 50004: "campo", 50003: "lista", 50030: "documento",
         50002: "caixa", 50013: "opção", 50005: "link", 50007: "item", 50024: "item", 50029: "item", 50020: "texto"}
DA_AREA_DE_TRABALHO = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}
EDITORES = re.compile(r"edit|scintilla|_wwg", re.I)

APELIDOS = {"notepad": "bloco de notas", "calc": "calculadora", "explorer": "explorador de arquivos",
            "arquivos": "explorador de arquivos", "pastas": "explorador de arquivos", "explorador": "explorador de arquivos",
            "gerenciador de arquivos": "explorador de arquivos", "vscode": "visual studio code", "vs code": "visual studio code",
            "config": "configuracoes", "configuracoes do windows": "configuracoes", "zap": "whatsapp", "zapzap": "whatsapp",
            "cmd": "prompt de comando", "loja": "microsoft store"}
NAVEGADORES = {"brave": "brave", "chrome": "google chrome", "msedge": "microsoft edge", "firefox": "firefox", "opera": "opera"}
# o que o nome do app tem e o título ou o .exe não têm: "Adobe Photoshop 2021" é photoshop.exe
SOBRAS = re.compile(r"\b(microsoft|google|adobe|mozilla|app|\d+)\b")


class Janela(NamedTuple):
    hwnd: int
    titulo: str
    pid: int
    exe: str                # "notepad"


class Controle(NamedTuple):
    nome: str
    tipo: str
    ret: tuple              # (esquerda, topo, direita, baixo)
    ativo: bool = True
    fora: bool = False      # existe, mas precisa rolar para aparecer
    senha: bool = False
    foco: bool = False
    escreve: bool = False   # aceita texto
    valor: str = ""         # o que já está escrito no campo
    el: object = None

    @property
    def centro(self):
        return (self.ret[0] + self.ret[2]) // 2, (self.ret[1] + self.ret[3]) // 2


# ---------- nomes ----------
def limpo(texto):
    return " ".join(re.findall(r"\w+|[+\-*/=×÷]", semAcento(texto or "")))


def semelhanca(pedido, nome):
    """0 a 100. 100 = igual; 90 = começa igual; 80 = as palavras estão lá; abaixo disso, só parecido."""
    a, b = limpo(pedido), limpo(nome)
    if not a or not b:
        return 0
    if a == b:
        return 100
    if b.startswith(a + " "):
        return 90
    if set(a.split()) <= set(b.split()):
        return 80
    r = SequenceMatcher(None, a, b).ratio()
    return round(r * 78) if len(a) >= 4 and r >= 0.8 else 0


def navegadorPadrao():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations"
                            r"\UrlAssociations\https\UserChoice") as k:
            programa = winreg.QueryValueEx(k, "ProgId")[0].lower()
        return next((nome for parte, nome in NAVEGADORES.items() if programa.startswith(parte)), "microsoft edge")
    except (ImportError, OSError):
        return "microsoft edge"


def nomeDeApp(nome):
    """O que a pessoa disse -> o nome do app: "o navegador" -> "brave"."""
    n = re.sub(r"^(o|a|os|as|meu|minha) ", "", limpo(nome))
    n = re.sub(r"^(app|aplicativo|programa|jogo) (do |da |de )?", "", n)
    return navegadorPadrao() if n in ("navegador", "internet", "browser") else APELIDOS.get(n, n)


def ehDoApp(janela, nome):
    """A janela é deste app? O nome dele fica no fim do título ("Documento - Word") ou no .exe."""
    def miolo(texto):
        return SOBRAS.sub("", limpo(texto)).replace(" ", "")
    n = miolo(nome)
    return bool(n) and n in (miolo(re.split(r"\s[-–—|]\s", janela.titulo)[-1]), miolo(janela.exe))


# ---------- janelas ----------
def _api():
    if sys.platform != "win32":
        raise Bloqueado("isto só funciona no Windows")
    return ctypes.windll.user32


def _processo(hwnd):
    pid = wintypes.DWORD()
    _api().GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = wintypes.HANDLE
    h, exe = k.OpenProcess(0x1000, False, pid.value), ""
    if h:
        nome, tamanho = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        if k.QueryFullProcessImageNameW(wintypes.HANDLE(h), 0, nome, ctypes.byref(tamanho)):
            exe = Path(nome.value).stem.lower()
        k.CloseHandle(wintypes.HANDLE(h))
    return pid.value, exe


def _classe(hwnd):
    nome = ctypes.create_unicode_buffer(128)
    _api().GetClassNameW(wintypes.HWND(hwnd), nome, 128)
    return nome.value


def _titulo(hwnd):
    nome = ctypes.create_unicode_buffer(512)
    _api().GetWindowTextW(wintypes.HWND(hwnd), nome, 512)
    titulo = nome.value.strip()
    return "" if titulo == "PopupHost" else titulo       # balões e menus dos apps novos do Windows


def _visiveis():
    """Janelas visíveis, da frente para trás."""
    u, lista = _api(), []

    def uma(hwnd, _):
        coberta = wintypes.DWORD()
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(coberta), 4)
        if u.IsWindowVisible(wintypes.HWND(hwnd)) and not coberta.value:
            lista.append(hwnd)
        return True
    u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(uma), 0)
    return lista


def janelas():
    """As janelas dos programas, da frente para trás, sem as do agente nem as do navegador dele."""
    u, lista, proprios = _api(), [], contexto_agente.processos | navegador.processos()
    for hwnd in _visiveis():
        titulo = _titulo(hwnd)
        if not titulo or u.GetWindowLongW(wintypes.HWND(hwnd), -20) & 0x80 or _classe(hwnd) in DA_AREA_DE_TRABALHO:
            continue
        pid, exe = _processo(hwnd)
        if pid not in proprios:
            lista.append(Janela(hwnd, titulo, pid, exe))
    return lista


def minimizada(janela):
    return bool(_api().IsIconic(wintypes.HWND(janela.hwnd)))


def _dialogoDe(janela):
    u = _api()
    u.GetLastActivePopup.restype = wintypes.HWND
    return u.GetLastActivePopup(wintypes.HWND(janela.hwnd))


def alvo(app=""):
    """A janela pedida ou, sem nome, a que está na frente. Se ela abriu um diálogo, devolve o diálogo."""
    todas = janelas()
    if app:
        nome = nomeDeApp(app)
        achada = next((j for j in todas if ehDoApp(j, nome)), None) \
            or next((j for j in todas if semelhanca(app, j.titulo) >= 80), None)
        if not achada:
            abertas = ", ".join(f"'{j.titulo[:50]}'" for j in todas[:12]) or "nenhuma"
            raise Bloqueado(f"não há janela aberta de '{app}'. Abertas: {abertas}")
    else:
        achada = next((j for j in todas if not minimizada(j)), None)
        if not achada:
            raise Bloqueado("não há nenhuma janela aberta na tela")
    dialogo = _dialogoDe(achada)
    return next((j for j in todas if j.hwnd == dialogo), achada)


def focar(janela):
    u, h = _api(), wintypes.HWND(janela.hwnd)
    u.GetForegroundWindow.restype = wintypes.HWND
    if u.IsIconic(h):
        u.ShowWindow(h, 9)
    for tentativa in range(3):
        if u.GetForegroundWindow() == janela.hwnd:
            return True
        # o Windows só deixa trocar a janela da frente quem está ligado à que está na frente agora
        meu = ctypes.windll.kernel32.GetCurrentThreadId()
        dela = u.GetWindowThreadProcessId(wintypes.HWND(u.GetForegroundWindow() or 0), None)
        ligou = dela and dela != meu and u.AttachThreadInput(meu, dela, True)
        u.BringWindowToTop(h)
        u.SetForegroundWindow(h)
        if ligou:
            u.AttachThreadInput(meu, dela, False)
        time.sleep(0.15)
        if u.GetForegroundWindow() != janela.hwnd and tentativa:
            u.ShowWindow(h, 6)
            u.ShowWindow(h, 9)
            time.sleep(0.2)
    return u.GetForegroundWindow() == janela.hwnd


def pedirParaFechar(janela):
    """O mesmo que clicar no X: o app ainda pode perguntar se é para salvar."""
    _api().PostMessageW(wintypes.HWND(janela.hwnd), 0x0010, 0, 0)


def existe(janela):
    return any(j.hwnd == janela.hwnd for j in janelas())


def _partes(janela):
    """A janela e os menus abertos por ela, que o Windows trata como janelas separadas e sem título."""
    soltas = [h for h in _visiveis() if h != janela.hwnd and not _titulo(h) and _classe(h) not in DA_AREA_DE_TRABALHO
              and _processo(h)[0] == janela.pid]
    return soltas + [janela.hwnd]


def livreEm(janela, x, y):
    """O ponto mostra mesmo esta janela, ou há outra por cima (a ilha, por exemplo)?"""
    u = _api()
    u.WindowFromPoint.argtypes, u.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
    u.GetAncestor.restype = wintypes.HWND
    h = u.GetAncestor(wintypes.HWND(u.WindowFromPoint(wintypes.POINT(x, y)) or 0), 2)
    return bool(h) and h in _partes(janela)


# ---------- acessibilidade (sempre na mesma thread, com prazo: um app travado não trava o agente) ----------
_trava = threading.Lock()
_fila = None
_local = threading.local()


def _preparar():
    sys.coinit_flags = 0
    try:
        import comtypes
        import comtypes.client as cliente
    except ImportError as erro:
        raise Bloqueado("falta o comtypes. Feche o agente e abra pelo ABRIR_AGENTE.bat, que instala") from erro
    with contextlib.suppress(OSError):
        comtypes.CoInitializeEx(0)
    _local.cliente = cliente
    _local.uia = cliente.GetModule("UIAutomationCore.dll")
    _local.auto = cliente.CreateObject("{ff48dba4-60ef-4201-aa87-54103eef594e}", interface=_local.uia.IUIAutomation)


def _na(funcao, *args):
    global _fila

    def rodar():
        if not hasattr(_local, "auto"):
            _preparar()
        return funcao(*args)
    with _trava:
        _fila = _fila or ThreadPoolExecutor(1, "acessibilidade")
        try:
            return _fila.submit(rodar).result(ESPERA)
        except Demorou:
            _fila = None
            raise Bloqueado("a janela demorou demais para responder. Ela pode estar travada") from None


def _ler(janela):
    uia, auto = _local.uia, _local.auto
    pedido = auto.CreateCacheRequest()
    for p in (30001, 30003, 30005, 30008, 30010, 30012, 30019, 30022, 30043, 30045, 30046):
        pedido.AddProperty(p)
    saida = []
    for hwnd in _partes(janela):
        try:
            achados = auto.ElementFromHandle(hwnd).FindAllBuildCache(uia.TreeScope_Descendants, auto.CreateTrueCondition(), pedido)
        except Exception:           # a janela fechou no meio da leitura
            continue
        for i in range(achados.Length):
            e = achados.GetElement(i)
            tipo = TIPOS.get(e.CachedControlType)
            if not tipo:
                continue
            nome, r = " ".join((e.CachedName or "").split()), e.CachedBoundingRectangle
            escreve = bool(tipo in ("campo", "lista", "documento") and (
                (e.GetCachedPropertyValue(30043) and not e.GetCachedPropertyValue(30046))
                or (tipo == "documento" and EDITORES.search(e.CachedClassName or ""))))
            if not escreve and (tipo == "documento" or not nome):
                continue
            saida.append(Controle(nome, tipo, (r.left, r.top, r.right, r.bottom), bool(e.CachedIsEnabled),
                                  bool(e.CachedIsOffscreen) or r.right <= r.left or r.bottom <= r.top,
                                  bool(e.CachedIsPassword), bool(e.CachedHasKeyboardFocus), escreve,
                                  str(e.GetCachedPropertyValue(30045) or "") if escreve and not e.CachedIsPassword else "", e))
    return saida


def controles(janela):
    lidos = _na(_ler, janela)
    if len(lidos) < 12:             # navegadores e apps feitos com eles só montam a lista depois do primeiro pedido
        time.sleep(0.8)
        lidos = _na(_ler, janela)
    return lidos


def mostrar(c):
    """Rola até o controle aparecer. Devolve o controle com a posição nova."""
    def rolar():
        import comtypes
        with contextlib.suppress(comtypes.COMError, ValueError):
            p = c.el.GetCurrentPattern(10017)
            p.QueryInterface(_local.uia.IUIAutomationScrollItemPattern).ScrollIntoView()
            time.sleep(0.3)
        r = c.el.CurrentBoundingRectangle
        return c._replace(ret=(r.left, r.top, r.right, r.bottom),
                          fora=bool(c.el.CurrentIsOffscreen) or r.right <= r.left)
    return _na(rolar)


def porCursor(c):
    """Põe o cursor no campo sem o mouse, quando outra janela está por cima dele."""
    def por():
        import comtypes
        with contextlib.suppress(comtypes.COMError):
            c.el.SetFocus()
            time.sleep(0.2)
            return bool(c.el.CurrentHasKeyboardFocus)
        return False
    return _na(por)


def acionar(c):
    """Aperta o controle sem o mouse, quando outra janela está por cima dele. False = ele não aceita."""
    def apertar():
        import comtypes
        for padrao, tipo, acao in ((10000, "IUIAutomationInvokePattern", "Invoke"),
                                   (10015, "IUIAutomationTogglePattern", "Toggle"),
                                   (10010, "IUIAutomationSelectionItemPattern", "Select")):
            with contextlib.suppress(comtypes.COMError, ValueError):
                p = c.el.GetCurrentPattern(padrao)
                if p:
                    getattr(p.QueryInterface(getattr(_local.uia, tipo)), acao)()
                    return True
        return False
    return _na(apertar)


# ---------- apps instalados (os mesmos do menu Iniciar, com os jogos) ----------
_apps = {"em": 0.0, "nomes": []}


def _lerApps():
    itens = _local.cliente.CreateObject("Shell.Application", dynamic=True).NameSpace("shell:AppsFolder").Items()
    _local.itens = {}
    for i in range(itens.Count):
        item = itens.Item(i)
        _local.itens.setdefault(item.Name, item)
    return list(_local.itens)


def apps():
    if time.monotonic() - _apps["em"] > VALIDADE_APPS or not _apps["nomes"]:
        _apps.update(nomes=_na(_lerApps), em=time.monotonic())
    return _apps["nomes"]


def iniciar(nome):
    def abrir():
        if nome not in getattr(_local, "itens", {}):
            _lerApps()
        _local.itens[nome].InvokeVerb()
    _na(abrir)
