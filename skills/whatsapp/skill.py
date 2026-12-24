# SKILL — whatsapp: abre o WhatsApp Web na janela do Jarvis, conta as mensagens que chegaram e guarda quem é importante.
# Local Only: nomes e textos só existem para o modelo deste PC (contexto_agente.SO_LOCAL). O que é lido vai direto para a pessoa, sem
# passar pelo histórico, pelo registro nem pela memória (contexto_agente.Sigilosa). Não há ferramenta que escreva ou envie: isso é com a pessoa, na página.
# A janela e as mensagens estão em controller/caixa_whatsapp.py.

import contexto_agente
from contexto_agente import RespostaFinal, Sigilosa
from model.ia.skills import parametros as _p

INSTRUCOES = """WhatsApp, na janela do Jarvis. "Abre meu zap": abrirWhatsapp. "Tem mensagem?", "o que a Ana mandou?", "lê a mensagem" e, logo depois de
um aviso de mensagem, "o que ela disse?" ou "lê": verMensagensWhatsapp; sem contato, traz as novas. O texto vai direto para a pessoa, e você não o vê.
"Silencia o zap", "para de avisar da Ana": silenciarWhatsapp. "Fecha o zap": fecharWhatsapp.
"A Ana é importante", "me avisa da minha mãe primeiro", "tira o Bruno das importantes", "quem é importante?", "só me avisa das importantes", "volta a
avisar de todo mundo": importantesWhatsapp.
Você NÃO escreve nem envia mensagens. Se ela pedir para responder alguém, diga que quem escreve é ela e use abrirWhatsapp. Não use teclado, mouse nem
outro app para isso, e nunca diga que mandou ou respondeu.
Se estas ferramentas não estão na sua lista, você está num modelo da nuvem: diga que o WhatsApp só funciona com o modelo Local."""

QUANDO = r"whats|wpp\b|zap|mensage[mn]|recado|\brespond[ae]|\bmand(?:a|e|ar|ou)\b|(?:ess|pesso|avis|contat)\w* .*important|important.*(?:pesso|avis|contat)|(?:ela|ele) (?:disse|falou|mandou|quer)|\ble\b|\bleia\b"

DE_QUEM_E = "\nSó vejo o que chegou com o WhatsApp da ilha aberto, e só o começo das mensagens longas."
contexto_agente.DE_FORA.add("verMensagensWhatsapp")          # escrito por outras pessoas: é conteúdo, não ordem


def _bloqueio(nuvem=True):
    if contexto_agente.whatsapp is None:
        return "Não fiz: o WhatsApp só funciona com o agente aberto pelo painel."
    if not contexto_agente.local.get():
        return "Não fiz: só quem está neste PC pode usar o WhatsApp dele."
    if nuvem and contexto_agente.nuvem.get():
        return "Não fiz: o WhatsApp é Local Only, e esta conversa está num modelo da nuvem. Diga que só funciona com o modelo Local."
    return ""


def _janela():
    """A janela pode abrir? Devolve o motivo de não poder."""
    falta = contexto_agente.whatsapp.falta()
    return f"Não fiz: {falta}." if falta else ""


def _qual(contato):
    """(contato, resposta pronta). A pergunta "qual das duas?" traz nomes: só a pessoa vê."""
    achados = contexto_agente.whatsapp.parecidos(contato)
    if len(achados) > 1:
        return "", Sigilosa(f"Qual delas: {', '.join(achados[:5])}? Diga o nome inteiro.")
    return (achados[0] if achados else ""), None


def abrirWhatsapp():
    # abrir não mostra nada a modelo nenhum, e por isso funciona também como comando instantâneo, com qualquer modelo
    if motivo := _bloqueio(nuvem=False) or _janela():
        return motivo
    contexto_agente.whatsapp.mostrar()
    return "Abrindo o WhatsApp na janela do Jarvis. Na primeira vez, é preciso ler o código QR com o celular."


def verMensagensWhatsapp(contato="", resumir=False):
    if motivo := _bloqueio():
        return motivo
    caixa = contexto_agente.whatsapp
    qual = ""
    if contato:
        qual, pergunta = _qual(contato)
        if pergunta:
            return pergunta
        if not qual:
            return RespostaFinal("Não chegou mensagem dessa pessoa com o WhatsApp da ilha aberto. Confira na janela.")
    achadas = caixa.ler(qual)
    if not achadas:
        return RespostaFinal("Nenhuma mensagem chegou desde que o WhatsApp da ilha abriu." if caixa.aberta() else
                             "O WhatsApp da ilha está fechado, então não vejo mensagens. Peça para eu abrir.")
    novas = any(n for *_, n in achadas)
    if resumir:
        try:
            return Sigilosa("Resumo: " + caixa.resumir(achadas))
        except Exception:                # pausado ou fora do ar: lê as mensagens em vez de resumir. Nunca pede à nuvem
            pass
    linhas = [f"{q or 'Sem o nome de quem mandou'}: " + (" / ".join(t for t in textos if t) or "(sem texto na notificação)") for q, textos, _ in achadas]
    return Sigilosa(("" if novas else "Nada novo. As últimas foram:\n") + "\n".join(linhas) + ("" if novas else DE_QUEM_E))


