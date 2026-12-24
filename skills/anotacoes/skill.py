# SKILL — anotacoes: notas e lembretes, guardados neste PC.
# O agente não manda lembretes sozinho: ele lista os que venceram quando a pessoa pergunta. Só quem está neste PC lê, cria e apaga.

import sys
import threading
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
for _pasta in (str(RAIZ), str(RAIZ / "skills")):
    if _pasta not in sys.path:
        sys.path.insert(0, _pasta)
from _comum.acesso import soDaqui as _soDaqui  # noqa: E402
from model import arquivo  # noqa: E402
from model.ia.skills import parametros as _p  # noqa: E402

ARQUIVO = RAIZ / "dados" / "anotacoes.json"
_trava = threading.Lock()


def _ler():
    return arquivo.ler(ARQUIVO, {"proximoId": 1, "itens": []}, lambda d: d["proximoId"] + 0 and isinstance(d["itens"], list))


def _gravar(dados, esquecer=False):
    arquivo.gravar(ARQUIVO, dados, indent=2, esquecer=esquecer)


def _quando(texto):
    for formato in ("%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(texto).strip(), formato)
        except ValueError:
            pass
    raise ValueError("use DD/MM/AAAA HH:MM")


def salvarNota(texto):
    texto = str(texto).strip()
    if not texto:
        return "Erro: a nota está vazia."
    with _trava:
        dados = _ler()
        item = {"id": dados["proximoId"], "tipo": "nota", "texto": texto[:2000],
                "criadoEm": datetime.now().strftime("%d/%m/%Y %H:%M")}
        dados["itens"].append(item)
        dados["proximoId"] += 1
        _gravar(dados)
    return f"Nota {item['id']} salva."


def criarLembrete(texto, quando):
    try:
        momento = _quando(quando)
    except ValueError as erro:
        return f"Erro: data/hora inválida ({erro})."
    with _trava:
        dados = _ler()
        item = {"id": dados["proximoId"], "tipo": "lembrete", "texto": str(texto).strip()[:2000],
                "quando": momento.strftime("%d/%m/%Y %H:%M"), "criadoEm": datetime.now().strftime("%d/%m/%Y %H:%M")}
        dados["itens"].append(item)
        dados["proximoId"] += 1
        _gravar(dados)
    return f"Lembrete {item['id']} criado para {item['quando']}."


def listarAnotacoes(tipo="todos", busca=None):
    itens = _ler()["itens"]
    if tipo in ("nota", "lembrete"):
        itens = [i for i in itens if i["tipo"] == tipo]
    if busca:
        itens = [i for i in itens if str(busca).lower() in i["texto"].lower()]
    if not itens:
        return "Nenhuma anotação encontrada."
    agora = datetime.now()
    linhas = []
    for i in itens:
        if i["tipo"] == "lembrete":
            vencido = " (VENCIDO)" if _quando(i["quando"]) <= agora else ""
            linhas.append(f"#{i['id']} lembrete {i['quando']}{vencido}: {i['texto']}")
        else:
            linhas.append(f"#{i['id']} nota ({i['criadoEm']}): {i['texto']}")
    return "\n".join(linhas)


def lembretesVencidos():
    agora = datetime.now()
    vencidos = [i for i in _ler()["itens"] if i["tipo"] == "lembrete" and _quando(i["quando"]) <= agora]
    if not vencidos:
        return "Nenhum lembrete vencido."
    return "\n".join(f"#{i['id']} {i['quando']}: {i['texto']}" for i in vencidos)


def apagarAnotacao(id):
    with _trava:
        dados = _ler()
        antes = len(dados["itens"])
        dados["itens"] = [i for i in dados["itens"] if i["id"] != int(id)]
        if len(dados["itens"]) == antes:
            return f"Não existe anotação #{id}."
        _gravar(dados, esquecer=True)
    return f"Anotação #{id} apagada."


QUANDO = r"anot|lembr|nota|recado"   # palavras que ligam esta skill (ver skills.py)

FERRAMENTAS = [
    {"type": "function", "function": {"name": "salvarNota", "description": "Guarda uma nota de texto.",
        "parameters": _p({"texto": {"type": "string"}}, ["texto"])}},
    {"type": "function", "function": {"name": "criarLembrete", "description": "Cria um lembrete com data e hora (DD/MM/AAAA HH:MM).",
        "parameters": _p({"texto": {"type": "string"}, "quando": {"type": "string"}}, ["texto", "quando"])}},
    {"type": "function", "function": {"name": "listarAnotacoes", "description": "Lista notas e/ou lembretes, com busca opcional.",
        "parameters": _p({"tipo": {"type": "string", "enum": ["todos", "nota", "lembrete"]}, "busca": {"type": "string"}}, [])}},
    {"type": "function", "function": {"name": "lembretesVencidos", "description": "Lembretes cuja data/hora já chegou.",
        "parameters": _p({}, [])}},
    {"type": "function", "function": {"name": "apagarAnotacao", "description": "Apaga uma nota ou lembrete pelo número.",
        "parameters": _p({"id": {"type": "integer"}}, ["id"])}},
]
_soDaqui(globals(), FERRAMENTAS, "Não fiz: as anotações só podem ser usadas por quem está neste PC.")
