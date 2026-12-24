# MONITOR DO PC NA TELA — textos por cima de tudo, num canto do monitor, como o do MSI Afterburner. Aberto pelo agente
# (controller/monitor.py), em processo próprio:
#   python overlay_monitor.py <dados/monitor.json> <pid do agente>
# Não recebe clique nem teclado (os cliques passam para o que está atrás) e não aparece na barra de tarefas.
# Lê os sensores (model/pc/sensores.py) numa thread e redesenha só quando o texto muda: quase nada de processador e nada de placa
# de vídeo (o desenho é do Windows, sem OpenGL). Fecha sozinho quando o agente fecha. Com o item FPS marcado, roda o PresentMon
# (model/pc/fps.py) e grava o FPS em dados/fps.json para o agente.
# Em jogos em "tela cheia exclusiva" o Windows não deixa janela nenhuma por cima: use "tela cheia sem bordas" (borderless).

import ctypes
import json
import os
import sys
import threading
import time
from pathlib import Path

PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA.parent))

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal  # noqa: E402
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPainterPath, QPen, QPolygonF  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from model.pc import fps as modFps  # noqa: E402
from model.pc import sensores  # noqa: E402
from view import marca  # noqa: E402

TAMANHO = {"pequeno": 13, "medio": 16, "grande": 21}
# como o MSI Afterburner: o nome de cada grupo na cor dele, os números em laranja, a linha do FPS em branco
COR_GRUPO = {"CPU": "#4aa8ff", "RAM": "#4aa8ff", "GPU": "#3fd16a", "VRAM": "#3fd16a", "SSD": "#c38bff", "FAN": "#3fd1c6",
             "REDE": "#ffd75e", "W": "#ff6b6b", "FPS": "#ff8fb3", "HORA": "#c9ced8"}
COR_VALOR, COR_FPS, COR_GRAFICO = QColor("#ff9f1a"), QColor("#ffffff"), QColor("#d8dbe2")
ROTULO = {"CPU": "CPU", "RAM": "RAM", "GPU": "GPU", "VRAM": "VRAM", "SSD": "SSD", "FAN": "FAN", "REDE": "NET", "W": "PC", "FPS": "FPS",
          "HORA": ""}
MARGEM = 10


if sys.platform == "win32":
    from ctypes import wintypes
    _k = ctypes.WinDLL("kernel32")
    _k.OpenProcess.restype = wintypes.HANDLE
    _k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _k.CloseHandle.argtypes = [wintypes.HANDLE]
    _u = ctypes.WinDLL("user32")
    _u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]


def agenteVivo(pid):
    if sys.platform == "win32":
        k = _k
        h = k.OpenProcess(0x00100000, False, int(pid))         # SYNCHRONIZE
        if not h:
            return False
        try:
            return k.WaitForSingleObject(h, 0) != 0            # 0 = o processo terminou
        finally:
            k.CloseHandle(h)
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def linhas(itens, leitura):
    """[(rótulo do grupo, [(número, unidade, marca), ...])] só com o que tem leitura, na ordem do catálogo.
    O gráfico do frametime não é uma linha de texto: é desenhado embaixo (grafico)."""
    saida = []
    for grupo in sensores.GRUPOS:
        partes = []
        for id in (i for i in itens if sensores.ITENS.get(i, {}).get("grupo") == grupo and i != "fps_grafico"):
            valor = leitura.get(id)
            if valor is None or valor == []:
                continue
            item = sensores.ITENS[id]
            unidade = "" if id == "hora" else item["unidade"]
            if id == "fans":
                partes += [(sensores.formatar(id, [f], comUnidade=False), unidade, "") for f in valor]
            else:
                partes.append((sensores.formatar(id, valor, comUnidade=False), unidade, item["marca"]))
        if partes:
            saida.append((ROTULO[grupo], partes))
    return saida


def grafico(itens, leitura):
    """Os últimos tempos de quadro (ms), se o gráfico está marcado e há um jogo na frente; senão []."""
    valores = leitura.get("fps_grafico") if "fps_grafico" in itens else None
    return [float(v) for v in valores] if isinstance(valores, list) and len(valores) >= 2 else []


class Leituras(QObject):
    chegou = Signal(object)

    def __init__(self, config):
        super().__init__()
        self.config = config
        self.leitor = sensores.Leitor(config.get("lhm") or sensores.LHM_PADRAO)
        threading.Thread(target=self._rodar, daemon=True).start()

    def _rodar(self):
        while True:
            inicio = time.monotonic()
            try:
                if self.leitor.lhm != (self.config.get("lhm") or sensores.LHM_PADRAO):
                    self.leitor = sensores.Leitor(self.config.get("lhm") or sensores.LHM_PADRAO)
                self.chegou.emit(self.leitor.ler())
            except Exception as erro:          # um sensor com problema não fecha o monitor
                print(f"leitura: {type(erro).__name__}: {erro}", file=sys.stderr)
            espera = float(self.config.get("intervalo") or 1)
            time.sleep(max(0.2, espera - (time.monotonic() - inicio)))


