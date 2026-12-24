"""DISPENSA — com a personalidade Ultron, o que perguntava só para não gastar o plano à toa começa sem perguntar.

Dispensa: passar uma tarefa ao Claude (router.py), abrir a equipe (escritorio.py), criar mídia com o Claude (midia.py) e mandar uma
mensagem no app do Claude da própria pessoa (skills/_comum/app_claude.py).
Nunca dispensa: cada edição e cada comando do Claude Code, e-mail, mensagem ou tarefa para outros, apagar, comprar, mexer na memória,
o controle perigoso do PC e a ferramenta de fora paga. Esses nem passam por aqui. Os limites de uso também continuam.

Quem decide é o momento em que a pessoa pede. A tarefa guarda a decisão no campo "dispensada", porque quem a executa é outra thread, sem
o contexto da conversa. O campo sobrevive a pausar, a reabrir e a mudar de personalidade.
"""
import re

import contexto_agente
from model.lembrancas import ultron
from model.texto import semAcento

# As skills que não trazem texto de fora: só estas podem ter sido usadas antes, no mesmo pedido. É a lista das que podem, e não a das
# proibidas, para uma skill nova ou importada cair na pergunta. contexto_agente.turno["usadas"] guarda nomes de skills, e não de ferramentas.
DAQUI = {"agent_router", "anotacoes", "aplicativos", "calculadora", "calendario", "claude_app", "codar", "conversor_unidades", "cronometro", "datas",
         "documentos", "escritorio", "fim_de_conversa", "horario", "localidade", "midia", "monitor_pc", "mouse", "previsao_do_tempo", "teclado",
         "texto", "utilidades", "wakeUpAndTalk"}
QUER_VER = re.compile(r"\b(?:pergunt|confirm|mostr)\w*[^.?!]{0,25}\b(?:antes|primeiro|comigo)\b|\bantes\b[^.?!]{0,40}\bme (?:pergunt|confirm|mostr)")
PEDIU = re.compile(r"claude|cloud|escritorio|office|\bequipe|\bagentes?\b|\bprompt|\btarefa|\bcod(?:a|e|ar|igo)\b|\bprogram|\bimagem|\bvideo|\b3d\b"
                   r"|\b(?:cri[ae]r?|fa[zc]a?|fazer|mont[ae]r?|desenh[ae]r?|ger[ae]r?|escrev[ae]r?|corrig\w*|refator\w*)\b")
RETOMADO = "pode seguir com o que eu tinha pedido:"          # nucleo.py refaz assim um pedido parado, e o que ele já tinha lido não aparece aqui


def vale():
    """Este pedido pode começar sem o cartão? Na dúvida, não. Só faz sentido na thread da conversa, enquanto a ferramenta roda."""
    if not ultron.ligado() or not contexto_agente.local.get():        # outro modo, ou quem pede está no servidor
        return False
    pedido = semAcento(contexto_agente.pedido.get()).removeprefix("(voz)").strip()
    if not pedido or pedido.startswith(RETOMADO) or QUER_VER.search(pedido):      # sem frase da pessoa: é uma tarefa em segundo plano
        return False
    turno = contexto_agente.turno.get()
    if turno.get("usadas") is None or not turno["usadas"] <= DAQUI:      # um texto de fora lido antes não pode disparar um gasto
        return False
    return turno.get("deAntes", set()) <= DAQUI or bool(PEDIU.search(pedido))        # lido numa fala anterior: só se esta pede o trabalho


def criarTarefa(pilha, *argumentos, dispensada=None, **campos):
    """pilha.criar, com a decisão guardada na tarefa. A trava segura a pilha: a tarefa não começa antes de ter a marca."""
    if not (vale() if dispensada is None else dispensada):
        return pilha.criar(*argumentos, **campos)
    with pilha._trava:
        id = pilha.criar(*argumentos, **campos)["id"]
        pilha._achar(id)["dispensada"] = True
        pilha._gravar()
        return pilha.ver(id)


def avisar(ponte, log, titulo, texto):
    """Sem o cartão, a pessoa ainda precisa saber: um aviso curto na ilha e uma linha no registro."""
    log(f"Sem perguntar, no modo Ultron: {titulo}. {texto}")
    if ponte is not None:
        ponte.avisar("AVISO", {"origem": "agente", "titulo": titulo, "texto": texto})
