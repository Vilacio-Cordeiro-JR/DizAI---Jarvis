# SKILL — cronometro: liga, dispara, registra tempos, para e zera um cronômetro no relógio do canto da tela.
# Quem conta é o controller/relogio.py; quem desenha, em cada estilo, é o ilha/overlay_relogio.py.

import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
import contexto_agente  # noqa: E402
from model.ia.skills import parametros as _p  # noqa: E402

QUANDO = r"cronometr|cronograf|marca (?:o|um) tempo|quanto (?:tempo )?(?:deu|passou)|dispar|registr|zera|retoma|pausa"
ACOES = ["ligar", "iniciar", "registrar", "parar", "zerar", "reiniciar", "ver", "fechar"]


def _falado(segundos):
    """72.4 -> "1 minuto e 12 segundos"; abaixo de um minuto, com os décimos."""
    if segundos < 60:
        return f"{int(round(segundos * 10, 3)) / 10:.1f}".replace(".", ",").removesuffix(",0") + " segundos"
    s = int(segundos)
    partes = [f"{n} {nome}{'s' if n > 1 else ''}" for n, nome in ((s // 3600, "hora"), (s // 60 % 60, "minuto"), (s % 60, "segundo")) if n]
    return " e ".join([", ".join(partes[:-1]), partes[-1]] if len(partes) > 1 else partes)


def _quando():
    """Quando a pessoa começou a falar, se o pedido veio por voz: a transcrição leva um ou dois segundos."""
    falou = getattr(contexto_agente, "falouEm", None)
    recente = falou is not None and 0 <= time.monotonic() - falou < 15
    return falou if recente and contexto_agente.pedido.get().startswith("(voz)") else None


def cronometro(acao):
    if not contexto_agente.local.get():
        return "Não fiz: só quem está neste PC pode usar o cronômetro."
    relogio = getattr(contexto_agente, "relogio", None)
    if relogio is None:
        return "Não fiz: o cronômetro só funciona com o agente aberto pelo painel."
    if acao not in ACOES:
        return "Erro: a ação tem de ser " + ", ".join(ACOES) + "."
    antes, tempo = relogio.cronometro(acao, _quando())
    if acao in ("ligar", "iniciar", "reiniciar"):
        if antes == "rodando" and acao != "reiniciar":
            return f"O cronômetro já está rodando: {_falado(tempo)}."
        motivo = "" if relogio.ativo() else relogio.ligar(True)       # o cronômetro aparece no relógio: se está desligado, liga
        if motivo:
            return f"O cronômetro {'está ligado' if acao == 'ligar' else 'está contando'}, mas o relógio não abriu: {motivo}."
        return "Cronômetro no zero." if acao == "ligar" else "Cronômetro rodando."
    if antes is None:
        return "O cronômetro está desligado."
    if acao == "registrar":
        return f"Tempo {len(relogio.voltas)}: {_falado(tempo)}." if antes == "rodando" else "Não registrei: o cronômetro está parado."
    if acao == "parar":
        return f"Parou em {_falado(tempo)}." if antes != "zerado" else "O cronômetro já está parado no zero."
    if acao == "ver":
        marcados = "; ".join(f"tempo {n}, {_falado(t)}" for n, t in enumerate(relogio.voltas, 1))
        return f"{'Está em' if antes == 'rodando' else 'Parado em'} {_falado(tempo)}." + (f" Registrados: {marcados}." if marcados else "")
    return "Cronômetro zerado." if acao == "zerar" else "Cronômetro fechado."


FERRAMENTAS = [{"type": "function", "function": {
    "name": "cronometro",
    "description": "O cronômetro no relógio da tela. ligar mostra no zero, parado; iniciar dispara a contagem, ou continua de onde parou; "
                   "registrar anota o tempo de agora sem parar; parar (ou pausar) para a contagem; zerar volta ao zero; reiniciar zera e já "
                   "conta; ver diz o tempo e os registrados; fechar volta a mostrar a hora.",
    "parameters": _p({"acao": {"type": "string", "enum": ACOES}}, ["acao"])}}]
