# PLACA DE VÍDEO — percebe quando um jogo ou outro programa pesado está usando a placa.
#
# Lê os contadores do próprio Windows (os mesmos do Gerenciador de Tarefas), que dizem quanta memória de vídeo e
# quanto processamento 3D cada programa usa. Não olha o conteúdo de nenhum programa, só o nome e esses dois números.

import ctypes
import os
import re
import sys
from ctypes import wintypes

MEMORIA = r"\GPU Process Memory(*)\Dedicated Usage"
USO_3D = r"\GPU Engine(*engtype_3D)\Utilization Percentage"
DOUBLE, MAIS_DADOS = 0x00000200, 0x800007D2
# o próprio modelo local e o que desenha a área de trabalho não contam
FORA = {"ollama", "ollama app", "llama-server", "ollama_llama_server", "dwm", "csrss", "system", "explorer"}


class _Valor(ctypes.Structure):
    _fields_ = [("estado", wintypes.DWORD), ("valor", ctypes.c_double)]


class _Item(ctypes.Structure):
    _fields_ = [("nome", wintypes.LPWSTR), ("v", _Valor)]


class _Processo(ctypes.Structure):
    _fields_ = [("tamanho", wintypes.DWORD), ("_uso", wintypes.DWORD), ("pid", wintypes.DWORD),
                ("_heap", ctypes.c_size_t), ("_modulo", wintypes.DWORD), ("_threads", wintypes.DWORD),
                ("_pai", wintypes.DWORD), ("_prioridade", wintypes.LONG), ("_opcoes", wintypes.DWORD),
                ("nome", wintypes.WCHAR * 260)]


def nomeDoProcesso(pid):
    """Pela lista de processos do Windows, que mostra até os protegidos (dwm e jogos com antitrapaça)."""
    k = ctypes.WinDLL("kernel32")
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Processo)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    lista = k.CreateToolhelp32Snapshot(2, 0)
    p = _Processo(tamanho=ctypes.sizeof(_Processo))
    try:
        achou = k.Process32FirstW(lista, ctypes.byref(p))
        while achou:
            if p.pid == pid:
                return os.path.splitext(p.nome)[0]
            achou = k.Process32NextW(lista, ctypes.byref(p))
        return ""
    finally:
        k.CloseHandle(lista)


class Medidor:
    """ler() -> {pid: (MB de memória de vídeo, % de uso 3D)}. O uso 3D é a média desde a leitura anterior."""

    def __init__(self):
        if sys.platform != "win32":
            raise OSError("só no Windows")
        self._pdh = ctypes.WinDLL("pdh")
        self._consulta = wintypes.HANDLE()
        self._conferir(self._pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._consulta)))
        self._contadores = []
        for caminho in (MEMORIA, USO_3D):
            c = wintypes.HANDLE()
            self._conferir(self._pdh.PdhAddEnglishCounterW(self._consulta, caminho, 0, ctypes.byref(c)))
            self._contadores.append(c)
        self._pdh.PdhCollectQueryData(self._consulta)

    @staticmethod
    def _conferir(codigo):
        if codigo:
            raise OSError(f"o Windows não informou o uso da placa (0x{codigo & 0xFFFFFFFF:08X})")

    def _valores(self, contador):
        tamanho, quantos = wintypes.DWORD(0), wintypes.DWORD(0)
        ler = self._pdh.PdhGetFormattedCounterArrayW
        if ler(contador, DOUBLE, ctypes.byref(tamanho), ctypes.byref(quantos), None) & 0xFFFFFFFF != MAIS_DADOS:
            return {}
        memoria = ctypes.create_string_buffer(tamanho.value)
        if ler(contador, DOUBLE, ctypes.byref(tamanho), ctypes.byref(quantos), memoria):
            return {}
        soma = {}
        for item in ctypes.cast(memoria, ctypes.POINTER(_Item))[:quantos.value]:
            pid = re.match(r"pid_(\d+)_", item.nome or "")
            if pid and item.v.estado in (0, 1):
                soma[int(pid.group(1))] = soma.get(int(pid.group(1)), 0) + item.v.valor
        return soma

    def ler(self):
        self._pdh.PdhCollectQueryData(self._consulta)
        memoria, uso = (self._valores(c) for c in self._contadores)
        return {pid: (bytes_ / 2 ** 20, uso.get(pid, 0)) for pid, bytes_ in memoria.items()}


class Placa:
    """ocupadaPor(): nome do programa pesado que está usando a placa, ou "". Chame a cada poucos segundos."""
    MUITA_MEMORIA = 1200         # MB: com isto o Qwen (5,6 GB) já não cabe com folga numa placa de 8 GB
    ALGUMA_MEMORIA, MUITO_USO = 400, 50
    PARA_OCUPAR, PARA_LIVRAR = 2, 4        # leituras seguidas até mudar de ideia (telas de carregamento, por exemplo)

    def __init__(self, medidor=None, nome=nomeDoProcesso, ignorar=()):
        self._medidor, self._nome, self.ignorar = medidor, nome, {i.lower() for i in ignorar}
        self._falhou = False
        self._seguidas, self._atual = 0, ""

    def _pesado(self):
        candidatos = sorted(((mb, uso, pid) for pid, (mb, uso) in self._medidor.ler().items()
                             if mb >= self.MUITA_MEMORIA or (mb >= self.ALGUMA_MEMORIA and uso >= self.MUITO_USO)),
                            reverse=True)
        for _, _, pid in candidatos:
            nome = self._nome(pid) or "um programa"
            if nome.lower() not in FORA | self.ignorar and pid != os.getpid():
                return nome
        return ""

    def ocupadaPor(self):
        if self._falhou:
            return ""
        try:
            if self._medidor is None:
                self._medidor = Medidor()
            agora = self._pesado()
        except Exception:                  # sem os contadores, o agente funciona como antes
            self._falhou = True
            return ""
        if bool(agora) == bool(self._atual):
            self._seguidas = 0
            self._atual = agora
        else:
            self._seguidas += 1
            if self._seguidas >= (self.PARA_OCUPAR if agora else self.PARA_LIVRAR):
                self._seguidas, self._atual = 0, agora
        return self._atual
