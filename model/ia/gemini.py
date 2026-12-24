"""GEMINI — a API grátis do Google (AI Studio) como nuvem por papel, junto do modelo local (Ollama).

Papéis (cada um com o seu modelo, e cada modelo com a sua cota no plano grátis):
  router        escolhe as skills de cada pedido, lendo só o nome e uma linha de cada uma (Flash-Lite: mais folga)
  orquestrador  conversa e chama as ferramentas das skills escolhidas (Flash)
  complexo      tarefas em segundo plano e a equipe de subagentes (router.py, destino "gemini")
  reservas      se o Gemini falhar ou mandar esperar (qualquer espera), na hora a Groq; se ela falhar, o Ollama

A chave e os modelos vêm do painel (Modelos, Gemini) ou das variáveis de ambiente GEMINI_API_KEY, GEMINI_MODEL_ROUTER,
GEMINI_MODEL_ORCHESTRATOR e GEMINI_MODEL_COMPLEX (o painel vence).

A cota do plano grátis: RPM (pedidos por minuto), TPM (tokens por minuto) e RPD (pedidos por dia), por modelo e por
projeto (várias chaves do mesmo projeto dividem a mesma cota). O dia vira à meia-noite do Pacífico. O Google não diz
quanto sobrou: aqui se conta localmente, para não estourar, e um erro 429 diz o resto. Ninguém espera:
  - o minuto está cheio, ou o 429 é por minuto: este pedido vai para a reserva;
  - o 429 é do dia: o modelo fica esgotado até a virada, e tudo vai para a reserva até lá;
  - o Google caiu ou pendurou (5xx, timeout, conexão): o modelo fica de castigo, e tudo vai direto para a reserva.
Os números padrão (LIMITES) foram lidos em sites de terceiros em out-nov/2026; o Google manda conferir os do seu
projeto no AI Studio. Eles só servem para frear antes do 429, que é quem manda de verdade.
"""
import json
import os
import re
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from model import arquivo as disco
from model.segredos import limparMensagens

URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
PACIFICO = ZoneInfo("America/Los_Angeles")
VIRADA = "às 4h ou 5h, meia-noite no Pacífico"
ARQUIVO = Path(__file__).resolve().parents[2] / "dados" / "gemini_cota.json"
PAPEIS = {"router": ("GEMINI_MODEL_ROUTER", "gemini-3.5-flash-lite"),
          "orquestrador": ("GEMINI_MODEL_ORCHESTRATOR", "gemini-3.8-flash"),
          "complexo": ("GEMINI_MODEL_COMPLEX", "gemini-3.8-flash")}
ESPERAS = {"router": 3, "orquestrador": 8, "complexo": 90}     # segundos até desistir do Google e ir para a reserva
CASTIGO, CASTIGO_MAXIMO = 60, 600      # segundos sem tentar um modelo que caiu; dobra a cada queda seguida
# O Gemini recusa (erro 400) um histórico com chamadas de ferramenta sem assinatura, como as feitas pela Groq no lugar
# dele. Esta é a assinatura neutra que o Google documenta para esse caso.
SEM_ASSINATURA = {"google": {"thought_signature": "skip_thought_signature_validator"}}
# (padrão no nome do modelo, rpm, tpm, rpd). O primeiro que casar vale.
LIMITES = [(r"flash-lite", 15, 250_000, 500), (r"flash", 5, 250_000, 20), (r"", 5, 250_000, 20)]
ROTEAR = """Escolha as skills que um assistente precisa para atender a mensagem abaixo. Skills:
{catalogo}
Responda só com JSON: {{"skills": ["nome", ...]}}. Lista vazia se for só conversa. No máximo 4.

Mensagem: {texto}"""


class SemCota(Exception):
    """Nem o Gemini nem o modelo local puderam responder. O texto é para a pessoa.
    tipo: "minuto" (o limite por minuto), "dia", "caiu" (o serviço) ou "erro".  espera: segundos pedidos pelo serviço, se ele disse.
    Só o Escritório usa os dois, para saber se vale tentar de novo (controller/escritorio.py; a Groq também levanta esta)."""

    def __init__(self, texto, tipo="erro", espera=None):
        super().__init__(texto)
        self.tipo, self.espera = tipo, espera


