# FALA — texto -> som, frase por frase, para começar a falar logo e poder parar no meio.

import queue
import re
import threading
import time

from model import segredos

from . import aparelhos, eco, modelos

MAX_FALADO = 700       # respostas longas: fala o começo, e o resto fica escrito na ilha


def limpar(texto):
    """Tira o que só faz sentido escrito: código, links, marcação e emojis."""
    texto = re.sub(r"```.*?(```|$)", " O código está na ilha. ", texto, flags=re.S)
    texto = re.sub(r"(#\w+\s*){2,}", "", texto)           # hashtags de um post
    texto = re.sub(r"!?\[([^\]]+)\]\([^)]+\)", r"\1", texto)
    texto = re.sub(r"https?://\S+", "link", texto)
    texto = re.sub(r"^\s*(#+|[-*•]|\|)\s*", "", texto, flags=re.M)
    texto = re.sub(r"[*_`|#>~]+", " ", texto)
    texto = re.sub("[\U0001F000-\U0001FFFF☀-➿️‍]", "", texto)
    texto = re.sub(r"\s*\n\s*", ". ", texto.strip())
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"([.!?:;,])\s*\.(?=\s|$)", r"\1", texto).strip()
    if len(texto) > MAX_FALADO:
        corte = max(texto.rfind(s, 0, MAX_FALADO) for s in (". ", "! ", "? "))
        texto = texto[:corte + 1 if corte > 200 else MAX_FALADO] + " O resto está escrito na ilha."
    return texto


def frases(texto):
    return [f.strip() for f in re.split(r"(?<=[.!?…:;])\s+", texto) if re.search(r"\w", f)]


# id -> (nome no painel, detalhe, voz do Edge; None = a voz local do Piper)
VOZES = {
    "antonio": ("Antonio", "Masculina, natural. Microsoft Edge, precisa de internet", "pt-BR-AntonioNeural"),
    "francisca": ("Francisca", "Feminina, natural. Microsoft Edge, precisa de internet", "pt-BR-FranciscaNeural"),
    "thalita": ("Thalita", "Feminina, natural. Microsoft Edge, precisa de internet", "pt-BR-ThalitaMultilingualNeural"),
    "faber": ("Faber", "Masculina, local: funciona sem internet, mais robótica", None),
}
PADRAO = "faber"
LOCAL = "faber"          # a reserva: sem internet (ou com o Edge fora do ar), a fala sai com ela
ESPERA_EDGE = 8          # segundos para o Edge mandar o áudio de uma frase
PAUSA_EDGE = 60          # depois de uma falha, segundos usando só a Faber (para não esperar a cada frase)


def motor(voz):
    return "piper" if VOZES.get(voz, VOZES[PADRAO])[2] is None else "edge"


def aparar(amostras, taxa, pausa, limiar=0.01, margem=0.03):
    """Tira o silêncio do começo e do fim (deixa margem segundos) e põe pausa segundos de silêncio no fim."""
    import numpy as np
    som = np.asarray(amostras, dtype="float32")
    alto = np.flatnonzero(np.abs(som) >= limiar)
    if len(alto):
        m = int(margem * taxa)
        som = som[max(alto[0] - m, 0):alto[-1] + m + 1]
    return np.concatenate([som, np.zeros(int(pausa * taxa), "float32")])


def _faber(pasta, velocidade=1.12, entonacao=0.667, variacaoRitmo=0.8, pausa=0.15):
    import sherpa_onnx
    d = pasta / modelos.VOZ
    c = sherpa_onnx.OfflineTtsConfig()
    c.model.vits.model = str(d / "pt_BR-faber-medium.onnx")
    c.model.vits.tokens = str(d / "tokens.txt")
    c.model.vits.data_dir = str(d / "espeak-ng-data")
    c.model.vits.noise_scale = entonacao
    c.model.vits.noise_scale_w = variacaoRitmo
    c.model.num_threads = 2
    tts = sherpa_onnx.OfflineTts(c)

    def sintetizar(frase):
        audio = tts.generate(frase, sid=0, speed=velocidade)
        return aparar(audio.samples, audio.sample_rate, pausa), audio.sample_rate
    return sintetizar


def edge(frase, voz, espera=ESPERA_EDGE):
    """Uma frase pela voz do Microsoft Edge (edge-tts): o texto vai para a Microsoft, volta MP3, sai como amostras."""
    import asyncio

    import edge_tts
    import miniaudio
    import numpy as np

    async def pedir():
        dados = bytearray()
        async for pedaco in edge_tts.Communicate(frase, voz).stream():
            if pedaco["type"] == "audio":
                dados += pedaco["data"]
        return bytes(dados)
    dados = asyncio.run(asyncio.wait_for(pedir(), espera))
    if not dados:
        raise RuntimeError("o Edge não mandou áudio")
    som = miniaudio.decode(dados, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1)
    return np.frombuffer(som.samples, dtype=np.int16).astype("float32") / 32768, som.sample_rate


