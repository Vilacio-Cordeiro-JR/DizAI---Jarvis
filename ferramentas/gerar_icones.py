# GERAR ÍCONES — desenha a marca do DizAI - Jarvis e grava tudo em recursos/marca. Só para quem mexe no projeto: o agente usa os arquivos prontos.
#   python ferramentas/gerar_icones.py [folha_de_contato.png]
#
# A ideia: um balão de fala feito do anel de pontos que gira em volta do relógio (ilha/orbs.py). Os pontos crescem (ele pensa), viram um traço
# e o traço termina na ponta do balão (ele fala). No meio, o núcleo: na bandeja, é ele que muda de cor com o estado do agente.
# Os apps são o mesmo balão, cheio, cada um com sua cor e um símbolo nosso: nenhuma marca registrada dos serviços.
#
# Tudo é SVG escrito aqui. O letreiro também é desenhado (LETRAS), então não depende de fonte instalada, e sai igual em qualquer PC.

import os
import struct
import sys
from math import cos, pi, sin
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QByteArray, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

PROJETO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJETO))

from view.bandeja import CORES as ESTADOS  # noqa: E402
from view.marca import APPS, PASTA  # noqa: E402

TAMANHOS = (16, 20, 24, 32, 40, 48, 64, 256)
NOITE, FUNDO, CIANO, GELO, TINTA = "#0b1524", "#07101c", "#35c3f5", "#eefaff", "#0b1220"
CORES = {"painel": "#d8dbe2", "calendario": "#ff8f86", "email": "#f0c24b", "github": "#a78bfa", "whatsapp": "#3fd1c6",
         "navegador": "#5aa9ff", "escritorio": "#ee9a5c", "monitor": "#5fd08f"}
X, Y = 52, 47                             # o centro do balão, num quadro de 100


def no(angulo, raio):
    """Um ponto em volta do centro. 0 é a direita, e os graus andam como o relógio."""
    a = angulo * pi / 180
    return X + cos(a) * raio, Y + sin(a) * raio


def n(*valores):
    return " ".join(f"{v:.2f}".rstrip("0").rstrip(".") for v in valores)


def balao(raio, cor, canto=8):
    """O balão cheio: um círculo com um canto só, embaixo, à esquerda."""
    esquerda, baixo = X - raio, Y + raio
    return (f'<path d="M{n(X, baixo)}H{n(esquerda + canto)}Q{n(esquerda, baixo, esquerda, baixo - canto)}V{Y}A{n(raio, raio)} 0 1 1 {n(X, baixo)}Z" '
            f'fill="{cor}"/>')


def faixa(raio, traco, fim, cor):
    """O traço da fala: o mesmo contorno do balão, que nasce no canto dele e termina redondo onde começam os pontos."""
    fora, dentro, j = raio + traco / 2, raio - traco / 2, 1.5             # j: metade do contorno que arredonda as quinas
    a, b, c, d = (X - fora + j, Y), no(fim, fora - j), no(fim, dentro + j), no(122, dentro + j)
    baixo, canto = Y + fora - j, 4
    return (f'<path d="M{n(*a)}A{n(fora - j, fora - j)} 0 {int(fim > 360)} 1 {n(*b)}A{n(traco / 2 - j, traco / 2 - j)} 0 0 1 {n(*c)}'
            f'A{n(dentro + j, dentro + j)} 0 1 0 {n(*d)}L{n(d[0], baixo)}H{n(a[0] + canto)}Q{n(a[0], baixo, a[0], baixo - canto)}Z" '
            f'fill="{cor}" stroke="{cor}" stroke-width="{2 * j}" stroke-linejoin="round"/>')


def simbolo(lado, nucleo=None, anel=CIANO):
    """A marca. Quanto menor o lado em pixels, mais grosso o traço e menos pontos. nucleo: a cor do estado, na bandeja."""
    if lado <= 24:
        traco, raio, fim, pontos, meio, fora = 12.5, 38.5, 345, ((20, 6.6), (55, 5)), 17.5, 47
    elif lado <= 48:
        traco, raio, fim, pontos, meio, fora = 10, 38, 358, ((20, 4.9), (43, 3.9), (64, 3), (84, 2.2)), 14.5, 47
    else:
        traco, raio, fim, pontos, meio, fora = 8, 37.5, 360, ((17, 4), (33, 3.5), (48, 3), (62.5, 2.5), (76, 2), (89, 1.6)), 13.5, 47
    cor = nucleo or "url(#nucleo)"
    return (f'<defs><radialGradient id="nucleo" cx=".42" cy=".36" r=".7"><stop offset="0" stop-color="#ffffff"/>'
            f'<stop offset=".55" stop-color="{GELO}"/><stop offset="1" stop-color="#9fe2fb"/></radialGradient></defs>'
            + balao(fora, NOITE)
            + faixa(raio, traco, fim, anel)
            + "".join(f'<circle cx="{n(no(g, raio)[0])}" cy="{n(no(g, raio)[1])}" r="{r}" fill="{anel}"/>' for g, r in pontos)
            + f'<circle cx="{X}" cy="{Y}" r="{meio}" fill="{cor}"/>')


