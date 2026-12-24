# SKILL — escritorio: monta uma equipe de agentes para uma tarefa, com a sua permissão (no modo Ultron, só avisa), e abre a sala deles.
# Aqui só se confere o pedido e a pasta. O cartão, os limites e a equipe são de controller/escritorio.py. O uso está em SKILL.md.

import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
for _pasta in (str(RAIZ), str(RAIZ / "skills")):
    if _pasta not in sys.path:
        sys.path.insert(0, _pasta)
from _comum import controle  # noqa: E402
from _comum.pastas import acharPasta  # noqa: E402
from model.lembrancas.memoria import trazParticular  # noqa: E402
from model.ia.skills import parametros as _p  # noqa: E402
from model.texto import semAcento  # noqa: E402
import contexto_agente  # noqa: E402

QUANDO = r"escritorio|office\b|equipes?\b|agentes\b|subagentes?\b"
# sem pasta, mas é trabalho em arquivos: só com o Claude de chefe
DE_CODIGO = re.compile(r"\b(?:codigo|codar?|program(?:ar|acao)|refator\w*|depur\w*|debug\w*|bugs?|compil\w*|repositorio|arquivos?|pastas?)\b")


def _fora():
    if not contexto_agente.local.get():
        return "Não fiz: só quem está neste PC pode usar o Escritório."
    if contexto_agente.escritorio is None or contexto_agente.pilha is None:
        return "Não consegui: a ilha não está aberta."


def montarEquipe(titulo, pedido, pasta="", prioridade="normal"):
    if motivo := _fora():
        return motivo
    titulo, pedido = " ".join(str(titulo or "").split())[:80] or "Tarefa", str(pedido or "").strip()
    if not pedido:
        return "Não fiz: falta dizer o que é para a equipe fazer."
    # o modelo local vê as lembranças particulares e pode tê-las posto no pedido, que vai para a nuvem
    if not contexto_agente.nuvem.get() and trazParticular(f"{titulo} {pedido}", contexto_agente.turno.get().get("pedido", "")):
        return "Não fiz: o pedido tem algo particular que a pessoa não disse agora. Refaça sem isso."
    try:
        onde = str(acharPasta(pasta, criar=False)) if str(pasta or "").strip() else ""
    except (ValueError, OSError, controle.Bloqueado) as erro:
        return f"Não fiz: {erro}."
    return contexto_agente.escritorio.propor(titulo, pedido, onde, bool(onde or DE_CODIGO.search(semAcento(f"{titulo} {pedido}"))), prioridade,
                                             contexto_agente.autor.get() or "", contexto_agente.pedido.get())


def abrirEscritorio():
    return _fora() or contexto_agente.escritorio.abrir() or "Abri a sala do Escritório."


FERRAMENTAS = [{"type": "function", "function": {
    "name": "montarEquipe", "description": "Abre o Escritório com uma equipe de agentes para uma tarefa. O retorno diz se começou ou se a pessoa recusou.",
    "parameters": _p({
        "titulo": {"type": "string", "description": "Nome curto, de 2 a 6 palavras."},
        "pedido": {"type": "string", "description": "O pedido completo, com tudo o que é preciso saber."},
        "pasta": {"type": "string", "description": "Nome do projeto ou caminho da pasta, como a pessoa disse. Vazio se a tarefa não usa arquivos dela."},
        "prioridade": {"type": "string", "enum": ["alta", "normal", "baixa"]}}, ["titulo", "pedido", "pasta"])}},
    {"type": "function", "function": {
        "name": "abrirEscritorio", "description": "Só mostra a sala do Escritório, sem tarefa nenhuma.", "parameters": _p({}, [])}}]
