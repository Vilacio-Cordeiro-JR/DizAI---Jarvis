# SENSORES DO PC — o que o monitor (ilha/overlay_monitor.py) mostra e o que o agente responde (skills/monitor_pc).
#
# De onde vem cada número, sem instalar nada:
#   - Windows (contadores de desempenho, os mesmos do Gerenciador de Tarefas): uso do processador, de cada thread, clock,
#     memória, disco e rede;
#   - placa NVIDIA (nvml.dll, que vem com o driver de vídeo): uso, temperatura, VRAM, clocks, consumo e cooler;
#   - SSD (a consulta de temperatura do próprio Windows, sem administrador): temperatura do disco do sistema.
# O que o Windows não entrega sem um driver (temperatura e voltagem do processador, coolers da placa-mãe, hotspot da placa
# de vídeo, temperatura da RAM) vem do LibreHardwareMonitor, se ele estiver aberto com o "Remote Web Server" ligado (em
# 127.0.0.1 ou num IP da rede de casa; o endereço muda no painel). Sem ele, esses itens ficam vazios. O FPS vem do PresentMon
# (model/pc/fps.py), rodado pelo monitor na tela. Nada daqui sai deste PC.

import ctypes
import ipaddress
import json
import os
import re
import shutil
import struct
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

LHM_PADRAO = "http://127.0.0.1:8085/data.json"


def enderecoLhm(texto):
    """O endereço do LibreHardwareMonitor que a pessoa escreveu ("192.168.0.10:8085", "http://127.0.0.1:8085/") → a URL do
    data.json. None se não for deste PC nem da rede de casa (10.x, 172.16-31.x, 192.168.x): a busca nunca vai para a internet."""
    texto = str(texto or "").strip()
    if not texto:
        return None
    if "://" not in texto:
        texto = "http://" + texto
    try:
        u = urllib.parse.urlsplit(texto)
        porta = u.port
    except ValueError:
        return None
    host = (u.hostname or "").lower()
    if u.scheme != "http" or not host or u.username or u.password:
        return None
    if host != "localhost":
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            return None
        if not (ip.is_loopback or (ip.version == 4 and ip.is_private and not ip.is_link_local)):
            return None
    caminho = u.path.rstrip("/")
    if not caminho.lower().endswith("data.json"):
        caminho += "/data.json"
    return urllib.parse.urlunsplit(("http", host + (f":{porta}" if porta else ""), caminho, "", ""))


def testarLhm(url, buscar=None):
    """(conseguiu, frase para a pessoa). Lê o data.json uma vez e conta os sensores que o monitor entende."""
    try:
        if buscar is None:
            abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with abridor.open(url, timeout=3) as r:
                dados = json.loads(r.read().decode("utf-8", "replace"))
        else:
            dados = buscar(url)
        achados = {k: v for k, v in lerLhm(dados).items() if v not in (None, [], {})}
    except Exception as erro:
        return False, f"Não achei o LibreHardwareMonitor em {url} ({type(erro).__name__}). Ele está aberto, com o Remote Web Server ligado?"
    if not achados:
        return False, f"Achei um servidor em {url}, mas sem sensores que eu entenda."
    return True, f"LibreHardwareMonitor conectado: {len(achados)} leituras."

