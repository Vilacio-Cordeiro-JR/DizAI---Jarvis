# QUEM ESTÁ FALANDO — o agente só atende a voz de quem a ensinou (Voice ID). Ideia do OpenUltron, feita aqui com o
# próprio sherpa-onnx e o mesmo modelo dele: WeSpeaker ResNet34, treinado no VoxCeleb (CC BY 4.0).
#
# A pessoa lê 3 frases. Cada frase vira um vetor de 256 números (a "marca" da voz), e a média delas fica em
# ~/.dizai/voz/minha_voz.npy, só neste PC e fora do OneDrive. Depois, cada frase ouvida é comparada com essa marca:
# a TV, outras pessoas e a própria voz do agente ficam de fora. Frases curtas ("sim", "para") não dá para julgar e passam.
# Sem marca guardada, ou sem o modelo, todo mundo passa (como antes).
#
# Teste com as vozes do projeto: a mesma voz deu de 0,86 a 0,95; vozes diferentes, até 0,44 (vozes sintéticas do mesmo
# motor, mais parecidas entre si que pessoas). O OpenUltron mediu perto de 0,1 para outras pessoas ao vivo.
# Se o agente ignorar você, o log mostra a nota de cada fala ignorada: baixe o limite para um pouco abaixo dela.

import os
import threading
from pathlib import Path

from . import modelos

TAXA = 16000
MINIMO = 0.8               # segundos: menos que isso não dá para julgar, e passa
PARA_ENSINAR = 1.5         # segundos: frase mínima para ensinar a voz
PARECIDA = 0.45            # nota mínima (0 a 1) para ser a voz da pessoa. Troque em config_agente.json: "voz": {"limiteDaVoz": 0.4}
MODELO = "wespeaker_en_voxceleb_resnet34_LM.onnx"
ARQUIVOS = [(modelos.BASE + f"speaker-recongition-models/{MODELO}",
             "ce2c5db3fb2c438f1d58de35577c951bc27ea0d41ef74968de4a480a1a59e39b", 26, MODELO)]
MARCA = "minha_voz.npy"


class Identidade:
    def __init__(self, pasta=None, extrator=None):
        """extrator: função(amostras) -> vetor. None = carrega o modelo na primeira vez (os testes passam um falso)."""
        self.pasta = Path(pasta or modelos.PASTA)
        self._extrator = extrator
        self._trava = threading.Lock()
        self.marca = self._ler()
        self.ultimaNota = None

    # ---- estado ----
    def modeloPronto(self):
        return self._extrator is not None or (self.pasta / MODELO).exists()

    def cadastrada(self):
        return self.marca is not None

    def _ler(self):
        try:
            import numpy as np
            v = np.load(self.pasta / MARCA)
            return v / (np.linalg.norm(v) or 1)
        except (OSError, ValueError, ImportError, EOFError):      # EOFError: arquivo vazio, de um desligamento no meio da gravação
            return None

    # ---- vetores ----
    def _carregar(self):
        import sherpa_onnx
        c = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(self.pasta / MODELO), num_threads=2)
        if not c.validate():
            raise OSError("o modelo de reconhecer a voz não está neste PC")
        extrator = sherpa_onnx.SpeakerEmbeddingExtractor(c)

        def extrair(amostras):
            s = extrator.create_stream()
            s.accept_waveform(TAXA, amostras)
            s.input_finished()
            return extrator.compute(s)
        return extrair

    def vetor(self, amostras):
        import numpy as np
        with self._trava:
            if self._extrator is None:
                self._extrator = self._carregar()
            v = np.asarray(self._extrator(np.asarray(amostras, dtype="float32")), dtype="float32")
        return v / (np.linalg.norm(v) or 1)

    def nota(self, amostras):
        """0 a 1: quanto esta fala parece a voz ensinada. None = não dá para julgar (sem marca ou curta demais)."""
        if self.marca is None or len(amostras) < MINIMO * TAXA:
            return None
        return float(self.vetor(amostras) @ self.marca)

    def ehDono(self, amostras, limite=PARECIDA):
        """True se é a voz da pessoa, ou se não dá para saber. Um erro no modelo nunca deixa o agente surdo."""
        try:
            self.ultimaNota = n = self.nota(amostras)
        except Exception:
            self.ultimaNota = None
            return True
        return n is None or n >= limite

    # ---- ensinar / esquecer ----
    def aprender(self, falas):
        import numpy as np
        vetores = [self.vetor(f) for f in falas]
        media = np.mean(vetores, axis=0)
        media /= np.linalg.norm(media) or 1
        self.pasta.mkdir(parents=True, exist_ok=True)
        parcial = self.pasta / (MARCA + ".parcial")
        with open(parcial, "wb") as f:                     # só troca a marca de antes quando a nova está inteira
            np.save(f, media)
        os.replace(parcial, self.pasta / MARCA)
        self.marca = media
        return min(float(v @ media) for v in vetores)      # a frase menos parecida com a média, para o log

    def esquecer(self):
        (self.pasta / MARCA).unlink(missing_ok=True)
        self.marca = None
