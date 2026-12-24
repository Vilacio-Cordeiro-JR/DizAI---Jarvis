# DESPEDIDA — "tchau", "até mais" ou um "valeu" seco fecham a conversa por voz na hora, sem chamar o modelo.
#
# Só vale se a frase inteira for despedida ou agradecimento: em "valeu, agora abre o Chrome" sobra um pedido, e ela segue
# para o modelo. Depois disso o agente dorme até ser chamado pelo nome. O resto ("boa noite" sozinho, "era só isso") quem
# decide é o modelo, pela skill fim_de_conversa.
#
# Para mudar as frases, edite as listas abaixo: em minúsculas e sem acento.

import re

from model.lembrancas import ultron
from model.texto import semAcento

from .nome import nomes

DIA = r"(?:amanha|segunda|terca|quarta|quinta|sexta|sabado|domingo|depois|mais tarde|semana que vem)"
TCHAU = (r"tchau", r"tchauzinho", r"xau", r"adeus", r"falou", r"fui", r"bye", r"ate mais", r"ate logo", r"ate breve", r"ate a proxima",
         rf"ate {DIA}", r"a gente se (?:fala|ve)", r"nos falamos", r"se cuida", r"(?:ja )?(?:vou|to) (?:indo|nessa|dormir)",
         r"(?:pode|vai|volta a|pode ir|pode voltar a) dormir")
VALEU = (r"valeu", r"vlw", r"valeuzao")
# o que pode vir junto sem virar outro assunto. "obrigado" sozinho não fecha
JUNTO = (r"obrigad[oa]", r"brigad[oa]", r"boa noite", r"boa tarde", r"bom dia", r"bom descanso", r"por hoje e so", r"por enquanto e so", r"e so isso", r"era so isso",
         r"so isso", r"ok", r"ta", r"ta bom", r"beleza", r"certo", r"show", r"entao", r"ai", r"mesmo", r"demais", r"muito", r"cara", r"mano",
         r"amigo", r"meu", r"viu", r"por tudo", r"agora", r"e", r"ah", r"opa", DIA)
RESPOSTA_TCHAU, RESPOSTA_VALEU = "Até mais!", "Tamo junto!"

MAX_PALAVRAS = 12      # mais que isso não é só uma despedida, e uma frase longa e repetida faria a busca demorar minutos

# "até amanhã" também responde a uma pergunta ("Até quando?"): depois de uma pergunta do agente, quem entende é o modelo
PRAZO = re.compile(rf"ate {DIA}")


def _frase(partes, nome):
    return re.compile(rf"(?:(?:{'|'.join((*partes, nomes(nome)))})(?: |$))+")


def despedida(texto, nome="", perguntou=False):
    """O que o agente responde antes de dormir, ou None se a frase não é só uma despedida. perguntou: a última fala dele foi pergunta."""
    frase = " ".join(re.findall(r"\w+", semAcento(texto)))
    if not frase or len(frase.split()) > MAX_PALAVRAS or not _frase((*TCHAU, *VALEU, *JUNTO), nome).fullmatch(frase) or perguntou and PRAZO.fullmatch(frase):
        return None
    if re.search(rf"\b(?:{'|'.join(TCHAU)})\b", frase):
        return ultron.dita(RESPOSTA_TCHAU)
    return ultron.dita(RESPOSTA_VALEU) if re.search(rf"\b(?:{'|'.join(VALEU)})\b", frase) else None