# id, grupo (a linha do monitor), nome no painel, unidade, fonte, se aparece de início, marca curta no monitor
CATALOGO = [
    ("cpu_uso", "CPU", "Uso total (multi thread)", "%", "windows", True, ""),
    ("cpu_thread", "CPU", "Thread mais usada (single thread)", "%", "windows", True, "1T"),
    ("cpu_clock", "CPU", "Clock efetivo", "MHz", "windows", False, ""),
    ("cpu_temp", "CPU", "Temperatura", "°C", "lhm", True, ""),
    ("cpu_hotspot", "CPU", "Hotspot (núcleo mais quente)", "°C", "lhm", False, "hot"),
    ("cpu_nucleos", "CPU", "Temperatura de cada núcleo", "°C", "lhm", False, ""),
    ("cpu_volt", "CPU", "Voltagem (Vcore)", "V", "lhm", False, ""),
    ("cpu_power", "CPU", "Consumo do processador", "W", "lhm", False, ""),
    ("ram_usada", "RAM", "Em uso (GB)", "GB", "windows", True, ""),
    ("ram_uso", "RAM", "Uso (%)", "%", "windows", True, ""),
    ("ram_temp", "RAM", "Temperatura", "°C", "lhm", False, ""),
    ("gpu_uso", "GPU", "Uso", "%", "nvidia", True, ""),
    ("gpu_temp", "GPU", "Temperatura", "°C", "nvidia", True, ""),
    ("gpu_hotspot", "GPU", "Hotspot", "°C", "lhm", False, "hot"),
    ("gpu_clock", "GPU", "Clock do núcleo", "MHz", "nvidia", False, ""),
    ("gpu_power", "GPU", "Consumo da placa", "W", "nvidia", True, ""),
    ("gpu_fan", "GPU", "Cooler da placa", "%", "nvidia", False, "fan"),
    ("vram_uso", "VRAM", "Em uso", "MB", "nvidia", True, ""),
    ("vram_temp", "VRAM", "Temperatura da memória", "°C", "lhm", False, ""),
    ("vram_clock", "VRAM", "Clock da memória", "MHz", "nvidia", False, ""),
    ("ssd_temp", "SSD", "Temperatura", "°C", "windows", True, ""),
    ("ssd_uso", "SSD", "Tempo ativo", "%", "windows", True, "ativo"),
    ("ssd_leitura", "SSD", "Leitura", "MB/s", "windows", False, "L"),
    ("ssd_escrita", "SSD", "Escrita", "MB/s", "windows", False, "E"),
    ("ssd_espaco", "SSD", "Espaço usado no C:", "%", "windows", False, "C:"),
    ("fans", "FAN", "Coolers da placa-mãe", "RPM", "lhm", False, ""),
    ("rede_baixa", "REDE", "Download", "MB/s", "windows", False, "↓"),
    ("rede_sobe", "REDE", "Upload", "MB/s", "windows", False, "↑"),
    ("consumo", "W", "Consumo do PC (CPU + placa)", "W", "lhm", False, ""),
    ("fps", "FPS", "FPS do jogo em primeiro plano", "FPS", "presentmon", False, ""),
    ("frametime", "FPS", "Tempo de quadro (frametime)", "ms", "presentmon", False, ""),
    ("fps_grafico", "FPS", "Gráfico do frametime", "ms", "presentmon", False, ""),
    ("hora", "HORA", "Hora", "", "windows", False, ""),
]
ITENS = {i[0]: {"id": i[0], "grupo": i[1], "nome": i[2], "unidade": i[3], "fonte": i[4], "padrao": i[5], "marca": i[6]}
         for i in CATALOGO}
PADRAO = [i[0] for i in CATALOGO if i[5]]
GRUPOS = list(dict.fromkeys(i[1] for i in CATALOGO))
NOME_GRUPO = {"CPU": "Processador", "RAM": "Memória RAM", "GPU": "Placa de vídeo", "VRAM": "Memória de vídeo", "SSD": "SSD (disco do sistema)",
              "FAN": "Coolers", "REDE": "Rede", "W": "Energia", "FPS": "Jogo (FPS)", "HORA": "Outros"}
NOME_FONTE = {"windows": "Windows", "nvidia": "Placa NVIDIA", "lhm": "LibreHardwareMonitor", "presentmon": "PresentMon"}


# ---------- formatação ----------
def _num(valor, casas=0):
    return f"{valor:.{casas}f}".replace(".", ",")


def formatar(id, valor, comUnidade=True):
    """O valor de um item como aparece no monitor e na resposta: "61 °C", "1,24 V". Vazio se não há leitura."""
    if valor is None or valor == []:
        return ""
    item = ITENS[id]
    u = f" {item['unidade']}" if comUnidade and item["unidade"] else ""
    if id == "hora":
        return str(valor)
    if id == "cpu_nucleos":
        return " ".join(_num(v) for v in valor) + u
    if id == "fans":
        return " ".join(_num(rpm) for _, rpm in valor) + u
    if id == "fps_grafico":
        return _num(valor[-1], 1) + u if isinstance(valor, list) and valor else ""
    if item["unidade"] == "V":
        return _num(valor, 3 if valor < 2 else 2) + u
    if item["unidade"] in ("GB", "MB/s", "ms"):
        return _num(valor, 1) + u
    return _num(valor) + u