def carregar(pasta=None, voz=PADRAO, pedirEdge=edge, aoFalhar=lambda motivo: None,
             velocidade=1.12, entonacao=0.667, variacaoRitmo=0.8, pausaFrases=0.15):
    """Devolve sintetizar(frase) -> (amostras, taxa). Voz do Edge: se ele falhar (sem internet, fora do ar), a frase
    sai com a Faber, e as próximas também por PAUSA_EDGE segundos. aoFalhar(motivo) avisa uma vez por queda."""
    pasta = pasta or modelos.PASTA
    nomeEdge = VOZES.get(voz, VOZES[PADRAO])[2]
    faber = {}

    def local(frase):
        if "f" not in faber:
            faber["f"] = _faber(pasta, velocidade, entonacao, variacaoRitmo, pausaFrases)
        return faber["f"](frase)
    if nomeEdge is None:
        local("Oi.")                        # aquece já: a primeira síntese a frio é a mais lenta
        return local
    estado = {"ate": 0.0}
    trava = threading.Lock()

    def sintetizar(frase, daqui=False):
        """daqui: a frase tem um segredo (Fala._sigilosa), e não sai deste PC."""
        if not daqui and time.monotonic() >= estado["ate"]:
            try:
                return pedirEdge(frase, nomeEdge)
            except Exception as erro:
                if time.monotonic() >= estado["ate"]:      # as frases pedidas juntas avisam a queda uma vez só
                    estado["ate"] = time.monotonic() + PAUSA_EDGE
                    aoFalhar(f"{type(erro).__name__}: {erro}")
        with trava:                         # a Faber é uma só: uma frase por vez
            return local(frase)
    sintetizar.paralelo = 3                 # pede até 3 frases ao Edge ao mesmo tempo
    return sintetizar


def comecoCurto(lista, limite=80, minimo=20):
    """Quebra a primeira frase longa na primeira vírgula depois de minimo caracteres, para o som começar antes."""
    if lista and len(lista[0]) > limite:
        i = lista[0].find(",", minimo)
        if 0 < i < len(lista[0]) - 1:
            return [lista[0][:i + 1], lista[0][i + 1:].strip()] + lista[1:]
    return lista


class Aberta:
    """Uma fala que ainda está sendo escrita (voz/aovivo.py): as frases chegam aos poucos, e ela só acaba com fechar()."""
    DESISTE = 180      # segundos sem frase nova: quem escrevia sumiu, e a voz não fica presa esperando

    def __init__(self, vez):
        self.vez, self.frases, self.fechada, self.aoFim = vez, [], False, None
        self.acabou = False                  # a voz já largou esta fala (disse tudo, foi calada ou deu erro)
        self.trava = threading.Condition()

    def por(self, texto):
        """Põe mais um pedaço, já limpo."""
        with self.trava:
            if not self.fechada and not self.acabou:
                self.frases += frases(texto)
                self.trava.notify_all()

    def fechar(self, aoFim=None):
        with self.trava:
            jaAcabou, self.aoFim, self.fechada = self.acabou, aoFim, True
            self.trava.notify_all()
        if jaAcabou and aoFim:
            aoFim()

    def largar(self):
        """Quem fala terminou com esta fala. Devolve o que rodar no fim (None se ela ainda não foi fechada: fechar() roda)."""
        with self.trava:
            self.acabou = True
            return self.aoFim

    def ler(self, valendo):
        """As frases, uma a uma, esperando as que ainda não chegaram. Para quando valendo() deixa de ser verdade."""
        n, limite = 0, time.monotonic() + self.DESISTE
        while True:
            with self.trava:
                while valendo() and n >= len(self.frases) and not self.fechada and not self.acabou and time.monotonic() < limite:
                    self.trava.wait(0.05)
                if not valendo() or self.acabou or n >= len(self.frases):
                    return
                frase = self.frases[n]
            n, limite = n + 1, time.monotonic() + self.DESISTE
            yield frase


