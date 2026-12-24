# BASE DE CIDADES EMBUTIDA (offline) — usada pelas skills horario, localidade e previsao_do_tempo.
# Pastas que começam com "_" não são carregadas como skill.

import math
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

from model import arquivo
from model.texto import DIAS_SEMANA, MESES  # noqa: F401  (horario e previsao_do_tempo usam daqui)

try:
    from zoneinfo import ZoneInfo
except ImportError:  # Python antigo
    ZoneInfo = None

# nome, UF/estado, país, latitude, longitude, fuso IANA, deslocamento padrão (horas, sem horário de verão)
_CIDADES = [
    ("São Paulo", "SP", "Brasil", -23.55, -46.63, "America/Sao_Paulo", -3),
    ("Rio de Janeiro", "RJ", "Brasil", -22.91, -43.17, "America/Sao_Paulo", -3),
    ("Santos", "SP", "Brasil", -23.96, -46.33, "America/Sao_Paulo", -3),
    ("Campinas", "SP", "Brasil", -22.91, -47.06, "America/Sao_Paulo", -3),
    ("Belo Horizonte", "MG", "Brasil", -19.92, -43.94, "America/Sao_Paulo", -3),
    ("Vitória", "ES", "Brasil", -20.32, -40.34, "America/Sao_Paulo", -3),
    ("Brasília", "DF", "Brasil", -15.79, -47.88, "America/Sao_Paulo", -3),
    ("Goiânia", "GO", "Brasil", -16.68, -49.25, "America/Sao_Paulo", -3),
    ("Cuiabá", "MT", "Brasil", -15.60, -56.10, "America/Cuiaba", -4),
    ("Campo Grande", "MS", "Brasil", -20.47, -54.62, "America/Campo_Grande", -4),
    ("Curitiba", "PR", "Brasil", -25.43, -49.27, "America/Sao_Paulo", -3),
    ("Florianópolis", "SC", "Brasil", -27.60, -48.55, "America/Sao_Paulo", -3),
    ("Porto Alegre", "RS", "Brasil", -30.03, -51.23, "America/Sao_Paulo", -3),
    ("Salvador", "BA", "Brasil", -12.97, -38.50, "America/Bahia", -3),
    ("Aracaju", "SE", "Brasil", -10.91, -37.07, "America/Maceio", -3),
    ("Maceió", "AL", "Brasil", -9.67, -35.74, "America/Maceio", -3),
    ("Recife", "PE", "Brasil", -8.05, -34.88, "America/Recife", -3),
    ("João Pessoa", "PB", "Brasil", -7.12, -34.86, "America/Fortaleza", -3),
    ("Natal", "RN", "Brasil", -5.79, -35.21, "America/Fortaleza", -3),
    ("Fortaleza", "CE", "Brasil", -3.73, -38.52, "America/Fortaleza", -3),
    ("Teresina", "PI", "Brasil", -5.09, -42.80, "America/Fortaleza", -3),
    ("São Luís", "MA", "Brasil", -2.53, -44.30, "America/Fortaleza", -3),
    ("Belém", "PA", "Brasil", -1.46, -48.49, "America/Belem", -3),
    ("Macapá", "AP", "Brasil", 0.03, -51.07, "America/Belem", -3),
    ("Palmas", "TO", "Brasil", -10.18, -48.33, "America/Araguaina", -3),
    ("Manaus", "AM", "Brasil", -3.12, -60.02, "America/Manaus", -4),
    ("Boa Vista", "RR", "Brasil", 2.82, -60.67, "America/Boa_Vista", -4),
    ("Porto Velho", "RO", "Brasil", -8.76, -63.90, "America/Porto_Velho", -4),
    ("Rio Branco", "AC", "Brasil", -9.97, -67.81, "America/Rio_Branco", -5),
    ("Lisboa", "", "Portugal", 38.72, -9.14, "Europe/Lisbon", 0),
    ("Porto", "", "Portugal", 41.15, -8.61, "Europe/Lisbon", 0),
    ("Madri", "", "Espanha", 40.42, -3.70, "Europe/Madrid", 1),
    ("Londres", "", "Reino Unido", 51.51, -0.13, "Europe/London", 0),
    ("Paris", "", "França", 48.86, 2.35, "Europe/Paris", 1),
    ("Berlim", "", "Alemanha", 52.52, 13.40, "Europe/Berlin", 1),
    ("Roma", "", "Itália", 41.90, 12.50, "Europe/Rome", 1),
    ("Moscou", "", "Rússia", 55.76, 37.62, "Europe/Moscow", 3),
    ("Nova York", "NY", "Estados Unidos", 40.71, -74.01, "America/New_York", -5),
    ("Miami", "FL", "Estados Unidos", 25.76, -80.19, "America/New_York", -5),
    ("Los Angeles", "CA", "Estados Unidos", 34.05, -118.24, "America/Los_Angeles", -8),
    ("Toronto", "ON", "Canadá", 43.65, -79.38, "America/Toronto", -5),
    ("Cidade do México", "", "México", 19.43, -99.13, "America/Mexico_City", -6),
    ("Buenos Aires", "", "Argentina", -34.60, -58.38, "America/Argentina/Buenos_Aires", -3),
    ("Santiago", "", "Chile", -33.45, -70.67, "America/Santiago", -4),
    ("Tóquio", "", "Japão", 35.68, 139.69, "Asia/Tokyo", 9),
    ("Pequim", "", "China", 39.90, 116.40, "Asia/Shanghai", 8),
    ("Dubai", "", "Emirados Árabes Unidos", 25.20, 55.27, "Asia/Dubai", 4),
    ("Sydney", "", "Austrália", -33.87, 151.21, "Australia/Sydney", 10),
    ("Joanesburgo", "", "África do Sul", -26.20, 28.05, "Africa/Johannesburg", 2),
]

