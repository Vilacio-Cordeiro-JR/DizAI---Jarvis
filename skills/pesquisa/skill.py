# SKILL — pesquisa: perguntas sobre fatos, com pesquisa na internet.

import re

import contexto_agente
from model.lembrancas.memoria import trazParticular
from model.ia.pesquisa import SemGroq

INSTRUCOES = """Você não guarda fatos do mundo com segurança. Para qualquer pergunta sobre fatos, pessoas, lugares, história, ciência,
produtos, preços, notícias, curiosidades ou "o que é", chame pesquisar, em vez de responder de memória.
Escreva a pergunta completa, porque quem pesquisa não vê esta conversa.
Não chame para conversa, opinião, o que está nesta conversa, nem para o que outra ferramenta sua resolve: hora, data,
conta, conversão, clima, distância, texto, notas, tela e PC."""

FERRAMENTAS = [{
    "type": "function",
    "function": {
        "name": "pesquisar",
        "description": "Pergunta um fato a um modelo na nuvem, que também procura na internet. Gasta um limite diário pequeno.",
        "parameters": {"type": "object", "properties": {
            "pergunta": {"type": "string", "description": "A pergunta completa, que se entenda sozinha."}},
            "required": ["pergunta"], "additionalProperties": False}}}]

# resolvem sem gastar nada: se a pergunta tem a ver com uma delas, ela vem primeiro
# (mais estrito que o QUANDO delas: "em que ano morreu?" é pesquisa, e não a skill de datas)
GRATIS = {
    "calculadora": r"\d+ *(%|por cento|[-+*/x] *\d|vezes|dividido|mais \d|menos \d)|raiz (quadrada )?de \d",
    "conversor_unidades": r"\bconvert|quant[oa]s? (km|quilometros|milhas|metros|quilos|gramas|litros|libras|graus)\b.*\d",
    "datas": r"que dia (e|foi|sera|cai|da semana)|quantos dias (falta|ate|entre|para)|proximo feriado",
    "horario": r"que horas|fuso",
    "previsao_do_tempo": r"previsao do tempo|\bclima\b|vai chover|vai fazer (sol|frio|calor)|temperatura (em|hoje|amanha|agora)",
}


def pesquisar(pergunta):
    groq, turno = contexto_agente.groq, contexto_agente.turno.get()
    if groq is None:
        return "Não fiz: a pesquisa não está disponível. Diga isso à pessoa, sem inventar a resposta."
    antes = {s for s, quando in GRATIS.items() if re.search(quando, turno.get("pedido", ""))} - turno.get("usadas", set())
    if antes and not turno.get("avisou"):
        turno["avisou"] = True
        return (f"Ainda não pesquisei. Antes, tente as skills {', '.join(sorted(antes))}, que não gastam o limite. "
                "Se nenhuma servir, chame pesquisar de novo, agora mesmo.")
    if not contexto_agente.nuvem.get() and trazParticular(pergunta, turno.get("pedido", "")):
        return "Não fiz: a pergunta leva algo particular que a pessoa não disse agora, e a pesquisa é na nuvem. Pergunte de novo sem isso."
    try:
        resposta = groq.perguntar(str(pergunta))
    except SemGroq as motivo:
        return f"Não fiz: {motivo}. Diga isso à pessoa, sem inventar a resposta."
    # numa tarefa, o resultado é material de trabalho; na conversa, já é a resposta
    return resposta if str(contexto_agente.chatId.get()).startswith("tarefa-") else contexto_agente.RespostaFinal(resposta)
