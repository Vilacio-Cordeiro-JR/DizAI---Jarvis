# MEMÓRIA — o que o agente sabe sobre quem usa este PC, entre uma conversa e outra (um RAG local).
#
# Cada lembrança é uma frase curta ("Bianca mora em Curitiba"), guardada em dados/memoria.json com o vetor dela.
# O vetor vem de um modelo pequeno de embeddings no Ollama (EmbeddingGemma, uns 600 MB), na CPU, para não
# disputar a placa de vídeo com o Qwen. A cada mensagem da conversa, as lembranças mais parecidas com ela
# vão junto, em "Agora", com algumas ligadas a elas. Assim o modelo não precisa reler conversas antigas.
#
# As lembranças entram de três jeitos: você pede ("lembra que..."), uma conversa acaba e vira lembrança
# (memoria_curta.py), ou você escreve na aba Memória do painel. Quem lê a conversa é sempre o modelo local.
#
# Cada lembrança é particular ou não (Memoria.particular). As particulares só existem para o modelo local: quem consulta
# para um modelo da nuvem passa nuvem=True, que é o padrão, e elas não entram no resultado nem servem de ponte.
#
# As que nascem com o modo Ultron ligado (ultron.py) levam a marca "ultron". Valem como as outras; a marca serve para o cérebro do
# painel mostrá-las em carmesim, para medir a influência dele e para esquecê-las de uma vez (esquecerUltron).
#
# Ao lado dela há o DEV RAG (MemoriaDev), com arquivo próprio, só para código: como a pessoa programa, e não quem ela é.

import json
import math
import re
import threading
import urllib.request
from datetime import datetime
from itertools import combinations
from pathlib import Path

from model import arquivo as disco
from model.ia import modelo_local
from model.lembrancas import ultron
from model.segredos import limpar
from model.texto import semAcento

ARQUIVO = Path(__file__).resolve().parents[2] / "dados" / "memoria.json"
MODELO = "embeddinggemma:300m"
TIPOS = ("pessoa", "preferencia", "rotina", "projeto", "fato", "comportamento")
atual = None            # a memória do agente em uso, para as skills (memoria.atual)
dev = None              # e o DEV RAG dele (memoria.dev)


class Embutidor:
    """Texto -> vetor, pelo Ollama. O EmbeddingGemma pede um prefixo diferente para perguntas e para documentos."""

    def __init__(self, url="http://127.0.0.1:11434", modelo=MODELO):
        self.raiz = modelo_local.endereco(url).rstrip("/").removesuffix("/v1")
        self.modelo = modelo

    def __call__(self, textos, pergunta=False):
        if "embeddinggemma" in self.modelo:
            textos = [("task: search result | query: " if pergunta else "title: none | text: ") + t for t in textos]
        corpo = json.dumps({"model": self.modelo, "input": textos, "keep_alive": "30m", "options": {"num_gpu": 0}}).encode()
        with urllib.request.urlopen(urllib.request.Request(self.raiz + "/api/embed", corpo), timeout=120) as r:
            return [_normal(v) for v in json.loads(r.read())["embeddings"]]