def descrever(leitura, ids=None):
    """Texto para o modelo: uma linha por item, com o nome completo. Diz o que não deu para ler."""
    ids = [i for i in (ids or ITENS) if i in ITENS and i not in ("hora", "fps_grafico")]
    linhas, faltam = [], []
    for grupo in GRUPOS:
        for id in (i for i in ids if ITENS[i]["grupo"] == grupo):
            valor = leitura.get(id)
            nome = f"{NOME_GRUPO[grupo]}, {ITENS[id]['nome'].lower()}"
            if valor is None or valor == []:
                faltam.append((nome, ITENS[id]["fonte"]))
                continue
            texto = formatar(id, valor)
            if id == "cpu_nucleos":
                texto = ", ".join(f"núcleo {n} {_num(v)} °C" for n, v in enumerate(valor, 1))
            elif id == "fans":
                texto = ", ".join(f"{nome_} {_num(rpm)} RPM" for nome_, rpm in valor)
            elif id == "ram_usada" and leitura.get("ram_total"):
                texto += f" de {_num(leitura['ram_total'], 1)} GB"
            elif id == "vram_uso" and leitura.get("vram_total"):
                texto += f" de {_num(leitura['vram_total'])} MB"
            elif id == "gpu_power" and leitura.get("gpu_limite"):
                texto += f" (limite {_num(leitura['gpu_limite'])} W)"
            elif id == "fps" and leitura.get("fps_app"):
                texto += f" ({leitura['fps_app']})"
            elif id == "consumo":
                texto += " (medido na fonte)" if leitura.get("consumo_medido") else " (só processador + placa de vídeo, estimado)"
            linhas.append(f"{nome}: {texto}")
    if leitura.get("gpu_nome") and any(ITENS[i]["grupo"] in ("GPU", "VRAM") for i in ids):
        linhas.insert(0, f"Placa de vídeo: {leitura['gpu_nome']}")
    if faltam:
        semLhm = [n for n, f in faltam if f == "lhm"]
        semFps = [n for n, f in faltam if f == "presentmon"]
        outros = [n for n, f in faltam if f not in ("lhm", "presentmon")]
        if semLhm:
            linhas.append("Sem leitura (precisa do LibreHardwareMonitor aberto, com o Remote Web Server ligado): " + "; ".join(semLhm))
        if semFps:
            linhas.append("Sem leitura de FPS: só aparece com o monitor na tela ligado, o item FPS marcado e um jogo na janela da "
                          "frente" + (f" (agora: {leitura['fps_estado']})" if leitura.get("fps_estado") not in (None, "", "ok") else "")
                          + ": " + "; ".join(semFps))
        if outros:
            linhas.append("Sem leitura agora: " + "; ".join(outros))
    return "\n".join(linhas) or "Não consegui ler nenhum sensor."


# ---------- LibreHardwareMonitor (data.json do Remote Web Server) ----------
_NUMERO = re.compile(r"-?\d+(?:[.,]\d+)?")


def _valor(texto):
    if isinstance(texto, (int, float)):
        return float(texto)
    m = _NUMERO.search(str(texto or ""))
    return float(m.group().replace(",", ".")) if m else None


def _folhas(no, caminho=()):
    """Cada sensor do data.json: (caminho de nomes, SensorId, Type, valor)."""
    texto = str(no.get("Text") or "")
    if no.get("SensorId") and no.get("Type"):
        v = _valor(no.get("Value"))
        if v is not None:
            yield caminho, str(no["SensorId"]).lower(), str(no["Type"]).lower(), texto, v
    for filho in no.get("Children") or ():
        yield from _folhas(filho, caminho + (texto,))


