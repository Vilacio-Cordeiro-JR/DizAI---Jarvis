# ORBS — as animações de pontinhos em volta e por cima do relógio (overlay_relogio.py).
#
# As seis animações do agente trabalhando (ouvindo, pensando, buscando, tarefa, escreve, pede) são do projeto thinking-orbs
# (https://github.com/Jakubantalik/thinking-orbs), convertidas de TypeScript para Python com os mesmos números do tamanho 64.
# A de espera é daqui: os pontos só dão voltas no contorno da caixa, sem ondular (anel).
#
# Cada animação é uma função do tempo que devolve os pontos já na ordem de desenho: [(x, y, raio, claridade, opacidade)],
# em unidades de um quadro de 64 com o centro em (0, 0). Sem Qt, para dar para testar os números.
#
# thinking-orbs: MIT License. Copyright (c) 2026 Jakub Antalik
# Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files
# (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge,
# publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do
# so, subject to the following conditions: The above copyright notice and this permission notice shall be included in all copies or
# substantial portions of the Software.
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
# MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE
# FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN
# CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

from bisect import bisect_left
from functools import lru_cache
from math import acos, atan2, cos, exp, floor, hypot, pi, sin, sqrt

LADO = 64
VOLTA = 2 * pi
ESCALA_RAIO = (LADO / 300) ** 0.6         # os raios foram afinados num quadro de 300


def _acaso(a, b):
    """Sempre o mesmo número entre 0 e 1 para o mesmo par."""
    h = sin(a * 12.9898 + b * 78.233) * 43758.5453
    return h - floor(h)


def _inteiro(x):
    return floor(x + 0.5)                 # o Math.round do original


def _camera(giro, inclinacao, escala):
    si, ci, sg, cg = sin(inclinacao), cos(inclinacao), sin(giro), cos(giro)

    def ver(x, y, z):
        frente = -x * sg + z * cg
        return (x * cg + z * sg) * escala, -(y * ci - frente * si) * escala, y * si + frente * ci
    return ver


def _pronto(pontos, minimo=0.3):
    """pontos: (z, x, y, raio, tinta, opacidade). Do fundo para a frente, sem os invisíveis."""
    pontos = [p for p in pontos if p[5] >= 0.02]
    pontos.sort(key=lambda p: p[0])
    return [(x, y, max(minimo, r), 1 - min(1, max(0, tinta)), a) for _, x, y, r, tinta, a in pontos]


@lru_cache(maxsize=None)
def _esfera(aneis, porAnel):
    """Pontos em paralelos e meridianos: [(anel, longitude, x, y, z)]."""
    saida = []
    for i in range(aneis + 1):
        lat = -pi / 2 + i / aneis * pi
        n = max(1, _inteiro(abs(cos(lat)) * porAnel))
        for j in range(n):
            lon = j / n * VOLTA
            saida.append((i, lon, cos(lat) * cos(lon), sin(lat), cos(lat) * sin(lon)))
    return saida


# ---- pensando: partículas em órbitas inclinadas ----
@lru_cache(maxsize=1)
def _orbitas():
    saida = []
    for n in range(12):
        h1, h2, h3 = _acaso(n, 1.7), _acaso(n, 5.2), _acaso(n, 8.9)
        raio, th, phi = LADO / 2 * 0.82 * (0.45 + 0.52 * h1), h1 * VOLTA, acos(2 * h2 - 1)
        nx, ny, nz = sin(phi) * cos(th), cos(phi), sin(phi) * sin(th)
        tam = max(1e-6, hypot(nx, ny))
        ux, uy = -ny / tam, nx / tam
        v = (-nz * uy, nz * ux, nx * uy - ny * ux)

        def ponto(a, ux=ux, uy=uy, v=v, raio=raio):
            c, s = cos(a) * raio, sin(a) * raio
            return ux * c + v[0] * s, uy * c + v[1] * s, v[2] * s
        saida.append((raio, h2 * 6, (0.25 + 0.55 * h3) * (1 if h3 > 0.5 else -1), ponto, [ponto(k / 40 * VOLTA) for k in range(40)]))
    return saida


def orbitas(t):
    ver, pontos = _camera(t * 0.12, 0.3, 1), []
    for raio, comeco, passo, ponto, caminho in _orbitas():
        for p in caminho:
            x, y, z = ver(*p)
            pontos.append((z, x, y, 0.9 * ESCALA_RAIO, 0.72, 0.5 * (0.4 + 0.6 * (z / raio + 1) / 2)))
        for m in range(3):
            x, y, z = ver(*ponto(t * passo + m / 3 * VOLTA + comeco))
            perto = (z / raio + 1) / 2
            pontos.append((z, x, y, (1.2 + 1.6 * perto) * ESCALA_RAIO, 0.3 - 0.22 * perto, 1))
    return _pronto(pontos)