# Saúde, família, dinheiro, documentos, senhas e endereço são particulares mesmo que ninguém tenha marcado. Com os acentos de propósito: "pais" não é "país".
PARTICULAR = re.compile(
    r"al[ée]rgi|intoler[âa]n|doen[çc]a|doente|rem[ée]dio|medica[çm]|m[ée]dic[oa]|hospital|cl[íi]nica|cirurgi|internad|gr[áa]vid|gestante"
    r"|diabet|cel[íi]ac|hipertens|press[ãa]o (alta|baixa|arterial)|colesterol|glicemia|insulina|depress|ansiedade|terapi|terapeuta|psic[óo]log|psiquiatr|c[âa]ncer|tumor|\basma"
    r"|exames? (de|do|da|m[ée]dic)|diagn[óo]stic|sintoma|tratamento|dentista|vacina|transtorno|\btdah\b|autis|enxaqueca|\bsa[úu]de\b|les[ãa]o|fratur"
    r"|comprimid|antibi[óo]tic|vitamina|\d ?mg\b|\bdor(es)?\b|\bfebre|cir[úu]rgic|\boperad[oa]s?\b|\bUTI\b|emagrec"
    r"|\b\w{2,}(sartana|prazol|statina|cilina|oxetina|azepam|zolam|formina|olol|dipino|profeno|triptilina|zepina|tiroxina|pirona)\b"      # remédios
    r"|n[ãa]o pode (comer|beber|tomar)|\bm[ãa]es?\b|\bpais?\b|mam[ãa]e|papai|espos[oa]|marido|\bmulher\b|namorad|noiv[oa]|filh[oa]|\birm[ãa](o|os|s)?\b"
    r"|\bav[óôo]s?\b|\bti[oa]s?\b|\bprim[oa]s?\b|sobrinh|\bnet[oa]s?\b|sogr[oa]|cunhad|genro|\bnora\b|padrasto|madrasta|entead|parentes?\b|fam[íi]lia"
    r"|\bbeb[êe]s?\b|div[óo]rci|casamento"
    r"|\bsenhas?\b|\bCPF\b|\bRG\b|\bCNH\b|passaporte|\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b|endere[çc]o|\bpix\b|sal[áa]rio|conta banc[áa]ria"
    r"|cart[ãa]o de cr[ée]dito|\bd[íi]vidas?\b|empr[ée]stimo", re.I)


def trazParticular(texto, pedido):
    """O modelo local pôs em texto, que vai para a nuvem, algo particular que a pessoa não disse no pedido?"""
    return any(semAcento(m[0]) not in semAcento(pedido) for m in PARTICULAR.finditer(str(texto)))