def lerLhm(dados):
    """data.json -> o que só o LibreHardwareMonitor sabe, nos ids do CATALOGO."""
    cpu_t, cpu_v, cpu_p, gpu_t, ram_t, ssd_t, fans, psu, nucleos = {}, {}, {}, {}, [], [], [], [], []
    placa_v = {}
    for caminho, sid, tipo, nome, v in _folhas(dados):
        hw = sid.split("/")[1] if sid.count("/") >= 2 else ""
        n = nome.lower()
        if hw in ("amdcpu", "intelcpu", "cpu"):
            if tipo == "temperature" and "distance" not in n and "average" not in n and v > 0:
                cpu_t[n] = v
                if re.match(r"(core #\d+$|p-core #\d+$|e-core #\d+$|ccd\s?\d+)", n):
                    nucleos.append(v)
            elif tipo == "voltage":
                cpu_v[n] = v
            elif tipo == "power":
                cpu_p[n] = v
        elif hw.startswith("gpu") and tipo == "temperature":
            gpu_t[n] = v
        elif hw in ("lpc", "motherboard", "mainboard") or "superio" in hw:
            if tipo == "fan" and v > 0:
                fans.append((nome, v))
            elif tipo == "voltage":
                placa_v[n] = v
        elif (hw in ("memory", "ram", "dimm") or "dimm" in sid) and tipo == "temperature":
            ram_t.append(v)
        elif hw in ("nvme", "hdd", "ssd", "storage") and tipo == "temperature":
            ssd_t.append(v)
        elif hw == "psu" and tipo == "power" and ("total" in n or "input" in n):
            psu.append(v)

    def primeiro(d, *nomes):
        for alvo in nomes:
            for k, v in d.items():
                if k == alvo or k.startswith(alvo):
                    return v
        return None

    r = {}
    r["cpu_temp"] = primeiro(cpu_t, "core (tctl/tdie)", "cpu package", "package", "core (tctl)", "tdie", "core max") \
        or (max(cpu_t.values()) if cpu_t else None)
    r["cpu_hotspot"] = max(cpu_t.values()) if cpu_t else None
    r["cpu_nucleos"] = nucleos
    r["cpu_volt"] = primeiro(cpu_v, "core (svi3 tfn)", "core (svi2 tfn)", "cpu core", "core") or primeiro(placa_v, "vcore", "cpu core", "cpu vcore")
    r["cpu_power"] = primeiro(cpu_p, "package", "cpu package")
    r["gpu_temp_lhm"] = primeiro(gpu_t, "gpu core")
    r["gpu_hotspot"] = primeiro(gpu_t, "gpu hot spot", "gpu hotspot", "hot spot")
    r["vram_temp"] = primeiro(gpu_t, "gpu memory junction", "gpu memory")
    r["ram_temp"] = max(ram_t) if ram_t else None
    r["ssd_temp_lhm"] = ssd_t[0] if ssd_t else None
    r["fans"] = fans
    r["psu"] = sum(psu) if psu else None
    return r


# ---------- Windows ----------
if sys.platform == "win32":
    from ctypes import wintypes

    class _Valor(ctypes.Structure):
        _fields_ = [("estado", wintypes.DWORD), ("valor", ctypes.c_double)]

    class _ItemPdh(ctypes.Structure):
        _fields_ = [("nome", wintypes.LPWSTR), ("v", _Valor)]

    class _Memoria(ctypes.Structure):
        _fields_ = [("tamanho", wintypes.DWORD), ("carga", wintypes.DWORD), ("total", ctypes.c_ulonglong),
                    ("livre", ctypes.c_ulonglong), ("_a", ctypes.c_ulonglong), ("_b", ctypes.c_ulonglong),
                    ("_c", ctypes.c_ulonglong), ("_d", ctypes.c_ulonglong), ("_e", ctypes.c_ulonglong)]


class Contadores:
    """Os contadores de desempenho do Windows (PDH). ler() -> {nome: valor ou {instância: valor}}."""
    DOUBLE, SEM_LIMITE, MAIS_DADOS = 0x00000200, 0x00008000, 0x800007D2
    LISTA = {
        "cpu": r"\Processor Information(_Total)\% Processor Utility",
        "cpu_antigo": r"\Processor Information(_Total)\% Processor Time",
        "threads": r"\Processor Information(*)\% Processor Utility",
        "threads_antigo": r"\Processor Information(*)\% Processor Time",
        "desempenho": r"\Processor Information(_Total)\% Processor Performance",
        "frequencia": r"\Processor Information(_Total)\Processor Frequency",
        "disco_ocioso": r"\PhysicalDisk(*)\% Idle Time",
        "disco_le": r"\PhysicalDisk(*)\Disk Read Bytes/sec",
        "disco_escreve": r"\PhysicalDisk(*)\Disk Write Bytes/sec",
        "rede_recebe": r"\Network Interface(*)\Bytes Received/sec",
        "rede_envia": r"\Network Interface(*)\Bytes Sent/sec",
    }

    def __init__(self):
        self._pdh = ctypes.WinDLL("pdh")
        self._pdh.PdhGetFormattedCounterArrayW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                                           ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        self._consulta = wintypes.HANDLE()
        if self._pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._consulta)):
            raise OSError("o Windows não abriu os contadores de desempenho")
        self._contadores = {}
        for nome, caminho in self.LISTA.items():
            c = wintypes.HANDLE()
            if not self._pdh.PdhAddEnglishCounterW(self._consulta, caminho, 0, ctypes.byref(c)):
                self._contadores[nome] = c
        self._pdh.PdhCollectQueryData(self._consulta)

    def _um(self, c):
        v = _Valor()
        if self._pdh.PdhGetFormattedCounterValue(c, self.DOUBLE | self.SEM_LIMITE, None, ctypes.byref(v)) or v.estado not in (0, 1):
            return None
        return v.valor

    def _varios(self, c):
        tamanho, quantos = wintypes.DWORD(0), wintypes.DWORD(0)
        ler = self._pdh.PdhGetFormattedCounterArrayW
        if ler(c, self.DOUBLE | self.SEM_LIMITE, ctypes.byref(tamanho), ctypes.byref(quantos), None) & 0xFFFFFFFF != self.MAIS_DADOS:
            return {}
        memoria = ctypes.create_string_buffer(tamanho.value)
        if ler(c, self.DOUBLE | self.SEM_LIMITE, ctypes.byref(tamanho), ctypes.byref(quantos), memoria):
            return {}
        return {i.nome: i.v.valor for i in ctypes.cast(memoria, ctypes.POINTER(_ItemPdh))[:quantos.value] if i.v.estado in (0, 1)}

    def ler(self):
        self._pdh.PdhCollectQueryData(self._consulta)
        return {nome: (self._varios(c) if "(*)" in self.LISTA[nome] else self._um(c)) for nome, c in self._contadores.items()}


