# ESCUTA — microfone -> trechos com fala -> texto. O som nunca sai deste PC nem é gravado em arquivo.

import queue
import threading
import time

from . import aparelhos, modelos

TAXA = 16000
BLOCO = 512            # o que o detector de fala consome por vez (32 ms)
SILENCIO = 0.4         # segundos de pausa que o detector de fala já espera antes disso
PRIMEIRA_PAUSA = 0.3   # o mesmo, quando a espera depende do texto: é nela que a frase é transcrita pela primeira vez
TENTAR = 10            # segundos: acima disto, na primeira pausa só o fim da frase é transcrito, para não pesar no processador
JUNTAR = 0.7           # segundos de pausa extra para juntar pedaços da mesma frase (0.5 cortava pedidos com hesitação no meio)
MAXIMO = 30            # segundos: frase maior que isso é transcrita em partes
PARCIAL = 0.8          # enquanto o agente fala: a cada quanto tempo de som olhar o que já foi dito (para interromper)
JANELA = 2.5           # segundos de som olhados de cada vez
ANTES = 1.5            # depois de interromper: quanto do som antes do corte ainda é da pessoa


def microfones():
    """Nomes dos microfones, sem repetir, do sistema de som padrão."""
    import sounddevice as sd
    aparelhos.renovar()                # um que acabou de ser ligado também aparece
    with aparelhos.usando():
        api = sd.query_devices(kind="input")["hostapi"]
        nomes = [d["name"] for d in sd.query_devices() if d["max_input_channels"] > 0 and d["hostapi"] == api]
    return list(dict.fromkeys(nomes))


def indiceDoMicrofone(nome):
    """O mesmo microfone aparece uma vez em cada sistema de som do Windows (MME, DirectSound, WASAPI...),
    e o sounddevice recusa um nome repetido: escolhe pelo número, de preferência no sistema padrão.
    None = o microfone padrão do Windows."""
    if not nome:
        return None
    import sounddevice as sd
    api = sd.query_devices(kind="input")["hostapi"]
    achados = [(d["hostapi"] != api, i) for i, d in enumerate(sd.query_devices())
               if d["name"] == nome and d["max_input_channels"] > 0]
    if not achados:
        raise OSError(f"o microfone '{nome}' não está ligado. Escolha outro na aba Voz")
    return min(achados)[1]


def carregar(pasta=None, silencio=SILENCIO):
    """Devolve (detector de fala, transcritor). Demora alguns segundos. silencio: a pausa que o detector espera para dizer que a fala parou."""
    import sherpa_onnx
    pasta = pasta or modelos.PASTA
    c = sherpa_onnx.VadModelConfig()
    c.silero_vad.model = str(pasta / "silero_vad.onnx")
    c.silero_vad.threshold = 0.5
    c.silero_vad.min_silence_duration = silencio
    c.silero_vad.min_speech_duration = 0.2
    c.silero_vad.max_speech_duration = 20
    c.sample_rate = TAXA
    detector = sherpa_onnx.VoiceActivityDetector(c, buffer_size_in_seconds=60)
    d = pasta / modelos.OUVIDO
    ouvido = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=str(d / "encoder.int8.onnx"), decoder=str(d / "decoder.int8.onnx"),
        joiner=str(d / "joiner.int8.onnx"), tokens=str(d / "tokens.txt"),
        num_threads=4, model_type="nemo_transducer")

    def transcrever(amostras):
        s = ouvido.create_stream()
        s.accept_waveform(TAXA, amostras)
        ouvido.decode_stream(s)
        return s.result.text.strip()
    return detector, transcrever


