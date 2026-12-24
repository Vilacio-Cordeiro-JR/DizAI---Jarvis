# RELÓGIO-ILHA — um relógio pequeno e fixo embaixo, à esquerda, no centro ou à direita, com os orbs do agente em volta. Aberto pelo agente
# (controller/relogio.py), em processo próprio:
#   python overlay_relogio.py <dados/ponte_local.json>
# Não recebe clique nem teclado (os cliques passam para o que está atrás) e não aparece na barra de tarefas. O desenho é do
# Windows, sem OpenGL. Em espera os orbs só dão voltas na caixa; com o agente trabalhando viram uma animação em cima do
# mostrador. Com o cronômetro, o ponteiro dos segundos vai às 12h e conta (desenharRelogio e _visor). O calendário se abre em cima do relógio quando o agente manda, e fecha sozinho. Sem o agente, a janela fecha.
#
# Os mostradores estão em relogios/<estilo>.svg, uma camada por linha; as animações, em orbs.py. No Reator, no Triângulo e no Ultron são as
# peças do mostrador que acendem para mostrar o que o agente faz, no volume da voz quando ele fala (brilhos.py).

import ctypes
import json
import os
import re
import sys
import time
from datetime import datetime
from functools import lru_cache
from math import cos, exp, pi, sin
from pathlib import Path

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient, QTransform
from PySide6.QtNetwork import QHostAddress, QTcpSocket
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QWidget

PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA))
import brilhos  # noqa: E402
import orbs  # noqa: E402

TAMANHO = {"P": 80, "M": 104, "G": 132}          # a altura da caixa, em pixels
FORA, DENTRO = 14, 12                            # do canto da tela ao cartão do calendário, e do cartão ao relógio
LARGURA_CARTAO, LARGURA_CENTRO, LINHA = 300, 440, 30     # no centro o cartão abre em volta do relógio
LADO = {"esquerda": 0, "centro": 0.5, "direita": 1}       # quanto da folga fica à esquerda
FUNDO, TINTA, FRACO, AZUL, FERIADO = (QColor(c) for c in ("#0b0c0f", "#eceef2", "#a3a9b6", "#5aa9ff", "#f08a7e"))
BRANCO, AMBAR = (255, 255, 255), (255, 190, 84)
PREPARO = 0.7                                    # segundos dos ponteiros até o lugar novo (o mesmo de controller/relogio.py)
QUADRO, QUADRO_ESPERA, QUADRO_JOGO, PARADO = 33, 50, 66, 1000      # milissegundos entre um desenho e o outro
DIAS = ["SEGUNDA", "TERÇA", "QUARTA", "QUINTA", "SEXTA", "SÁBADO", "DOMINGO"]
DIAS_LCD = ["SE", "TE", "QA", "QI", "SX", "SA", "DO"]

# caixa: meia largura, meia altura e quão quadrada (orbs.borda). veu: o que escurece atrás dos orbs, um raio ou um retângulo.
# subs: os mostradores pequenos do cronômetro, {camada do ponteiro: (x do centro, segundos de uma volta)}; com eles, o ponteiro
# grande dos segundos segue com a hora. data: onde e de que tamanho. marca: o raio do triângulo do próximo compromisso.
ESTILOS = {
    "mergulho": {"caixa": (50, 50, 2), "veu": 34.6, "marca": 32},
    "romano": {"caixa": (50, 50, 2), "veu": 36.6, "marca": 34, "data": (24, 0.4, 8.4), "semana": (28.7, 5.4)},
    "corrida": {"caixa": (47, 47, 12), "veu": (-37.6, -37.6, 75.2, 75.2, 2), "marca": 35, "data": (0, 26, 6),
                "subs": {"cs": (-20, 60), "cm": (20, 1800)}},
    "digital": {"caixa": (44, 49, 5), "veu": (-30, -14.5, 60, 33, 2.5), "lcd": True},
    "bicolor": {"caixa": (50, 50, 2), "veu": 35.4, "marca": 33, "data": (25.5, 0.4, 6.4), "saltos": 1},
    # luz: a cor dos orbs e da aura, quantas peças tem a roda, e as camadas de luz do núcleo, que ficam por cima
    # dos ponteiros, com o pino: a bolinha no Reator, o triângulo do meio no Triângulo, o capacete no Ultron
    "reator": {"caixa": (50, 50, 2), "marca": 38, "luz": ((120, 212, 255), 9, "n")},
    "triangulo": {"caixa": (50, 50, 2), "marca": 38, "luz": ((130, 232, 255), 6, "en")},
    "ultron": {"caixa": (50, 50, 2), "marca": 41, "luz": ((255, 58, 58), 8, "en")},
}
SEGMENTOS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc",
             "8": "abcdefg", "9": "abcdfg"}
