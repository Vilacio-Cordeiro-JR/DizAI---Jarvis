# SKILL — horario: data e hora em outras cidades. A daqui é obterHoraAtual, do cérebro, que vale mesmo com esta skill desligada.

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _comum import cidades  # noqa: E402


def _texto(dt, cidade=None, exato=True):
    dia = cidades.DIAS_SEMANA[dt.weekday()]
    deslocamento = dt.utcoffset() or timedelta(0)
    horas = deslocamento.total_seconds() / 3600
    utc = f"UTC{horas:+g}" if horas else "UTC"
    onde = f" em {cidades.descreverCidade(cidade)}" if cidade else ""
    aviso = "" if exato else " (fuso fixo, sem horário de verão: instale o pacote tzdata para precisão)"
    return f"{dia}, {dt.day:02d}/{dt.month:02d}/{dt.year} {dt:%H:%M}{onde} ({utc}){aviso}"


def horaEmCidade(cidade):
    c, aviso = cidades.buscarOuGeocodificar(cidade)
    if not c:
        return cidades.naoEncontrada(cidade, aviso)
    dt, exato = cidades.agoraEm(c)
    return _texto(dt, c, exato)


def diferencaDeFuso(cidadeA, cidadeB):
    a, avA = cidades.buscarOuGeocodificar(cidadeA)
    b, avB = cidades.buscarOuGeocodificar(cidadeB)
    if not a:
        return cidades.naoEncontrada(cidadeA, avA)
    if not b:
        return cidades.naoEncontrada(cidadeB, avB)
    agora = datetime.now(timezone.utc)
    da, _ = cidades.agoraEm(a, agora)
    db, _ = cidades.agoraEm(b, agora)
    horas = ((db.utcoffset() - da.utcoffset()).total_seconds()) / 3600
    if horas == 0:
        return f"{a['nome']} e {b['nome']} estão no mesmo horário agora."
    sentido = "à frente de" if horas > 0 else "atrás de"
    return f"{b['nome']} está {abs(horas):g} h {sentido} {a['nome']} agora."


def converterHorario(hora, cidadeOrigem, cidadeDestino, data=None):
    a, avA = cidades.buscarOuGeocodificar(cidadeOrigem)
    b, avB = cidades.buscarOuGeocodificar(cidadeDestino)
    if not a:
        return cidades.naoEncontrada(cidadeOrigem, avA)
    if not b:
        return cidades.naoEncontrada(cidadeDestino, avB)
    try:
        partes = str(hora).strip().lower().replace("h", ":").strip(":").split(":")
        h, m = int(partes[0]), int(partes[1]) if len(partes) > 1 and partes[1] else 0
        if not (0 <= h < 24 and 0 <= m < 60):
            raise ValueError
    except ValueError:
        return "Erro: hora deve ser no formato HH:MM."
    tzA, exato = cidades.fusoDe(a)
    tzB, exatoB = cidades.fusoDe(b)
    base = datetime.now(tzA).date()
    if data:
        try:
            base = datetime.strptime(data, "%d/%m/%Y").date()
        except ValueError:
            try:
                base = datetime.strptime(data, "%Y-%m-%d").date()
            except ValueError:
                return "Erro: data deve ser DD/MM/AAAA."
    origem = datetime(base.year, base.month, base.day, h, m, tzinfo=tzA)
    destino = origem.astimezone(tzB)
    return f"{origem:%H:%M} em {a['nome']} = {_texto(destino, b, exato and exatoB)}"


QUANDO = r"hora|fuso"   # palavras que ligam esta skill (ver skills.py)

FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "horaEmCidade",
        "description": "Data e hora atuais em uma cidade (ex.: 'Tóquio', 'Manaus', 'Nova York').",
        "parameters": {"type": "object", "properties": {"cidade": {"type": "string"}},
                       "required": ["cidade"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "diferencaDeFuso",
        "description": "Quantas horas uma cidade está à frente ou atrás de outra agora.",
        "parameters": {"type": "object", "properties": {"cidadeA": {"type": "string"}, "cidadeB": {"type": "string"}},
                       "required": ["cidadeA", "cidadeB"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "converterHorario",
        "description": "Converte um horário de uma cidade para outra (ex.: 15:00 em São Paulo em Lisboa). Data opcional DD/MM/AAAA.",
        "parameters": {"type": "object", "properties": {
            "hora": {"type": "string", "description": "HH:MM"},
            "cidadeOrigem": {"type": "string"}, "cidadeDestino": {"type": "string"},
            "data": {"type": "string", "description": "DD/MM/AAAA (opcional, padrão hoje)"}},
            "required": ["hora", "cidadeOrigem", "cidadeDestino"], "additionalProperties": False}}},
]