class Escuta:
    """aoOuvir(texto, sobreposto): uma frase terminou. sobreposto = começou enquanto o agente falava.
    aoVoz(bool): alguém começou ou parou de falar.  falando(): o agente está falando agora?"""

    def __init__(self, aoOuvir, aoVoz=lambda s: None, aoErro=lambda t: None, falando=lambda: False,
                 microfone="", carregar=carregar):
        self.aoOuvir, self.aoVoz, self.aoErro, self.falando = aoOuvir, aoVoz, aoErro, falando
        self.microfone, self._carregar = microfone, carregar
        self.aoParcial = None          # função(texto): o que a pessoa diz enquanto o agente fala, antes de a frase acabar
        self.porta = None              # função(amostras, parcial) -> False para descartar a fala sem transcrever (Voice ID)
        self.esperaPor = None          # função(texto) -> segundos de silêncio até dar esta frase por terminada (voz/turnos.py). None = sempre JUNTAR
        self.pausaDoDetector = PRIMEIRA_PAUSA      # quanto do silêncio já passou quando o detector diz que a fala parou
        self.pronta = threading.Event()            # o primeiro som já chegou: está ouvindo de verdade
        self._cortar = threading.Event()
        self._som = queue.Queue()
        self._eco = None               # voz/eco.py: tira a voz do agente do microfone
        self._parar = threading.Event()
        self._thread = None

    def iniciar(self, comMicrofone=True):
        self._thread = threading.Thread(target=self._rodar, args=(comMicrofone,), daemon=True)
        self._thread.start()

    def parar(self):
        self._parar.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(5)

    def cortar(self):
        """O agente parou de falar porque a pessoa o interrompeu: a frase dela começa agora, e não no eco de antes."""
        self._cortar.set()

    def entregar(self, amostras):
        """Um pedaço de som (float32, 16 kHz). O microfone usa isto; os testes também."""
        self._som.put(amostras)

    def _passa(self, amostras, parcial):
        try:
            return self.porta is None or self.porta(amostras, parcial) is not False
        except Exception:
            return True                 # um erro no Voice ID não deixa o agente surdo

    def _espera(self, texto):
        """Quanto falta de silêncio, a partir da pausa do detector, com o texto da primeira pausa ("" = não deu para saber)."""
        try:
            return max(0.0, self.esperaPor(texto) - self.pausaDoDetector)
        except Exception:
            return JUNTAR

    def _conferirMicrofone(self):
        """Antes de carregar os modelos (segundos de processador): sem microfone, nem adianta."""
        import sounddevice as sd
        aparelhos.renovar()
        with aparelhos.usando():
            sd.query_devices(indiceDoMicrofone(self.microfone), "input")          # erro, se o Windows não tem nenhum

    def _rodar(self, comMicrofone):
        fluxo, uso = None, None
        try:
            if comMicrofone:
                self._conferirMicrofone()
            motor = self._carregar(silencio=PRIMEIRA_PAUSA) if self._carregar is carregar and self.esperaPor else self._carregar()
            if self._parar.is_set():
                return
            if comMicrofone:
                import sounddevice as sd
                from . import eco
                try:
                    self._eco = eco.atual = eco.Cancelador()
                except ImportError:
                    self._eco = None              # sem o pacote: o som passa direto
                uso = aparelhos.usando()
                uso.__enter__()
                fluxo = sd.InputStream(samplerate=TAXA, channels=1, dtype="float32", blocksize=BLOCO,
                                       device=indiceDoMicrofone(self.microfone),
                                       callback=lambda dados, *_: self.entregar(dados[:, 0].copy()))
                fluxo.start()
            self._ouvir(*motor, fluxo)
        except Exception as erro:
            if not self._parar.is_set():
                if type(erro).__name__ == "PortAudioError":
                    erro = (f"não consegui abrir o microfone. Veja se o Python está liberado em Configurações do Windows > "
                            f"Privacidade e segurança > Microfone. ({erro})")
                self.aoErro(str(erro) or type(erro).__name__)
        finally:
            if fluxo:
                fluxo.close()
            if uso:
                uso.__exit__(None, None, None)
            from . import eco
            if eco.atual is self._eco:
                eco.atual = None

    def _ouvir(self, detector, transcrever, fluxo):
        import numpy as np
        resto = np.zeros(0, dtype="float32")
        partes, emFala, avisado, sobreposto = [], False, False, False
        bruto, corte, proxima = [], None, 0            # o som desde que a fala começou, para olhar antes de ela acabar
        quieto, ultimoSom = 0.0, time.monotonic()
        tentativa, juntar = None, JUNTAR               # o texto achado na primeira pausa, e quanto silêncio esperar por causa dele
        lido = False                                   # a primeira pausa já transcreveu a frase inteira ("" = só barulho)

        def som():
            if corte is not None:                      # interrompeu: só o que veio perto do corte e depois é dela
                return np.concatenate(bruto)[max(0, corte - int(ANTES * TAXA)):]
            return np.concatenate(partes)
        while not self._parar.is_set():
            try:
                pedaco = self._som.get(timeout=0.2)
                resto = np.concatenate([resto, self._eco.limpar(pedaco) if self._eco else pedaco])
                ultimoSom = time.monotonic()
                self.pronta.set()
            except queue.Empty:
                if fluxo and time.monotonic() - ultimoSom > 5:
                    raise OSError("o microfone parou de mandar som (foi desconectado?)")
                continue
            while len(resto) >= BLOCO:
                bloco, resto = resto[:BLOCO], resto[BLOCO:]
                detector.accept_waveform(bloco)
                agora = detector.is_speech_detected()
                if agora and not emFala:
                    if not avisado:
                        sobreposto = self.falando()
                        avisado = True
                        self.aoVoz(True)
                emFala = agora
                if agora:
                    tentativa, juntar = None, JUNTAR   # voltou a falar: é a mesma fala, e o que se achou na pausa não vale mais
                quieto = 0.0 if agora else quieto + BLOCO / TAXA
                if avisado:
                    bruto.append(bloco)
                    if self._cortar.is_set():
                        self._cortar.clear()
                        corte, tentativa = len(bruto) * BLOCO, None
                    tamanho = len(bruto) * BLOCO
                    if self.aoParcial and corte is None and sobreposto and self.falando() and tamanho >= proxima:
                        proxima = tamanho + int(PARCIAL * TAXA)
                        janela = np.concatenate(bruto)[-int(JANELA * TAXA):]
                        parcial = transcrever(janela) if self._passa(janela, True) else ""
                        if parcial:
                            self.aoParcial(parcial)
                while not detector.empty():
                    partes.append(np.array(detector.front.samples, dtype="float32"))
                    detector.pop()
                if self.esperaPor and partes and not agora and tentativa is None:
                    # a primeira pausa: já transcreve, e o texto diz se a frase acabou. Nada é entregue antes de a espera passar.
                    dito = som()
                    inteiro = len(dito) <= TENTAR * TAXA
                    olhado = dito if inteiro else dito[-int(TENTAR / 2 * TAXA):]
                    passou = self._passa(olhado, True)
                    texto = transcrever(olhado) if passou else ""
                    lido = inteiro and passou
                    tentativa = texto if inteiro else ""
                    juntar = self._espera(texto) if inteiro or not texto else max(self._espera(texto), self._espera(""))
                if sum(map(len, partes)) > MAXIMO * TAXA or (partes and quieto >= juntar):
                    dito = som()
                    if corte is not None:
                        sobreposto, corte = False, None
                    pronto = tentativa is not None and lido
                    texto = (tentativa if pronto else transcrever(dito)) if self._passa(dito, False) else ""
                    partes, tentativa, juntar = [], None, JUNTAR
                    bruto, proxima = [], 0
                    avisado = emFala
                    if not emFala:
                        self.aoVoz(False)
                    if texto:
                        self.aoOuvir(texto, sobreposto)
                elif avisado and not partes and quieto >= 1:
                    avisado = False            # era só um barulho curto
                    bruto, proxima, corte = [], 0, None
                    self.aoVoz(False)