class Nvidia:
    """A placa NVIDIA pelo nvml.dll do driver de vídeo. ler() -> dict, ou levanta OSError sem placa/driver."""

    class _Uso(ctypes.Structure):
        _fields_ = [("gpu", ctypes.c_uint), ("memoria", ctypes.c_uint)]

    class _Vram(ctypes.Structure):
        _fields_ = [("total", ctypes.c_ulonglong), ("livre", ctypes.c_ulonglong), ("usada", ctypes.c_ulonglong)]

    def __init__(self, biblioteca=None):
        if biblioteca is None:
            nomes = ["nvml.dll", os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "NVIDIA Corporation", "NVSMI", "nvml.dll")] \
                if sys.platform == "win32" else ["libnvidia-ml.so.1"]
            for nome in nomes:
                try:
                    biblioteca = ctypes.CDLL(nome)
                    break
                except OSError:
                    continue
            else:
                raise OSError("sem o nvml do driver NVIDIA")
        self._n = biblioteca
        if self._n.nvmlInit_v2():
            raise OSError("o driver NVIDIA não respondeu")
        self._h = ctypes.c_void_p()
        if self._n.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(self._h)):
            raise OSError("nenhuma placa NVIDIA")
        nome = ctypes.create_string_buffer(96)
        self.nome = nome.value.decode("utf-8", "replace") if not self._n.nvmlDeviceGetName(self._h, nome, 96) else "NVIDIA"

    def _uint(self, funcao, *antes):
        v = ctypes.c_uint()
        return None if getattr(self._n, funcao)(self._h, *antes, ctypes.byref(v)) else v.value

    def ler(self):
        r = {"gpu_nome": self.nome}
        uso, vram = self._Uso(), self._Vram()
        if not self._n.nvmlDeviceGetUtilizationRates(self._h, ctypes.byref(uso)):
            r["gpu_uso"] = float(uso.gpu)
        if not self._n.nvmlDeviceGetMemoryInfo(self._h, ctypes.byref(vram)):
            r["vram_uso"], r["vram_total"] = vram.usada / 2 ** 20, vram.total / 2 ** 20
        t = self._uint("nvmlDeviceGetTemperature", 0)
        r["gpu_temp"] = None if t is None else float(t)
        mw, limite = self._uint("nvmlDeviceGetPowerUsage"), self._uint("nvmlDeviceGetEnforcedPowerLimit")
        r["gpu_power"] = None if mw is None else mw / 1000
        r["gpu_limite"] = None if limite is None else limite / 1000
        fan = self._uint("nvmlDeviceGetFanSpeed")
        r["gpu_fan"] = None if fan is None else float(fan)
        clock, memoria = self._uint("nvmlDeviceGetClockInfo", 0), self._uint("nvmlDeviceGetClockInfo", 2)
        r["gpu_clock"] = None if clock is None else float(clock)
        r["vram_clock"] = None if memoria is None else float(memoria)
        if not any(v is not None for k, v in r.items() if k != "gpu_nome"):       # o driver reiniciou ou foi trocado: só abrindo de novo
            self._n.nvmlShutdown()
            raise OSError("a placa NVIDIA parou de responder")
        return r