def diaNoPacifico(agora=None):
    return (agora or datetime.now(PACIFICO)).astimezone(PACIFICO).date().isoformat()


def limites(modelo):
    return next((rpm, tpm, rpd) for padrao, rpm, tpm, rpd in LIMITES if re.search(padrao, modelo or ""))


def limitesTexto(modelo):
    """Os limites do plano grátis em uma linha, para o agente saber dizer. Os números são só os de LIMITES."""
    rpm, tpm, rpd = limites(modelo)
    return (f"Gemini ({modelo}): uns {rpm} pedidos por minuto, {tpm // 1000} mil tokens por minuto e {rpd} pedidos por dia, no projeto "
            f"inteiro (aproximado; o certo está em aistudio.google.com/rate-limit). O dia vira {VIRADA}")


def tokens(argumentos):
    """Estimativa: uns 4 caracteres por token, contando mensagens e ferramentas."""
    return len(json.dumps([argumentos.get("messages"), argumentos.get("tools")], ensure_ascii=False, default=str)) // 4 + 1


class Cota:
    """Conta os pedidos de cada modelo: no minuto (memória) e no dia do Pacífico (dados/gemini_cota.json)."""

    def __init__(self, arquivo=ARQUIVO, relogio=time.monotonic, hoje=diaNoPacifico):
        self.arquivo, self._relogio, self._hoje = Path(arquivo), relogio, hoje
        self._trava = threading.Lock()
        self._minuto = {}             # modelo -> deque[(instante, tokens)]
        self._dia = self._ler()

    def _ler(self):
        vazio = {"dia": "", "modelos": {}}
        try:
            return disco.ler(self.arquivo, vazio, lambda d: d["dia"] is not None and isinstance(d["modelos"], dict))
        except OSError:              # só uma contagem: se o arquivo não abre, o 429 do Google corrige
            return vazio

    def _gravar(self):
        try:
            disco.gravar(self.arquivo, self._dia, indent=2)
        except OSError:
            pass

    def _modelo(self, modelo):
        hoje = self._hoje()
        if self._dia["dia"] != hoje:                  # virou o dia no Pacífico: a cota volta
            self._dia = {"dia": hoje, "modelos": {}}
        return self._dia["modelos"].setdefault(modelo, {"pedidos": 0, "tokens": 0, "esgotado": False})

    def esgotado(self, modelo, folga=0):
        """folga: pedidos do dia que quem pergunta não pode gastar."""
        with self._trava:
            m = self._modelo(modelo)
            return m["esgotado"] or m["pedidos"] >= limites(modelo)[2] - folga

    def reservar(self, modelo, estimados):
        """Quantos segundos esperar para caber no minuto (0 = já). Não registra nada."""
        rpm, tpm, _ = limites(modelo)
        with self._trava:
            agora = self._relogio()
            janela = self._minuto.setdefault(modelo, deque())
            while janela and agora - janela[0][0] >= 60:
                janela.popleft()
            espera = 0.0
            if len(janela) >= rpm:
                espera = 60 - (agora - janela[len(janela) - rpm][0])
            usados = sum(t for _, t in janela)
            if usados + estimados > tpm:
                soma, i = usados, 0
                while i < len(janela) and soma + estimados > tpm:
                    soma -= janela[i][1]
                    i += 1
                espera = max(espera, 60 - (agora - janela[i - 1][0]) if i else 60)
            return max(0.0, espera)

    def registrar(self, modelo, gastos):
        with self._trava:
            self._minuto.setdefault(modelo, deque()).append((self._relogio(), gastos))
            m = self._modelo(modelo)
            m["pedidos"] += 1
            m["tokens"] += gastos
            self._gravar()

    def esgotar(self, modelo):
        with self._trava:
            self._modelo(modelo)["esgotado"] = True
            self._gravar()

    def resumo(self):
        with self._trava:
            self._modelo("_")
            self._dia["modelos"].pop("_", None)
            return {m: {**d, "limite": limites(m)[2]} for m, d in self._dia["modelos"].items()}


