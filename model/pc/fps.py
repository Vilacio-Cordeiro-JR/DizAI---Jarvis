# FPS DO JOGO — quadros por segundo do programa em primeiro plano, lidos pelo PresentMon (Intel, código aberto).
#
# O PresentMon só escuta os eventos que o próprio Windows registra a cada quadro apresentado (ETW). Ele não injeta nada no jogo,
# não instala driver nem serviço, então o anti-cheat não é afetado. É o programa de linha de comando que se baixa em
# github.com/GameTechDev/PresentMon/releases ("PresentMon-x.y.z-x64.exe") e se coloca em _AgenteIA\ferramentas\.
# Para ler os eventos sem ser administrador, o usuário do Windows precisa estar no grupo "Usuários de log de desempenho".
#
# Quem roda o PresentMon é o monitor na tela (ilha/overlay_monitor.py), só enquanto o item FPS está marcado. Ele grava o
# FPS de agora em dados/fps.json; o agente lê esse arquivo quando a pessoa pergunta.

import csv
import ctypes
import json
import re
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

PASTA = Path(__file__).resolve().parents[2] / "ferramentas"
SESSAO = "DizAI_FPS"
ITENS = ("fps", "frametime")
QUEREM = ("fps", "frametime", "fps_grafico")      # itens do monitor que precisam do PresentMon
NOVA_TENTATIVA = 60         # s até tentar de novo depois de um erro (sem permissão, programa fechou)
VELHO = 2.0                 # s sem quadros: o programa parou de desenhar
FRESCO = 3.0                # s: o arquivo dados/fps.json ainda vale
GRAFICO = 150               # quadros no gráfico do frametime


def acharPresentMon(pasta=None):
    """O PresentMon mais novo da pasta ferramentas (o GUI da Intel, que vem com serviço, não é usado)."""
    def versao(p):                  # pelos números: na ordem das letras, a 2.10 viria antes da 2.9
        numeros = re.search(r"\d+(?:\.\d+)+", p.name)
        return [int(n) for n in numeros[0].split(".")] if numeros else [], p.name
    try:
        candidatos = sorted((p for p in Path(pasta or PASTA).glob("PresentMon*.exe") if p.is_file()), key=versao)
    except OSError:
        return None
    return candidatos[-1] if candidatos else None


def primeiroPlano():
    """pid do programa da janela em primeiro plano (no Windows)."""
    if sys.platform != "win32":
        return None
    from ctypes import wintypes
    u = ctypes.WinDLL("user32")
    u.GetForegroundWindow.restype = wintypes.HWND
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    janela = u.GetForegroundWindow()
    if not janela:
        return None
    pid = wintypes.DWORD()
    u.GetWindowThreadProcessId(janela, ctypes.byref(pid))
    return pid.value or None


def _amarrar(processo):
    """No Windows: o PresentMon fecha junto com o monitor, mesmo se o monitor cair (job com KILL_ON_JOB_CLOSE).
    Levanta OSError se o Windows não deixar."""
    if sys.platform != "win32":
        return None
    from ctypes import wintypes

    class Basico(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

    class Io(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                                   "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class Estendido(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", Basico), ("IoInfo", Io), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    job = k.CreateJobObjectW(None, None)
    if not job:
        raise OSError(f"CreateJobObject: erro {ctypes.get_last_error()}")
    info = Estendido()
    info.BasicLimitInformation.LimitFlags = 0x2000          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not (k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))      # JobObjectExtendedLimitInformation
            and k.AssignProcessToJobObject(job, int(processo._handle))):
        erro = ctypes.get_last_error()
        k.CloseHandle(job)
        raise OSError(f"job do Windows: erro {erro}")
    return job                  # fica aberto enquanto o monitor existir