def temperaturaDoDisco(numero):
    """°C do PhysicalDrive<numero>, pela consulta do Windows (sem administrador), e o nome do disco. (None, "") se não der."""
    if sys.platform != "win32":
        return None, ""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                  ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    # acesso 0: só perguntar sobre o disco, sem ler nada dele (não pede administrador)
    h = k.CreateFileW(rf"\\.\PhysicalDrive{int(numero)}", 0, 3, None, 3, 0, None)
    if h in (None, wintypes.HANDLE(-1).value):
        return None, ""
    try:
        def perguntar(propriedade):
            pedido, saida, n = struct.pack("<II4x", propriedade, 0), ctypes.create_string_buffer(1024), wintypes.DWORD()
            ok = k.DeviceIoControl(h, 0x2D1400, pedido, len(pedido), saida, 1024, ctypes.byref(n), None)
            return saida.raw[:n.value] if ok else b""
        nome, d = "", perguntar(0)
        if len(d) >= 20:
            inicio = struct.unpack_from("<I", d, 16)[0]
            if 0 < inicio < len(d):
                nome = d[inicio:].split(b"\0")[0].decode("ascii", "replace").strip()
        for propriedade in (52, 51):           # StorageDeviceTemperatureProperty, StorageAdapterTemperatureProperty
            d = perguntar(propriedade)
            if len(d) >= 24 + 16 and struct.unpack_from("<H", d, 12)[0]:      # InfoCount; as leituras começam no byte 24
                t = struct.unpack_from("<h", d, 24 + 2)[0]
                if -40 < t < 150:
                    return float(t), nome
        return None, nome
    finally:
        k.CloseHandle(h)


def memoria():
    """(GB em uso, GB no total, % em uso)."""
    if sys.platform != "win32":
        return None, None, None
    m = _Memoria(tamanho=ctypes.sizeof(_Memoria))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return None, None, None
    return (m.total - m.livre) / 2 ** 30, m.total / 2 ** 30, float(m.carga)


