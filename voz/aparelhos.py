# APARELHOS DE SOM — microfones e caixas de som, pelo sounddevice (PortAudio).
#
# O PortAudio faz a lista de aparelhos uma vez só, quando começa. Um microfone USB tirado e posto de novo, ou um fone que só
# foi ligado depois, não aparece nela: sem refazer a lista, tentar de novo falharia até o agente ser reaberto.
# Refazer a lista fecha todo som aberto por ele, então só pode acontecer com ninguém ouvindo nem falando.

import threading
from contextlib import contextmanager

_trava = threading.Lock()
_emUso = 0


@contextmanager
def usando():
    """Enquanto alguém ouve, fala ou lê a lista, ela não é refeita."""
    global _emUso
    with _trava:
        _emUso += 1
    try:
        yield
    finally:
        with _trava:
            _emUso -= 1


def renovar():
    """Refaz a lista de aparelhos. False = há som aberto, e ela ficou como estava."""
    import sounddevice as sd
    with _trava:
        if _emUso:
            return False
        try:
            sd._terminate()
        except Exception:                     # a tentativa anterior parou no meio: já estava fechado
            pass
        sd._initialize()
        return True