class Quadros:
    """Roda o PresentMon e conta os quadros de cada programa. ler() → {"fps", "frametime", "fps_app"} do primeiro plano."""

    def __init__(self, exe=None, popen=None, frente=primeiroPlano, relogio=time.monotonic):
        self._exe = exe
        self._popen = popen or subprocess.Popen
        self._frente, self._relogio = frente, relogio
        self.processo, self.erro, self._job = None, "", None
        self._falhou = -1e9
        self._trava = threading.Lock()
        self._quadros = {}          # (pid, swapchain) → deque[(chegada, ms entre quadros)]
        self._nomes = {}

    # ---- o processo ----
    def exe(self):
        return self._exe or acharPresentMon()

    def rodando(self):
        return self.processo is not None and self.processo.poll() is None

    def iniciar(self):
        if self.rodando() or self._relogio() < self._falhou + NOVA_TENTATIVA:
            return self.rodando()
        exe = self.exe()
        if not exe:
            self.erro = "PresentMon não encontrado na pasta ferramentas"
            self._falhou = self._relogio()
            return False
        comando = [str(exe), "--output_stdout", "--no_console_stats", "--session_name", SESSAO, "--stop_existing_session",
                   "--no_track_display", "--no_track_gpu", "--no_track_input", "--exclude", "dwm.exe"]
        try:
            self.processo = self._popen(comando, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as erro:
            self.erro, self._falhou, self.processo = f"não abri o PresentMon ({erro})", self._relogio(), None
            return False
        try:
            self._job = _amarrar(self.processo)
        except Exception as erro:       # o FPS funciona igual. Se o monitor cair, a sessão que sobrar é encerrada na próxima vez (--stop_existing_session)
            self._job = None
            print(f"PresentMon solto: se o monitor cair, ele continua aberto ({erro})", file=sys.stderr)
        self.erro = ""
        threading.Thread(target=self._ouvir, args=(self.processo,), daemon=True).start()
        return True

    def parar(self):
        processo, self.processo = self.processo, None
        if processo is None or processo.poll() is not None:
            return
        try:                    # pede para o próprio PresentMon fechar a sessão do Windows, e só então fecha à força
            self._popen([str(self.exe()), "--session_name", SESSAO, "--terminate_existing_session"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).wait(timeout=5)
            processo.wait(timeout=3)
        except Exception:
            pass
        if processo.poll() is None:
            processo.kill()

    def _ouvir(self, processo):
        cabecalho, texto = None, []
        for bruta in processo.stdout:
            linha = bruta.decode("utf-8", "replace").strip() if isinstance(bruta, bytes) else bruta.strip()
            if not linha:
                continue
            if cabecalho is None:
                if linha.startswith("Application,"):
                    cabecalho = next(csv.reader([linha]))
                else:
                    texto.append(linha)          # mensagens do PresentMon antes do CSV (erros, avisos)
                continue
            self.anotar(dict(zip(cabecalho, next(csv.reader([linha])))))
        if processo is self.processo or self.processo is None:
            juntas = " ".join(texto[-6:])
            if any(t in juntas.lower() for t in ("access denied", "acesso negado", "performance log users")):
                self.erro = "sem permissão: coloque seu usuário no grupo \"Usuários de log de desempenho\" do Windows e entre de novo"
            elif processo is self.processo:
                self.erro = "o PresentMon fechou" + (f" ({juntas[:160]})" if juntas else "")
            self._falhou = self._relogio()
            if processo is self.processo:
                self.processo = None

    # ---- os quadros ----
    def anotar(self, linha):
        try:
            pid, ms = int(linha.get("ProcessID") or 0), float(linha.get("MsBetweenPresents") or "nan")
        except ValueError:
            return
        if not pid or not (0 < ms < 1000):
            return
        chave = (pid, linha.get("SwapChainAddress") or "")
        with self._trava:
            fila = self._quadros.setdefault(chave, deque(maxlen=1000))
            fila.append((self._relogio(), ms))
            self._nomes[pid] = linha.get("Application") or ""

    def ler(self):
        vazio = {"fps": None, "frametime": None, "fps_app": "", "fps_grafico": None}
        pid = self._frente()
        agora = self._relogio()
        with self._trava:
            for chave in [c for c, f in self._quadros.items() if not f or agora - f[-1][0] > 30]:
                del self._quadros[chave]          # programas que fecharam
            filas = [f for (p, _), f in self._quadros.items() if p == pid and f and agora - f[-1][0] <= VELHO]
            if not filas:
                return vazio
            fila = max(filas, key=len)            # a janela principal do jogo, não uma camada extra
            soma, n = 0.0, 0
            for _, ms in reversed(fila):          # o último segundo de quadros
                soma += ms
                n += 1
                if soma >= 1000:
                    break
            nome = self._nomes.get(pid, "")
            grafico = [ms for _, ms in list(fila)[-GRAFICO:]]
        return {"fps": 1000 * n / soma, "frametime": soma / n, "fps_app": nome, "fps_grafico": grafico}

    def estado(self):
        if self.rodando():
            return "ok"
        return self.erro or "parado"


# ---- o arquivo que o monitor grava e o agente lê ----
def gravar(arquivo, leitura, estado):
    arquivo = Path(arquivo)
    dados = {"quando": time.time(), "estado": estado, **{k: leitura.get(k) for k in (*ITENS, "fps_app")}}
    temporario = arquivo.with_suffix(".tmp")
    try:
        temporario.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
        temporario.replace(arquivo)
    except OSError:
        pass


def lerArquivo(arquivo, agora=None):
    """{"fps", "frametime", "fps_app", "estado"} se o monitor gravou há pouco; senão None."""
    try:
        dados = json.loads(Path(arquivo).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(dados, dict) or (agora or time.time()) - float(dados.get("quando") or 0) > FRESCO:
        return None
    return dados
