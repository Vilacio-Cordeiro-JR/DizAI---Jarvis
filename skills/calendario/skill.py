# SKILL — calendario: a agenda da pessoa, com eventos de dia e hora (agenda.py guarda em dados/agenda.json).
# Ver ou marcar algo mostra o calendário no dia certo: no relógio do canto da tela ou, com ele desligado, numa janela. O agente avisa na hora do evento (controlador_ilha.py).
# Só quem está neste PC vê, marca, muda e apaga.

import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
for _pasta in (str(RAIZ), str(RAIZ / "skills")):
    if _pasta not in sys.path:
        sys.path.insert(0, _pasta)
from _comum.acesso import soDaqui as _soDaqui  # noqa: E402
from model.apps import agenda  # noqa: E402
from model.apps.feriados import feriados  # noqa: E402
from model.ia.skills import parametros as _p  # noqa: E402
from model.texto import MESES, semAcento  # noqa: E402
import contexto_agente  # noqa: E402

INSTRUCOES = """Agenda: marcar, agendar, compromisso, reunião, consulta, "me lembra amanhã às 3" é marcarEvento. "Como está
o meu dia", "o que tenho amanhã", "minha semana", "abre o calendário", "quais os feriados de abril?", "qual o próximo compromisso?" é verAgenda: ela abre o calendário
no relógio da tela e devolve o que está escrito nele (o mês, os feriados, os dias marcados e o próximo compromisso). Responda só a partir disso, e
para uma pergunta nova sobre a agenda chame de novo, com o dia ou o mês de que a pessoa fala. "Fecha o calendário" é fecharCalendario.
Responda em uma ou duas frases, sem ler a lista inteira se for longa. Passe o dia e a hora como a pessoa falou
("amanhã", "sexta", "25/12", "15h", "3 da tarde"): a ferramenta faz a conta. Sem hora, o evento é do dia todo.
Para mudar ou apagar, veja o número com verAgenda. Só apague quando a pessoa pedir."""

QUANDO = (r"agend|calend|marc|compromiss|reuni|consult|evento|lembr|meu dia|minha semana|o que (eu )?tenho|"
          r"hoje|amanha|semana|feriad|\bmes\b|"
          r"janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro|segunda|terca|quarta|quinta|sexta|sabado|domingo|desmarc|remarc|cancel")


def _mostrar(dia, destaque=None, janela=False):
    """Devolve "relogio" se o calendário se abriu no relógio."""
    mostrar = getattr(contexto_agente, "calendario", None)
    if mostrar:
        try:
            return mostrar(dia, destaque, janela=True) if janela else mostrar(dia, destaque)
        except Exception:
            pass


def _dia(texto):
    return agenda.lerDia(texto or "hoje")


def _mes(texto, hoje=None):
    """"janeiro", "mês que vem", "abril de 2027" -> (o dia a mostrar, quantos dias faltam no mês). None se não é um mês."""
    hoje = hoje or date.today()
    t = " ".join(semAcento(texto or "").split())
    nomes = [semAcento(m) for m in MESES]
    primeiro = hoje.replace(day=1)
    if re.fullmatch(r"(?:n?[oe]?s[st]e |este |o |no )?mes(?: atual)?", t):
        d = hoje
    elif re.fullmatch(r"(?:o |no )?(?:mes que vem|proximo mes)", t):
        d = (primeiro + timedelta(days=32)).replace(day=1)
    elif re.fullmatch(r"(?:o |no )?mes passado", t):
        d = (primeiro - timedelta(days=1)).replace(day=1)
    elif (m := re.fullmatch(r"(?:em |mes de )?([a-z]+)(?:(?: de |/| )(\d{4}))?", t)) and m[1] in nomes:
        n = nomes.index(m[1]) + 1
        d = date(int(m[2]) if m[2] else hoje.year + (n < hoje.month), n, 1)
        d = hoje if (d.year, d.month) == (hoje.year, hoje.month) else d
    else:
        return None
    return d, ((d.replace(day=1) + timedelta(days=32)).replace(day=1) - d).days


def _noCalendario(d):
    """O que o calendário mostra no mês do dia: feriados, dias marcados e o próximo compromisso."""
    hoje = date.today()
    marcados = sorted({int(e["dia"][8:]) for e in agenda.mes(d.year, d.month)["eventos"]})
    doMes = [f"{f[0].day} {f[1]}" + ("" if f[2] == "nacional" else f" ({f[2]})") for f in feriados(d.year) if f[0].month == d.month]
    folga = next(f for ano in (hoje.year, hoje.year + 1) for f in feriados(ano) if f[0] >= hoje)
    agora = f"{datetime.now():%H:%M}"
    proximo = next((e for e in agenda.entre(hoje, hoje + timedelta(days=60)) if e["dia"] > hoje.isoformat() or not e["hora"] or e["hora"] > agora), None)
    return (f"Calendário de {MESES[d.month - 1]} de {d.year} (hoje é {hoje:%d/%m/%Y}). Feriados do mês: {', '.join(doMes) or 'nenhum'}. "
            f"Dias com algo marcado: {', '.join(map(str, marcados)) or 'nenhum'}.\n"
            f"Próximo compromisso: {agenda._linha(proximo, comDia=True) if proximo else 'nenhum nos próximos 60 dias'}. "
            f"Próximo feriado: {folga[1]}, {folga[0]:%d/%m}, {'hoje' if folga[0] == hoje else f'daqui a {(folga[0] - hoje).days} dia(s)'}.")