QUADRADO = QRectF(-54, -54, 108, 108)            # o viewBox dos mostradores


@lru_cache(maxsize=2)
def camadas(estilo):
    """As camadas do mostrador: {fundo, h, m, s, pino} e, no Corrida, os ponteiros pequenos {cs, cm}. Os ponteiros vêm girados no arquivo (10:08) e aqui voltam ao zero."""
    texto = (PASTA / "relogios" / f"{estilo}.svg").read_text(encoding="utf-8")
    defs = re.search(r"<defs>.*?</defs>", texto).group()
    saida = {}
    for nome, camada in re.findall(r'^(?=<g id="(\w+)")(.*)$', texto, re.M):
        if nome != "exemplo":                    # a data e o visor de enfeite, só para a miniatura do painel
            camada = re.sub(r'^(<g id="\w+") transform="[^"]*"', r"\1", camada)
            svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-54 -54 108 108">{defs}{camada}</svg>'
            saida[nome] = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    return saida


@lru_cache(maxsize=64)
def acesas(estilo, lado, ambar):
    """As camadas de luz do mostrador, já desenhadas: {camada: QPixmap}. ambar: tingidas da cor do pedido de permissão."""
    saida = {}
    for nome, camada in camadas(estilo).items():
        if nome in ("fundo", "h", "m", "s", "pino"):
            continue
        desenho = QPixmap(lado, lado)
        desenho.fill(Qt.transparent)
        p = QPainter(desenho)
        p.setRenderHint(QPainter.Antialiasing)
        camada.render(p, QRectF(0, 0, lado, lado))
        if ambar:
            p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            p.fillRect(desenho.rect(), QColor(*AMBAR, 205))
        p.end()
        saida[nome] = desenho
    return saida


@lru_cache(maxsize=64)
def _letras(texto, peso):
    """O texto como desenho, com 100 de altura e o meio das maiúsculas no zero. (caminho, largura)."""
    fonte = QFont("Segoe UI")
    fonte.setPixelSize(100)
    fonte.setWeight(peso)
    medida, caminho = QFontMetricsF(fonte), QPainterPath()
    caminho.addText(-medida.horizontalAdvance(texto) / 2, medida.capHeight() / 2, fonte, texto)
    return caminho, medida.horizontalAdvance(texto)


def escrever(p, x, y, texto, tamanho, cor, peso=QFont.DemiBold):
    p.fillPath(QTransform(tamanho / 100, 0, 0, tamanho / 100, x, y).map(_letras(texto, peso)[0]), cor)


def digito(p, n, x, y, w, h, cor):
    """Um dígito de sete segmentos. Os apagados aparecem de leve, como no cristal líquido."""
    e, m, apagado = w * 0.2, h / 2, QColor(cor)
    apagado.setAlphaF(cor.alphaF() * 0.06)
    for nome, (a, b, c, d) in {
            "a": (e * 0.6, 0, w - e * 1.2, e), "d": (e * 0.6, h - e, w - e * 1.2, e), "g": (e * 0.6, m - e / 2, w - e * 1.2, e),
            "f": (0, e * 0.6, e, m - e * 0.9), "b": (w - e, e * 0.6, e, m - e * 0.9),
            "e": (0, m + e * 0.3, e, m - e * 0.9), "c": (w - e, m + e * 0.3, e, m - e * 0.9)}.items():
        p.setBrush(cor if nome in SEGMENTOS[n] else apagado)
        p.drawRoundedRect(QRectF(x + a, y + b, c, d), e * 0.35, e * 0.35)


def ponteiros(agora, saltos=8):
    """Os ângulos de h, m e s. saltos: quantas vezes por segundo o ponteiro dos segundos anda (8, como nos automáticos)."""
    s = agora.second + agora.microsecond / 1e6
    return {"h": agora.hour % 12 * 30 + agora.minute / 2, "m": agora.minute * 6 + s / 10, "s": int(s * saltos) / saltos * 6}


def volta(segundos, porVolta=60):
    """O ângulo de um ponteiro do cronômetro, que anda 8 vezes por segundo."""
    return int(segundos * 8) / 8 / porVolta * 360 % 360


