# SKILL — fim_de_conversa: o próprio agente percebe que a conversa por voz acabou e para de ouvir.

import contexto_agente

INSTRUCOES = """Numa conversa por voz, você decide quando ela acabou. Use a ferramenta encerrarConversa quando a pessoa se despedir,
agradecer sem pedir mais nada, disser que era só isso ou mandar você parar de ouvir. Em despedida,
escreva o seu tchau em poucas palavras. Não chame se ela fez uma pergunta, se você perguntou algo e espera a resposta, ou na dúvida."""

FERRAMENTAS = [{
    "type": "function",
    "function": {
        "name": "encerrarConversa",
        "description": "Encerra a conversa por voz. O agente volta a dormir até ser chamado pelo nome.",
        "parameters": {"type": "object", "properties": {
            "despedida": {"type": "string", "description": "O que você diz ao se despedir."}},
            "required": ["despedida"], "additionalProperties": False}}}]


def encerrarConversa(despedida=""):
    voz = contexto_agente.voz
    if not contexto_agente.local.get() or voz is None or not voz.conversando:
        return "Não há conversa por voz aberta com esta pessoa."
    voz.encerrarConversa(depoisDaResposta=True)
    return contexto_agente.RespostaFinal(despedida.strip() or "Até logo!")