def _normal(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [round(x / n, 5) for x in v]


def _parecido(a, b):
    return sum(x * y for x, y in zip(a, b))


def _np():
    import numpy
    return numpy


def _limpo(texto, limite=400):
    texto = re.sub(r"\s+", " ", str(texto)).strip()[:limite]
    if not texto:
        raise ValueError("lembrança vazia")
    return texto


def _matriz(itens):
    return _np().asarray([i["vetor"] for i in itens], dtype="float32")


class Memoria:
    ARQUIVO, NOME, LIMITE = ARQUIVO, "a memória", 400           # LIMITE: letras de uma lembrança
    TIPOS, PADRAO = TIPOS, "fato"
    # Medido com o EmbeddingGemma: a mesma ideia com outras palavras passa de 0,97; "gosta de pizza de calabresa" e
    # "de abacaxi" dão 0,93; duas lembranças sem nada em comum ficam perto de 0,6, por causa do nome da pessoa.
    # Uma pergunta e a lembrança que responde a ela ficam entre 0,3 e 0,5; sem relação, abaixo de 0,3.
    IGUAL = 0.96         # a mesma lembrança dita de outro jeito: substitui a antiga, em vez de repetir
    RELEVANTE = 0.3      # parecida o bastante com a mensagem para ir junto com ela
    LIGADA = 0.7         # duas lembranças com uma linha entre elas, no grafo
    LIGADA_CENTRADA = 0.1    # o mesmo, sem o que todas têm em comum (com 5 lembranças ou mais)
    MESMA_CONVERSA = 0.5     # força da ligação entre lembranças da mesma conversa; o assunto aumenta ou diminui
    PISO_LIGADA = 0.15       # nota da direta x força da ligação: abaixo disso, a ligada é ruído

    def __init__(self, arquivo=None, embutir=None):
        self.arquivo = Path(arquivo or self.ARQUIVO)
        self.embutir = embutir or Embutidor()
        self._trava = threading.RLock()
        self.erro = ""
        self.aoMudar = lambda: None
        self._lidos = self._pronto = None          # _pronto: (matriz, ligações), refeito depois de cada gravação
        try:
            self._dados
        except OSError as erro:
            self.erro = f"Não consegui abrir {self.NOME}: {erro}"

    # ---- arquivo ----
    @property
    def _dados(self):
        """Arquivo travado: OSError, e a próxima vez tenta ler de novo. Nunca começa vazia por causa disso."""
        with self._trava:
            if self._lidos is None:
                self._lidos = disco.ler(self.arquivo, {"modelo": getattr(self.embutir, "modelo", ""), "proximoId": 1, "itens": []},
                                        lambda d: d["proximoId"] + 0 and all(i["id"] + 0 and i["texto"] + i["tipo"] and i["vetor"] for i in d["itens"]))
                self.erro = ""
            return self._lidos

    def _gravar(self, esquecer=False):
        """esquecer: algum texto saiu, e não pode ficar na cópia .bak."""
        self._pronto = None
        try:
            disco.gravar(self.arquivo, self._dados, esquecer=esquecer)
        except OSError:
            self._lidos = None       # não gravou: volta a valer o que está no disco
            raise
        try:
            self.aoMudar()
        except Exception:
            pass

    def _vetor(self, textos, pergunta=False):
        try:
            v = self.embutir(textos, pergunta)
            self.erro = ""
            return v
        except OSError as erro:
            self.erro = f"O modelo de memória não respondeu: {erro}. Rode: ollama pull {MODELO}"
            raise

    def _emDia(self):
        """Trocou o modelo de embeddings: os vetores antigos não servem mais."""
        modelo = getattr(self.embutir, "modelo", "")
        if self._dados.get("modelo") != modelo and self._dados["itens"]:
            vetores = self._vetor([i["texto"] for i in self._dados["itens"]])
            for item, v in zip(self._dados["itens"], vetores):
                item["vetor"] = v
            self._dados["modelo"] = modelo
            self._gravar()
        self._dados["modelo"] = modelo

    # ---- usar ----
    def itens(self):
        with self._trava:
            return [self._sem(i) for i in self._dados["itens"]]

    @staticmethod
    def _pessoal(texto):
        return bool(PARTICULAR.search(texto))

    def _aceito(self, texto, limite=None):
        return _limpo(texto, limite or self.LIMITE)

    @classmethod
    def particular(cls, item):
        """Vale o que a pessoa marcou no painel; senão, o que o modelo local marcou ou a expressão PARTICULAR."""
        if "marcada" in item:
            return item["marcada"]
        return bool(item.get("particular") or cls._pessoal(item["texto"]))

    def adicionar(self, texto, tipo="fato", origem="você", particular=False, marcada=None, trocar=True):
        """Devolve (item, "nova" | "atualizada" | "parecida"). Uma lembrança quase igual a outra a substitui.
        particular: o modelo acha que é. marcada: a pessoa disse se é, e isso vence.
        trocar=False: se já há uma quase igual, não muda nada e devolve essa, como "parecida"."""
        texto = self._aceito(texto)
        with self._trava:
            self._emDia()
            item, como = self._por(texto, self._vetor([texto])[0], tipo, origem, particular, trocar)
            if marcada is not None and como != "parecida":
                item["marcada"] = bool(marcada)
            if como != "parecida":
                self._gravar(esquecer=como == "atualizada")
            return self._sem(item), como

    def _por(self, texto, vetor, tipo, origem, particular, trocar=True, doUltron=None):
        """Põe ou atualiza, sem gravar. doUltron: nasceu no modo Ultron? None = o modo de agora."""
        doUltron = ultron.ligado() if doUltron is None else doUltron
        tipo, agora = tipo if tipo in self.TIPOS else self.PADRAO, datetime.now().strftime("%d/%m/%Y %H:%M")
        parecida = max((i for i in self._dados["itens"] if i["tipo"] != "conversa"), key=lambda i: _parecido(i["vetor"], vetor), default=None)
        if parecida and _parecido(parecida["vetor"], vetor) >= self.IGUAL:
            if trocar:         # o que já era particular não deixa de ser porque a frase mudou
                parecida.update(texto=texto, vetor=vetor, atualizado=agora, particular=bool(particular) or self.particular(parecida),
                                tipo=tipo if origem == "você" else parecida["tipo"])
                if not doUltron:          # dita de novo ao agente de sempre: não depende mais do Ultron
                    parecida.pop("ultron", None)
            return parecida, "atualizada" if trocar else "parecida"
        item = {"id": self._dados["proximoId"], "texto": texto, "tipo": tipo, "origem": origem, "particular": bool(particular),
                "criado": agora, "atualizado": agora, "vetor": vetor, **({"ultron": True} if doUltron else {})}
        self._dados["proximoId"] += 1
        self._dados["itens"].append(item)
        return item, "nova"

    def guardarConversa(self, id, quando, titulo, resumo, topicos):
        """Uma conversa que acabou vira uma lembrança dela e uma de cada tópico [{texto, tipo, particular, data, ultron}], ligadas pelo id.
        Grava tudo de uma vez, então repetir depois de uma queda não duplica. Devolve as lembranças da conversa."""
        with self._trava:
            if not any(id in i.get("conversas", ()) for i in self._dados["itens"]):
                self._emDia()
                textos = [_limpo(t["texto"]) for t in topicos]
                geral = _limpo(f"Conversa de {quando:%d/%m/%Y}: {titulo.rstrip('.')}. {resumo}", 700)
                *vetores, vetorGeral = self._vetor([*textos, geral])
                particular = False
                for t, texto, vetor in zip(topicos, textos, vetores):
                    particular = particular or bool(t.get("particular") or PARTICULAR.search(texto))
                    item, _ = self._por(texto, vetor, t.get("tipo"), "conversa", t.get("particular"), doUltron=t.get("ultron") is True)
                    item["conversas"] = [*item.get("conversas", ()), *([id] if id not in item.get("conversas", ()) else [])]
                    if t.get("data"):
                        item["data"] = t["data"]
                    particular = particular or self.particular(item)
                agora = datetime.now().strftime("%d/%m/%Y %H:%M")
                self._dados["itens"].append({"id": self._dados["proximoId"], "texto": geral, "tipo": "conversa", "origem": "conversa",
                                             "particular": particular, "criado": agora, "atualizado": agora, "vetor": vetorGeral,
                                             "data": quando.date().isoformat(), "conversas": [id],
                                             **({"ultron": True} if any(t.get("ultron") for t in topicos) else {})})
                self._dados["proximoId"] += 1
                self._gravar()
            return [self._sem(i) for i in self._dados["itens"] if id in i.get("conversas", ())]

    def editar(self, id, texto=None, tipo=None, marcada=None, se=None):
        """marcada: a pessoa disse se é particular. se: o texto que ela viu ao confirmar; se mudou, não edita."""
        with self._trava:
            item = self._achar(id, se)
            if texto is not None and texto.strip() and texto.strip() != item["texto"]:
                novo = self._aceito(texto, 700 if item["tipo"] == "conversa" else None)
                item["vetor"] = self._vetor([novo])[0]
                if se is not None:         # veio da nuvem, e não do painel: o que já era particular continua sendo
                    item["particular"] = self.particular(item)
                item["texto"] = novo
            if tipo in self.TIPOS and item["tipo"] != "conversa":
                item["tipo"] = tipo
            if marcada is not None:
                item["marcada"] = bool(marcada)
            item["atualizado"] = datetime.now().strftime("%d/%m/%Y %H:%M")
            self._gravar(esquecer=True)
            return self._sem(item)

    def apagar(self, id, se=None):
        with self._trava:
            item = self._achar(id, se)
            self._tirar(item)
            self._gravar(esquecer=True)
            return self._sem(item)

    def _tirar(self, item):
        self._dados["itens"].remove(item)
        for c in item.get("conversas", ()):        # sobrou uma só daquela conversa: não há mais o que ligar
            restam = [i for i in self._dados["itens"] if c in i.get("conversas", ())]
            if len(restam) == 1:
                restam[0]["conversas"].remove(c)

    def marcas(self):
        """[{id, ultron}] de cada lembrança, para ultron.nivel()."""
        with self._trava:
            return [{"id": i["id"], "ultron": bool(i.get("ultron"))} for i in self._dados["itens"]]

    def esquecerUltron(self):
        """Apaga tudo o que nasceu no modo Ultron, também da cópia. Devolve o que saiu."""
        with self._trava:
            saem = [i for i in self._dados["itens"] if i.get("ultron")]
            for item in saem:
                self._tirar(item)
            if saem:
                self._gravar(esquecer=True)
            return [self._sem(i) for i in saem]

    def buscar(self, consulta, k=3, minimo=None, nuvem=True):
        """As k lembranças mais parecidas com a consulta: [(item, nota de 0 a 1)]. nuvem: sem as particulares."""
        minimo = self.RELEVANTE if minimo is None else minimo
        with self._trava:
            if not self._dados["itens"] or not str(consulta).strip():
                return []
            self._emDia()
            v = self._vetor([str(consulta)], pergunta=True)[0]
            itens = self._dados["itens"]
            notas = self._indice()[0] @ _np().asarray(v, dtype="float32")
            melhores = [j for j in notas.argsort()[::-1] if notas[j] >= minimo and not (nuvem and self.particular(itens[j]))]
            return [(self._sem(itens[j]), round(float(notas[j]), 3)) for j in melhores[:k]]

    def ligadas(self, achadas, k=2, nuvem=True):
        """As k lembranças mais ligadas às que buscar() achou, a um passo delas: [(item, nota da achada x força da ligação)]."""
        with self._trava:
            porId = {i["id"]: i for i in self._dados["itens"] if not (nuvem and self.particular(i))}
            diretas, notas = {i["id"]: n for i, n in achadas if i["id"] in porId}, {}
            for (a, b), forca in (self._indice()[1] if diretas else {}).items():
                for daqui, dela in ((a, b), (b, a)):
                    if daqui in diretas and dela in porId and dela not in diretas:
                        notas[dela] = max(notas.get(dela, 0), diretas[daqui] * forca)
            melhores = sorted((n, i) for i, n in notas.items() if n >= self.PISO_LIGADA)[::-1][:k]
            return [(self._sem(porId[i]), round(n, 3)) for n, i in melhores]

    def contexto(self, mensagem, nuvem=True):
        """O bloco que vai junto da mensagem. Vazio se não há nada parecido ou o modelo de memória falhou."""
        try:
            achadas = self.buscar(mensagem, nuvem=nuvem)
            ligadas = self.ligadas(achadas, nuvem=nuvem) if achadas else []
        except Exception as erro:            # sem o Ollama, sem o numpy, um vetor de outro tamanho...: a conversa segue sem lembranças
            self.erro = self.erro or f"Não consegui procurar n{self.NOME}: {type(erro).__name__}: {erro}"
            return ""
        if not achadas:
            return ""
        return "\n# O que você lembra de outras conversas (use só se ajudar)\n" + "\n".join(
            f"- {i['texto']}" for i, _ in achadas + ligadas)

    def grafo(self):
        """As lembranças e as ligações entre elas, para o painel."""
        with self._trava:
            try:
                self._dados
            except OSError as erro:
                return {"itens": [], "ligacoes": [], "modelo": "", "erro": f"Não consegui abrir {self.NOME}: {erro}"}
            return {"itens": self.itens(), "ligacoes": [[a, b, n] for (a, b), n in self._indice()[1].items()],
                    "modelo": self._dados.get("modelo", ""), "erro": self.erro}

    def _indice(self):
        """(matriz dos vetores, ligações {(id, id): força}), para o grafo e para a busca. Duas lembranças se ligam se são da
        mesma conversa, ou pelo assunto: cada uma com as suas 2 mais próximas, se forem parecidas o bastante."""
        if self._pronto is None:
            itens, ligacoes, matriz = self._dados["itens"], {}, None
            if itens:
                np, m = _np(), _matriz(itens)
                matriz = m
                minimo = self.LIGADA
                if len(itens) >= 5:
                    # Toda lembrança fala da mesma pessoa, e isso aproxima todas. Tirando a média, sobra o assunto de cada uma.
                    m = m - m.mean(axis=0)
                    m /= np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-6)
                    minimo = self.LIGADA_CENTRADA
                notas = m @ m.T
                np.fill_diagonal(notas, -1)
                lugar = {i["id"]: n for n, i in enumerate(itens)}
                for a, linha in enumerate(notas):
                    for b in linha.argsort()[::-1][:2]:
                        if linha[b] >= minimo:
                            ligacoes[tuple(sorted((itens[a]["id"], itens[b]["id"])))] = round(float(linha[b]), 3)
                juntas = {}
                for i in itens:
                    for c in i.get("conversas", ()):
                        juntas.setdefault(c, []).append(i["id"])
                for ids in juntas.values():
                    for par in combinations(sorted(ids), 2):
                        assunto = float(notas[lugar[par[0]], lugar[par[1]]])
                        ligacoes[par] = round(max(ligacoes.get(par, 0), self.MESMA_CONVERSA * (1 + assunto)), 3)
            self._pronto = (matriz, ligacoes)
        return self._pronto

    def _achar(self, id, se=None):
        item = next((i for i in self._dados["itens"] if i["id"] == int(id)), None)
        if item is None:
            raise KeyError(f"não existe a lembrança #{id}")
        if se is not None and item["texto"] != se:
            raise ValueError("a lembrança mudou nesse meio tempo")
        return item

    @classmethod
    def _sem(cls, item):
        return {**{k: v for k, v in item.items() if k not in ("vetor", "marcada", "conversas")}, "particular": cls.particular(item)}