def marcarEvento(titulo, dia="hoje", hora="", duracao=60, local="", avisarAntes=15):
    try:
        d, h = _dia(dia), agenda.lerHora(hora)
    except ValueError as erro:
        return f"Erro: {erro}."
    if d < date.today():
        return f"Erro: {d:%d/%m/%Y} já passou. Confira o dia com a pessoa."
    choque = agenda.conflitos(d, h, duracao)
    e = agenda.criar(titulo, d, h, duracao, local, avisarAntes)
    _mostrar(d, e["id"])
    texto = f"Marcado: {agenda._linha(e, comDia=True)}."
    if h and e["aviso"]:
        texto += f" Aviso {e['aviso']} min antes."
    if choque:
        texto += " Atenção, bate com: " + "; ".join(agenda._linha(c) for c in choque) + "."
    return texto


def verAgenda(dia="hoje", dias=1, janela=False):
    try:
        d, dias = _mes(dia) or (_dia(dia), dias)
    except ValueError as erro:
        return f"Erro: {erro}."
    dias = max(1, min(int(dias or 1), 31))
    onde = "no relógio, embaixo na tela, e fecha sozinho" if _mostrar(d, janela=bool(janela)) == "relogio" else "numa janela"
    return agenda.descrever(d, d + timedelta(days=dias - 1)) + "\n" + _noCalendario(d) + f"\n(O calendário está aberto {onde}.)"


def fecharCalendario():
    relogio = getattr(contexto_agente, "relogio", None)
    if relogio is not None and relogio.fecharCalendario():
        return "Calendário fechado."
    return "Não fiz: o calendário não está aberto no relógio. Se for a janela, feche no X dela."


def mudarEvento(id, titulo=None, dia=None, hora=None, duracao=None, local=None):
    try:
        campos = {"titulo": titulo, "duracao": duracao, "local": local,
                  "dia": _dia(dia) if dia else None, "hora": agenda.lerHora(hora) if hora else None}
        e = agenda.mudar(id, **campos)
    except (ValueError, KeyError) as erro:
        return f"Erro: {erro}."
    _mostrar(date.fromisoformat(e["dia"]), e["id"])
    return f"Mudado: {agenda._linha(e, comDia=True)}."


def apagarEvento(id):
    try:
        e = agenda.apagar(id)
    except (ValueError, KeyError) as erro:
        return f"Erro: {erro}."
    _mostrar(date.fromisoformat(e["dia"]))
    return f"Apagado: {agenda._linha(e, comDia=True)}."


_DIA = {"type": "string", "description": "Como a pessoa disse: hoje, amanhã, sexta, 25/12, 25/12/2026."}
_HORA = {"type": "string", "description": "Como a pessoa disse: 15h, 15:30, 3 da tarde. Vazio = dia todo."}
FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "marcarEvento", "description": "Marca um evento na agenda e mostra o calendário.",
        "parameters": _p({"titulo": {"type": "string"}, "dia": _DIA, "hora": _HORA,
                          "duracao": {"type": "integer", "description": "Minutos. Padrão 60."},
                          "local": {"type": "string"},
                          "avisarAntes": {"type": "integer", "description": "Minutos antes para avisar. Padrão 15."}},
                         ["titulo", "dia"])}},
    {"type": "function", "function": {
        "name": "verAgenda", "description": "Abre o calendário no relógio e lê o que ele mostra: o que está marcado, os feriados, o próximo compromisso.",
        "parameters": _p({"dia": {**_DIA, "description": _DIA["description"] + " Ou um mês: mês que vem, janeiro."}, "dias": {"type": "integer", "description": "Quantos dias a partir dele. 7 = a semana."},
                          "janela": {"type": "boolean", "description": "true só se a pessoa pedir a janela ou o app do calendário."}}, [])}},
    {"type": "function", "function": {
        "name": "fecharCalendario", "description": "Fecha o calendário do relógio.", "parameters": _p({}, [])}},
    {"type": "function", "function": {
        "name": "mudarEvento", "description": "Muda um evento pelo número (só os campos dados).",
        "parameters": _p({"id": {"type": "integer"}, "titulo": {"type": "string"}, "dia": _DIA, "hora": _HORA,
                          "duracao": {"type": "integer"}, "local": {"type": "string"}}, ["id"])}},
    {"type": "function", "function": {
        "name": "apagarEvento", "description": "Apaga um evento pelo número.",
        "parameters": _p({"id": {"type": "integer"}}, ["id"])}},
]
_soDaqui(globals(), FERRAMENTAS, "Não fiz: a agenda só pode ser usada por quem está neste PC.")
