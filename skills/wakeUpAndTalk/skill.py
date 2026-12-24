# SKILL — wakeUpAndTalk: abre uma conversa por voz neste PC.

import contexto_agente

INSTRUCOES = """Mensagens que começam com "(voz)" foram faladas, e a sua resposta será lida em voz alta.
Nelas, responda como numa conversa: uma a três frases curtas, sem listas, tabelas, código, links nem emojis.
A transcrição pode ter erros: entenda pelo sentido e, se não der, peça para repetir.
Às vezes vem junto uma nota do sistema sobre a fala. Ela muda o que você responde, e não é assunto da conversa:
- continuação do pedido anterior: as duas partes são um pedido só. Faça e responda o pedido inteiro, sem repetir o que já foi feito.
- a pessoa corrigiu você: vale a versão corrigida. Diga direto o resultado certo.
- a pessoa cortou a sua fala: responda ao que ela disse agora. Só volte ao que faltou se ela pedir, e a partir de onde parou.
- a frase parou no meio: não use ferramentas, só pergunte o que falta ("Ligar para quem?").
Em todos, não peça desculpas, não comente a pausa nem a interrupção, e não recomece do zero.
Se a fala claramente não era para você (outra pessoa, TV, música), responda só [SILENCIO]."""

FERRAMENTAS = [{
    "type": "function",
    "function": {
        "name": "iniciarConversa",
        "description": "Começa uma conversa por voz com quem está neste PC. Use só quando a pessoa pedir, por escrito, para conversar por voz.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}}]


def iniciarConversa():
    if not contexto_agente.local.get():
        return "Não fiz: só quem está neste PC pode abrir a conversa por voz."
    voz = contexto_agente.voz
    # com a resposta em áudio ligada, quem cumprimenta é a própria resposta
    motivo = voz.iniciarConversa(None if voz.resumo()["lerEscritas"] else "Oi! Pode falar.") if voz else "a ilha não está aberta."
    return f"Não consegui: {motivo}" if motivo else "Conversa por voz aberta."