# ---------- DEV RAG: como a pessoa programa ----------
# Uma tarefa de código, pelas palavras do pedido (sem acentos). Errar para o sim só custa umas notas a mais no texto.
DE_CODIGO = re.compile(
    r"\b(?:program(?:ar|e|acao|ador\w*)|codigos?|codar|codifi\w+|func(?:ao|oes)|metodos?|bugs?|debug\w*|scripts?|python|java(?:script)?|typescript|node|react"
    r"|html|css|qml|sql|json|regex|git(?:hub)?|commits?|refator\w*|compil\w+|sites?|web|apis?|apps?|aplicativos?|back-?end|front-?end"
    r"|banco de dados|bibliotecas?|frameworks?|skills?|testes? (?:unitario|automatic)\w*)\b")
# palavras de PARTICULAR que no código são outra coisa ("guarde senhas com bcrypt", "classe filha", "tratamento de erros")
TECNICO = re.compile(r"senha|CPF|RG$|CNH|endere|m[ãa]e|pai|filh|irm[ãa]|net[oa]|av[óôo]|prim[oa]|parente|fam|tratamento|sintoma|diagn|pix", re.I)
MEU = re.compile(r"\b(?:meus?|minhas?)\s+$", re.I)
CONTATO = re.compile(r"\b(?!git@)[\w.+-]+@[\w-]+\.[a-z]{2,}|\(?\b\d{2}\)?\s?9\d{4}-?\d{4}\b", re.I)      # e-mail e celular


