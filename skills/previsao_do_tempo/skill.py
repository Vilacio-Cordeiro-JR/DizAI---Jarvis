# SKILL — previsao_do_tempo: o tempo agora e nos próximos dias, em qualquer cidade.
# Com internet: previsão real do Open-Meteo (serviço aberto, sem chave de API).
# Sem internet: clima TÍPICO do mês (médias aproximadas embutidas), avisando que não é previsão.

import sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI.parent) not in sys.path:
    sys.path.insert(0, str(AQUI.parent))
from _comum import cidades, rede  # noqa: E402

import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("previsao_normais", AQUI / "normais.py")
_normais = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_normais)
NORMAIS = _normais.NORMAIS

URL_PREVISAO = "https://api.open-meteo.com/v1/forecast"

CODIGOS = {
    0: "céu limpo", 1: "predomínio de sol", 2: "parcialmente nublado", 3: "nublado",
    45: "nevoeiro", 48: "nevoeiro com geada", 51: "garoa fraca", 53: "garoa", 55: "garoa forte",
    56: "garoa congelante", 57: "garoa congelante forte", 61: "chuva fraca", 63: "chuva", 65: "chuva forte",
    66: "chuva congelante", 67: "chuva congelante forte", 71: "neve fraca", 73: "neve", 75: "neve forte",
    77: "grãos de neve", 80: "pancadas de chuva fracas", 81: "pancadas de chuva", 82: "pancadas de chuva fortes",
    85: "pancadas de neve", 86: "pancadas de neve fortes", 95: "trovoadas", 96: "trovoadas com granizo",
    99: "trovoadas com granizo forte",
}


def _cidade(cidade):
    if cidade:
        return cidades.buscarOuGeocodificar(cidade)
    return cidades.cidadeConfigurada(), None


def _estacao(mes, lat):
    sul = ["verão", "verão", "verão/outono", "outono", "outono", "outono/inverno",
           "inverno", "inverno", "inverno/primavera", "primavera", "primavera", "primavera/verão"]
    norte = {"verão": "inverno", "inverno": "verão", "outono": "primavera", "primavera": "outono"}
    e = sul[mes - 1]
    if lat >= 0:
        e = "/".join(norte[p] for p in e.split("/"))
    if abs(lat) < 10:
        return "região equatorial (as estações quase não mudam a temperatura; o que muda é a chuva)"
    return e


def climaTipico(cidade=None, mes=None):
    """Médias aproximadas do mês, sem internet."""
    c, aviso = _cidade(cidade)
    if not c:
        return cidades.naoEncontrada(cidade, aviso)
    mes = int(mes or datetime.now().month)
    if not 1 <= mes <= 12:
        return "Erro: mês deve ser de 1 a 12."
    if c["nome"] not in NORMAIS:
        return (f"Não tenho médias de clima offline para {c['nome']}. Tenho para: {', '.join(NORMAIS)}.")
    maxima, minima, chuva = NORMAIS[c["nome"]][mes - 1]
    regime = "mês chuvoso" if chuva >= 150 else "mês seco" if chuva < 50 else "chuva moderada"
    return (f"Clima TÍPICO de {cidades.MESES[mes - 1]} em {cidades.descreverCidade(c)} (média aproximada, "
            f"NÃO é previsão): máxima perto de {maxima} °C, mínima perto de {minima} °C, "
            f"cerca de {chuva} mm de chuva no mês ({regime}). Estação: {_estacao(mes, c['lat'])}.")


def previsaoDoTempo(cidade=None, dias=3):
    c, aviso = _cidade(cidade)
    if not c:
        return cidades.naoEncontrada(cidade, aviso)
    dias = max(1, min(int(dias or 3), 7))
    try:
        dados = rede.buscarJson(URL_PREVISAO, {
            "latitude": c["lat"], "longitude": c["lon"], "timezone": "auto", "forecast_days": dias,
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum",
        })
    except rede.SemRede:
        return "Sem internet agora, então não consigo a previsão real. " + climaTipico(c["nome"])
    try:
        atual, diario = dados["current"], dados["daily"]
        linhas = [f"Agora em {cidades.descreverCidade(c)}: {atual['temperature_2m']:.0f} °C "
                  f"(sensação {atual['apparent_temperature']:.0f} °C), {CODIGOS.get(atual['weather_code'], 'tempo indefinido')}, "
                  f"umidade {atual['relative_humidity_2m']:.0f}%, vento {atual['wind_speed_10m']:.0f} km/h."]
        for i, dia in enumerate(diario["time"]):
            d = datetime.strptime(dia, "%Y-%m-%d")
            prob = diario.get("precipitation_probability_max", [None] * len(diario["time"]))[i]
            chuva = f", chance de chuva {prob:.0f}%" if prob is not None else ""
            linhas.append(f"{('Hoje, ', 'Amanhã, ')[i] if i < 2 else ''}{cidades.DIAS_SEMANA[d.weekday()]} {d:%d/%m}: {CODIGOS.get(diario['weather_code'][i], '?')}, "
                          f"{diario['temperature_2m_min'][i]:.0f}–{diario['temperature_2m_max'][i]:.0f} °C{chuva}.")
        return "\n".join(linhas) + "\nFonte: Open-Meteo."
    except (KeyError, TypeError, ValueError, IndexError):
        return "O serviço de previsão respondeu num formato inesperado. " + climaTipico(c["nome"])


QUANDO = r"tempo|clima|chov|chuv|previsao|temperatura|frio|calor|sol\b|guarda"   # palavras que ligam esta skill (ver skills.py)

FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "previsaoDoTempo",
        "description": "Previsão do tempo real (internet, Open-Meteo) para até 7 dias. Sem internet, devolve o clima típico do mês. "
                       "Sem cidade, usa a cidade configurada do agente.",
        "parameters": {"type": "object", "properties": {
            "cidade": {"type": "string", "description": "Opcional"},
            "dias": {"type": "integer", "minimum": 1, "maximum": 7,
                     "description": "Quantos dias a partir de hoje: hoje = 1, amanhã = 2."}},
            "required": [], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "climaTipico",
        "description": "Como o clima costuma ser em um mês (médias aproximadas, offline). Não é previsão.",
        "parameters": {"type": "object", "properties": {
            "cidade": {"type": "string", "description": "Opcional"},
            "mes": {"type": "integer", "minimum": 1, "maximum": 12, "description": "Opcional, padrão mês atual"}},
            "required": [], "additionalProperties": False}}},
]
