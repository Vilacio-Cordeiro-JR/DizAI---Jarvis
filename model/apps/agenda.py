"""A agenda: eventos com dia e hora, guardados neste PC em dados/agenda.json.

Os lembretes da skill anotacoes aparecem junto no calendário (só para ver; quem mexe neles é aquela skill).
Datas por extenso ("amanhã", "sexta", "25/12") viram data aqui, para o modelo não ter de fazer conta.
"""
import re
import threading
from calendar import monthrange
from datetime import date, datetime, time as Hora, timedelta
from pathlib import Path

from model import arquivo as disco
from model.texto import DIAS_SEMANA, semAcento

ARQUIVO = Path(__file__).resolve().parents[2] / "dados" / "agenda.json"
ANOTACOES = Path(__file__).resolve().parents[2] / "dados" / "anotacoes.json"
DIAS = ["segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"]
MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
_trava = threading.Lock()


def _simples(texto):
    return " ".join(semAcento(texto or "").split())


def _data(ano, mes, dia, texto):
    try:
        return date(ano, mes, dia)
    except ValueError:
        raise ValueError(f"o dia {texto!r} não existe") from None


def lerDia(texto, hoje=None):
    """'hoje', 'amanhã', 'depois de amanhã', 'sexta', 'próxima segunda', '25/12', '25/12/2026', '2026-12-25',
    '25 de dezembro'. Erro de ValueError se não entender."""
    hoje = hoje or date.today()
    t = _simples(texto).replace("-feira", "").strip(" .")
    if t in ("", "hoje"):
        return hoje
    if t == "amanha":
        return hoje + timedelta(days=1)
    if t == "depois de amanha":
        return hoje + timedelta(days=2)
    if t == "ontem":
        return hoje - timedelta(days=1)
    m = re.fullmatch(r"(?:(?:proxim[oa]|que vem|n[oa]|esse|essa|este|esta)\s+)?(\w+)(?:\s+que vem)?", t)
    if m and m.group(1) in DIAS:
        falta = (DIAS.index(m.group(1)) - hoje.weekday()) % 7
        if falta == 0 and ("proxim" in t or "que vem" in t):
            falta = 7                         # "sexta que vem" dito numa sexta
        return hoje + timedelta(days=falta)
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        return _data(int(m.group(1)), int(m.group(2)), int(m.group(3)), texto)
    m = re.fullmatch(r"(?:dia\s+)?(\d{1,2})º?(?:/(\d{1,2})|\s+de\s+(\w+))?(?:(?:/|\s+de\s+)(\d{2,4}))?", t)
    if m:
        dia = int(m.group(1))
        mes = int(m.group(2)) if m.group(2) else (MESES.index(m.group(3)) + 1 if m.group(3) in MESES else None)
        if m.group(3) and mes is None:
            raise ValueError(f"não entendi o mês em {texto!r}")
        if m.group(4):
            ano = int(m.group(4))
            return _data(ano + (2000 if ano < 100 else 0), mes or (hoje.month if dia >= hoje.day else hoje.month % 12 + 1), dia, texto)
        # "dia 31" é o do próximo mês que tem 31, e "29/02" o do próximo ano bissexto
        for k in range(12 * 9):
            a, n = hoje.year + (hoje.month - 1 + k) // 12, (hoje.month - 1 + k) % 12 + 1
            if mes in (None, n) and 1 <= dia <= monthrange(a, n)[1] and date(a, n, dia) >= hoje:
                return date(a, n, dia)
        return _data(hoje.year, mes or hoje.month, dia, texto)
    raise ValueError(f"não entendi o dia {texto!r}. Use hoje, amanhã, um dia da semana ou DD/MM/AAAA")


def lerHora(texto):
    """'15:30', '15h', '15h30', '3 da tarde', '9 da manhã', 'meio-dia'. Vazio = None (o dia inteiro)."""
    t = _simples(texto).strip(" .")
    if not t:
        return None
    if t in ("meio-dia", "meio dia", "12"):
        return Hora(12, 0)
    if t in ("meia-noite", "meia noite"):
        return Hora(0, 0)
    m = re.fullmatch(r"(?:as\s+)?(\d{1,2})(?:\s*(?::|h)\s*(\d{2})?)?(?:\s*(?:hs?|horas?))?(?:\s+(?:da|de)\s+(manha|tarde|noite))?", t)
    if not m:
        raise ValueError(f"não entendi a hora {texto!r}. Use HH:MM")
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3) in ("tarde", "noite") and h < 12:
        h += 12
    elif m.group(3) == "noite" and h == 12:      # "12 da noite" é meia-noite
        h = 0
    if h > 23 or mi > 59:
        raise ValueError(f"hora inválida {texto!r}")
    return Hora(h, mi)


def _ler():
    """OSError se o arquivo está travado: quem chama avisa, em vez de gravar uma agenda vazia por cima."""
    return disco.ler(ARQUIVO, {"proximoId": 1, "eventos": []},
                     lambda d: d["proximoId"] + 0 and all(e["id"] + 0 and e["titulo"] and _inicio(e) for e in d["eventos"]))


def _gravar(dados, esquecer=False):
    disco.gravar(ARQUIVO, dados, indent=2, esquecer=esquecer)


def _inicio(e):
    return datetime.fromisoformat(e["dia"] + "T" + (e["hora"] or "00:00"))