class Relogio(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput
                         | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setWindowTitle("Relógio do agente")
        self.config = {"estilo": "mergulho", "tamanho": "M", "segundos": True, "marcar": True, "posicao": "esquerda"}
        self.anim, self.jogo = "espera", False
        self.peso = {"espera": 1.0, **dict.fromkeys(orbs.ANIMACOES, 0.0)}
        self.proximo = None                      # {"hora": "15:00", "hoje": True}: o que o mostrador marca
        self.som = ([], -1e9)                    # o volume da frase que a voz está dizendo, e quando ela começou
        self.crono = {}                          # {estado, antes, desde}: vazio = mostra a hora
        self._saida, self._girouEm = {}, -1e9    # de que ângulos os ponteiros saíram, e quando
        self.cartao, self._desenhoCartao, self.abertura, self._fecharEm = None, None, 0.0, 0.0
        self._mostrador = self._sombra = self._chave = None       # o que não se mexe, já desenhado (_parado)
        self.faixa = self._comFaixa = False      # um app cobre o calendário: só fica a parte de baixo, com o relógio. O segundo é o último pedido
        self.fase, self._ultimo = 0.0, time.monotonic()
        self._relogio = QTimer(self)
        self._relogio.setTimerType(Qt.PreciseTimer)
        self._relogio.timeout.connect(self.andar)
        porCima = QTimer(self)
        porCima.timeout.connect(self.conferir)
        porCima.start(1000)
        self._porCima = porCima

    # ---- o que o agente manda ----
    def receber(self, acao, dados):
        if acao == "RELOGIO":
            self.config.update({k: v for k, v in dados.items() if k in self.config})
            if self.config["estilo"] not in ESTILOS:
                self.config["estilo"] = "mergulho"
            if self.config["posicao"] not in LADO:
                self.config["posicao"] = "esquerda"
            self._desenhoCartao = None
        elif acao == "ANIM":
            self.anim = dados.get("anim") if dados.get("anim") in self.peso else "espera"
            self.jogo = bool(dados.get("jogo"))
        elif acao == "SOM":
            self.som = (dados.get("niveis") or [], time.monotonic())
        elif acao == "PROXIMO":
            self.proximo = dados if dados.get("hora") else None
        elif acao == "CRONOMETRO":
            if dados != self.crono:
                self._saida, self._girouEm = self._angulos(datetime.now()), time.monotonic()
                self.crono = dados
        elif acao == "CALENDARIO":
            self.cartao, self._desenhoCartao, self.faixa = dados, None, self._comFaixa
            self._fecharEm = time.monotonic() + float(dados.get("segundos") or 15)
        elif acao == "FAIXA":
            self._comFaixa = bool(dados.get("sim"))
            if not self.cartao or time.monotonic() < self._fecharEm:      # o que está se fechando termina como está
                self.faixa, self._desenhoCartao = self._comFaixa, None
        elif acao == "CALENDARIO_FECHAR":
            self._fecharEm = 0
        else:
            return
        self._posicionar()
        if not self.isVisible():
            self.show()
        self.andar()

    # ---- tamanho e lugar ----
    @property
    def lado(self):
        return TAMANHO.get(self.config["tamanho"], 104)

    @property
    def larguraCartao(self):
        return LARGURA_CENTRO if self.config["posicao"] == "centro" else LARGURA_CARTAO

    def _aoLado(self, margem, largura=0):
        """O x, dentro da janela, de algo encostado na margem do lado escolhido, ou centralizado."""
        return margem + (self.width() - 2 * margem - largura) * LADO[self.config["posicao"]]

    def alturaCartao(self):
        if self.faixa:
            return self.lado + 28
        semanas = -(-(self.cartao["primeiro"] + self.cartao["dias"]) // 7)
        return 46 + LINHA * (1 + semanas) + self.lado + 28

    def _posicionar(self):
        """A janela só cresce enquanto o calendário está aberto. Sempre embaixo, no lado escolhido, acima da barra de tarefas."""
        if self.cartao:
            largura, altura = FORA + self.larguraCartao + 2, FORA + self.alturaCartao() + 2
        else:
            largura = altura = round(FORA + DENTRO + self.lado * 1.2)
        tela = QGuiApplication.primaryScreen().availableGeometry()
        if self.config["posicao"] == "centro":
            largura += largura % 2               # par: o relógio não anda meio pixel quando o calendário abre
        novo = (tela.left() + int((tela.width() - largura) * LADO[self.config["posicao"]]), tela.bottom() + 1 - altura, largura, altura)
        if novo != self.geometry().getRect():
            self.setGeometry(*novo)

    def conferir(self):
        """A cada segundo: ainda no lugar (a tela pode ter mudado) e por cima das outras janelas?"""
        self._posicionar()
        if sys.platform == "win32" and self.isVisible() and QGuiApplication.platformName() == "windows":
            u = ctypes.windll.user32
            u.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, *[ctypes.c_int] * 4, ctypes.c_uint]
            u.SetWindowPos(int(self.winId()), -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)     # HWND_TOPMOST, sem mover nem ativar

    # ---- cronômetro ----
    def cronometrado(self):
        c = self.crono
        if not c:
            return 0.0
        return c["antes"] + (max(0.0, time.monotonic() - c["desde"]) if c["estado"] == "rodando" else 0.0)

    def _angulos(self, agora):
        """Os ângulos de todos os ponteiros. Quando o cronômetro muda de estado, eles vão pelo lado mais curto até o lugar novo."""
        estilo = ESTILOS[self.config["estilo"]]
        alvos, contado = ponteiros(agora, estilo.get("saltos", 8)), self.cronometrado()
        for nome, (_, porVolta) in estilo.get("subs", {}).items():
            alvos[nome] = volta(contado, porVolta)
        if self.crono and "subs" not in estilo:
            alvos["s"] = volta(contado)
        t = (time.monotonic() - self._girouEm) / PREPARO
        if t < 1 - 1e-9:                         # a conta do tempo sobra uns zeros, e 360 no lugar de 0
            for nome in ("s", "cs", "cm"):
                if nome in alvos and nome in self._saida:
                    falta = (alvos[nome] - self._saida[nome] + 180) % 360 - 180
                    alvos[nome] = self._saida[nome] + falta * (1 - (1 - max(0.0, t)) ** 3)
        return alvos

    # ---- animação ----
    def andar(self):
        agora = time.monotonic()
        passou, self._ultimo = min(0.1, agora - self._ultimo), agora
        # com o cronômetro, os orbs ficam em volta da caixa para não cobrir a contagem; só um pedido de permissão passa na frente
        anim = "espera" if self.crono and self.anim != "pede" else self.anim
        parado = self.jogo and anim == "espera"         # com um jogo aberto, só o relógio anda, uma vez por segundo
        mudando = agora - self._girouEm < PREPARO + 0.1
        for nome, peso in self.peso.items():
            alvo = float(nome == anim)
            novo = alvo if parado else peso + (alvo - peso) * (1 - exp(-passou * 6))
            self.peso[nome] = alvo if abs(novo - alvo) < 0.004 else novo
            mudando = mudando or self.peso[nome] != alvo
        if not parado:
            self.fase += passou
        if self.cartao:
            aberto = agora < self._fecharEm
            self.abertura = min(1.0, self.abertura + passou / 0.4) if aberto else max(0.0, self.abertura - passou / 0.25)
            mudando = mudando or self.abertura < 1
            if not aberto and self.abertura == 0:
                self.cartao = self._desenhoCartao = None
                self._posicionar()
        intervalo = (QUADRO if mudando else PARADO if parado else QUADRO_JOGO if self.jogo
                     else QUADRO_ESPERA if anim == "espera" else QUADRO)
        if intervalo == PARADO:                  # desenha logo depois da virada do segundo
            intervalo = 1010 - datetime.now().microsecond // 1000
        self._relogio.start(int(intervalo))
        self.update()

    # ---- desenho ----
    def paintEvent(self, evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if self.cartao:
            self._desenharCartao(p)
        p.translate(self._aoLado(FORA + DENTRO + self.lado / 2), self.height() - FORA - DENTRO - self.lado / 2)
        p.scale(self.lado / 100, self.lado / 100)
        self.desenharRelogio(p, datetime.now())
        p.end()

    def desenharRelogio(self, p, agora):
        estilo, forte = ESTILOS[self.config["estilo"]], 1 - self.peso["espera"]
        mostrador = self._parado(agora)
        if forte < 1:
            p.setOpacity(1 - forte)
            p.drawPixmap(QRectF(-70, -70, 140, 140), self._sombra, QRectF(self._sombra.rect()))
            p.setOpacity(1)
        luzes = self._luzes() if "luz" in estilo else {}
        if luzes:
            self._aura(p, luzes.pop("aura"), estilo["luz"][0])
        p.drawPixmap(QUADRADO, mostrador, QRectF(mostrador.rect()))
        self._acender(p, {k: v for k, v in luzes.items() if k not in estilo["luz"][2]} if luzes else {})
        if luzes and self.proximo and self.config["marcar"]:          # depois das peças acesas, que a cobririam
            self._marca(p, estilo["marca"])
        p.setPen(Qt.NoPen)
        if forte and "veu" in estilo:
            p.setBrush(QColor(4, 6, 9, round(255 * forte * (0.92 if "lcd" in estilo else 0.62))))
            if isinstance(estilo["veu"], tuple):
                *area, canto = estilo["veu"]
                p.drawRoundedRect(QRectF(*area), canto, canto)
            else:
                p.drawEllipse(QPointF(0, 0), estilo["veu"], estilo["veu"])
        if "lcd" in estilo:
            self._visor(p, agora, forte)
        else:
            partes, angulos, subs = camadas(self.config["estilo"]), self._angulos(agora), estilo.get("subs", {})
            for nome in (*subs, "h", "m", "s"):
                if nome == "s" and self.crono and not subs and not luzes:
                    self._placar(p)
                if nome != "s" or self.config["segundos"] or self.crono and not subs:
                    centro = subs[nome][0] if nome in subs else 0
                    p.save()
                    p.translate(centro, 0)
                    p.rotate(angulos[nome])
                    p.translate(-centro, 0)
                    partes[nome].render(p, QUADRADO)
                    p.restore()
            partes["pino"].render(p, QUADRADO)
            if luzes:
                self._acender(p, {k: v for k, v in luzes.items() if k in estilo["luz"][2]})
                if self.crono:                   # por cima de tudo: o capacete do Ultron cobriria os números
                    self._placar(p)
        p.setPen(Qt.NoPen)
        if luzes:
            pede = self.peso["pede"]
            self._pontos(p, orbs.anel(self.fase, estilo["caixa"]), 1, 1, 1, [a + (b - a) * pede for a, b in zip(estilo["luz"][0], AMBAR)])
            return
        for nome, peso in self.peso.items():
            if peso and nome == "espera":
                aperto = 0.86 + 0.14 * peso
                self._pontos(p, orbs.anel(self.fase, estilo["caixa"]), aperto, 1, peso, BRANCO)
            elif peso:
                animacao, velocidade = orbs.ANIMACOES[nome]
                escala = (0.98 if "lcd" in estilo else 1.18) * (0.9 + 0.1 * peso)
                self._pontos(p, animacao((self.fase + 3) * velocidade), escala, escala * 1.15, peso, AMBAR if nome == "pede" else BRANCO)

    # ---- a luz do Reator, do Triângulo e do Ultron ----
    def _volume(self, atraso):
        """O volume da voz há "atraso" segundos. Sem voz (a resposta é só escrita), um sobe e desce de mentira."""
        niveis, desde = self.som
        passou = time.monotonic() - desde - atraso
        if passou < len(niveis) / brilhos.POR_SEGUNDO + 1:         # dizendo a frase, ou na pausa antes da próxima
            return brilhos.volume(niveis, passou)
        return brilhos.fala(self.fase - atraso)

    def _luzes(self):
        """Quanto cada camada de luz brilha agora: {camada: 0 a 1}, e a aura."""
        nome = self.config["estilo"]
        roda, nucleo, anel, aura = brilhos.mistura(nome, self.peso, self.fase, ESTILOS[nome]["luz"][1], self._volume)
        return {**{f"a{k}": forca for k, forca in enumerate(roda)}, "e": anel, "n": nucleo, "r": 0.3 + 0.7 * aura, "aura": aura}

    def _acender(self, p, luzes):
        pede, lado = self.peso["pede"], round(self.lado * 1.08 * self.devicePixelRatioF())
        for ambar, parte in ((False, 1 - pede), (True, pede)):
            desenhos = acesas(self.config["estilo"], lado, ambar) if parte else {}
            for nome, forca in luzes.items():
                if nome in desenhos:
                    p.setOpacity(min(1.0, forca) * parte)
                    p.drawPixmap(QUADRADO, desenhos[nome], QRectF(desenhos[nome].rect()))
        p.setOpacity(1)

    def _aura(self, p, forca, cor):
        """O clarão que escapa em volta da caixa."""
        cor = [a + (b - a) * self.peso["pede"] for a, b in zip(cor, AMBAR)]
        degrade = QRadialGradient(QPointF(0, 0), 61)
        for onde, opaco in ((0.8, 0.85), (0.88, 0.4), (1, 0)):
            degrade.setColorAt(onde, QColor(*map(int, cor), int(255 * opaco * min(1.0, forca))))
        p.setPen(Qt.NoPen)
        p.setBrush(degrade)
        p.drawEllipse(QPointF(0, 0), 61, 61)

    @staticmethod
    def _pontos(p, pontos, escala, escalaRaio, peso, cor):
        for x, y, raio, claro, opaco in pontos:
            p.setBrush(QColor(int(cor[0] * claro), int(cor[1] * claro), int(cor[2] * claro), int(255 * opaco * peso)))
            p.drawEllipse(QPointF(x * escala, y * escala), raio * escalaRaio, raio * escalaRaio)

    @staticmethod
    def _halo(caixa, pixels):
        """Uma sombra larga embaixo do anel: os pontos claros aparecem também em cima de uma janela branca."""
        contorno = QPainterPath()
        for i in range(73):
            onde = QPointF(*orbs.borda(caixa, i * pi / 36))
            contorno.lineTo(onde) if i else contorno.moveTo(onde)
        desenho = QPixmap(round(140 * pixels), round(140 * pixels))
        desenho.fill(Qt.transparent)
        p = QPainter(desenho)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(desenho.width() / 140, desenho.height() / 140)
        p.translate(70, 70)
        for largura in range(17, 1, -2):
            p.setPen(QPen(QColor(6, 9, 14, 19), largura, Qt.SolidLine, Qt.FlatCap, Qt.RoundJoin))
            p.drawPath(contorno)
        p.end()
        return desenho

    def _parado(self, agora):
        """O que não se mexe: a sombra, a caixa, o mostrador, a data e a marca do compromisso. Refeito só quando algo muda."""
        nome, proximo = self.config["estilo"], self.proximo if self.config["marcar"] else None
        densidade = self.devicePixelRatioF()
        chave = (nome, self.lado, densidade, agora.date(), (proximo or {}).get("hora"))
        if chave == self._chave:
            return self._mostrador
        estilo, lado = ESTILOS[nome], round(self.lado * 1.08 * densidade)
        desenho = QPixmap(lado, lado)
        desenho.fill(Qt.transparent)
        p = QPainter(desenho)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(lado / 108, lado / 108)
        p.translate(54, 54)
        camadas(nome)["fundo"].render(p, QUADRADO)
        preto = QColor("#111111")
        if "data" in estilo:
            x, y, tamanho = estilo["data"]
            escrever(p, x, y, str(agora.day), tamanho, preto)
        if "semana" in estilo:
            self._emArco(p, DIAS[agora.weekday()], *estilo["semana"], preto)
        if proximo and "marca" in estilo:
            if "luz" not in estilo:              # nos que têm luz, desenharRelogio a põe por cima das peças acesas
                self._marca(p, estilo["marca"])
        elif proximo:
            escrever(p, -9.5, 29, "PRÓX. " + proximo["hora"], 4.8, QColor("#f3d164"))
        p.end()
        self._chave, self._mostrador = chave, desenho
        self._sombra = self._halo(estilo["caixa"], self.lado / 100 * densidade)
        return desenho

    def _marca(self, p, r):
        """O triângulo do próximo compromisso, na hora dele."""
        h, m = map(int, self.proximo["hora"].split(":"))
        p.save()
        p.rotate(h % 12 * 30 + m / 2)
        marca = QPainterPath(QPointF(-3.2, -r - 5))
        for x, y in ((3.2, -r - 5), (0, -r + 0.5), (-3.2, -r - 5)):
            marca.lineTo(x, y)
        p.setPen(QPen(QColor(0, 0, 0, 102), 0.5))
        p.setBrush(QColor("#ff8a3d"))
        p.drawPath(marca)
        p.restore()

    @staticmethod
    def _emArco(p, texto, raio, tamanho, cor):
        larguras = [_letras(c, QFont.DemiBold)[1] * tamanho / 100 for c in texto]
        onde = -sum(larguras) / 2
        for letra, largura in zip(texto, larguras):
            angulo = (onde + largura / 2) / raio
            p.save()
            p.translate(sin(angulo) * raio, -cos(angulo) * raio)
            p.rotate(angulo * 180 / pi)
            escrever(p, 0, 0, letra, tamanho, cor)
            p.restore()
            onde += largura

    def _visor(self, p, agora, forte):
        """O cristal líquido: escuro no visor claro, e claro quando os orbs escurecem o fundo."""
        n, segundos = round(20 + forte * 205), self.config["segundos"]
        cor, hora = QColor(n, n + 4, n - 3), f"{agora:%H%M}"
        if self.crono:
            return self._visorCronometro(p, cor)
        escrever(p, -7, -8.2, DIAS_LCD[agora.weekday()], 8.5, cor)
        escrever(p, -22, -8.2, "AM" if agora.hour < 12 else "PM", 5, cor)
        dia = str(agora.day)
        for i, d in enumerate(dia):
            digito(p, d, 27 - len(dia) * 7 + i * 7, -12.5, 5.5, 8.5, cor)
        for i, d in enumerate(hora):
            digito(p, d, (-28 if segundos else -22) + i * 10.2 + (3.4 if i > 1 else 0), -1.5, 8.4, 18, cor)
        p.setBrush(cor)
        for y in (4, 10.5):
            p.drawRect(QRectF(-7.6 if segundos else -1.6, y, 2, 2.2))
        if segundos:
            for i, d in enumerate(f"{agora:%S}"):
                digito(p, d, 15 + 7 * i, 5.5, 5.6, 11, cor)

    def _placar(self, p):
        """O tempo em números, para os estilos sem mostradores pequenos: o ponteiro sozinho não conta os minutos."""
        s = int(self.cronometrado())
        texto = f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60:02}:{s % 60:02}"
        largura = 50 if s >= 3600 else 39
        p.setPen(QPen(QColor(255, 255, 255, 90), 0.6))
        p.setBrush(QColor(8, 10, 14, 235))
        p.drawRoundedRect(QRectF(-largura / 2, 11, largura, 17), 4, 4)
        p.setPen(Qt.NoPen)
        escrever(p, 0, 19.5, texto, 13, QColor("#ffffff"), QFont.Bold)

    def _visorCronometro(self, p, cor):
        """Como num Casio: ST em cima, minutos e segundos grandes e os centésimos pequenos. A partir de uma hora, as horas em cima."""
        centesimos = int(self.cronometrado() * 100)
        minutos, segundos, horas = centesimos // 6000 % 60, centesimos // 100 % 60, centesimos // 360000 % 100
        escrever(p, -7, -8.2, "ST", 8.5, cor)
        if horas:
            escrever(p, 25, -8.2, "H", 5, cor)
            for i, d in enumerate(str(horas)):
                digito(p, d, 21.5 - len(str(horas)) * 7 + i * 7, -12.5, 5.5, 8.5, cor)
        for i, d in enumerate(f"{minutos:02}{segundos:02}"):
            digito(p, d, -28 + i * 10.2 + (3.4 if i > 1 else 0), -1.5, 8.4, 18, cor)
        p.setBrush(cor)
        for y in (4, 10.5):
            p.drawRect(QRectF(-7.6, y, 2, 2.2))
        for i, d in enumerate(f"{centesimos % 100:02}"):
            digito(p, d, 15 + 7 * i, 5.5, 5.6, 11, cor)

    # ---- calendário ----
    def _desenharCartao(self, p):
        largura, altura, densidade = self.larguraCartao, self.alturaCartao(), self.devicePixelRatioF()
        if self._desenhoCartao is None:
            desenho = QPixmap(round(largura * densidade), round(altura * densidade))
            desenho.setDevicePixelRatio(densidade)
            desenho.fill(Qt.transparent)
            q = QPainter(desenho)
            q.setRenderHint(QPainter.Antialiasing)
            self._cartaoInteiro(q, altura)
            q.end()
            self._desenhoCartao = desenho
        f = 1 - (1 - self.abertura) ** 3
        largo, alto = largura * f, altura * f             # cresce a partir do relógio
        area = QRectF(self._aoLado(FORA, largo), self.height() - FORA - alto, largo, alto)
        recorte = QPainterPath()
        recorte.addRoundedRect(area, 20, 20)
        p.save()
        p.setClipPath(recorte)
        p.setOpacity(min(1.0, f * 1.4))
        p.drawPixmap(QPointF(self._aoLado(FORA, largura), self.height() - FORA - altura), self._desenhoCartao)
        p.restore()

    def _cartaoInteiro(self, p, altura):
        c, largura = self.cartao, self.larguraCartao

        def fonte(pixels, peso=QFont.Normal):
            f = QFont("Segoe UI")
            f.setPixelSize(pixels)
            f.setWeight(peso)
            p.setFont(f)
            return QFontMetricsF(f)

        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.setBrush(FUNDO)
        p.drawRoundedRect(QRectF(0.5, 0.5, largura - 1, altura - 1), 20, 20)
        if not self.faixa:
            self._mes(p, fonte)
        self._ladoDoRelogio(p, fonte, altura)

    def _mes(self, p, fonte):
        c, largura = self.cartao, self.larguraCartao
        p.setPen(TINTA)
        fonte(16, QFont.DemiBold)
        p.drawText(QRectF(22, 14, largura - 44, 26), Qt.AlignVCenter | (Qt.AlignHCenter if self.config["posicao"] == "centro" else Qt.AlignLeft), c["titulo"])
        coluna = (largura - 28) / 7
        fonte(13, QFont.Medium)
        p.setPen(FRACO)
        for i, letra in enumerate("DSTQQSS"):
            p.drawText(QRectF(14 + i * coluna, 46, coluna, LINHA), Qt.AlignCenter, letra)
        for dia in range(1, c["dias"] + 1):
            casa = c["primeiro"] + dia - 1
            area = QRectF(14 + casa % 7 * coluna, 46 + LINHA * (1 + casa // 7), coluna, LINHA)
            hoje, escolhido = dia == c["hoje"], dia == c["escolhido"]
            if hoje or escolhido:
                p.setPen(QPen(AZUL, 1.5) if hoje else Qt.NoPen)
                p.setBrush(QColor(90, 169, 255, 56) if escolhido else Qt.NoBrush)
                p.drawRoundedRect(area.adjusted(1.5, 1.5, -1.5, -1.5), 8, 8)
            fonte(14, QFont.DemiBold if hoje or escolhido else QFont.Normal)
            p.setPen(FERIADO if dia in c["feriados"] else TINTA)
            p.drawText(area, Qt.AlignCenter, str(dia))
            if dia in c["marcados"]:
                p.setPen(Qt.NoPen)
                p.setBrush(AZUL)
                p.drawEllipse(QPointF(area.center().x(), area.bottom() - 4.5), 2, 2)

    def _ladoDoRelogio(self, p, fonte, altura):
        """O dia, o próximo feriado e os compromissos, ao lado do relógio. No centro, os compromissos ficam à direita e o resto à esquerda."""
        c, posicao = self.cartao, self.config["posicao"]
        x = (self.larguraCartao + self.lado * 1.2) / 2 + 4 if posicao == "centro" else DENTRO + self.lado * 1.1 + 12
        largo, cabe = self.larguraCartao - x - (10 if posicao == "centro" else 12), self.lado + 20
        if posicao == "direita":
            x = 12
        if posicao == "centro":
            self._diaNoCentro(p, fonte, QRectF(14, altura - self.lado - 24, largo, cabe))
        cabecalho = 0 if posicao == "centro" else 42 if c["feriado"] else 24
        itens = c["itens"][:max(1, int((cabe - cabecalho) // 38))]
        y = altura - (self.lado + 28) / 2 - (max(0, cabecalho - 2) + 38 * len(itens)) / 2 - 2

        def linha(texto, pixels, cor, peso=QFont.Normal, recuo=0):
            nonlocal y
            medida = fonte(pixels, peso)
            p.setPen(cor)
            p.drawText(QRectF(x + recuo, y, largo - recuo, 18), Qt.AlignVCenter, medida.elidedText(texto, Qt.ElideRight, largo - recuo))
            y += 18
        if posicao != "centro":
            linha(c["dia"], 14, TINTA, QFont.DemiBold)
            if c["feriado"]:
                linha(c["feriado"], 13, FERIADO)
            y += 4
        for quando, titulo in itens:
            p.fillRect(QRectF(x, y + 1, 3, 34), AZUL)
            linha(quando, 13, FRACO, recuo=10)
            linha(titulo, 13, TINTA, recuo=10)
            y += 2

    def _diaNoCentro(self, p, fonte, area):
        """À esquerda do relógio centralizado: o dia e o feriado, que quebra a linha para caber."""
        c, quebra = self.cartao, Qt.TextWordWrap | Qt.AlignLeft
        medida = fonte(13)
        alto = medida.boundingRect(area, quebra, c["feriado"]).height() if c["feriado"] else 0
        y = area.center().y() - (18 + alto) / 2
        p.setPen(FERIADO)
        p.drawText(QRectF(area.x(), y + 18, area.width(), alto), quebra, c["feriado"])
        medida = fonte(14, QFont.DemiBold)
        p.setPen(TINTA)
        p.drawText(QRectF(area.x(), y, area.width(), 18), Qt.AlignVCenter, medida.elidedText(c["dia"], Qt.ElideRight, area.width()))


class Ponte:
    """A ligação com o agente: só recebe. Sem o agente não há relógio, e o processo fecha."""

    def __init__(self, arquivo, receber):
        self.chave, self.receber, self._resto = os.environ.pop("JARVIS_CHAVE_DA_JANELA", ""), receber, b""
        self.socket = s = QTcpSocket()
        s.connected.connect(self._entrar)
        s.readyRead.connect(self._ler)
        s.disconnected.connect(QApplication.quit)
        s.errorOccurred.connect(lambda *_: QApplication.quit())
        s.connectToHost(QHostAddress("127.0.0.1"), int(json.loads(Path(arquivo).read_text(encoding="utf-8"))["porta"]))

    def _entrar(self):
        entrada = {"action": "ENTRAR", "data": {"chave": self.chave, "pid": os.getpid()}}
        self.socket.write((json.dumps(entrada) + "\n").encode("utf-8"))

    def _ler(self):
        *linhas, self._resto = (self._resto + bytes(self.socket.readAll().data())).split(b"\n")
        for linha in filter(None, linhas):
            env = json.loads(linha.decode("utf-8"))
            self.receber(env["action"], env.get("data") or {})


def main():
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("DizAI.Agente.Relogio")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    janela = Relogio()                           # aparece quando a primeira configuração chega
    ponte = Ponte(sys.argv[1], janela.receber)
    codigo = app.exec()
    del ponte, janela
    sys.stderr.flush()
    os._exit(codigo)


if __name__ == "__main__":
    main()