def _assinadas(mensagens):
    """Cópia das mensagens com a assinatura neutra nas chamadas sem assinatura. Mensagem com uma real vai igual: em
    chamadas paralelas o Gemini só assina a primeira."""
    return [{**m, "tool_calls": [{**c, "extra_content": SEM_ASSINATURA} for c in m["tool_calls"]]}
            if m.get("tool_calls") and not any(c.get("extra_content") for c in m["tool_calls"]) else m for m in mensagens]


def semAssinatura(mensagens):
    """Cópia sem a assinatura do raciocínio, que só serve para o modelo que a fez."""
    return [{**m, "tool_calls": [{k: v for k, v in c.items() if k != "extra_content"} for c in m["tool_calls"]]}
            if m.get("tool_calls") else m for m in mensagens]


def _caiu(erro):
    """O serviço está fora do ar ou pendurado? Os outros erros (400, 404, 429) são do pedido ou da cota."""
    codigo = getattr(erro, "status_code", None)
    return codigo >= 500 if codigo else isinstance(erro, OSError) or type(erro).__name__ in ("APIConnectionError", "APITimeoutError")


def _espera429(erro):
    """(é do dia?, segundos pedidos) a partir do erro 429 do Google."""
    texto = str(getattr(erro, "body", "") or "") + " " + str(erro)
    doDia = bool(re.search(r"PerDay|per.?day|daily", texto, re.I))
    m = re.search(r"retryDelay\W+(\d+(?:\.\d+)?)s", texto) or re.search(r"retry in (\d+(?:\.\d+)?)", texto, re.I)
    if m:
        return doDia, float(m.group(1))
    try:
        return doDia, float(erro.response.headers["retry-after"])
    except (AttributeError, KeyError, TypeError, ValueError):
        return doDia, None


