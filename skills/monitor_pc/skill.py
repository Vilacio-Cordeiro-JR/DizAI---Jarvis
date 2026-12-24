# SKILL — monitor_pc: o uso e as temperaturas do PC (processador, RAM, placa de vídeo, SSD, coolers), o FPS e o monitor na tela.
# Local Only: os números deste PC só vão para o modelo deste PC. Numa conversa que vai para a nuvem, as ferramentas nem são
# oferecidas (contexto_agente.SO_LOCAL), e se chegarem a ser chamadas recusam. Quem fala pelo servidor também não usa.

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
import contexto_agente  # noqa: E402
from model.pc import sensores  # noqa: E402
from model.ia.skills import parametros as _p  # noqa: E402

INSTRUCOES = """Monitor do PC (como o MSI Afterburner): "quanto está a temperatura do processador?", "uso da placa de vídeo",
"quanta RAM estou usando", "o PC está esquentando?", "quantos FPS está dando?" é lerSensores, com os itens que a pessoa perguntou (ou vazio para um
resumo). Responda só o que ela perguntou, em uma ou duas frases, com os números como vieram. Se um item vier sem leitura,
diga que aquele sensor não está disponível. "Liga/mostra o monitor", "tira o monitor da tela" é ligarMonitor.
"Mostra a temperatura da placa no monitor", "tira a RAM do monitor" é mudarMonitor."""

QUANDO = (r"monitor|afterburn|overlay|temperatura|temp\b|graus|esquent|quente|cpu|processador|gpu|placa de video|vram|"
          r"memoria ram|\bram\b|uso do pc|desempenho|voltagem|tensao|vcore|cooler|ventoinha|\bfan|rpm|ssd|\bdisco|nvme|"
          r"consumo|watts|potencia|\bfonte|clock|hotspot|thread|nucleo|sensor|\bfps\b|quadros por segundo|frametime|frame time")

_GRUPOS = {"processador": "CPU", "cpu": "CPU", "ram": "RAM", "memoria": "RAM", "placa": "GPU", "gpu": "GPU", "video": "GPU",
           "vram": "VRAM", "ssd": "SSD", "disco": "SSD", "cooler": "FAN", "coolers": "FAN", "fan": "FAN", "rede": "REDE",
           "internet": "REDE", "energia": "W", "consumo": "W", "fonte": "W", "fps": "FPS", "jogo": "FPS", "quadros": "FPS"}
_IDS = sorted(sensores.ITENS)


def _bloqueio():
    if contexto_agente.nuvem.get():
        return "Não fiz: os dados do PC são Local Only e esta conversa está num modelo da nuvem. Diga que só responde isso pelo modelo deste PC."
    if not contexto_agente.local.get():
        return "Não fiz: só quem está neste PC pode ver o monitor."
    if getattr(contexto_agente, "monitor", None) is None:
        return "Não fiz: o monitor do PC só funciona com o agente aberto pelo painel."
    return ""


def _escolher(itens):
    ids = []
    for pedido in itens or []:
        p = str(pedido).strip().lower()
        if p in sensores.ITENS:
            ids.append(p)
        elif p in _GRUPOS:
            ids += [i for i, d in sensores.ITENS.items() if d["grupo"] == _GRUPOS[p]]
        elif p.upper() in sensores.GRUPOS:
            ids += [i for i, d in sensores.ITENS.items() if d["grupo"] == p.upper()]
    return list(dict.fromkeys(ids))


def lerSensores(itens=None):
    bloqueio = _bloqueio()
    if bloqueio:
        return bloqueio
    ids = _escolher(itens) or [i for i in sensores.ITENS if sensores.ITENS[i]["padrao"] or i in ("cpu_hotspot", "gpu_hotspot")]
    try:
        leitura = contexto_agente.monitor.ler()
    except Exception as erro:
        return f"Erro: não consegui ler os sensores ({type(erro).__name__})."
    return sensores.descrever(leitura, ids)


def ligarMonitor(ligar=True):
    bloqueio = _bloqueio()
    if bloqueio:
        return bloqueio
    monitor = contexto_agente.monitor
    motivo = monitor.ligar(bool(ligar))
    if motivo:
        return f"Não abri o monitor: {motivo}."
    if not ligar:
        return "Monitor desligado."
    nomes = ", ".join(sensores.ITENS[i]["nome"].lower() for i in monitor.c["itens"][:8]) or "nada (escolha os itens no painel)"
    return f"Monitor ligado no canto da tela, mostrando: {nomes}."


def mudarMonitor(mostrar=None, esconder=None):
    bloqueio = _bloqueio()
    if bloqueio:
        return bloqueio
    mais, menos = _escolher(mostrar), _escolher(esconder)
    if not mais and not menos:
        return "Erro: diga o que mostrar ou esconder. Itens: " + ", ".join(_IDS) + "."
    contexto_agente.monitor.mudarItens(mais, menos)
    feito = []
    if mais:
        feito.append("agora mostra " + ", ".join(sensores.ITENS[i]["nome"].lower() for i in mais))
    if menos:
        feito.append("não mostra mais " + ", ".join(sensores.ITENS[i]["nome"].lower() for i in menos))
    return "Monitor: " + "; ".join(feito) + "." + ("" if contexto_agente.monitor.c["ativo"] else " (Ele está desligado: use ligarMonitor para ver.)")


_ITENS = {"type": "array", "items": {"type": "string"},
          "description": "Ids (" + ", ".join(_IDS) + ") ou grupos (processador, ram, placa, vram, ssd, coolers, rede, consumo, fps)."}
FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "lerSensores", "description": "Lê agora o uso, as temperaturas, a voltagem, os coolers e o consumo do PC.",
        "parameters": _p({"itens": _ITENS}, [])}},
    {"type": "function", "function": {
        "name": "ligarMonitor", "description": "Liga ou desliga o monitor (os textos no canto da tela, como o Afterburner).",
        "parameters": _p({"ligar": {"type": "boolean"}}, ["ligar"])}},
    {"type": "function", "function": {
        "name": "mudarMonitor", "description": "Escolhe o que aparece no monitor da tela.",
        "parameters": _p({"mostrar": _ITENS, "esconder": _ITENS}, [])}},
]