def desenho_app(app, lado):
    """O símbolo de um app, em volta de (0, 0). Nos tamanhos pequenos o traço engrossa e os detalhes saem."""
    mini, cor = lado <= 24, CORES[app]
    e = 9 if mini else 7 if lado <= 48 else 6

    def linha(d, grossura=e, tinta=TINTA):
        return f'<path d="{d}" fill="none" stroke="{tinta}" stroke-width="{grossura}" stroke-linecap="round" stroke-linejoin="round"/>'

    def bola(x, y, r, tinta=TINTA):
        return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{tinta}"/>'

    def folha(x, y, w, h, r=5):
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{TINTA}"/>'

    if app == "email":
        return folha(-27, -19, 54, 38) + linha("M-26 -16L0 5L26 -16", e * .75, cor)
    if app == "github":                   # um galho de código
        r = 8.5 if mini else 7.5
        return linha("M-12 -18V18M14 -10C14 5 -10 2 -12 14") + bola(-12, -19, r) + bola(-12, 19, r) + bola(14, -12, r)
    if app == "whatsapp":                 # alguém escrevendo
        return "".join(bola(x, 0, 6.8 if mini else 5.8) for x in ((-18.75, 0, 18.75) if mini else (-19, 0, 19)))
    if app == "calendario":
        furos = "" if mini else linha("M-12 -27V-19M12 -27V-19", e * .9)
        return furos + folha(-24, -21, 48, 45) + linha("M-24 -8H24", e * .6, cor) + bola(9 if not mini else 8, 9, 6.5 if not mini else 7.5, cor)
    if app == "navegador":
        r = 24 if mini else 25
        return (f'<circle r="{r}" fill="none" stroke="{TINTA}" stroke-width="{e * .9}"/>'
                + ("" if mini else f'<ellipse rx="10.5" ry="{r}" fill="none" stroke="{TINTA}" stroke-width="{e * .75}"/>')
                + linha(f"M{-r} 0H{r}" + (f"M0 {-r}V{r}" if mini else ""), e * .75))
    if app == "escritorio":               # alguém na sua mesa
        return bola(0, -17, 10) + f'<path d="M-17 11C-17 -9 17 -9 17 11Z" fill="{TINTA}"/>' + linha("M-26 13H26", e) + linha("M-20 14V25M20 14V25", e)
    if app == "painel":                   # os ajustes
        filas = ((-11, 9), (11, -9)) if mini else ((-17, 10), (0, -10), (17, 4))
        r = 9.5 if mini else 7.5
        return "".join(linha(f"M-25 {y}H25", e * .8) + bola(x, y, r) + ("" if mini else bola(x, y, 3, cor)) for y, x in filas)
    if app == "monitor":                  # o pulso do computador
        return linha("M-27 4H-14L-5 -19L6 19L14 4H27")
    raise KeyError(app)


def icone(app, lado):
    """O conteúdo de um quadro de 100."""
    if app == "jarvis":
        return simbolo(lado)
    x, y = (50, 50) if lado <= 24 else (X, Y)            # em 16, 20 e 24 o meio cai entre dois pixels, e as linhas ficam nítidas
    return balao(47, CORES[app]) + f'<g transform="translate({x} {y})">{desenho_app(app, lado)}</g>'


# ---- o letreiro: cada letra é um traço, com a linha de base em 0. (largura, traço, [bola do i]) ----
LETRAS = {
    "D": (47, "M0 0V-64H15A32 32 0 0 1 15 0Z"), "A": (52, "M0 0L26 -64L52 0M9 -21H43"), "I": (0, "M0 0V-64"),
    "J": (27, "M27 -64V-17A17 17 0 0 1 -5 -9"), "F": (34, "M36 -64H0V0M0 -33H29"), "i": (0, "M0 0V-42"), "l": (0, "M0 0V-64"),
    "z": (30, "M0 -42H29L0 0H31"), "a": (42, "M42 -21A21 21 0 1 0 0 -21A21 21 0 1 0 42 -21M42 -42V0"),
    "r": (20, "M0 0V-42M0 -20C0 -34 8 -42 21 -42"), "v": (35, "M0 -42L17.5 0L35 -42"), "e": (42, "M0 -21H42A21 21 0 1 0 35 -5.5"),
    "s": (29, "M28 -34C26 -40 21 -42 15 -42C7 -42 1.5 -38 1.5 -32C1.5 -25 8 -23 15 -21.5C23 -20 29.5 -17.5 29.5 -10.5C29.5 -3.5 23 0 15 0C7.5 0 1.5 -3 0 -9"),
    "n": (34, "M0 0V-42M0 -25A17 17 0 0 1 34 -25V0"), "p": (42, "M0 -21A21 21 0 1 0 42 -21A21 21 0 1 0 0 -21M0 -42V19"),
    "f": (18, "M20 -64C10 -64 6 -59 6 -50V0M-5 -42H19"), ",": (3, "M3 0L-1 11"), ".": (0, "M0 0V-.01"),
}
AR = {"r": -7, "v": -5, "A": -5, "z": -2, ",": 2, "f": -4, "F": -7}            # letras abertas pedem menos espaço em volta


