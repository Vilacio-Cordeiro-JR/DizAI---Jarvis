# SKILL — pilha_de_tarefas: ver e reorganizar o que o agente tem para fazer.

import contexto_agente

INSTRUCOES = """As tarefas abertas aparecem em "Agora", nas informações do sistema que vêm junto da última mensagem. Use mudarTarefa quando a pessoa pedir para
pausar, retomar, cancelar ou mudar a prioridade, e verTarefa para ler o resultado inteiro de uma que já terminou."""

_ID = {"type": "integer", "description": "Número da tarefa."}
QUANDO = r"tarefa|pilha|priorid|cancel|paus|retom|urgen|resultado"   # palavras que ligam esta skill (ver skills.py)

FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "mudarTarefa", "description": "Pausa, retoma, cancela ou muda a prioridade de uma tarefa.",
        "parameters": {"type": "object", "properties": {
            "id": _ID, "acao": {"type": "string", "enum": ["pausar", "retomar", "cancelar", "alta", "normal", "baixa"]}},
            "required": ["id", "acao"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "verTarefa", "description": "Mostra uma tarefa, com o resultado ou o andamento.",
        "parameters": {"type": "object", "properties": {"id": _ID}, "required": ["id"], "additionalProperties": False}}}]


def _pilha():
    return contexto_agente.pilha if contexto_agente.local.get() else None


def mudarTarefa(id, acao):
    if _pilha() is None:
        return "Não fiz: só quem está neste PC mexe nas tarefas, com a ilha aberta."
    motivo = _pilha().mudar(id, acao)
    return f"Não fiz: {motivo}" if motivo else "Feito."


def verTarefa(id):
    if _pilha() is None:
        return "Só quem está neste PC vê as tarefas, com a ilha aberta."
    t = _pilha().ver(id)
    if not t:
        return f"Não existe a tarefa {id}."
    return f"{t['titulo']} [{t['estado']}]\n{t['resultado'] or t['andamento'] or t['descricao']}"[:4000]
