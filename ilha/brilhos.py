# BRILHOS — a luz dos relógios Reator, Triângulo e Ultron (overlay_relogio.py). Neles os orbs só dão voltas em volta da caixa, e quem mostra
# o que o agente está fazendo são as peças que acendem:
#   roda    as peças em volta, a primeira no alto, no sentido do relógio (as camadas a0, a1... do .svg)
#   nucleo  o centro; no Ultron, os olhos (camada n)
#   anel    o que fica entre os dois; no Ultron, as grades da boca (camada e)
#   aura    o clarão em volta da caixa
# Sem Qt, para dar para testar os números. Todo brilho vai de 0 (apagado) a 1.

from math import cos, exp, pi, sin

VOLTA = 2 * pi
POR_SEGUNDO = 20              # os volumes de cada frase (voz/fala.niveis)


def _entre(x):
    return max(0.0, min(1.0, x))


def _onda(x):
    return 0.5 + 0.5 * sin(x)


def _perto(k, n, onde):
    """1 na peça para onde "onde" (em voltas) aponta, caindo para as vizinhas."""
    longe = abs((k / n - onde + 0.5) % 1 - 0.5) * n
    return exp(-longe * longe / 0.9)


def fala(t):
    """Um sobe e desce de voz, para uma resposta só escrita, que não tem som."""
    return abs(sin(9 * t) * sin(5.3 * t + 1)) ** 0.6


def volume(niveis, passou):
    """O volume (0 a 1) de uma frase, passou segundos depois de ela começar. 0 antes e depois dela."""
    x = passou * POR_SEGUNDO
    if not 0 <= x < len(niveis):
        return 0.0
    i = int(x)
    depois = niveis[i + 1] if i + 1 < len(niveis) else 0
    return (niveis[i] + (depois - niveis[i]) * (x - i)) / 9


def _falando(estilo, n, som):
    """Cada relógio fala do seu jeito. som(atraso): o volume da voz há tantos segundos."""
    agora = som(0)
    if estilo == "ultron":        # os olhos ardem, a boca acende e o aro sobe dos dois lados, como um medidor de volume
        altura = [(1 + cos(k / n * VOLTA)) / 2 for k in range(n)]
        return [0.15 + 0.85 * _entre((agora * 1.25 - h) * 3 + 0.3) for h in altura], 0.6 + 0.4 * agora, agora, agora
    if estilo == "triangulo":     # do coração para as pontas, e das pontas para as janelas
        pontas, janelas = som(0.1), som(0.2)
        return [0.2 + 0.8 * (pontas if k % 2 else janelas) for k in range(n)], 0.45 + 0.55 * agora, 0.3 + 0.7 * som(0.05), som(0.2)
    return [0.2 + 0.8 * som(0.16)] * n, 0.45 + 0.55 * agora, 0.3 + 0.7 * som(0.08), som(0.22)      # reator: uma onda do centro para fora


def luz(estilo, anim, t, n, som=lambda atraso: 0.0):
    """(roda, nucleo, anel, aura) do estado anim no segundo t. n: quantas peças tem a roda."""
    if anim == "escreve":
        return _falando(estilo, n, som)
    if anim == "ouvindo":         # a luz vem de fora para dentro, como quem puxa o som
        return [0.25 + 0.65 * _onda(5 * t - 0.8)] * n, 0.35 + 0.65 * _onda(5 * t - 2.6), 0.3 + 0.6 * _onda(5 * t - 1.7), 0.6 * _onda(5 * t)
    if anim == "pensando":        # uma luz dá voltas
        return [0.18 + 0.82 * _perto(k, n, t * 0.6) for k in range(n)], 0.55 + 0.25 * _onda(3 * t), 0.45 + 0.35 * _onda(3 * t + pi), 0.25
    if anim == "buscando":        # duas luzes opostas, varrendo depressa
        return ([0.15 + 0.85 * max(_perto(k, n, t), _perto(k, n, t + 0.5)) for k in range(n)], 0.4 + 0.5 * _onda(VOLTA * 2 * t),
                0.6, 0.2 + 0.2 * _onda(VOLTA * 2 * t))
    if anim == "tarefa":          # as peças acendem uma a uma, e recomeçam
        cheio = t * 0.45 % 1.25 * n
        return [0.18 + 0.82 * _entre(cheio - k) for k in range(n)], 0.65, 0.35 + 0.5 * _entre(cheio / n), 0.25
    if anim == "pede":            # tudo pisca junto (em âmbar)
        forte = _entre(0.5 + 1.6 * sin(5.5 * t))
        return [0.2 + 0.8 * forte] * n, 0.35 + 0.65 * forte, 0.25 + 0.75 * forte, 0.2 + 0.6 * forte
    calma = _onda(1.5 * t)        # espera: respira devagar
    return [0.42 + 0.16 * calma] * n, 0.6 + 0.2 * calma, 0.45 + 0.15 * calma, 0.08 + 0.1 * calma


def mistura(estilo, pesos, t, n, som):
    """A luz de agora: a de cada estado, pelo peso dele (na troca, dois valem juntos)."""
    total, roda, nucleo, anel, aura = sum(pesos.values()) or 1, [0.0] * n, 0.0, 0.0, 0.0
    for anim, peso in pesos.items():
        if peso:
            r, c, a, au = luz(estilo, anim, t, n, som)
            peso /= total
            roda = [x + peso * y for x, y in zip(roda, r)]
            nucleo, anel, aura = nucleo + peso * c, anel + peso * a, aura + peso * au
    return roda, nucleo, anel, aura
