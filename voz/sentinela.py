# SENTINELA — o agente dormindo: ouve tudo, não chama modelo nenhum e decide só com regras.
#
#   frase sem o nome ──> é um comando exato (volume, música, abrir app...)? roda sem modelo (controller/instantaneo.py)
#                   └──> parece que era com ele? pergunta "Precisa de mim?" e espera uns segundos por um "sim"
#                   └──> senão: esquecida na hora. Não vai para log, ilha, memória nem modelo.
#
# "Parece que era com ele" junta sinais fracos, e só pergunta com dois ou mais:
#   - disse o nome no meio da frase ("o Jarvis travou")                      +2
#   - começou com algo parecido com o nome (a transcrição errou?)             +1
#   - tem cara de pedido a um assistente ("me lembra de", "abre o", "qual a previsão")   +1
#   - acabou de conversar com ele (menos de 90 s)                             +1
# Cada "não" ou silêncio depois da pergunta dobra a espera até a próxima (2 min, 4, 8... até 30).

import re
from difflib import SequenceMatcher

from model.texto import semAcento

from .nome import CHAMADOS, COMUNS, GRAFIAS, chave, nomes

PERGUNTA = "Precisa de mim?"
ESPERA_RESPOSTA = 12.0      # segundos esperando o "sim" depois de perguntar
LOGO_DEPOIS = 90.0          # segundos depois de uma conversa em que um pedido solto ainda pode ser com ele
INTERVALO = (120.0, 1800.0)  # segundos entre uma pergunta e outra: o primeiro, e o máximo depois de vários "não"
PONTOS = 2

PEDIDO = re.compile(
    r"^(?:(?:por favor|ei|oi|e|agora|entao|ai)\s+)*(?:"
    r"(?:abre|abra|abrir|fecha|feche|toca|toque|coloca|coloque|poe|ponha|bota|pesquisa|pesquise|procura|procure|busca|busque"
    r"|anota|anote|marca|marque|agenda|agende|manda|mande|envia|envie|escreve|escreva|digita|digite|mostra|mostre|calcula|calcule"
    r"|converte|converta|traduz|traduza|desliga|desligue|liga|ligue|aumenta|aumente|abaixa|abaixe|diminui|diminua|pausa|pause"
    r"|para de tocar|pula|repete|lembra|lembre)\b"
    r"|me (?:lembra|lembre|diz|diga|fala|fale|mostra|mostre|ajuda|ajude|avisa|avise|conta|conte)\b"
    r"|(?:que horas|que dia|qual (?:a|o) (?:previsao|clima|temperatura|tempo|hora|data)|como (?:vai|esta|ta) o tempo|vai chover|quanto (?:e|da|ta))\b)")
SIM = (r"(?:sim|preciso|pode|pode falar|quero|claro|isso|uhum|aham|opa|era|e sim|era sim|era com voce|com voce|fala|diga|pois nao)"
       r"(?:\s+(?:sim|preciso|sim preciso|era|por favor|{nomes}))*")          # {nomes}: o que vale agora (nome.py)
DEPOIS_DO_SIM = re.compile(r"^(?:sim|preciso|quero|claro|era)\b[\s,.;:!]*(?:(?:sim|preciso|era)\b[\s,.;:!]*)*")


def _palavras(texto):
    return re.findall(r"\w+", semAcento(texto))


def _limpo(texto):
    return " ".join(_palavras(texto))


def chamouNoFim(texto, nome, apelidos=()):
    """ "abre o Spotify, Jarvis" também é chamar: devolve o que veio antes do nome, ou None."""
    alvo, tamanho = chave(nome), len(re.findall(r"\w+", nome))
    palavras = list(re.finditer(r"\w+", texto))
    if not alvo or len(palavras) <= tamanho:
        return None
    ultima = semAcento("".join(p.group() for p in palavras[-tamanho:]))          # "Tia Benta" -> "tiabenta"
    if ultima == alvo or ultima in apelidos or ultima in GRAFIAS.get(alvo, ()) or (len(alvo) >= 5 and ultima[:1] == alvo[:1]
                                                    and SequenceMatcher(None, ultima, alvo).ratio() >= 0.8):
        antes = texto[:palavras[-tamanho].start()].strip(" ,.;:!?-…")
        return antes if re.search(r"\w", antes) else None
    return None


