# CONVERSA DA ILHA — uma conversa só, com três modelos à escolha: "local", "groq" e "claude".
#
# local   o agente, com o modelo do painel (o Qwen, neste PC). É o principal, a não ser que o painel diga outro.
# groq    o mesmo agente, com as mesmas skills, pensando na nuvem (menos tela, imagens e arquivos).
# claude  o Claude Code deste PC, com as ferramentas e as permissões dele.
#
# Escolhe-se na lista da aba Conversa ou falando: "fala com o Claude", "usa a Groq", "volta pro local".
# Cada modelo só conhece o que foi dito a ele: trocar não manda a conversa de um para o outro.

import re

from model.lembrancas import ultron
from model.ia.modelos import curto
from voz.nome import nomes, normalizar

NOMES = {"local": "o modelo local", "groq": "a Groq", "gemini": "o Gemini", "claude": "o Claude"}
# como a pessoa diz e como a transcrição costuma escrever
_APELIDOS = {"claude": r"claude?|cloude?|clode|claudio|claudi", "groq": r"groq|grok|groc|grog|grock",
             "gemini": r"gemini|jemini|gemine",
             "local": r"local|qwen|modelo local|modelo principal|principal"}
_TROCA = re.compile(
    r"(?:agora |entao |por favor |pode )*"
    r"(?:us[ae]r?|troc(?:a|ar|que)|mud(?:a|ar|e)|pass(?:a|ar|e)|volt(?:a|ar|e)|fal(?:a|ar|e)|convers(?:a|ar|e)|cham(?:a|ar|e)|"
    r"(?:quero|deixa eu) (?:falar|conversar|usar))"
    r"(?: a (?:falar|conversar|usar))?(?: (?:me|pr[oa]|para|com|o|a|ao|no|na|modelo))*"
    r" (" + "|".join(f"(?:{a})" for a in _APELIDOS.values()) + r")(?: (?:agora|por favor|por gentileza|de novo))*")
_MODELO = re.compile(r"\b(?:" + "|".join(_APELIDOS.values()) + r")\b")
_CORTESIA = r"(?:por (?:favor|gentileza)|obrigad[oa]|valeu|{nomes}|agente|ok|oi|beleza)(?: (?:{nomes}|agente))?"      # {nomes}: o que vale agora (voz/nome.py)
_DESPEDIDA = re.compile(
    r"(?:(?:ok|valeu|obrigad[oa]|brigad[oa]|beleza|certo|entao|muito) )*"
    r"(?:tchau|ate (?:mais|logo|depois|amanha)|(?:era|e) so isso|por (?:hoje|enquanto) e so|encerra(?:r)? (?:a )?conversa|"
    r"pode (?:parar de ouvir|dormir))(?: .{0,20})?")


def _palavras(texto):
    return " ".join(re.findall(r"\w+", normalizar(texto)))


def modeloPedido(texto):
    """"fala com o Claude" -> "claude". None se a mensagem não é só um pedido de troca."""
    cortesia = _CORTESIA.replace("{nomes}", nomes())
    partes = [p for p in (_palavras(x) for x in re.split(r"[,.;:!?]+", texto)) if p and not re.fullmatch(cortesia, p)]
    if not partes:
        return None
    # "Ele está no Groq ainda, muda para o Claude": o que vem antes só pode falar do modelo de agora
    *antes, pedido = partes
    m = _TROCA.fullmatch(pedido)
    if not m or any(len(p.split()) > 8 or not _MODELO.search(p) for p in antes):
        return None
    return next(i for i, a in _APELIDOS.items() if re.fullmatch(a, m.group(1)))


def despediu(texto):
    return bool(_DESPEDIDA.fullmatch(_palavras(texto)))