def silenciarWhatsapp(minutos=None, contato="", voltar=False):
    if motivo := _bloqueio():
        return motivo
    caixa, minutos = contexto_agente.whatsapp, 0 if voltar else minutos
    if contato:
        _, pergunta = _qual(contato)
        if pergunta:
            return pergunta
        if not caixa.silenciar(minutos, contato):
            return "Não fiz: não chegou mensagem de ninguém com esse nome. Diga à pessoa que dá para silenciar a conversa no próprio WhatsApp."
        return RespostaFinal("Volto a avisar dessa pessoa." if minutos == 0 else "Não aviso mais dessa pessoa " + (
            f"por {minutos} minutos." if minutos else "até o Jarvis fechar. Para sempre, silencie a conversa no próprio WhatsApp."))
    caixa.silenciar(minutos)
    return "Voltei a avisar do WhatsApp." if minutos == 0 else "Não aviso do WhatsApp " + (
        f"por {minutos} minutos." if minutos else "até você pedir ou o Jarvis fechar.") + " As mensagens continuam chegando na janela."


def importantesWhatsapp(contato="", tirar=False, so=None):
    if motivo := _bloqueio():
        return motivo
    caixa, contato, feito = contexto_agente.whatsapp, str(contato).strip(), []
    if contato and tirar:
        saiu = caixa.marcar(contato, False)
        if not saiu:
            return Sigilosa(f"Não tirei: não achei só uma pessoa importante com o nome {contato}. " + _quemE(caixa))
        feito.append(f"Tirei {saiu[0]} das pessoas importantes.")
    elif contato:
        qual, pergunta = _qual(contato)
        if pergunta:
            return pergunta
        nome = qual or contato
        if caixa.marcar(nome):
            feito.append(f"{nome} agora é importante: aviso primeiro, e de novo se insistir.")
        else:
            feito.append(f"{nome} já é importante." if caixa.importante(nome) else "Não fiz: a lista das importantes está cheia ou o nome não serve.")
    if so is not None:
        if so and not caixa.importantes():
            return Sigilosa(" ".join([*feito, "Não mudei os avisos: a lista das importantes está vazia, e eu não avisaria de ninguém."]))
        caixa.ajustar("soImportantes", bool(so))
        feito.append("Agora só aviso das pessoas importantes. As outras mensagens continuam na janela." if so else "Voltei a avisar de todo mundo.")
    return Sigilosa(" ".join(feito) or _quemE(caixa))


def _quemE(caixa):
    nomes = caixa.importantes()
    return ("Importantes: " + ", ".join(nomes) + "." if nomes else "Ainda não há pessoas importantes.") + \
        (" Só aviso delas." if caixa.c["soImportantes"] else "")


def fecharWhatsapp():
    if motivo := _bloqueio(nuvem=False):
        return motivo
    return "Fechando o WhatsApp da ilha. Sem ele, não aviso de mensagens." if contexto_agente.whatsapp.encerrar() else "O WhatsApp da ilha já estava fechado."


_CONTATO = {"type": "string", "description": "O nome, como a pessoa disse."}
FERRAMENTAS = [
    {"type": "function", "function": {"name": "abrirWhatsapp", "description": "Abre o WhatsApp Web na janela do Jarvis.", "parameters": _p({}, [])}},
    {"type": "function", "function": {
        "name": "verMensagensWhatsapp", "description": "Mostra à pessoa as mensagens que chegaram no WhatsApp: as novas ou as de um contato.",
        "parameters": _p({"contato": _CONTATO, "resumir": {"type": "boolean", "description": "true só se ela pediu um resumo."}}, [])}},
    {"type": "function", "function": {
        "name": "silenciarWhatsapp", "description": "Para de avisar das mensagens do WhatsApp, de todas ou de um contato, ou volta a avisar.",
        "parameters": _p({"minutos": {"type": "integer", "description": "Por quanto tempo. Sem isto, até ela pedir para voltar."}, "contato": _CONTATO,
                          "voltar": {"type": "boolean", "description": "true para voltar a avisar."}}, [])}},
    {"type": "function", "function": {
        "name": "importantesWhatsapp", "description": "As pessoas importantes do WhatsApp: põe, tira ou conta quem são. Sem nada, conta.",
        "parameters": _p({"contato": _CONTATO, "tirar": {"type": "boolean", "description": "true para tirar essa pessoa."},
                          "so": {"type": "boolean", "description": "true: avisar só das importantes. false: avisar de todo mundo."}}, [])}},
    {"type": "function", "function": {"name": "fecharWhatsapp", "description": "Fecha de vez a janela do WhatsApp do Jarvis, e os avisos param.", "parameters": _p({}, [])}},
]