def pontos(texto, nome, apelidos=(), desdeConversa=1e9):
    """(pontos, motivo, ouviuONome) de a frase ser com o agente. Só regras: nada de modelo.
    ouviuONome: um dos sinais é o nome (ou algo parecido). Sem o Voice ID, só esses valem: a TV também faz pedidos."""
    alvo, tamanho = chave(nome), len(re.findall(r"\w+", nome))
    palavras = _palavras(texto)
    if not alvo or not palavras:
        return 0, "", False
    total, motivos = 0, []
    juntas = ["".join(palavras[i:i + tamanho]) for i in range(len(palavras) - tamanho + 1)]
    if {alvo, *apelidos, *GRAFIAS.get(alvo, ())} & {*palavras[1:], *juntas[1:]}:
        total, motivos = total + 2, motivos + ["disse o nome no meio da frase"]
    else:
        i = next((i for i, p in enumerate(palavras[:3]) if p not in CHAMADOS), None)
        inicio = juntas[i] if i is not None and i < len(juntas) else ""
        if len(alvo) >= 4 and len(inicio) >= 4 and inicio not in COMUNS and inicio[:1] == alvo[:1] and SequenceMatcher(None, inicio, alvo).ratio() >= 0.6:
            total, motivos = total + 1, motivos + ["começou com algo parecido com o nome"]
            palavras = palavras[i + tamanho:]                  # o pedido, se houver, vem depois do nome
    ouviuONome = total > 0
    if PEDIDO.search(" ".join(palavras)):
        total, motivos = total + 1, motivos + ["parece um pedido"]
    if desdeConversa < LOGO_DEPOIS:
        total, motivos = total + 1, motivos + ["logo depois de uma conversa"]
    return total, ", ".join(motivos), ouviuONome


def respostaSim(texto, nome=""):
    """A resposta a "Precisa de mim?" foi sim? Devolve (sim, o pedido que veio junto: "" se nenhum)."""
    t = _limpo(texto)
    if not t:
        return False, ""
    if len(t.split()) <= 12 and re.fullmatch(SIM.replace("{nomes}", nomes(nome)), t):
        return True, ""
    if m := DEPOIS_DO_SIM.match(semAcento(texto)):       # semAcento não muda o tamanho de um texto já composto (NFC)
        resto = texto[len(m.group(0)):].strip(" ,.;:!?-…")
        if re.search(r"\w", resto):
            return True, resto
    return False, ""


class Sentinela:
    """Guarda a pergunta em aberto e quanto esperar até a próxima."""

    def __init__(self):
        self.pendente = None        # {"frase", "ate"}: perguntou e espera a resposta
        self.proxima = 0.0          # antes disto, não pergunta de novo
        self._recusas = 0

    def podePerguntar(self, agora):
        return self.pendente is None and agora >= self.proxima

    def perguntou(self, frase, agora):
        self.pendente = {"frase": frase, "ate": agora + ESPERA_RESPOSTA}

    def esperando(self, agora):
        """Há uma pergunta esperando resposta? Uma vencida conta como "não"."""
        if self.pendente and agora > self.pendente["ate"]:
            self.recusou(agora)
        return self.pendente is not None

    def aceitou(self):
        frase, self.pendente, self._recusas, self.proxima = (self.pendente or {}).get("frase", ""), None, 0, 0.0
        return frase

    def recusou(self, agora):
        self.pendente = None
        self.proxima = agora + min(INTERVALO[0] * 2 ** self._recusas, INTERVALO[1])
        self._recusas += 1

    def chamado(self):
        """Chamaram pelo nome: a pergunta perde o sentido, e a espera volta ao começo."""
        self.pendente, self._recusas, self.proxima = None, 0, 0.0