def criar(titulo, dia, hora=None, duracao=60, local="", aviso=15):
    """dia: date. hora: time ou None (dia inteiro). Devolve o evento."""
    titulo = " ".join(str(titulo or "").split())[:200]
    if not titulo:
        raise ValueError("o evento precisa de um nome")
    with _trava:
        dados = _ler()
        e = {"id": dados["proximoId"], "titulo": titulo, "dia": dia.isoformat(),
             "hora": hora.strftime("%H:%M") if hora else "", "duracao": max(5, int(duracao or 60)),
             "local": str(local or "").strip()[:200], "aviso": max(0, int(aviso if aviso is not None else 15)),
             "avisado": False}
        dados["eventos"].append(e)
        dados["proximoId"] += 1
        _gravar(dados)
    return e


def gravar(id, titulo, dia, hora, duracao, local, aviso):
    """Todos os campos de uma vez, como no formulário do calendário. id None = um evento novo. hora None = o dia inteiro."""
    if id is None:
        return criar(titulo, dia, hora, duracao, local, aviso)
    titulo = " ".join(str(titulo or "").split())[:200]
    if not titulo:
        raise ValueError("o evento precisa de um nome")
    return mudar(id, titulo=titulo, dia=dia, hora=hora or "", duracao=max(5, duracao), local=str(local or "").strip()[:200], aviso=aviso)


def mudar(id, **campos):
    with _trava:
        dados = _ler()
        e = next((e for e in dados["eventos"] if e["id"] == int(id)), None)
        if not e:
            raise KeyError(f"não existe o evento {id}")
        for k, v in campos.items():
            if v is None:
                continue
            if k == "dia":
                v = v.isoformat()
            elif k == "hora":
                v = v.strftime("%H:%M") if v else ""
            e[k] = v
        if {"dia", "hora", "aviso"} & {k for k, v in campos.items() if v is not None}:
            e["avisado"] = False
        _gravar(dados)
    return e


def apagar(id):
    with _trava:
        dados = _ler()
        e = next((e for e in dados["eventos"] if e["id"] == int(id)), None)
        if not e:
            raise KeyError(f"não existe o evento {id}")
        dados["eventos"].remove(e)
        _gravar(dados, esquecer=True)
    return e


def _lembretes():
    try:
        itens = disco.ler(ANOTACOES, {"itens": []}, lambda d: isinstance(d["itens"], list))["itens"]
    except OSError:
        return []
    saida = []
    for i in itens:
        try:
            if i.get("tipo") == "lembrete":
                q = datetime.strptime(i["quando"], "%d/%m/%Y %H:%M")
                saida.append({"id": f"l{i['id']}", "titulo": i["texto"], "dia": q.date().isoformat(),
                              "hora": q.strftime("%H:%M"), "duracao": 0, "local": "", "lembrete": True})
        except (KeyError, ValueError, TypeError):
            pass
    return saida


def entre(de, ate):
    """Eventos e lembretes de de até ate (dates, inclusive), em ordem."""
    itens = [e for e in _ler()["eventos"] + _lembretes() if de.isoformat() <= e["dia"] <= ate.isoformat()]
    return sorted(itens, key=lambda e: (e["dia"], e["hora"] or "", str(e["id"])))


def _linha(e, comDia=False):
    hora = e["hora"] or "o dia todo"
    if e["hora"] and e.get("duracao"):
        fim = (_inicio(e) + timedelta(minutes=e["duracao"])).strftime("%H:%M")
        hora = f"{e['hora']}–{fim}"
    dia = ""
    if comDia:
        d = date.fromisoformat(e["dia"])
        dia = f"{DIAS_SEMANA[d.weekday()]} {d:%d/%m}, "
    tipo = "lembrete" if e.get("lembrete") else f"#{e['id']}"
    return f"{tipo} {dia}{hora}: {e['titulo']}" + (f" ({e['local']})" if e.get("local") else "")


def descrever(de, ate):
    itens = entre(de, ate)
    if de == ate:
        cab = f"{DIAS_SEMANA[de.weekday()]}, {de:%d/%m/%Y}"
    else:
        cab = f"de {de:%d/%m} a {ate:%d/%m/%Y}"
    if not itens:
        return f"Nada marcado {('para ' + cab) if de == ate else cab}."
    return cab + ":\n" + "\n".join(_linha(e, comDia=de != ate) for e in itens)


def mes(ano, mes_):
    """Tudo o que o calendário precisa para mostrar um mês."""
    primeiro = date(ano, mes_, 1)
    ultimo = (primeiro + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    return {"ano": ano, "mes": mes_, "eventos": entre(primeiro, ultimo)}


def vencendo(agora=None):
    """Eventos cujo aviso chegou e que ainda não foram avisados. Marca como avisados."""
    agora = agora or datetime.now()
    saida, mudou = [], False
    with _trava:
        dados = _ler()
        for e in dados["eventos"]:
            if e.get("avisado") or not e["hora"]:
                continue
            inicio = _inicio(e)
            if inicio - timedelta(minutes=e.get("aviso", 15)) <= agora <= inicio + timedelta(minutes=30):
                e["avisado"] = mudou = True
                saida.append(e)
            elif inicio + timedelta(minutes=30) < agora:
                e["avisado"] = mudou = True      # passou com o agente fechado: não avisa atrasado
        if mudou:
            _gravar(dados)
    return saida


def conflitos(dia, hora, duracao, ignorar=None):
    if not hora:
        return []
    ini = datetime.combine(dia, hora)
    fim = ini + timedelta(minutes=duracao or 60)
    return [e for e in _ler()["eventos"] if e["id"] != ignorar and e["hora"]
            and _inicio(e) < fim and ini < _inicio(e) + timedelta(minutes=e.get("duracao") or 60)]