class MemoriaDev(Memoria):
    """As notas de código: tecnologias, estilo e vícios de programação. O que o projeto é e as decisões dele ficam na memória."""
    ARQUIVO, NOME, LIMITE = ARQUIVO.with_name("memoria_dev.json"), "o DEV RAG", 700
    TIPOS, PADRAO = ("tecnologia", "estilo", "padrao", "feito", "erro", "evitar"), "feito"
    # Medido com 15 notas de código: a mesma nota com outras palavras dá de 0,92 a 0,98, e notas que se contradizem de 0,77 a
    # 0,975, então IGUAL continua alto: melhor repetir uma nota do que perder outra. Um pedido de código e as notas que servem
    # para ele ficam entre 0,24 e 0,53; o que não é de código não passa de 0,20.
    RELEVANTE = 0.22
    GRUPOS = (("Siga", ("estilo", "padrao")), ("Evite", ("evitar",)), ("Já feito ou resolvido", ("feito", "erro")), ("Tecnologias", ("tecnologia",)))

    @staticmethod
    def _pessoal(texto):
        """Dado pessoal de verdade. Os termos técnicos só contam com "meu" ou "minha" antes."""
        return bool(CONTATO.search(texto)) or any(not TECNICO.match(m[0]) or MEU.search(texto[:m.start()]) for m in PARTICULAR.finditer(texto))

    def _aceito(self, texto, limite=None):
        visto = re.sub(r"\b[A-Z]+(?:_[A-Z]+)+\b", "VARIAVEL", str(texto))            # GROQ_API_KEY é o nome da chave, e não ela
        if any(limpar(t) != t for t in (visto, " ".join(visto.split()))):
            raise ValueError("isso parece ter uma senha, chave ou token, e o DEV RAG não guarda segredos. Escreva a nota sem o valor")
        return super()._aceito(texto, limite)

    def paraTarefa(self, tarefa):
        """As notas que vão junto de uma tarefa de código, para quem a executa. Vazio se não é de código, não há notas ou a busca falhou.
        Só as não particulares: até a tarefa do modelo local pode acabar na nuvem."""
        if not DE_CODIGO.search(semAcento(" ".join(str(tarefa.get(c) or "") for c in ("titulo", "descricao", "pedido")))):
            return ""
        try:
            notas = [i for i, _ in self.buscar(f"{tarefa['titulo']}. {tarefa['descricao']}"[:1500], k=5)]
        except (OSError, ValueError, KeyError):
            return ""
        blocos = [f"{nome}:\n" + "\n".join(linhas) for nome, tipos in self.GRUPOS if (linhas := [f"- {i['texto']}" for i in notas if i["tipo"] in tipos])]
        return "\n\n# Como esta pessoa programa (notas dela; se o pedido disser outra coisa, vale o pedido)\n" + "\n".join(blocos) if blocos else ""