def escrever(texto, grossura, cor, bola=None, ar=20):
    """Devolve (largura, svg) do texto em traços."""
    x, saida, antes = grossura / 2, [], ""
    for letra in texto:
        if letra == " ":
            x, antes = x + 24, ""
            continue
        largura, d = LETRAS[letra]
        x += AR.get(letra, 0) if antes else 0
        saida.append(f'<path transform="translate({n(x)} 0)" d="{d}"/>')
        if letra == "i":
            saida.append(f'<circle cx="{n(x)}" cy="-61" r="{n(grossura * .72)}" fill="{bola or cor}" stroke="none"/>')
        x, antes = x + largura + ar + AR.get(letra, 0), letra
    traco = f'fill="none" stroke="{cor}" stroke-width="{grossura}" stroke-linecap="round" stroke-linejoin="round"'
    return x - ar + grossura / 2, f"<g {traco}>{''.join(saida)}</g>"


def nome(cor, bola):
    """DizAI, forte, e Jarvis, leve."""
    w1, a = escrever("DizAI", 11, cor, bola)
    w2, b = escrever("Jarvis", 6, cor, bola)
    return w1 + 26 + w2, f'{a}<g transform="translate({n(w1 + 26)} 0)">{b}</g>'


def svg(largura, altura, dentro, titulo="DizAI - Jarvis"):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n(largura)} {n(altura)}" width="{n(largura * 4)}" height="{n(altura * 4)}" '
            f'role="img"><title>{titulo}</title>{dentro}</svg>\n')


def logo_nome(cor, bola):
    largura, letras = nome(cor, bola)
    escala = .72
    return svg(100 + 16 + largura * escala + 4, 100, simbolo(256) + f'<g transform="translate(116 {n(Y + 32 * escala)}) scale({escala})">{letras}</g>')


