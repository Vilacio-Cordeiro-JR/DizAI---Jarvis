# SKILL — datas: calendário, contas com datas, idade e feriados nacionais do Brasil (offline).

from datetime import date, datetime, timedelta

from model.apps.feriados import feriados as _feriados, pascoa  # noqa: F401
from model.ia.skills import parametros as _p
from model.texto import DIAS_SEMANA



def _data(texto):
    texto = str(texto or "").strip().lower()
    if texto in ("", "hoje"):
        return date.today()
    if texto == "amanhã" or texto == "amanha":
        return date.today() + timedelta(days=1)
    if texto == "ontem":
        return date.today() - timedelta(days=1)
    for formato in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y", "%d.%m.%Y"):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            pass
    raise ValueError(f"data inválida '{texto}' (use DD/MM/AAAA)")


def _fmt(d):
    return f"{d:%d/%m/%Y} ({DIAS_SEMANA[d.weekday()]})"


def hoje():
    d = date.today()
    return f"Hoje é {_fmt(d)}, dia {d.timetuple().tm_yday} do ano, semana {d.isocalendar()[1]}."


def diaDaSemana(data):
    try:
        return _fmt(_data(data))
    except ValueError as erro:
        return f"Erro: {erro}."


def diferencaEntreDatas(inicio, fim):
    try:
        a, b = _data(inicio), _data(fim)
    except ValueError as erro:
        return f"Erro: {erro}."
    dias = (b - a).days
    uteis = sum(1 for i in range(abs(dias)) if (min(a, b) + timedelta(days=i)).weekday() < 5)
    return (f"De {_fmt(a)} a {_fmt(b)}: {abs(dias)} dia(s) "
            f"({abs(dias) / 7:.1f} semanas), {uteis} dia(s) útil(eis) de segunda a sexta, sem contar feriados.")


def somarDias(data, dias):
    try:
        d = _data(data) + timedelta(days=int(dias))
    except (ValueError, OverflowError) as erro:
        return f"Erro: {erro}."
    return _fmt(d)


def calcularIdade(nascimento, naData=None):
    try:
        n, ref = _data(nascimento), _data(naData)
    except ValueError as erro:
        return f"Erro: {erro}."
    if n > ref:
        return "Erro: a data de nascimento é depois da data de referência."
    anos = ref.year - n.year - ((ref.month, ref.day) < (n.month, n.day))
    proximo = date(ref.year + ((ref.month, ref.day) >= (n.month, n.day)), n.month, 28 if (n.month, n.day) == (2, 29) else n.day)
    return f"{anos} ano(s). Próximo aniversário em {_fmt(proximo)}, daqui a {(proximo - ref).days} dia(s)."


def feriadosDoAno(ano=None):
    ano = int(ano or date.today().year)
    if not 1900 <= ano <= 2200:
        return "Erro: ano fora do intervalo 1900–2200."
    linhas = [f"{_fmt(d)}: {nome} ({tipo})" for d, nome, tipo in _feriados(ano)]
    return f"Feriados nacionais de {ano} (sem os estaduais e municipais):\n" + "\n".join(linhas)


def proximoFeriado():
    hojeData = date.today()
    for ano in (hojeData.year, hojeData.year + 1):
        for d, nome, tipo in _feriados(ano):
            if d >= hojeData and tipo != "domingo":
                return f"Próximo feriado: {nome} ({tipo}), {_fmt(d)}, daqui a {(d - hojeData).days} dia(s)."
    return "Não encontrei."


DATA = {"type": "string", "description": "DD/MM/AAAA, ou hoje/amanhã/ontem"}
QUANDO = r"dias\b|que dia|qual dia|dia d[aeo]|dia \d|datas?\b|semana|mes\b|meses|feriad|idade|anos?\b|amanha|ontem|hoje|natal|falta"   # palavras que ligam esta skill (ver skills.py)

FERRAMENTAS = [
    {"type": "function", "function": {"name": "hoje", "description": "Data de hoje, dia da semana, dia do ano e semana.",
                                      "parameters": _p({}, [])}},
    {"type": "function", "function": {"name": "diaDaSemana", "description": "Em que dia da semana cai uma data, feriado ou aniversário, deste ou de outro ano. Use sempre que perguntarem isso.",
                                      "parameters": _p({"data": DATA}, ["data"])}},
    {"type": "function", "function": {"name": "diferencaEntreDatas", "description": "Dias (e dias úteis) entre duas datas.",
                                      "parameters": _p({"inicio": DATA, "fim": DATA}, ["inicio", "fim"])}},
    {"type": "function", "function": {"name": "somarDias", "description": "Soma (ou subtrai, com negativo) dias a uma data.",
                                      "parameters": _p({"data": DATA, "dias": {"type": "integer"}}, ["data", "dias"])}},
    {"type": "function", "function": {"name": "calcularIdade", "description": "Idade a partir da data de nascimento e próximo aniversário.",
                                      "parameters": _p({"nascimento": DATA, "naData": DATA}, ["nascimento"])}},
    {"type": "function", "function": {"name": "feriadosDoAno", "description": "Feriados nacionais do Brasil em um ano.",
                                      "parameters": _p({"ano": {"type": "integer"}}, [])}},
    {"type": "function", "function": {"name": "proximoFeriado", "description": "Próximo feriado nacional do Brasil.",
                                      "parameters": _p({}, [])}},
]