def tocar(amostras, taxa, parar):
    import numpy as np
    import sounddevice as sd
    som = np.asarray(amostras, dtype="float32")
    passo = taxa // 20
    with aparelhos.usando(), sd.OutputStream(samplerate=taxa, channels=1, dtype="float32") as saida:
        for i in range(0, len(som), passo):
            if parar():
                saida.abort()
                return
            saida.write(som[i:i + passo].reshape(-1, 1))
            eco.referencia(som[i:i + passo], taxa)       # para o microfone tirar esta voz do que ouve


def niveis(amostras, taxa, porSegundo=20):
    """O volume da frase ao longo do tempo, de 0 a 9, porSegundo vezes por segundo."""
    import numpy as np
    passo = max(1, taxa // porSegundo)
    som = np.asarray(amostras, dtype="float32")
    som = som[:len(som) // passo * passo].reshape(-1, passo)
    alto = np.sqrt((som ** 2).mean(axis=1)) if len(som) else som
    return [int(n) for n in np.round(9 * alto / max(float(alto.max()), 1e-6))] if len(alto) else []


class Fala:
    CAUDA = 0.4        # segundos em que o eco da própria voz ainda pode chegar ao microfone
    ESPERA = 8         # segundos que uma fala espera a pessoa terminar a dela antes de começar

    def __init__(self, aoMudar=lambda falando: None, aoErro=lambda t: None, carregar=carregar, tocar=tocar):
        """carregar() -> sintetizar(frase). Enquanto uma frase toca, a próxima já está sendo gerada."""
        self.aoMudar, self.aoErro, self._carregar, self._tocar = aoMudar, aoErro, carregar, tocar
        self._fila = queue.Queue()
        self._vez = 0              # muda quando mandam calar: o que é de antes não toca mais
        self._ativo = False
        self._ate = 0.0
        self.segurar = lambda: False          # a pessoa está falando: a próxima fala espera por ela
        self.aoSom = None                     # aoSom(niveis): a frase vai começar a tocar
        self.dizendo = ""          # a última frase que começou a sair em voz alta (inteira, mesmo se quebrada na vírgula)
        self._agora = None         # a fala em andamento: {vez, frases, tocadas, retomavel}
        self._trava = threading.Lock()
        threading.Thread(target=self._rodar, daemon=True).start()

    def falar(self, texto, aoFim=None, urgente=False, retomavel=False):
        """aoFim() roda quando esta fala termina, é interrompida ou dá erro. urgente: não espera a pessoa terminar de falar.
        retomavel: se for cortada, calar() conta onde parou."""
        self._fila.put((self._vez, limpar(texto), aoFim, urgente, retomavel))

    def abrir(self, urgente=False, retomavel=True):
        """Começa uma fala que ainda está sendo escrita. Devolve a Aberta: por(texto) a cada pedaço, e fechar(aoFim) no fim."""
        aberta = Aberta(self._vez)
        self._fila.put((aberta.vez, aberta, None, urgente, retomavel))
        return aberta

    def vale(self, aberta):
        """Ninguém mandou calar desde que esta fala foi aberta?"""
        return aberta.vez == self._vez

    def calar(self):
        """Devolve (frases já ditas, frases que faltaram) das falas retomáveis. Uma frase cortada no meio conta como faltando."""
        with self._trava:
            vez, self._vez = self._vez, self._vez + 1
            ditas, faltam = [], []
            if self._agora and self._agora["vez"] == vez and self._agora["retomavel"]:
                n = self._agora["tocadas"]
                ditas, faltam = list(self._agora["frases"][:n]), list(self._agora["frases"][n:])
        for item in list(self._fila.queue):
            if item and item[0] == vez and item[4]:
                faltam = faltam + (list(item[1].frases) if isinstance(item[1], Aberta) else frases(item[1]))
        return ditas, faltam

    def fechar(self):
        self.calar()
        self._fila.put(None)

    def ocupada(self):
        """Está falando, gerando a voz ou com algo na fila."""
        return self._fila.unfinished_tasks > 0 or self.falando()       # conta também a que saiu da fila e ainda não começou

    def falando(self):
        return self._ativo or time.monotonic() < self._ate

    def _adiantar(self, sintetizar, lista, vez):
        """Gera as frases numa linha à parte, à frente da que toca, para não ficar silêncio entre elas.
        sintetizar.paralelo (o Edge, que espera a rede): quantas frases pedir ao mesmo tempo, na ordem."""
        from concurrent.futures import ThreadPoolExecutor, wait
        juntas = getattr(sintetizar, "paralelo", 1)
        prontas = queue.Queue(maxsize=2 if juntas == 1 else juntas)
        largou = threading.Event()              # quem toca foi embora (a caixa de som sumiu, ou calaram o agente)

        def por(item):
            while not largou.is_set():
                try:
                    return prontas.put(item, timeout=0.2)
                except queue.Full:
                    pass

        def gerar():
            try:
                if juntas == 1:
                    for frase in lista:
                        if vez != self._vez or largou.is_set():
                            break
                        por(sintetizar(frase))
                else:
                    antes = ""
                    with ThreadPoolExecutor(juntas) as grupo:
                        for frase in lista:             # a fila tem um limite: não pede a resposta inteira de uma vez
                            if vez != self._vez or largou.is_set():
                                break
                            por(grupo.submit(sintetizar, frase, **({"daqui": True} if self._sigilosa(antes, frase) else {})))
                            antes = frase
            except Exception as erro:
                por(erro)
            por(None)
        threading.Thread(target=gerar, daemon=True).start()
        calado = lambda: juntas > 1 and vez != self._vez  # noqa: E731  (a Faber termina a frase atual; pelo Edge, que pode demorar, ninguém espera)
        try:
            while not calado():
                try:
                    item = prontas.get(timeout=0.1)
                except queue.Empty:
                    continue
                if item is None:
                    return
                if isinstance(item, Exception):
                    raise item
                if vez != self._vez:
                    continue                    # deixa a geração terminar a frase atual e parar
                if juntas > 1:
                    while not wait([item], timeout=0.1).done:
                        if calado():
                            return
                    item = item.result()
                yield item
        finally:
            largou.set()

    @staticmethod
    def _sigilosa(antes, frase):
        """Tem senha, chave ou código? A mesma regra do que vai para os modelos da nuvem (model/segredos.py). antes: "A senha é:" fica na frase anterior."""
        return segredos.TROCA in segredos.limpar(f"{antes} {frase}")

    @staticmethod
    def _partes(lista, pedacos):
        """As frases para gerar, com a primeira quebrada na vírgula se for longa. Anota em pedacos de que frase é cada uma."""
        for n, frase in enumerate(lista):
            quebrada = comecoCurto([frase]) if n == 0 else [frase]
            for parte in quebrada:
                pedacos.append((frase, parte is quebrada[-1]))
                yield parte

    def _chamar(self, funcao, *dados):
        """Um erro de quem escuta estes avisos não mata a voz: ela ficaria muda até reabrirem o agente."""
        try:
            funcao(*dados)
        except Exception as erro:
            try:
                self.aoErro(f"{type(erro).__name__}: {erro}")
            except Exception:
                pass

    def _rodar(self):
        try:
            sintetizar = self._carregar()        # aquece já: carregar a frio leva segundos. A voz fica na memória
        except Exception as erro:
            sintetizar = None                    # tenta de novo na primeira fala
            self._chamar(self.aoErro, f"{type(erro).__name__}: {erro}")
        while True:
            item = self._fila.get()
            if item is None:
                return
            vez, texto, aoFim, urgente, retomavel = item
            aberta = texto if isinstance(texto, Aberta) else None
            self._agora = agora = {"vez": vez, "frases": aberta.frases if aberta else frases(texto), "tocadas": 0, "retomavel": retomavel}
            try:
                if vez == self._vez and texto:
                    if sintetizar is None:
                        sintetizar = self._carregar()
                    pedacos = []                    # (frase inteira, é o último pedaço dela?): o pedaço quebrado não conta como frase dita
                    lista = self._partes(aberta.ler(lambda v=vez: v == self._vez) if aberta else agora["frases"], pedacos)
                    for i, (amostras, taxa) in enumerate(self._adiantar(sintetizar, lista, vez)):
                        if not self._ativo:
                            limite = time.monotonic() + self.ESPERA
                            while not urgente and vez == self._vez and self.segurar() and time.monotonic() < limite:
                                time.sleep(0.05)
                            if vez != self._vez:
                                continue
                            self._ativo = True
                            self._chamar(self.aoMudar, True)
                        self.dizendo = pedacos[i][0]
                        if self.aoSom:
                            try:
                                self.aoSom(niveis(amostras, taxa))
                            except Exception:            # é só o brilho do relógio: nunca cala a voz
                                pass
                        self._tocar(amostras, taxa, lambda: vez != self._vez)
                        with self._trava:
                            agora["tocadas"] += vez == self._vez and pedacos[i][1]
            except Exception as erro:
                self._chamar(self.aoErro, f"{type(erro).__name__}: {erro}")
            self._agora = None
            self._fila.task_done()
            if self._ativo:
                self._ativo, self._ate = False, time.monotonic() + self.CAUDA
                self._chamar(self.aoMudar, False)
            if aberta:
                aoFim = aberta.largar()
            if aoFim:
                self._chamar(aoFim)