class Conversa:
    """Decide quem responde cada mensagem local.  mudou(): a escolha mudou."""

    def __init__(self, agente, claude, groq, voz, mudou=lambda: None):
        self.agente, self.claude, self.groq, self.voz, self.mudou = agente, claude, groq, voz, mudou
        self.gemini = None
        self._soNestaConversa = False        # trocou falando: volta ao local quando a conversa por voz acabar
        self._porVoz = self._esperando = False
        agente.desvio = self.receber
        agente.ocupadoFora = lambda: claude.ocupado

    @property
    def modelo(self):
        return self.agente.modeloDaConversa

    def problema(self, modelo):
        if modelo == "groq":
            return self.groq.problema() or ""
        if modelo == "gemini":
            return (self.gemini.problema() if self.gemini else "o Gemini não está configurado") or ""
        if modelo == "claude":
            return "o Claude Code não está instalado neste PC" if not self.claude.comando() else \
                "falta entrar na sua conta" if self.claude.logado is False else ""
        return ""

    def opcoes(self):
        c = self.agente.cerebro
        local = c.modo == "local"
        nuvem = self.agente.cerebro.reserva()
        lista = [{"id": "local", "nome": "Local" if local else "Agente", "detalhe": "neste PC" if local else "nuvem",
                 "resumo": f"{c.modelo or 'sem modelo'}, neste PC" if local else c.descricao(), "problema": ""},
                {"id": "groq", "nome": "Groq", "detalhe": "nuvem",
                 "resumo": f"{curto(nuvem[1])}. Não vê a tela nem arquivos." if nuvem else "Não vê a tela nem arquivos.", "problema": self.problema("groq")},
                {"id": "gemini", "nome": "Gemini", "detalhe": "nuvem",
                 "resumo": "Cota grátis do Google. Sem cota, responde o local.", "problema": self.problema("gemini")},
                {"id": "claude", "nome": "Claude", "detalhe": "seu plano", "resumo": "Decisões, criação e código. Gasta o seu plano.",
                 "problema": self.problema("claude")}]
        for o in lista:
            if o["id"] == self.agente.modeloPrincipal:
                o["detalhe"] = "principal"
        return lista

    def escolher(self, modelo, porVoz=False):
        if modelo not in NOMES:
            return
        self.agente.modeloDaConversa = modelo
        self._soNestaConversa = porVoz and modelo != self.agente.modeloPrincipal
        if modelo == "claude":
            self.claude.atualizar()
        self.mudou()

    def conversaPorVozAcabou(self):
        if self._soNestaConversa:
            self.escolher(self.agente.modeloPrincipal)

    def nova(self, chats):
        for chat in chats:
            self.agente.cerebro.esquecer(chat)
        self._esperando = False
        self.claude.novaConversa()

    # ---- mensagens ----
    def receber(self, texto, porVoz):
        """Chamado pelo núcleo a cada mensagem local. True = já foi tratada aqui."""
        pedido = modeloPedido(texto)
        if pedido:
            problema = self.problema(pedido)
            if problema:
                self.agente.recado(f"Não dá para usar {NOMES[pedido]} agora: {problema}.", porVoz=porVoz, lembrar=False)
            else:
                self.escolher(pedido, porVoz)
                self.agente.recado(f"Pronto, agora quem responde é {NOMES[pedido]}.", porVoz=porVoz, lembrar=False,
                                   contar={"naNuvem": f"A pessoa pediu para trocar de modelo. Agora quem responde é {NOMES[pedido]}.", "exige": [NOMES[pedido].split()[-1]], "limite": 8})
            return True
        if self.modelo != "claude":
            return False
        if porVoz and despediu(texto):       # o Claude não controla a conversa por voz
            self.voz.encerrarConversa(depoisDaResposta=True)
            self.agente.recado(ultron.dita("Até logo!"), porVoz=True, lembrar=False)
            return True
        ocupado = self.claude.ocupado
        motivo = self.claude.enviar(f"(voz) {texto}" if porVoz else texto)
        if motivo:
            self.agente.recado(f"Não enviei: {motivo}", porVoz=porVoz, lembrar=False)
        if not ocupado:
            self._porVoz, self._esperando = porVoz, not motivo
        return True

    def claudeRespondeu(self, texto):
        self._esperando = False
        self.voz.responder(texto, self._porVoz)

    def claudeMudou(self, resumo):
        if self._esperando and resumo["erro"] and not resumo["ocupado"]:
            self._esperando = False
            self.agente.recado(f"O Claude não respondeu: {resumo['erro']}", porVoz=self._porVoz, lembrar=False)