# ---- buscando: um globo varrido por um meridiano ----
def globo(t):
    ver, pontos = _camera(t * 0.5, 0.4 + 0.06 * sin(t * 0.35), LADO / 2 * 0.82), []
    varre = t * (0.5 + 1.2 * 4.08)
    for _, lon, *p in _esfera(11, 29):
        x, y, z = ver(*p)
        perto = (z + 1) / 2
        longe = lon + t * 0.5 - varre
        longe = atan2(sin(longe), cos(longe))
        luz = exp(-(longe * longe) / 0.18) * max(0, z)
        pontos.append((z, x, y, (0.69 + 1.955 * perto + luz) * ESCALA_RAIO, 0.62 - 0.54 * perto, 0.45 + 0.55 * min(1, luz)))
    return _pronto(pontos)


# ---- tarefa: faixas que giram como um cubo mágico, embaralha e resolve ----
GIROS = 14


@lru_cache(maxsize=1)
def _giros():
    return [(min(2, floor(_acaso(i, 2.3) * 3)), -1 + 0.5 * min(3, floor(_acaso(i, 5.9) * 4)),
             (1 if _acaso(i, 7.7) < 0.5 else -1) * pi / 2) for i in range(GIROS)]


def cubo(t):
    ver, pontos = _camera(t * 0.55, 0.35 + 0.1 * sin(t * 0.9), LADO / 2 * 0.82), []
    quanto, ativo, agora = [0] * GIROS, -1, t % (2 * GIROS * 0.42 + 1.2)
    if agora < 2 * GIROS * 0.42:
        vez = floor(agora / 0.42)
        feito = 1 - (1 - min(1, (agora - vez * 0.42) / 0.42 / 0.7)) ** 3
        ativo = vez if vez < GIROS else 2 * GIROS - 1 - vez
        quanto[:ativo] = [1] * ativo
        quanto[ativo] = feito if vez < GIROS else 1 - feito
    giros = [(i, eixo, de, cos(ang * q), sin(ang * q)) for i, ((eixo, de, ang), q) in enumerate(zip(_giros(), quanto)) if q > 0]
    for _, _, x, y, z in _esfera(9, 24):
        girando = False
        for i, eixo, de, c, s in giros:
            onde = x if eixo == 0 else y if eixo == 1 else z
            if not de <= onde < de + 0.5:
                continue
            girando = girando or i == ativo
            if eixo == 0:
                y, z = y * c - z * s, y * s + z * c
            elif eixo == 1:
                x, z = x * c + z * s, -x * s + z * c
            else:
                x, y = x * c - y * s, x * s + y * c
        x, y, z = ver(x, y, z)
        perto = (z + 1) / 2
        pontos.append((z, x, y, (0.63 + 1.785 * perto + (0.315 if girando else 0)) * ESCALA_RAIO,
                       0.62 - 0.54 * perto - (0.14 if girando else 0), 1))
    return _pronto(pontos)


# ---- ouvindo: uma onda de som passa pelos anéis ----
def onda(t):
    raio = LADO / 2 * 0.874
    ver, pontos = _camera(t * 0.18, 0.38, 1), []
    ondas = [0.62 * sin(t * 2.1 - i * 0.52) + 0.38 * sin(t * 1.27 + i * 0.83) for i in range(10)]
    for i, _, x, y, z in _esfera(9, 23):
        r, crista = raio * (0.88 + 0.105 * ondas[i]), max(0, ondas[i])
        x, y, z = ver(x * r, y * r, z * r)
        perto = (z / raio + 1) / 2
        pontos.append((z, x, y, (0.6 + 1.7 * perto) * (1 + 0.4 * crista) * ESCALA_RAIO, 0.66 - 0.56 * perto - 0.1 * crista, 1))
    return _pronto(pontos)


# ---- escreve: uma faixa de linhas ondulando em volta de uma esfera ----
def faixa(t):
    raio = LADO / 2 * 0.78
    ver, pontos = _camera(0, 0.3, 1), []
    for i in range(38):
        y = 1 - 2 * (i + 0.5) / 38
        r, a = sqrt(1 - y * y), i * pi * (3 - sqrt(5))
        x, y, z = ver(r * cos(a) * raio, y * raio, r * sin(a) * raio)
        pontos.append((z, x, y, 0.8 * ESCALA_RAIO, 0.78, 0.1 + 0.22 * (z / raio + 1) / 2))
    vy, vz, linhas = cos(0.55), sin(0.55), 12
    for w in range(linhas):
        fora = w - (linhas - 1) / 2
        borda = abs(fora) / ((linhas - 1) / 2)
        for k in range(44):
            a = k / 44 * VOLTA
            sobe = fora * 0.075 + 0.16 * sin(a * 3 - t * 1.7 + w * 0.22) + 0.07 * sin(a * 5 + t * 1.1)
            x, y, z = cos(a), vy * sin(a) - vz * sobe, vz * sin(a) + vy * sobe
            r = raio / sqrt(x * x + y * y + z * z)
            x, y, z = ver(x * r, y * r, z * r)
            perto = (z / raio + 1) / 2
            pontos.append((z, x, y, (0.935 + 1.445 * perto) * (1 - 0.25 * borda) * ESCALA_RAIO,
                           0.52 - 0.44 * perto + 0.18 * borda, 0.4 + 0.6 * perto))
    return _pronto(pontos)


