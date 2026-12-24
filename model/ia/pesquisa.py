# GROQ — responde perguntas pontuais e pesquisa na internet, quando nenhuma skill do agente resolve.
#
# Usa a chave da seção "nuvem" do painel. Dois usos: a skill pesquisa (perguntar) e a conversa
# inteira, quando a pessoa escolhe a Groq ou há um jogo na placa de vídeo (reserva). A conta grátis conta o limite de cada modelo em separado,
# então, se um estiver no limite, o outro responde. O limite que aperta é o de tokens por dia (LIMITES), umas 45 pesquisas.

import re
import time
from datetime import datetime
from types import SimpleNamespace

import contexto_agente
from model import segredos
from model.ia.gemini import SemCota, _caiu
from model.ia.modelos import daNuvem, escolha

# Plano grátis, por modelo e por organização (console.groq.com/docs/rate-limits, lido em 2026-12-22). A página não deixa claro de que
# plano é a tabela, então é um freio conservador: quem manda são os cabeçalhos x-ratelimit-* de cada resposta (direto()).
LIMITES = {"rpm": 10, "rpd": 100, "tpm": 8_000, "tpd": 200_000}
RESERVA = ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]
JEITO = ("Responda em português do Brasil, em texto simples, sem listas, tabelas, links nem citações. "
         "Vá direto ao ponto, em até {frases} frases. O que você sabe de memória está desatualizado em mais de um ano: "
         "para notícias, esportes, cargos, preços, versões, \"último\", \"atual\" e afins, pesquise na internet antes de responder. "
         "Se não achar, diga que não achou. Agora são {agora}.")


class SemGroq(Exception):
    """O texto é para a pessoa."""


def limitesTexto():
    return (f"Groq: uns {LIMITES['rpm']} pedidos por minuto, {LIMITES['rpd']} por dia, {LIMITES['tpm'] // 1000} mil tokens por minuto e "
            f"{LIMITES['tpd'] // 1000} mil por dia, em cada modelo")


def _segundos(texto):
    """O tempo dos cabeçalhos da Groq ("2m59.56s", "7.66s", "120ms") em segundos."""
    return sum(float(n) * {"d": 86400, "h": 3600, "m": 60, "s": 1, "ms": 0.001}[u] for n, u in re.findall(r"([\d.]+)(ms|[dhms])", texto or ""))


def limpar(texto):
    texto = re.sub(r"【[^】]*】", "", texto or "").replace("**", "")
    return re.sub(r"[ \t]+([.,;:!?])", r"\1", re.sub(r"[   ]+", " ", texto)).strip()