def banner():
    """1280x640. O GitHub corta as bordas em alguns lugares: o que importa fica longe delas."""
    largura, letras = nome("#f2f6fb", CIANO)
    _, frase = escrever("Fala, pensa e faz.", 6.5, "#9fb3c8", CIANO)
    escala = 560 / largura
    aneis = []                            # o anel de pontos do relógio, bem fraco, em volta do símbolo
    for volta, (raio, quantos) in enumerate(((214, 54), (262, 66))):
        for k in range(quantos):
            forca = (k % (quantos // 3)) / (quantos // 3 - 1)
            a = 2 * pi * k / quantos + volta * .7
            aneis.append(f'<circle cx="{n(330 + cos(a) * raio)}" cy="{n(320 + sin(a) * raio)}" r="{n(1.6 + 2.6 * min(1, forca))}" '
                         f'fill="{CIANO}" fill-opacity="{n((.1 + .5 * min(1, forca)) * (1 - volta * .28))}"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 640"><rect width="1280" height="640" fill="{FUNDO}"/>{"".join(aneis)}'
            f'<g transform="translate({n(330 - X * 3.3)} {n(320 - Y * 3.3)}) scale(3.3)">{simbolo(256)}</g>'
            f'<g transform="translate(646 330) scale({n(escala)})">{letras}</g><g transform="translate(646 402) scale(.47)">{frase}</g></svg>')


# ---- os arquivos ----
def pintar(texto, largura, altura=None):
    desenho = QSvgRenderer(QByteArray(texto.encode("utf-8")))
    if not desenho.isValid():
        raise ValueError("SVG inválido")
    imagem = QImage(largura, altura or largura, QImage.Format.Format_ARGB32)
    imagem.fill(Qt.GlobalColor.transparent)
    p = QPainter(imagem)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    desenho.render(p, QRectF(imagem.rect()))
    p.end()
    return imagem


def png(imagem):
    b = QBuffer()
    b.open(QBuffer.OpenModeFlag.WriteOnly)
    imagem.save(b, "PNG")
    return bytes(b.data().data())


def bmp(imagem):
    """Um quadro de .ico no formato antigo, que todo programa do Windows lê: BGRA de baixo para cima, e a máscara vazia."""
    lado, dados = imagem.width(), bytes(imagem.constBits())
    linhas = b"".join(dados[y * lado * 4:(y + 1) * lado * 4] for y in range(lado - 1, -1, -1))
    mascara = bytes((lado + 31) // 32 * 4 * lado)
    return struct.pack("<IiiHHIIiiII", 40, lado, lado * 2, 1, 32, 0, len(linhas) + len(mascara), 0, 0, 0, 0) + linhas + mascara


def ico(imagens):
    quadros = [png(i) if i.width() >= 256 else bmp(i) for i in imagens]
    onde, indice = 6 + 16 * len(quadros), b""
    for i, q in zip(imagens, quadros):
        indice += struct.pack("<BBBBHHII", i.width() % 256, i.height() % 256, 0, 0, 1, 32, len(q), onde)
        onde += len(q)
    return struct.pack("<HHH", 0, 1, len(quadros)) + indice + b"".join(quadros)


def quadro(app, lado):
    return pintar(svg(100, 100, icone(app, lado)), lado)


def gerar(pasta=PASTA):
    pasta.mkdir(parents=True, exist_ok=True)
    for arquivo, texto in {"logo.svg": svg(100, 100, simbolo(256)), "logo_nome.svg": logo_nome("#0b1524", "#0f8fc4"),
                           "logo_nome_escuro.svg": logo_nome("#f2f6fb", CIANO)}.items():
        (pasta / arquivo).write_text(texto, encoding="utf-8", newline="\n")
    (pasta / "logo.png").write_bytes(png(pintar(svg(100, 100, simbolo(256)), 1024)))
    (pasta / "banner.png").write_bytes(png(pintar(banner(), 1280, 640).convertToFormat(QImage.Format.Format_RGB32)))
    for app in APPS:
        (pasta / f"{app}.ico").write_bytes(ico([quadro(app, lado) for lado in TAMANHOS]))
    for estado, cor in ESTADOS.items():   # o pystray reduz esta imagem até uns 16 pixels: o desenho já é o pequeno
        apagado = {"anel": "#8a90a0"} if estado == "desconectado" else {}
        (pasta / f"bandeja_{estado}.png").write_bytes(png(pintar(svg(100, 100, simbolo(16, cor, **apagado)), 64)))


def folha(arquivo):
    """Todos os ícones em 16, 32 e 256, em fundo claro e escuro, para olhar antes de aceitar."""
    colunas, passo = len(APPS), 176
    imagem = QImage(colunas * passo, 2 * 410 + 420, QImage.Format.Format_RGB32)
    imagem.fill(QColor("#ffffff"))
    p = QPainter(imagem)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    for f, fundo in enumerate(("#f2f3f5", "#1b1d22")):
        y = f * 410
        p.fillRect(0, y, imagem.width(), 410, QColor(fundo))
        for c, app in enumerate(APPS):
            x = c * passo + 10
            p.drawImage(QRectF(x, y + 10, 156, 156), quadro(app, 256))
            p.drawImage(x, y + 180, quadro(app, 48))
            p.drawImage(x + 54, y + 188, quadro(app, 32))
            p.drawImage(x + 92, y + 192, quadro(app, 24))
            p.drawImage(x + 122, y + 196, quadro(app, 16))
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)       # os de 32 e 16 ampliados, pixel por pixel
            p.drawImage(QRectF(x, y + 240, 64, 64), quadro(app, 32))
            p.drawImage(QRectF(x + 74, y + 240, 80, 80), quadro(app, 16))
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for c, estado in enumerate(ESTADOS):
            i = QImage(str(PASTA / f"bandeja_{estado}.png"))
            p.drawImage(c * 130 + 10, y + 334, i)
            p.drawImage(c * 130 + 84, y + 358, i.scaled(16, 16, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        letreiro = (PASTA / ("logo_nome_escuro.svg" if f else "logo_nome.svg")).read_text(encoding="utf-8")
        t = QSvgRenderer(QByteArray(letreiro.encode("utf-8"))).defaultSize()
        p.drawImage(560, y + 326, pintar(letreiro, round(72 * t.width() / t.height()), 72))
    p.drawImage(QRectF(0, 820, 840, 420), QImage(str(PASTA / "banner.png")))
    p.drawImage(QRectF(900, 850, 360, 360), QImage(str(PASTA / "logo.png")))
    p.end()
    imagem.save(str(arquivo))


if __name__ == "__main__":
    gerar()
    print(f"{len(list(PASTA.iterdir()))} arquivos em {PASTA}")
    if len(sys.argv) > 1:
        folha(sys.argv[1])