# ---------- aprender com a conversa ----------
# "lembra que eu sou alérgico a camarão": um pedido de guardar, e não um lembrete com hora (esse é da skill anotacoes)
PEDIU_PARA_LEMBRAR = re.compile(r"\b(?:lembr[ae]|guard[ae]|grav[ae]|anot[ae]|nao esquec[ae])(?:-se)?\s+(?:de\s+)?que\b")

EXTRAIR = """Você organiza a memória de longo prazo de um assistente pessoal. Leia o trecho de conversa abaixo e
liste só o que vale lembrar por meses sobre a pessoa ({nome}): quem ela é, pessoas próximas, gostos, rotina, projetos,
planos e decisões. Não liste o que ela pediu agora, perguntas, contas, horas, o clima nem o que o assistente disse.
Liste também o comportamento dela na conversa, quando ficar claro (tipo "comportamento"): como ela fala e escreve
(informal, com gírias, por voz), o que a irrita ou agrada no assistente, como quer as respostas (curtas, com
confirmação antes de agir), o humor e o jeito de pedir as coisas. Só o que se repete ou ela disse com todas as
letras, não uma impressão de uma frase só.
Escreva cada item como uma frase curta e completa, em terceira pessoa ("{nome} ..."). Não use adjetivos
com gênero para {nome} ("cansada", "nervoso"). Só o que foi dito na conversa.
O que a pessoa pediu para lembrar entra sempre.
Marque "sempre": true no que precisa valer em toda conversa: como a pessoa quer ser chamada, alergias e saúde,
e os nomes da família próxima.
Marque "particular": true em saúde, família, dinheiro, documentos, senhas, endereço e assuntos íntimos.
Responda só com JSON: [{{"texto": "...", "tipo": "pessoa|preferencia|rotina|projeto|fato|comportamento", "sempre": false, "particular": false}}].
Sem nada para lembrar: [].
{ja}
Conversa:
{conversa}"""