# ---------- o leitor ----------
class Leitor:
    """ler() -> {id: valor} com tudo o que der para ler agora (os que não derem ficam None).
    Cada fonte é aberta uma vez; se falhar, tenta de novo de tempos em tempos, sem travar quem lê."""
    NOVA_TENTATIVA = 30         # s até tentar de novo uma fonte que falhou
    DISCO_A_CADA = 5            # s entre leituras da temperatura do disco

    def __init__(self, lhm=LHM_PADRAO, contadores=None, nvidia=None, disco=temperaturaDoDisco, buscar=None, mem=memoria):
        self.lhm = lhm
        self._fontes = {"windows": contadores, "nvidia": nvidia}
        self._falhou = {}
        self._disco, self._mem = disco, mem
        self._buscar = buscar or self._baixar
        self._discoQuando, self._discoValor, self.discoNome = 0, None, ""
        self._lhmQuando, self.lhmOk, self.lhmErro = 0, False, ""
        self._primeira = True
        self._abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))    # este PC e a rede de casa: nunca por proxy

    def _fonte(self, nome):
        if self._fontes.get(nome) is not None:
            return self._fontes[nome]
        if time.monotonic() < self._falhou.get(nome, -1e9) + self.NOVA_TENTATIVA:
            return None
        try:
            if nome == "windows":
                if sys.platform != "win32":
                    raise OSError("só no Windows")
                self._fontes[nome] = Contadores()
            else:
                self._fontes[nome] = Nvidia()
        except Exception:
            self._falhou[nome] = time.monotonic()
            return None
        return self._fontes[nome]

    def _baixar(self, url):
        with self._abridor.open(url, timeout=0.6) as r:
            return json.loads(r.read().decode("utf-8", "replace"))

    def _lerLhm(self):
        if not self.lhm or (not self.lhmOk and time.monotonic() < self._lhmQuando + 15):
            return {}
        self._lhmQuando = time.monotonic()
        try:
            r = lerLhm(self._buscar(self.lhm))
            self.lhmOk, self.lhmErro = True, ""
            return r
        except Exception as erro:
            self.lhmOk, self.lhmErro = False, type(erro).__name__
            return {}

    def fontes(self):
        """Para o painel: o que está funcionando."""
        win, nv = self._fonte("windows"), self._fonte("nvidia")
        return [
            {"id": "windows", "nome": "Windows (uso, memória, disco, rede)", "ok": win is not None, "detalhe": "" if win else "contadores indisponíveis"},
            {"id": "nvidia", "nome": "Placa NVIDIA (nvml do driver)", "ok": nv is not None, "detalhe": getattr(nv, "nome", "") or "driver NVIDIA não encontrado"},
            {"id": "disco", "nome": "Temperatura do SSD (Windows)", "ok": self._discoValor is not None,
             "detalhe": self.discoNome or ("" if self._discoValor is not None else "o disco não informou")},
            {"id": "lhm", "nome": "LibreHardwareMonitor (temperaturas e voltagem do processador, coolers, hotspot)", "ok": self.lhmOk,
             "detalhe": "conectado" if self.lhmOk else f"não encontrado em {self.lhm}"},
        ]

    def ler(self):
        r = {id: None for id in ITENS}
        win = self._fonte("windows")
        if win is not None:
            try:
                c = win.ler()
                if self._primeira:             # o uso precisa de duas leituras com um tempo entre elas
                    self._primeira = False
                    time.sleep(0.25)
                    c = win.ler()
                r.update(self._doWindows(c))
            except Exception:                  # os outros sensores continuam
                self._fontes["windows"], self._falhou["windows"], self._primeira = None, time.monotonic(), True
        usada, total, carga = self._mem()
        r["ram_usada"], r["ram_total"], r["ram_uso"] = usada, total, carga
        try:
            uso = shutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\" if sys.platform == "win32" else "/")
            r["ssd_espaco"] = 100 * uso.used / uso.total
        except OSError:
            pass
        nv = self._fonte("nvidia")
        if nv is not None:
            try:
                r.update(nv.ler())
            except Exception:
                self._fontes["nvidia"], self._falhou["nvidia"] = None, time.monotonic()
        if time.monotonic() >= self._discoQuando + self.DISCO_A_CADA:
            self._discoQuando = time.monotonic()
            try:
                self._discoValor, self.discoNome = self._disco(self._discoDoSistema)
            except Exception:
                self._discoValor = None
        r["ssd_temp"] = self._discoValor
        lhm = self._lerLhm()
        for chave, valor in lhm.items():
            if chave in r and valor not in (None, []):
                r[chave] = valor
        if r["gpu_temp"] is None:
            r["gpu_temp"] = lhm.get("gpu_temp_lhm")
        if r["ssd_temp"] is None:
            r["ssd_temp"] = lhm.get("ssd_temp_lhm")
        if lhm.get("psu"):
            r["consumo"], r["consumo_medido"] = lhm["psu"], True
        elif r["cpu_power"] is not None and r["gpu_power"] is not None:
            r["consumo"] = r["cpu_power"] + r["gpu_power"]
        r["hora"] = datetime.now().strftime("%H:%M")
        return r

    _discoDoSistema = 0

    def _doWindows(self, c):
        r = {}
        total = c.get("cpu") if c.get("cpu") is not None else c.get("cpu_antigo")
        r["cpu_uso"] = None if total is None else min(100.0, total)
        threads = {k: v for k, v in (c.get("threads") or c.get("threads_antigo") or {}).items() if re.match(r"^\d+,\d+$", k)}
        r["cpu_thread"] = min(100.0, max(threads.values())) if threads else None
        if c.get("frequencia") and c.get("desempenho") is not None:
            r["cpu_clock"] = c["frequencia"] * c["desempenho"] / 100
        ocioso = c.get("disco_ocioso") or {}
        sistema = next((k for k in ocioso if re.search(r"\bC:", k)), None)
        if sistema:
            self._discoDoSistema = int(sistema.split()[0]) if sistema.split()[0].isdigit() else 0
            r["ssd_uso"] = max(0.0, min(100.0, 100 - ocioso[sistema]))
            r["ssd_leitura"] = (c.get("disco_le") or {}).get(sistema, 0) / 1e6
            r["ssd_escrita"] = (c.get("disco_escreve") or {}).get(sistema, 0) / 1e6
        if c.get("rede_recebe") is not None:
            r["rede_baixa"] = sum((c.get("rede_recebe") or {}).values()) / 1e6
            r["rede_sobe"] = sum((c.get("rede_envia") or {}).values()) / 1e6
        return r