# ---- pede: o contorno vira círculo, triângulo e quadrado ----
def _poligono(*cantos):
    lados = [hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(cantos, cantos[1:] + cantos[:1])]

    def ponto(f):
        falta, i = f * sum(lados), 0
        while falta > lados[i] and i < len(lados) - 1:
            falta -= lados[i]
            i += 1
        a, b, f = cantos[i], cantos[(i + 1) % len(cantos)], min(1, falta / lados[i])
        return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
    return ponto


FORMAS = [lambda f: (cos(f * VOLTA - pi / 2) * 0.24, sin(f * VOLTA - pi / 2) * 0.24),
          _poligono((0, -0.26), (0.24, 0.16), (-0.24, 0.16)),
          _poligono((0, -0.2), (0.2, -0.2), (0.2, 0.2), (-0.2, 0.2), (-0.2, -0.2))]


def formas(t):
    n, agora = divmod(t % 6.9, 2.3)
    m = max(0, (agora - 1.4) / 0.9)
    m, n = m * m * (3 - 2 * m), int(n)
    de, para = FORMAS[n % 3], FORMAS[(n + 1) % 3]
    contorno = []
    for i in range(160):
        a, b = de(i / 160), para(i / 160)
        contorno.append(((a[0] + (b[0] - a[0]) * m) * 1.45, (a[1] + (b[1] - a[1]) * m) * 1.45))
    pulso = LADO * (1 + 0.02 * sin(agora * 3.1))
    return [(x * pulso, y * pulso, max(0.35, 0.008295 * 1.35 * 1.45 * LADO), 0.9, 1) for x, y in _porIgual(contorno, 24)]


def _porIgual(contorno, quantos):
    """quantos pontos à mesma distância uns dos outros ao longo de um contorno fechado."""
    andado = [0]
    for a, b in zip(contorno, contorno[1:] + contorno[:1]):
        andado.append(andado[-1] + hypot(b[0] - a[0], b[1] - a[1]))
    saida = []
    for k in range(quantos):
        alvo = k / quantos * andado[-1]
        i = max(0, bisect_left(andado, alvo) - 1)
        a, b = contorno[i], contorno[(i + 1) % len(contorno)]
        f = (alvo - andado[i]) / ((andado[i + 1] - andado[i]) or 1)
        saida.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
    return saida


# nome do estado: (função, velocidade)
ANIMACOES = {"ouvindo": (onda, 4.388), "pensando": (orbitas, 1.885), "buscando": (globo, 2.015), "tarefa": (cubo, 1.82),
             "escreve": (faixa, 2.34), "pede": (formas, 2.405)}


# ---- em espera: os pontos dão voltas no contorno da caixa ----
SEGUNDOS_POR_VOLTA = 14
DISTANCIA = 7                             # entre a caixa e os pontos, nas unidades do mostrador (a caixa tem uns 100)
PASSOS = 720


def borda(caixa, angulo, fora=DISTANCIA):
    """Um ponto do contorno da caixa (meia largura, meia altura, quão quadrada: 2 = redonda), afastado dela."""
    w, h, n = caixa
    c, s = cos(angulo), sin(angulo)
    r = (abs(c / (w + fora)) ** n + abs(s / (h + fora)) ** n) ** (-1 / n)
    return c * r, s * r


@lru_cache(maxsize=None)
def _trilho(caixa):
    return _porIgual([borda(caixa, i / 1440 * VOLTA) for i in range(1440)], PASSOS)


def anel(t, caixa, quantos=54):
    """Os pontos em espera: sempre à mesma distância da caixa e uns dos outros, só andando. Três rastros, do maior ponto
    ao menor, deixam ver que estão girando. Nas unidades do mostrador."""
    trilho, saida = _trilho(caixa), []
    volta = t / SEGUNDOS_POR_VOLTA
    for k in range(quantos):
        onde = ((k / quantos + volta) % 1) * PASSOS
        i = int(onde)
        a, b, f = trilho[i % PASSOS], trilho[(i + 1) % PASSOS], onde - i
        forca = (k % (quantos // 3)) / (quantos // 3 - 1)         # 1 na cabeça do rastro
        saida.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, 0.75 + 0.95 * forca, 1, 0.3 + 0.7 * forca))
    return saida