class Groq:
    ESPERA_MAXIMA = 35

    def __init__(self, config, criarCliente=None):
        self._config, self._criarCliente = config, criarCliente
        self._cliente = (None, None)
        self._sobra = {}        # modelo -> {"dia": (pedidos que sobram, até quando vale), "minuto": (tokens que sobram, até quando)}
        self.outros = {}        # quem pode consultar no lugar da nuvem: {"claude": função(texto), "local": função(texto)}

    def _dados(self):
        d = (self._config.get("llm") or {}).get("nuvem") or {}
        return d.get("url") or "", d.get("chave") or "", d.get("modelo") or ""

    def problema(self):
        url, chave, modelo = self._dados()
        return None if url and chave and modelo else "falta a chave da Groq (no painel, em Modelos, Nuvem)"

    def _clienteAtual(self):
        dados = self._dados()
        if self._cliente[0] != dados[:2]:
            if self._criarCliente:
                novo = self._criarCliente()
            else:
                from model.ia.cerebro import OpenAI
                novo = OpenAI(base_url=dados[0], api_key=dados[1], timeout=60, max_retries=0)
            self._cliente = (dados[:2], novo)
        return self._cliente[1]

    def listar(self):
        """Os modelos que o serviço oferece. Não gasta nada."""
        return [m.id for m in self._clienteAtual().models.list().data]

    def reserva(self, modelo=None, trocar=True):
        """(cliente, modelo) da nuvem, ou None.  trocar: no limite de um modelo, usar o outro."""
        if self.problema():
            return None
        modelos = self._modelos(modelo)[1] if trocar else [modelo]
        if not modelos[0]:
            return None

        def create(model, **argumentos):
            argumentos["messages"] = segredos.limparMensagens(argumentos["messages"])
            for m in modelos[:-1]:
                try:
                    return self._clienteAtual().chat.completions.create(model=m, **argumentos)
                except Exception as erro:
                    if getattr(erro, "status_code", None) != 429:
                        raise
            return self._clienteAtual().chat.completions.create(model=modelos[-1], **argumentos)
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))), modelos[0]

    def modelo(self):
        return self._dados()[2]

    def problemaNoDia(self, folga=0):
        """O motivo de este modelo não poder mais hoje, pelo que os cabeçalhos disseram da última vez, ou None."""
        dia, ate = self._sobra.get(self.modelo(), {}).get("dia", (None, 0))
        if dia is not None and dia <= folga and time.monotonic() < ate:
            return ("os pedidos de hoje da Groq acabaram" + (f" (guardo {folga} para a conversa)" if dia else "")
                    + f"; voltam em {self._em(ate - time.monotonic())}")

    @staticmethod
    def _em(segundos):
        return f"{segundos / 3600:.0f} h" if segundos >= 5400 else f"{max(1, segundos / 60):.0f} min"

    def direto(self, argumentos, precisa=0, folga=0):
        """Um pedido só ao modelo do painel, sem trocar de modelo nem tentar de novo: quem espera é quem chama (controller/escritorio.py).
        precisa: tokens que o pedido pode gastar.  folga: pedidos do dia que este não pode gastar.  Levanta SemCota."""
        if self.problema():
            raise SemCota(self.problema())
        modelo = self.modelo()
        if motivo := self.problemaNoDia(folga):
            raise SemCota(motivo, "dia")
        tokens, ate = self._sobra.get(modelo, {}).get("minuto", (None, 0))
        if tokens is not None and tokens < precisa and time.monotonic() < ate:
            raise SemCota("limite por minuto da Groq", "minuto", ate - time.monotonic())
        try:
            crua = self._clienteAtual().chat.completions.with_raw_response.create(
                **{**argumentos, "model": modelo, "messages": segredos.limparMensagens(argumentos["messages"]),
                   **contexto_agente.semPensar(modelo, False)})
        except Exception as erro:
            codigo, texto = getattr(erro, "status_code", None), str(erro)
            if codigo == 413 or codigo == 429 and "too large" in texto.lower():
                raise SemCota(f"o pedido não cabe nos {LIMITES['tpm'] // 1000} mil tokens por minuto da Groq") from erro
            if codigo == 429:
                try:
                    espera = float(erro.response.headers["retry-after"])
                except (AttributeError, KeyError, TypeError, ValueError):
                    espera = None
                if re.search(r"per day|\b[RT]PD\b", texto, re.I):
                    raise SemCota("a cota de hoje da Groq acabou" + (f"; volta em {self._em(espera)}" if espera else ""), "dia") from erro
                raise SemCota("limite por minuto da Groq", "minuto", espera) from erro
            if codigo in (401, 403):
                raise SemCota("a chave da Groq foi recusada, confira no painel") from erro
            if _caiu(erro):
                raise SemCota(f"a Groq não respondeu ({codigo or type(erro).__name__})", "caiu") from erro
            raise SemCota(f"a Groq deu erro ({codigo or type(erro).__name__})") from erro
        agora, sobra = time.monotonic(), {}
        for nome, tipo in (("dia", "requests"), ("minuto", "tokens")):       # na Groq, os pedidos são do dia e os tokens, do minuto
            try:
                sobra[nome] = int(crua.headers[f"x-ratelimit-remaining-{tipo}"]), agora + _segundos(crua.headers[f"x-ratelimit-reset-{tipo}"])
            except (KeyError, TypeError, ValueError):
                pass
        self._sobra[modelo] = sobra
        return crua.parse()

    def _modelos(self, primeiro=None):
        """(é a Groq?, os modelos a tentar, em ordem)."""
        url, _, modelo = self._dados()
        ehGroq = "groq.com" in url
        primeiro = primeiro or modelo
        return ehGroq, [primeiro] + [m for m in RESERVA if ehGroq and m != primeiro]

    def perguntar(self, texto, frases=3):
        quem = escolha(self._config, "consultas")
        if quem in self.outros:
            return self.outros[quem](texto)
        if self.problema():
            raise SemGroq(self.problema())
        ehGroq, modelos = self._modelos(daNuvem(quem))
        mensagens = [{"role": "system", "content": JEITO.format(frases=frases, agora=f"{datetime.now():%d/%m/%Y, %H:%M}")},
                     {"role": "user", "content": segredos.limpar(texto)}]
        for tentativa in range(2):
            esperas = []
            for m in modelos:
                extra = {"reasoning_effort": "low"} if "gpt-oss" in m else {}
                if ehGroq and "gpt-oss" in m:
                    extra["tools"] = [{"type": "browser_search"}]
                try:
                    r = self._clienteAtual().chat.completions.create(model=m, messages=mensagens, **extra)
                    resposta = limpar(r.choices[0].message.content)
                    if resposta:
                        return resposta
                except Exception as erro:
                    codigo = getattr(erro, "status_code", None)
                    if codigo in (401, 403):
                        raise SemGroq("a chave da Groq foi recusada, confira no painel") from erro
                    if codigo is None:
                        raise SemGroq("não achei a Groq, confira a internet") from erro
                    if codigo == 429:
                        esperas.append(self._espera(erro))
                    # outros erros (modelo fora do ar, pergunta grande demais): tenta o próximo modelo
            if tentativa or not esperas or min(esperas) > self.ESPERA_MAXIMA:
                break
            time.sleep(min(esperas) + 0.5)
        raise SemGroq("o limite grátis da Groq acabou por agora" if esperas else "a Groq não respondeu")

    @staticmethod
    def _espera(erro):
        try:
            return float(erro.response.headers["retry-after"])
        except (AttributeError, KeyError, TypeError, ValueError):
            return 5