class Gemini:
    def __init__(self, config, log=lambda texto, tipo="info": None, criarCliente=None, cota=None, dormir=time.sleep):
        self._config, self.log = config, log
        self._criarCliente, self._dormir = criarCliente, dormir
        self._cliente = (None, None)
        self.cota = cota or Cota()
        self.local = lambda: None      # () -> (cliente, modelo, contexto) do Ollama, ou None (controlador_ilha.py)
        self.groq = lambda: None       # () -> (cliente, modelo) da Groq, ou None: a primeira reserva
        self._castigos = {}            # modelo -> (até quando, duração) do disjuntor
        self._trava = threading.Lock()
        self.ultimo = ""               # quem respondeu por último, para o painel

    # ---- configuração ----
    def _dados(self):
        return self._config.get("gemini") or {}

    def chave(self):
        return (self._dados().get("chave") or os.getenv("GEMINI_API_KEY") or "").strip()

    def modelo(self, papel):
        variavel, padrao = PAPEIS[papel]
        return (self._dados().get(papel) or os.getenv(variavel) or padrao).strip()

    def problema(self, papel="orquestrador"):
        if not self.chave():
            return "falta a chave do Gemini (no painel, em Modelos, Gemini)"
        if self.cota.esgotado(self.modelo(papel)):
            return f"a cota de hoje do {self.modelo(papel)} acabou (volta {VIRADA})"
        return None

    def castigo(self, modelo):
        """Segundos que faltam para tentar de novo um modelo que caiu (0 = pode tentar)."""
        return max(0.0, self._castigos.get(modelo, (0, 0))[0] - self.cota._relogio())

    def _castigar(self, modelo):
        with self._trava:
            if not self.castigo(modelo):       # dois pedidos que caíram juntos contam como uma queda
                duracao = min(CASTIGO_MAXIMO, self._castigos.get(modelo, (0, CASTIGO / 2))[1] * 2)
                self._castigos[modelo] = (self.cota._relogio() + duracao, duracao)

    def _clienteAtual(self):
        chave = self.chave()
        if self._cliente[0] != chave:
            if self._criarCliente:
                novo = self._criarCliente()
            else:
                from model.ia.cerebro import OpenAI
                novo = OpenAI(base_url=URL, api_key=chave, timeout=90, max_retries=0)
            self._cliente = (chave, novo)
        return self._cliente[1]

    def listar(self):
        """Os modelos que a chave enxerga. Não gasta cota."""
        return sorted(m.id.removeprefix("models/") for m in self._clienteAtual().models.list().data)

    # ---- para o resto do agente: um cliente no formato da OpenAI ----
    def cliente(self, papel):
        """(cliente, modelo) para cerebro/router. Sem chave, None. Com a cota acabada, o cliente já usa o local."""
        if not self.chave():
            return None
        cliente = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
            create=lambda model=None, **argumentos: self.pedir(papel, argumentos, model))))
        # com o orquestrador fora, quem responde é a reserva: não vale gastar tempo com o router
        fora = self.castigo(self.modelo(papel)) or self.cota.esgotado(self.modelo(papel))
        cliente.rotear = self.rotear if papel == "orquestrador" and not fora else None
        cliente.gemini = True
        return cliente, self.modelo(papel)

    def pedir(self, papel, argumentos, modelo=None, reserva=True, folga=0):
        """Gemini; se ele falhar ou mandar esperar (qualquer espera), na hora a Groq; se a Groq falhar, o local.
        reserva=False: sem as reservas (o erro sobe como SemCota).  folga: pedidos do dia que este não pode gastar."""
        modelo = modelo or self.modelo(papel)
        argumentos = {**argumentos, "messages": limparMensagens(argumentos["messages"])}
        if argumentos.get("reasoning_effort") == "none":     # o Gemini 3 não desliga o raciocínio: o mínimo é "low"
            argumentos["reasoning_effort"] = "low"
        if not argumentos.get("tools"):
            argumentos.pop("tools", None)
        estimados = tokens(argumentos)
        acabou, tipo = self.cota.esgotado(modelo, folga), "erro"
        espera = 0 if acabou else self.cota.reservar(modelo, estimados)
        if acabou:
            tipo, espera = "dia", None
            motivo = f"cota de hoje do {modelo} acabou" + ("" if self.cota.esgotado(modelo) else f" (guardo {folga} pedidos para a conversa)")
        elif castigo := self.castigo(modelo):
            tipo, espera = "caiu", castigo
            motivo = f"o {modelo} caiu há pouco (tento de novo em {castigo:.0f} s)"
        elif espera:
            tipo = "minuto"
            motivo = f"limite por minuto do {modelo} (mandaria esperar {espera:.0f} s)"
        else:
            inicio = time.monotonic()
            try:
                resposta = self._clienteAtual().chat.completions.create(
                    model=modelo, timeout=ESPERAS[papel], **{**argumentos, "messages": _assinadas(argumentos["messages"])})
            except Exception as erro:
                if _caiu(erro):
                    self._castigar(modelo)
                motivo = self._motivo(erro, modelo)
                if getattr(erro, "status_code", None) == 429:
                    tipo, espera = "dia" if self.cota.esgotado(modelo) else "minuto", _espera429(erro)[1]
                elif _caiu(erro):
                    tipo, espera = "caiu", self.castigo(modelo)
            else:
                with self._trava:
                    self._castigos.pop(modelo, None)
                uso = getattr(resposta, "usage", None)
                self.cota.registrar(modelo, getattr(uso, "total_tokens", None) or estimados)
                self.ultimo = modelo
                self.log(f"Gemini ({papel}, {modelo}) respondeu em {time.monotonic() - inicio:.1f} s.", "debug")
                return resposta
        if not reserva:
            raise SemCota(motivo, tipo, espera or None)
        return self._naReserva(papel, argumentos, motivo)

    def _motivo(self, erro, modelo):
        codigo = getattr(erro, "status_code", None)
        if codigo == 429:
            doDia, pedida = _espera429(erro)
            if doDia:
                self.cota.esgotar(modelo)
                return f"cota de hoje do {modelo} acabou (erro 429)"
            return f"limite do {modelo} (erro 429" + (f", mandou esperar {pedida:.0f} s)" if pedida else ")")
        if codigo in (400, 401, 403) and re.search(r"api.?key|permission|unauthenticated", str(erro), re.I):
            return "a chave do Gemini foi recusada, confira no painel"
        if codigo == 404:
            return f"o modelo {modelo} não existe para esta chave (escolha outro no painel)"
        return f"o Gemini deu erro ({codigo or type(erro).__name__})"

    def _naReserva(self, papel, argumentos, motivo):
        """A Groq e depois o modelo local, sem esperar ninguém."""
        import contexto_agente
        semRaciocinio = {k: v for k, v in argumentos.items() if k != "reasoning_effort"}
        if semRaciocinio.get("messages"):
            semRaciocinio["messages"] = semAssinatura(semRaciocinio["messages"])
        groq = self.groq()
        if groq:
            cliente, modeloGroq = groq
            try:
                extra = {"reasoning_effort": "low"} if "gpt-oss" in (modeloGroq or "") else {}
                resposta = cliente.chat.completions.create(model=modeloGroq, **semRaciocinio, **extra)
                self.ultimo = f"{modeloGroq} (Groq, no lugar do Gemini)"
                self.log(f"Gemini ({papel}): {motivo}. Respondeu a Groq ({modeloGroq}).", "aviso")
                return resposta
            except Exception as erro:
                motivo += f"; a Groq também falhou ({getattr(erro, 'status_code', None) or type(erro).__name__})"
        local = self.local()
        if not local:
            self.log(f"Gemini ({papel}): {motivo}, e o modelo local não está disponível.", "erro")
            raise SemCota(f"nem o Gemini, nem a Groq, nem o modelo local puderam responder ({motivo})")
        cliente, modeloLocal, contexto = local
        self.log(f"Gemini ({papel}): {motivo}. Respondeu o modelo local ({modeloLocal}).", "aviso")
        with contexto():
            resposta = cliente.chat.completions.create(model=modeloLocal, **semRaciocinio,
                                                       **contexto_agente.semPensar(modeloLocal, True))
        self.ultimo = f"{modeloLocal} (local, no lugar do Gemini)"
        return resposta

    # ---- router: escolher as skills lendo só o nome e uma linha de cada ----
    def rotear(self, texto, catalogo):
        """catalogo: [(nome, descrição curta)]. Devolve os nomes escolhidos (set). Falhou: set() e o resto segue."""
        if not catalogo or self.cota.esgotado(self.modelo("router")):
            return set()
        nomes = {n for n, _ in catalogo}
        lista = "\n".join(f"- {n}: {d[:100]}" for n, d in catalogo)
        try:
            r = self.pedir("router", {"messages": [{"role": "user", "content": ROTEAR.format(catalogo=lista, texto=texto[:1500])}],
                                      "reasoning_effort": "low"}, reserva=False)   # falhou: as skills de sempre bastam
            m = re.search(r"\{.*\}", r.choices[0].message.content or "", re.S)
            escolhidas = set(json.loads(m.group(0)).get("skills") or []) & nomes if m else set()
        except Exception as erro:
            self.log(f"Gemini (router): não escolheu as skills ({erro}).", "debug")
            return set()
        self.log(f"Gemini (router): skills {', '.join(sorted(escolhidas)) or 'nenhuma'}.", "debug")
        return escolhidas

    def resumo(self):
        """Para o painel: quem é cada papel e o que já foi usado hoje (contagem deste PC)."""
        usados = self.cota.resumo()
        return {"temChave": bool(self.chave()), "chaveDoAmbiente": bool(os.getenv("GEMINI_API_KEY")) and not self._dados().get("chave"),
                "papeis": {p: self.modelo(p) for p in PAPEIS}, "ultimo": self.ultimo,
                "uso": [{"modelo": m, "pedidos": d["pedidos"], "limite": d["limite"], "esgotado": d["esgotado"]}
                        for m, d in sorted(usados.items())]}
