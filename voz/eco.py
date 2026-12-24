"""ECO — tira do microfone a própria voz do agente (cancelamento de eco acústico, o AEC3 do WebRTC).

O que a caixa de som toca entra como referência (fala.py chama referencia a cada pedaço tocado). O microfone passa
por aqui antes do detector de fala (escuta.py): o processador acha o atraso entre os dois sozinho e subtrai a voz do
agente, deixando a sua. Junto vão o filtro de ruído e o de graves, que ajudam o detector de fala.
Num teste com a voz real do agente, o eco caiu de -25 dB para -63 dB, e "espera, me fala do trânsito" dito por cima
foi transcrito inteiro. Sem o pacote pywebrtc-audio instalado, o som passa direto (e valem só os filtros de texto
de voz/controlador.py).
"""
import threading
from collections import deque

import numpy as np

TAXA = 16000
QUADRO = 160            # 10 ms: o que o processador do WebRTC consome por vez
MAXIMO = TAXA * 2       # referência guardada no máximo (2 s): mais que isso já não casa com o microfone

atual = None            # o Cancelador do microfone ligado (escuta.py)


def referencia(amostras, taxa):
    """Chamado por fala.py com o que acabou de ir para a caixa de som."""
    c = atual
    if c is not None:
        c.tocou(amostras, taxa)


class Cancelador:
    def __init__(self):
        from pywebrtc_audio import AudioProcessor          # ImportError: quem cria decide seguir sem
        self._ap = AudioProcessor(TAXA, 1, echo_cancellation=True, noise_suppression=True, high_pass_filter=True)
        self._ref = deque()
        self._tamRef = 0
        self._mic = np.zeros(0, dtype="float32")
        self._trava = threading.Lock()

    def tocou(self, amostras, taxa):
        som = np.asarray(amostras, dtype="float32").reshape(-1)
        if taxa != TAXA and len(som):
            som = np.interp(np.arange(0, len(som), taxa / TAXA), np.arange(len(som)), som).astype("float32")
        with self._trava:
            self._ref.append(som)
            self._tamRef += len(som)
            while self._tamRef > MAXIMO:
                self._tamRef -= len(self._ref.popleft())

    def _referencia(self, n):
        saida = np.zeros(n, dtype="float32")
        i = 0
        with self._trava:
            while i < n and self._ref:
                pedaco = self._ref[0]
                usar = min(n - i, len(pedaco))
                saida[i:i + usar] = pedaco[:usar]
                i += usar
                if usar == len(pedaco):
                    self._ref.popleft()
                else:
                    self._ref[0] = pedaco[usar:]
                self._tamRef -= usar
        return saida

    def limpar(self, amostras):
        """Um pedaço do microfone (float32, 16 kHz) -> o mesmo som sem a voz do agente. Devolve em quadros de 10 ms."""
        self._mic = np.concatenate([self._mic, np.asarray(amostras, dtype="float32").reshape(-1)])
        n = len(self._mic) // QUADRO * QUADRO
        if not n:
            return np.zeros(0, dtype="float32")
        perto, self._mic = self._mic[:n], self._mic[n:]
        longe = self._referencia(n)
        return np.concatenate([np.asarray(self._ap.process(perto[i:i + QUADRO], longe[i:i + QUADRO]), dtype="float32")
                               for i in range(0, n, QUADRO)])