RETRATAR = """Escreva, para um assistente pessoal, um retrato curto de {nome}: como é, como conversa e como prefere ser
atendido. Use o que foi aprendido nas conversas, abaixo. Mantenha do retrato atual o que continua valendo.
Frases curtas e diretas, em terceira pessoa ("{nome} fala de um jeito informal..."), sem adjetivos com gênero para
{nome}, sem inventar nada e sem listas. No máximo {limite} caracteres. Responda só com o retrato.

Retrato atual: {atual}

Aprendido:
{itens}"""


class Aprendiz:
    """Guarda na hora o que a pessoa pediu para lembrar, se o modelo esqueceu de guardar, e mantém o retrato dela em dia.
    O resto do que se aprende sai do resumo de cada conversa que acaba (memoria_curta.py)."""
    RECENTES = 8         # mensagens lidas: o pedido é a última delas

    def __init__(self, memoria, historico, perguntar, nome=lambda: "a pessoa", log=lambda t, n="": None, base=lambda: None):
        """historico() -> lista de mensagens da conversa local. perguntar(texto) -> resposta do modelo local.
        base() -> a memória base (memoria_base.py), que recebe o que precisa valer em toda conversa."""
        self.memoria, self.historico, self.perguntar = memoria, historico, perguntar
        self.base = base
        self.nome, self.log = nome, log
        self._trava = threading.Lock()

    def agora(self):
        """A pessoa pediu "lembra que..." e o modelo não guardou: lê o fim da conversa já."""
        def rodar():
            try:
                self.aprender()
            except Exception as erro:
                self.log(f"A memória não conseguiu guardar o que você pediu: {type(erro).__name__}: {erro}", "erro")
        threading.Thread(target=rodar, daemon=True).start()

    def aprender(self):
        """Devolve as lembranças guardadas."""
        with self._trava:
            return self._aprender()

    def _aprender(self):
        novas = [m for m in self.historico()[-self.RECENTES:] if m.get("role") in ("user", "assistant") and m.get("content")]
        falas = [m for m in novas if m["role"] == "user"]
        if not falas:
            return []
        conversa = "\n".join(f"{'Pessoa' if m['role'] == 'user' else 'Assistente'}: {str(m['content'])[:500]}" for m in novas)
        parecidas = self.memoria.buscar(" ".join(str(m["content"]) for m in falas)[-1500:], k=8, minimo=0.4, nuvem=False)
        if dev is not None:
            parecidas += dev.buscar(" ".join(str(m["content"]) for m in falas)[-1500:], k=4, minimo=0.4, nuvem=False)
        ja = ("Ela já está na memória assim (não repita):\n" + "\n".join(f"- {i['texto']}" for i, _ in parecidas)) if parecidas else ""
        resposta = self.perguntar(EXTRAIR.format(nome=self.nome(), ja=ja, conversa=conversa))
        guardadas = []
        for item in _json(resposta):
            if isinstance(item, dict) and str(item.get("texto", "")).strip():
                lembranca, como = self.memoria.adicionar(item["texto"], item.get("tipo", "fato"), origem="conversa",
                                                         particular=item.get("particular") is True)
                guardadas.append(lembranca)
                base = self.base()
                if base is not None and (item.get("sempre") is True or base.SEMPRE.search(lembranca["texto"])):
                    if not base.fixar(lembranca["texto"]):
                        self.log(f'Não coube na memória base (ou já estava): "{lembranca["texto"]}".', "debug")
        if guardadas:
            self.log(f"Lembrei de {len(guardadas)} coisa(s) da conversa: " + "; ".join(g["texto"] for g in guardadas), "debug")
        self.guardou(guardadas)
        return guardadas

    def guardou(self, itens):
        if any(i.get("tipo") in ("comportamento", "preferencia") for i in itens):
            self.retratar()

    def retratar(self):
        """Reescreve o bloco "retrato" da memória base: como a pessoa é e conversa, a partir do que foi aprendido.
        É ele que vai em toda conversa, para o assistente saber com quem está falando."""
        base = self.base()
        if base is None:
            return None
        itens = [i for i in self.memoria.itens() if i.get("tipo") in ("comportamento", "preferencia")][-30:]
        if not itens:
            return None
        limite = base.LIMITES["retrato"]
        texto = self.perguntar(RETRATAR.format(nome=self.nome(), limite=limite - 100, atual=base.ler("retrato") or "(vazio)",
                                               itens="\n".join(f"- {i['texto']}" for i in itens)))
        texto = re.sub(r"<think>.*?</think>", "", texto or "", flags=re.S).strip().strip('"')
        if not texto or len(texto) > limite:
            self.log("O retrato não foi atualizado (o modelo devolveu nada ou texto demais).", "debug")
            return None
        base.escrever("retrato", texto)
        self.log(f"Retrato de {self.nome()} atualizado.", "debug")
        return texto


def _json(texto):
    achado = re.search(r"\[.*\]", texto or "", re.S)
    try:
        return json.loads(achado.group(0)) if achado else []
    except ValueError:
        return []
