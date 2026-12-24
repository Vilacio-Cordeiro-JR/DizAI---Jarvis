# SKILL — localidade: onde o agente está, dados de cidades e distâncias.
# Usa a base embutida e, para cidades fora dela, o Open-Meteo Geocoding (aberto, sem chave).

import locale
import sys
from datetime import datetime
from pathlib import Path

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import contexto_agente  # noqa: E402
from _comum import cidades  # noqa: E402
from model.ia.skills import parametros as _parametros  # noqa: E402


def minhaLocalidade():
    c = cidades.cidadeConfigurada()
    tz = datetime.now().astimezone()
    try:
        idioma = locale.getlocale()[0] or "não informado"
    except ValueError:
        idioma = "não informado"
    return (f"Cidade configurada do agente: {cidades.descreverCidade(c)} "
            f"(lat {c['lat']:.2f}, lon {c['lon']:.2f}, fuso {c['fuso']}). "
            f"Fuso do computador: {tz.tzname()} (UTC{tz.utcoffset().total_seconds() / 3600:+g}). "
            f"Idioma do sistema: {idioma}.")


def definirMinhaCidade(cidade):
    if not contexto_agente.local.get():
        return "Só quem está neste PC muda a cidade do agente."
    c, aviso = cidades.buscarOuGeocodificar(cidade)
    if not c:
        return cidades.naoEncontrada(cidade, aviso)
    if c.get("online"):
        return (f"Encontrei {cidades.descreverCidade(c)} pela internet, mas a cidade padrão precisa estar "
                f"na base offline. Escolha uma destas: {cidades.nomesDisponiveis()}.")
    cidades.salvarCidade(c)
    return f"Cidade do agente definida como {cidades.descreverCidade(c)}."


def buscarCidade(nome):
    c, aviso = cidades.buscarOuGeocodificar(nome)
    if not c:
        return cidades.naoEncontrada(nome, aviso)
    origem = "internet (Open-Meteo)" if c.get("online") else "base offline"
    return (f"{cidades.descreverCidade(c)}: latitude {c['lat']:.2f}, longitude {c['lon']:.2f}, "
            f"fuso {c['fuso']}. Fonte: {origem}.")


def distanciaEntreCidades(cidadeA, cidadeB):
    a, avA = cidades.buscarOuGeocodificar(cidadeA)
    b, avB = cidades.buscarOuGeocodificar(cidadeB)
    if not a:
        return cidades.naoEncontrada(cidadeA, avA)
    if not b:
        return cidades.naoEncontrada(cidadeB, avB)
    km = cidades.distanciaKm(a, b)
    return f"Distância em linha reta entre {a['nome']} e {b['nome']}: cerca de {km:,.0f} km.".replace(",", ".")


QUANDO = r"cidade|onde|distancia|longe|mor[oa]\b|local"   # palavras que ligam esta skill (ver skills.py)

FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "minhaLocalidade",
        "description": "Onde o agente está: cidade configurada, coordenadas, fuso e idioma do computador.",
        "parameters": _parametros({}, [])}},
    {"type": "function", "function": {
        "name": "definirMinhaCidade",
        "description": "Muda a cidade padrão do agente (usada pelo clima e pela localidade).",
        "parameters": _parametros({"cidade": {"type": "string"}}, ["cidade"])}},
    {"type": "function", "function": {
        "name": "buscarCidade",
        "description": "Estado, país, coordenadas e fuso de uma cidade.",
        "parameters": _parametros({"nome": {"type": "string"}}, ["nome"])}},
    {"type": "function", "function": {
        "name": "distanciaEntreCidades",
        "description": "Distância em linha reta (km) entre duas cidades.",
        "parameters": _parametros({"cidadeA": {"type": "string"}, "cidadeB": {"type": "string"}}, ["cidadeA", "cidadeB"])}},
]