class Monitor(QWidget):
    def __init__(self, arquivo, pid):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput
                         | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.arquivo, self.pid = Path(arquivo), pid
        self.config, self._mudou, self._texto, self._desenho = {}, 0, None, []
        self.ler()
        self.leituras = Leituras(self.config)
        self.leituras.chegou.connect(self.chegou)
        self._ultima, self._quadros, self._grafico = {}, {}, []
        self.quadros = modFps.Quadros()
        self.arquivoFps = self.arquivo.with_name("fps.json")
        relogio = QTimer(self)
        relogio.timeout.connect(self.conferir)
        relogio.start(1000)
        self._relogio = relogio
        rapido = QTimer(self)                   # o FPS e o gráfico andam mais depressa que os sensores
        rapido.timeout.connect(self.contarQuadros)
        rapido.start(250)
        self._rapido = rapido

    # ---- FPS (PresentMon) ----
    def querFps(self):
        return any(i in (self.config.get("itens") or []) for i in modFps.QUEREM)

    def contarQuadros(self):
        if not self.querFps():
            if self._quadros:
                self._quadros = {}
                self.mostrar(self._ultima)
            return
        self.quadros.iniciar()
        self._quadros = self.quadros.ler()
        self.mostrar(self._ultima)

    def chegou(self, leitura):
        self.mostrar(leitura)

    def fechar(self):
        self.quadros.parar()

    # ---- configuração ----
    def ler(self):
        try:
            mudou = self.arquivo.stat().st_mtime
        except OSError:
            return False
        if mudou == self._mudou:
            return False
        try:
            novo = json.loads(self.arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        self._mudou = mudou
        self.config.clear()
        self.config.update(novo)
        return True

    def conferir(self):
        """A cada segundo: o agente ainda existe? a configuração mudou? ainda por cima das outras janelas?"""
        if not agenteVivo(self.pid):
            QApplication.quit()
            return
        if self.ler():
            if self.config.get("fechar"):       # o agente pediu: sair por aqui fecha também o PresentMon (main)
                QApplication.quit()
                return
            self._texto = None
            self.mostrar(self._ultima)
        if self.querFps():
            modFps.gravar(self.arquivoFps, self._quadros, self.quadros.estado())      # para o agente responder o FPS
        elif self.quadros.processo is not None:
            self.quadros.parar()
        if sys.platform == "win32" and self.isVisible():
            _u.SetWindowPos(int(self.winId()), -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)     # HWND_TOPMOST, sem mover nem ativar

    # ---- desenho ----
    def mostrar(self, leitura):
        self._ultima = leitura
        leitura = {**leitura, **{k: v for k, v in self._quadros.items()}} if self._quadros else leitura
        itens = self.config.get("itens") or []
        conteudo = linhas(itens, leitura)
        self._grafico = grafico(itens, leitura)
        chave = (json.dumps(conteudo, ensure_ascii=False), bool(self._grafico), self.config.get("tamanho"), self.config.get("canto"))
        if chave == self._texto:
            if self._grafico:
                self.update()                   # só o gráfico mudou
            return
        self._texto = chave
        px = TAMANHO.get(self.config.get("tamanho"), 16)
        grande, pequena, rotulo = QFont("Segoe UI", 10, QFont.Bold), QFont("Segoe UI", 10, QFont.DemiBold), QFont("Segoe UI", 10, QFont.Black)
        grande.setPixelSize(px)
        rotulo.setPixelSize(px)
        pequena.setPixelSize(max(9, round(px * 0.62)))
        mg, mp, mr = QFontMetricsF(grande), QFontMetricsF(pequena), QFontMetricsF(rotulo)
        coluna = max((mr.horizontalAdvance(r) for r, _ in conteudo), default=0) + px * 0.9
        altura = mg.height() * 1.05

        def largura(parte):
            numero, unidade, marca = parte
            return mg.horizontalAdvance(numero) + sum(mp.horizontalAdvance(e) + px * 0.15 for e in (unidade, marca) if e) + 2

        # colunas alinhadas entre as linhas, como no Afterburner
        larguras = {}
        for _, partes in conteudo:
            for n, parte in enumerate(partes):
                larguras[n] = max(larguras.get(n, 0), largura(parte))
        self._desenho, total = [], 0
        grupos = {ROTULO[g]: g for g in sensores.GRUPOS}
        for n, (nome, partes) in enumerate(conteudo):
            base = MARGEM + mg.ascent() + n * altura
            grupo = grupos.get(nome, "HORA")
            cor = COR_FPS if grupo == "FPS" else COR_VALOR
            self._desenho.append((nome, rotulo, QColor(COR_GRUPO.get(grupo, "#c9ced8")), QPointF(MARGEM, base)))
            x = MARGEM + coluna
            for k, (numero, unidade, marca) in enumerate(partes):
                self._desenho.append((numero, grande, cor, QPointF(x, base)))
                y = x + mg.horizontalAdvance(numero) + 2
                for extra in (unidade, marca):
                    if extra:
                        self._desenho.append((extra, pequena, cor, QPointF(y, base - mg.ascent() + mp.ascent())))      # em cima, menor
                        y += mp.horizontalAdvance(extra) + px * 0.15
                x += larguras[k] + px * 0.9
            total = max(total, x)
        altura_texto = MARGEM + altura * len(conteudo)
        self._px, self._pequena = px, pequena
        self._areaGrafico = None
        if self._grafico:
            alto = round(px * 2.6)
            largo = max(total - MARGEM, px * 16)
            topo = altura_texto + mp.height() + 4
            self._areaGrafico = QRectF(MARGEM, topo, largo, alto)
            total = max(total, MARGEM + largo)
            altura_texto = topo + alto
        if not conteudo and not self._grafico:
            self.hide()
            return
        self.resize(int(total + MARGEM), int(altura_texto + MARGEM))
        self._posicionar()
        if not self.isVisible():
            self.show()
        self.update()

    def _posicionar(self):
        tela = QGuiApplication.primaryScreen().geometry()
        canto = self.config.get("canto") or "superior-esquerdo"
        lado = int(self.config.get("aoLado") or 0)          # a ilha aberta ocupa este lado da tela
        x = tela.left() + lado if canto.endswith("esquerdo") else tela.right() - self.width() - lado
        y = tela.top() if canto.startswith("superior") else tela.bottom() - self.height() - 48 - int(self.config.get("acima") or 0)      # acima da barra de tarefas (e do relógio)
        self.move(x, y)

    def _texto_(self, p, texto, fonte, cor, onde, contorno):
        caminho = QPainterPath()
        caminho.addText(onde, fonte, texto)
        p.strokePath(caminho, contorno)          # borda escura: dá para ler em cima de qualquer fundo
        p.fillPath(caminho, cor)

    def paintEvent(self, evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        contorno = QPen(QColor(0, 0, 0, 220), 3.2)
        contorno.setJoinStyle(Qt.RoundJoin)
        for texto, fonte, cor, onde in self._desenho:
            self._texto_(p, texto, fonte, cor, onde, contorno)
        if self._grafico and self._areaGrafico is not None:
            self._desenharGrafico(p, contorno)
        p.end()

    def _desenharGrafico(self, p, contorno):
        area, valores = self._areaGrafico, self._grafico
        mp = QFontMetricsF(self._pequena)
        rosa = QColor(COR_GRUPO["FPS"])
        self._texto_(p, "Frametime", self._pequena, rosa, QPointF(area.left(), area.top() - 4), contorno)
        atual = sensores.formatar("frametime", valores[-1])
        self._texto_(p, atual, self._pequena, rosa, QPointF(area.right() - mp.horizontalAdvance(atual), area.top() - 4), contorno)
        p.fillRect(area, QColor(0, 0, 0, 70))
        teto = max(max(valores) * 1.15, sum(valores) / len(valores) * 2, 1.0)
        passo = area.width() / max(1, len(valores) - 1)
        pontos = QPolygonF([QPointF(area.left() + n * passo, area.bottom() - min(v, teto) / teto * area.height())
                            for n, v in enumerate(valores)])
        sombra = QPen(QColor(0, 0, 0, 200), 3.0)
        p.setPen(sombra)
        p.drawPolyline(pontos)
        p.setPen(QPen(COR_GRAFICO, 1.4))
        p.drawPolyline(pontos)


def criar(arquivo, pid):
    """Monta a janela, sem mostrar. Usado também pelos testes."""
    return Monitor(arquivo, pid)


def main():
    arquivo, pid = sys.argv[1], int(sys.argv[2])
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("DizAI.Agente.Monitor")
    app = QApplication(sys.argv)
    app.setWindowIcon(marca.icone("monitor"))
    app.setQuitOnLastWindowClosed(False)            # escondido (nada escolhido) continua esperando a configuração
    janela = criar(arquivo, pid)
    codigo = app.exec()
    janela.hide()
    janela.fechar()                                 # fecha o PresentMon, se estava aberto
    del janela
    sys.stderr.flush()
    os._exit(codigo)


if __name__ == "__main__":
    main()