APELIDOS = {"sp": "São Paulo", "sampa": "São Paulo", "rio": "Rio de Janeiro", "bh": "Belo Horizonte",
            "poa": "Porto Alegre", "floripa": "Florianópolis", "ny": "Nova York", "nyc": "Nova York",
            "new york": "Nova York", "london": "Londres", "tokyo": "Tóquio", "madrid": "Madri",
            "moscow": "Moscou", "berlin": "Berlim", "rome": "Roma", "mexico city": "Cidade do México",
            "beijing": "Pequim", "johannesburg": "Joanesburgo", "lisbon": "Lisboa"}

CIDADES = [dict(zip(("nome", "uf", "pais", "lat", "lon", "fuso", "utcPadrao"), c)) for c in _CIDADES]

# Configuração local do agente fica fora de skills/ para não se perder ao reimportar uma skill.
PASTA_DADOS = Path(__file__).resolve().parents[2] / "dados"
ARQUIVO_LOCALIDADE = PASTA_DADOS / "localidade.json"
CIDADE_PADRAO = "São Paulo"


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(texto.lower().replace("-", " ").split())


def buscar(nome):
    """Devolve o dicionário da cidade ou None. Aceita sem acento, 'Santos/SP', 'Santos, SP' e apelidos."""
    if not nome:
        return None
    alvo = normalizar(str(nome).replace("/", ",").split(",")[0])
    alvo = normalizar(APELIDOS.get(alvo, alvo))
    for c in CIDADES:
        if normalizar(c["nome"]) == alvo:
            return c
    candidatas = [c for c in CIDADES if normalizar(c["nome"]).startswith(alvo)] if len(alvo) >= 3 else []
    return candidatas[0] if len(candidatas) == 1 else None


def geocodificar(nome):
    """Procura a cidade no Open-Meteo Geocoding (aberto, sem chave). Devolve o mesmo formato
    da base embutida, ou None. Levanta rede.SemRede sem internet."""
    from . import rede
    dados = rede.buscarJson("https://geocoding-api.open-meteo.com/v1/search",
                            {"name": str(nome).replace("/", ",").split(",")[0].strip(),
                             "count": 1, "language": "pt", "format": "json"})
    resultados = (dados or {}).get("results") or []
    if not resultados:
        return None
    r = resultados[0]
    return {"nome": r.get("name", nome), "uf": r.get("admin1", ""), "pais": r.get("country", ""),
            "lat": r["latitude"], "lon": r["longitude"], "fuso": r.get("timezone") or "UTC",
            "utcPadrao": 0, "online": True}


def buscarOuGeocodificar(nome):
    """Primeiro a base offline; se não achar, tenta a internet. Devolve (cidade|None, aviso|None)."""
    c = buscar(nome)
    if c:
        return c, None
    from . import rede
    try:
        return geocodificar(nome), None
    except rede.SemRede:
        return None, "sem internet para procurar cidades fora da base offline"


def nomesDisponiveis():
    return ", ".join(c["nome"] for c in CIDADES)


def naoEncontrada(nome, aviso=None):
    extra = f" ({aviso})" if aviso else ""
    return f"Não encontrei a cidade '{nome}'{extra}. Na base offline há: {nomesDisponiveis()}."


def fusoDe(cidade):
    """tzinfo da cidade. Usa o banco de fusos do sistema (ou o pacote tzdata) e, sem ele,
    o deslocamento fixo da base (sem horário de verão)."""
    if ZoneInfo is not None:
        try:
            return ZoneInfo(cidade["fuso"]), True
        except Exception:
            pass
    return timezone(timedelta(hours=cidade["utcPadrao"])), False


def agoraEm(cidade, base=None):
    tz, exato = fusoDe(cidade)
    base = base or datetime.now(timezone.utc)
    return base.astimezone(tz), exato


def distanciaKm(a, b):
    r = 6371.0
    f1, f2 = math.radians(a["lat"]), math.radians(b["lat"])
    df, dl = f2 - f1, math.radians(b["lon"] - a["lon"])
    h = math.sin(df / 2) ** 2 + math.cos(f1) * math.cos(f2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def cidadeConfigurada():
    try:
        nome = arquivo.ler(ARQUIVO_LOCALIDADE, {}).get("cidade")
    except OSError:
        nome = None
    return buscar(nome) or buscar(CIDADE_PADRAO)


def salvarCidade(cidade):
    arquivo.gravar(ARQUIVO_LOCALIDADE, {"cidade": cidade["nome"]})


def descreverCidade(c):
    uf = f"/{c['uf']}" if c["uf"] else ""
    return f"{c['nome']}{uf}, {c['pais']}"


