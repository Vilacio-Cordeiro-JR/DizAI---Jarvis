# DESENHISTA — transforma em mídia o texto que o Claude escreveu, em processo próprio: se um desenho travar ou derrubar o Qt, o Jarvis
# continua. Aberto por controller/midia.py:  python desenhar_midia.py <tarefa.json>
#
# A tarefa: {tipo, fase, trabalho, saida, nome (do que é para a pessoa), marca (das prévias, em trabalho), largura, altura, fps, kb, duracao, maximo, ffmpeg, voz}. Na saída, uma linha de JSON por vez:
#   {"porcento": 40}   {"pronto": {...}}   {"erro": "...", "doDesenho": true}  (doDesenho: o Claude pode corrigir)
# Nada é baixado e nada do que veio do Claude é executado: o SVG é conferido de novo aqui, e o resto são números e textos.
#   imagem: SVG -> PNG.   vídeo: roteiro -> quadros -> MP4 (opencv; com ffmpeg, H.264 e a narração).   3D: formas -> OBJ, PNG e um giro em MP4.

import json
import math
import os
import re
import subprocess
import sys
import time
import wave
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
for _pasta in (RAIZ / "ilha", RAIZ):
    if str(_pasta) not in sys.path:
        sys.path.insert(0, str(_pasta))

from PySide6.QtCore import QByteArray, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

from model.criacao import midia_validar as validar  # noqa: E402
from model.criacao.midia_validar import ErroMidia  # noqa: E402

FONTE = "Segoe UI"
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TIRA = {"largura": 480, "colunas": 6, "maximo": 48}          # a prévia animada da ilha: uma imagem só, com os quadros lado a lado


def dizer(**d):
    print(json.dumps(d, ensure_ascii=False), flush=True)


def _figura(largura, altura, cor=None):
    q = QImage(largura, altura, QImage.Format_ARGB32_Premultiplied)
    q.fill(QColor(cor) if cor else Qt.transparent)
    return q


def _gravar(figura, caminho):
    """Num arquivo ao lado e só então no lugar: a ilha nunca abre uma imagem pela metade."""
    caminho = Path(caminho)
    parte = caminho.with_name(f"{caminho.stem}.parte.png")
    if not figura.save(str(parte), "PNG"):
        raise OSError(f"não consegui gravar {caminho.name} (disco cheio ou pasta travada?)")
    _trocar(parte, caminho)


def _trocar(parte, caminho):
    for espera in (0.1, 0.3, 0.8, None):                   # o OneDrive e o antivírus seguram o arquivo por um instante
        try:
            return os.replace(parte, caminho)
        except PermissionError:
            if espera is None:
                raise
            time.sleep(espera)


def _svg(texto):
    r = QSvgRenderer()
    if not r.load(QByteArray(texto.encode("utf-8"))) or not r.isValid():
        raise ErroMidia("o Qt não conseguiu abrir este SVG")
    return r


# ---------- imagem ----------
def imagem(t, texto):
    r = _svg(texto)
    caixa = r.viewBoxF()
    if caixa.width() <= 0 or caixa.height() <= 0:
        raise ErroMidia('o SVG precisa de viewBox, como viewBox="0 0 1024 1024"')
    previa = t["fase"] == "previa"
    fator = min(1, 768 / max(t["largura"], t["altura"])) if previa else 1
    largura, altura = max(1, round(t["largura"] * fator)), max(1, round(t["altura"] * fator))
    figura = _figura(largura, altura)
    p = QPainter(figura)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
    escala = min(largura / caixa.width(), altura / caixa.height())           # sem esticar: o que sobra fica transparente
    l, a = caixa.width() * escala, caixa.height() * escala
    r.render(p, QRectF((largura - l) / 2, (altura - a) / 2, l, a))
    p.end()
    if _vazia(figura):
        raise ErroMidia("o desenho saiu vazio: nada aparece dentro do viewBox")
    destino = Path(t["trabalho"]) / f"{t['marca']}.png" if previa else Path(t["saida"]) / f"{t['nome']}.png"
    _gravar(figura, destino)
    arquivos = [] if previa else [destino.name]
    if not previa:
        (Path(t["saida"]) / f"{t['nome']}.svg").write_text(texto, encoding="utf-8")
        arquivos.append(f"{t['nome']}.svg")
    return {"previa": str(destino), **({} if previa else {"principal": str(destino)}), "arquivos": arquivos, "detalhe": f"{largura}x{altura}"}


def _vazia(figura):
    m = figura.scaled(64, 64)
    return not any(m.pixelColor(x, y).alpha() for x in range(64) for y in range(64))


# ---------- vídeo ----------
def _suave(k):
    return k * k * (3 - 2 * k)


def _valor(marcas, s, curva):
    if s <= marcas[0][0]:
        return marcas[0][1]
    for (s0, v0), (s1, v1) in zip(marcas, marcas[1:]):
        if s < s1:
            k = (s - s0) / (s1 - s0)
            return v0 + (v1 - v0) * (0 if curva == "salto" else _suave(k) if curva == "suave" else k)
    return marcas[-1][1]


class Video:
    def __init__(self, roteiro, largura, altura):
        self.cenas, self.largura, self.altura = roteiro["cenas"], largura, altura
        self.pecas = {k: _svg(v) for k, v in roteiro["pecas"].items()}
        for c in self.cenas:
            for x in c["camadas"]:
                x["desenho"] = self.pecas[x["peca"]] if "peca" in x else _svg(x["svg"]) if "svg" in x else None
        # cada peça é desenhada em volta da origem dela, na escala do vídeo: uma folha bem maior que o quadro, com o zero no meio
        self.folha = QRectF(-2 * largura, -2 * altura, 4 * largura, 4 * altura)
        for r in {id(d): d for c in self.cenas for x in c["camadas"] if (d := x["desenho"])}.values():
            r.setViewBox(self.folha)

    def quadro(self, s):
        """A figura do segundo s."""
        i, comeco = 0, 0.0
        while i < len(self.cenas) - 1 and s >= comeco + self.cenas[i]["seg"]:
            comeco += self.cenas[i]["seg"]
            i += 1
        cena, s = self.cenas[i], s - comeco
        figura = self._cena(cena, s)
        passagem = min(0.6, cena["seg"] / 2)
        if i and cena["entra"] != "corte" and s < passagem:
            k, antes = _suave(s / passagem), self._cena(self.cenas[i - 1], self.cenas[i - 1]["seg"])
            p = QPainter(antes)
            if cena["entra"] == "fade":
                p.setOpacity(k)
                p.drawImage(0, 0, figura)
            else:
                p.drawImage(round(self.largura * (1 - k)), 0, figura)
            p.end()
            return antes
        return figura

    def _cena(self, cena, s):
        figura = _figura(self.largura, self.altura, cena["fundo"])
        p = QPainter(figura)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        for c in cena["camadas"]:
            v = {k: _valor(c[k], s, c["curva"]) for k in validar.MOVEIS}
            if v["opacidade"] <= 0 or v["escala"] <= 0:
                continue
            p.save()
            p.setOpacity(v["opacidade"])
            p.translate(v["x"], v["y"])
            p.rotate(v["giro"])
            p.scale(v["escala"], v["escala"])
            if c["desenho"]:
                c["desenho"].render(p, self.folha)
            else:
                self._texto(p, c)
            p.restore()
        p.end()
        return figura

    def _texto(self, p, c):
        fonte = QFont(FONTE)
        fonte.setStyleHint(QFont.SansSerif)
        fonte.setBold(c["negrito"])
        largura = c["larg"] or self.largura * 0.9
        x = {"centro": -largura / 2, "esquerda": 0, "direita": -largura}[c["alinha"]]
        modo = {"centro": Qt.AlignHCenter, "esquerda": Qt.AlignLeft, "direita": Qt.AlignRight}[c["alinha"]] | Qt.AlignVCenter | Qt.TextWordWrap
        p.setPen(QColor(c["cor"]))
        for tamanho in (c["tam"], c["tam"] * 0.8, c["tam"] * 0.6, c["tam"] * 0.45):       # o que não cabe no quadro encolhe
            fonte.setPixelSize(max(6, round(tamanho)))
            p.setFont(fonte)
            caixa = p.boundingRect(QRectF(x, -self.altura, largura, 2 * self.altura), int(modo), c["texto"])
            if caixa.height() <= self.altura * 0.9 and caixa.width() <= largura + 1:
                break
        p.drawText(QRectF(x, -self.altura, largura, 2 * self.altura), int(modo), c["texto"])


def _tira(figuras, fps, caminho):
    """Os quadros numa imagem só, para a ilha animar sem abrir vídeo (o PySide6 Essentials não toca vídeo)."""
    largura = TIRA["largura"]
    altura = round(figuras[0].height() * largura / figuras[0].width() / 2) * 2
    colunas = min(TIRA["colunas"], len(figuras))
    linhas = math.ceil(len(figuras) / colunas)
    folha = _figura(colunas * largura, linhas * altura, "#000000")
    p = QPainter(folha)
    for i, f in enumerate(figuras):
        p.drawImage(i % colunas * largura, i // colunas * altura, f.scaled(largura, altura, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
    p.end()
    _gravar(folha, caminho)
    return {"arquivo": str(caminho), "colunas": colunas, "linhas": linhas, "quadros": len(figuras), "fps": fps, "largura": largura, "altura": altura}


def _matriz(figura):
    import numpy as np
    f = figura.convertToFormat(QImage.Format_RGB888)
    dados = np.frombuffer(f.constBits(), np.uint8).reshape(f.height(), f.bytesPerLine())[:, :f.width() * 3]
    return dados.reshape(f.height(), f.width(), 3)[:, :, ::-1].copy()


def _tentativas():
    """O H.264 do próprio Windows abre em qualquer lugar; o mp4v vem sempre no opencv e é a reserva."""
    import cv2
    janela = [(cv2.CAP_MSMF, "H264")] if sys.platform == "win32" else []
    return [*janela, (cv2.CAP_FFMPEG, "mp4v"), (cv2.CAP_ANY, "mp4v")]


def _contar(nome):
    """Abre de volta e lê até o fim: (quadros, largura, altura)."""
    import cv2
    v = cv2.VideoCapture(nome)
    n, forma = 0, (0, 0)
    try:
        while True:
            leu, q = v.read()
            if not leu:
                break
            n, forma = n + 1, (q.shape[1], q.shape[0])
    finally:
        v.release()
    return n, *forma


def mp4(quadros, total, fps, largura, altura, destino, aoAvancar):
    """quadros(i) -> QImage. Grava e abre de volta para conferir. Trabalha de dentro da pasta, com um nome simples: o opencv não abre
    caminhos com acento no Windows."""
    import cv2
    destino, antes, motivo = Path(destino), os.getcwd(), ""
    os.chdir(destino.parent)
    try:
        for n, (motor, codec) in enumerate(_tentativas()):
            parte = f"{destino.stem}.parte.mp4"
            try:
                v = cv2.VideoWriter(parte, motor, cv2.VideoWriter_fourcc(*codec), float(fps), (largura, altura))
                try:
                    if not v.isOpened():
                        motivo = f"{codec} não abriu"
                        continue
                    for i in range(total):
                        v.write(_matriz(quadros(i)))
                        if i % 12 == 0:
                            aoAvancar(i / total)
                finally:                       # aberto, ele segura o arquivo no Windows: a outra tentativa e a limpeza não conseguiriam
                    v.release()
                lidos = _contar(parte)
            except cv2.error as erro:
                motivo = f"{codec}: {erro}"
                continue
            if lidos[1:] == (largura, altura) and abs(lidos[0] - total) <= 1:
                _trocar(parte, destino.name)
                return {"codec": codec, "quadros": lidos[0]}
            motivo = f"{codec}: gravei {total} quadros e li {lidos[0]}"
        raise OSError(f"o opencv não conseguiu gravar o MP4 neste PC ({motivo})")
    finally:
        try:
            Path(f"{destino.stem}.parte.mp4").unlink(missing_ok=True)
        except OSError:                        # preso por outro programa: o que importa é o erro de cima
            pass
        os.chdir(antes)


def video(t, roteiro):
    fps, segundos = t["fps"], roteiro["segundos"]
    v, total = Video(roteiro, t["largura"], t["altura"]), max(1, round(segundos * fps))
    trabalho, saida = Path(t["trabalho"]), Path(t["saida"])
    if t["fase"] == "previa":                              # três momentos de cada cena, e não o vídeo
        momentos, comeco = [], 0
        for c in roteiro["cenas"]:
            momentos += [comeco + c["seg"] * k for k in (0.25, 0.6, 0.95)]
            comeco += c["seg"]
        figuras = [v.quadro(s) for s in momentos]
        _gravar(figuras[1], trabalho / f"{t['marca']}.png")
        return {"previa": str(trabalho / f"{t['marca']}.png"), "tira": _tira(figuras, 1.5, trabalho / f"{t['marca']}-tira.png"), "arquivos": [],
                "detalhe": f"{len(figuras)} quadros de {len(roteiro['cenas'])} " + ("cena" if len(roteiro["cenas"]) == 1 else "cenas") + f", {segundos:.0f} s"}
    passo, amostra = max(1, total // TIRA["maximo"]), []

    def quadro(i):
        q = v.quadro(i / fps)
        if i % passo == 0 and len(amostra) < TIRA["maximo"]:
            amostra.append(q.scaledToWidth(TIRA["largura"], Qt.SmoothTransformation))
        return q
    destino = saida / f"{t['nome']}.mp4"

    def gravar(i):
        if i == 0:
            amostra.clear()                                # outra tentativa de codec recomeça
        return quadro(i)
    feito = mp4(gravar, total, fps, t["largura"], t["altura"], destino, lambda k: dizer(porcento=round(85 * k)))
    aviso = _acabar(t, destino, roteiro["narracao"], segundos)
    _gravar(amostra[len(amostra) // 2], trabalho / f"{t['marca']}.png")
    return {"previa": str(trabalho / f"{t['marca']}.png"), "tira": _tira(amostra, fps / passo, trabalho / f"{t['marca']}-tira.png"),
            "principal": str(destino), "arquivos": [destino.name], "aviso": aviso, **feito,
            "detalhe": f"{t['largura']}x{t['altura']}, {segundos:.0f} s" + ("" if t.get("narrou") else ", sem som")}


# ---------- som, com o ffmpeg ----------
def _acabar(t, destino, falas, segundos):
    """Com o ffmpeg do PC: H.264 e a narração. Sem ele, o vídeo do opencv já está pronto. Devolve um aviso, ou ""."""
    querNarrar = bool(t.get("narracao"))
    if not t.get("ffmpeg"):
        return "O vídeo ficou sem som: a narração precisa do ffmpeg neste PC." if querNarrar else ""
    som, aviso = None, ""
    if querNarrar and not falas:
        aviso = "O vídeo ficou sem som: o roteiro veio sem falas."
    elif querNarrar:
        try:
            som = _narrar(falas, segundos, t.get("voz") or {}, Path(t["trabalho"]) / "narracao.wav")
        except Exception as erro:                          # a voz é opcional: sem os arquivos dela, o vídeo fica mudo
            aviso = f"O vídeo ficou sem som: a voz do Jarvis não abriu ({str(erro)[:120] or type(erro).__name__})."
    dizer(porcento=90)
    parte = destino.with_name(f"{destino.stem}.som.mp4")
    try:
        for codec in (["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "veryfast"], ["-c:v", "copy"]):
            r = subprocess.run([t["ffmpeg"], "-y", "-nostdin", "-loglevel", "error", "-i", str(destino), *(["-i", str(som)] if som else []), *codec,
                                *(["-c:a", "aac", "-b:a", "160k"] if som else ["-an"]), "-movflags", "+faststart", str(parte)],
                               capture_output=True, timeout=300, creationflags=SEM_JANELA, stdin=subprocess.DEVNULL)
            if r.returncode == 0 and parte.exists() and parte.stat().st_size:
                _trocar(parte, destino)
                t["narrou"] = som is not None
                return aviso
        return aviso or ("O vídeo ficou sem som: o ffmpeg deu erro." if som else "")
    except (OSError, subprocess.TimeoutExpired):
        return aviso or ("O vídeo ficou sem som: o ffmpeg não rodou." if som else "")
    finally:
        parte.unlink(missing_ok=True)


def _narrar(falas, segundos, voz, destino):
    """A voz Faber, que roda neste PC. Cada fala entra no segundo dela, ou logo depois da anterior."""
    import numpy as np
    from voz import fala, modelos
    sintetizar = fala._faber(modelos.PASTA, float(voz.get("velocidade") or 1.12), float(voz.get("entonacao") or 0.667), float(voz.get("variacaoRitmo") or 0.8))
    pedacos, livre, taxa = [], 0, 22050
    for f in falas:
        som, taxa = sintetizar(fala.limpar(f["fala"]))
        inicio = max(int(f["em"] * taxa), livre)
        pedacos.append((inicio, som))
        livre = inicio + len(som)
    tudo = np.zeros(int(segundos * taxa), "float32")
    for inicio, som in pedacos:
        som = som[:max(0, len(tudo) - inicio)]
        tudo[inicio:inicio + len(som)] += som
    with wave.open(str(destino), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(taxa)
        w.writeframes((tudo.clip(-1, 1) * 32767).astype("<i2").tobytes())
    return destino


# ---------- 3D ----------
def objeto3d(t, modelo):
    import midia_3d
    previa = t["fase"] == "previa"
    cena = midia_3d.Cena(modelo, 12 if previa else 32)
    trabalho, saida, largura, altura = Path(t["trabalho"]), Path(t["saida"]), t["largura"], t["altura"]
    if previa:
        largura, altura = 640, round(640 * altura / largura / 2) * 2

    def figura(graus, l=largura, a=altura):
        q = _figura(l, a, "#000000")
        p = QPainter(q)
        cena.pintar(p, l, a, graus)
        p.end()
        return q
    retrato = trabalho / f"{t['marca']}.png" if previa else saida / f"{t['nome']}.png"
    _gravar(figura(-32), retrato)
    faces = sum(len(m[1]) for m in cena.malhas)
    detalhe = f"{len(cena.malhas)} " + ("peça" if len(cena.malhas) == 1 else "peças") + f", {faces} faces"
    if previa:
        n = 24
        tira = _tira([figura(-32 + 360 * i / n) for i in range(n)], 8, trabalho / f"{t['marca']}-tira.png")
        return {"previa": str(retrato), "tira": tira, "arquivos": [], "detalhe": detalhe}
    midia_3d.gravarObj(cena.malhas, saida / f"{t['nome']}.obj")
    total, amostra = 4 * t["fps"], []

    def quadro(i):
        if i == 0:
            amostra.clear()
        q = figura(-32 + 360 * i / total)
        if i % 2 == 0 and len(amostra) < TIRA["maximo"]:
            amostra.append(q.scaledToWidth(TIRA["largura"], Qt.SmoothTransformation))
        return q
    giro = saida / f"{t['nome']}-giro.mp4"
    feito = mp4(quadro, total, t["fps"], largura, altura, giro, lambda k: dizer(porcento=round(90 * k)))
    _acabar({**t, "narracao": False}, giro, [], 0)
    return {"previa": str(retrato), "tira": _tira(amostra, t["fps"] / 2, trabalho / f"{t['marca']}-tira.png"), "principal": str(giro),
            "arquivos": [giro.name, retrato.name, f"{t['nome']}.obj", f"{t['nome']}.mtl"], "detalhe": detalhe, **feito}


def desenhar(t):
    if not all(re.fullmatch(r"[\w-]{1,80}", t[k]) for k in ("nome", "marca")):
        raise OSError("nome de arquivo inválido")
    _, dados = validar.ler(t["trabalho"], t["tipo"], t["kb"], t.get("duracao") or 0, t.get("maximo") or 30)
    return {"imagem": imagem, "video": video, "3d": objeto3d}[t["tipo"]](t, dados)


def main():
    for canal in (sys.stdout, sys.stderr):
        canal.reconfigure(encoding="utf-8")
    app = QGuiApplication(sys.argv[:1])
    try:
        dizer(pronto=desenhar(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))))
    except ErroMidia as erro:
        dizer(erro=str(erro), doDesenho=True)
    except MemoryError:
        dizer(erro="faltou memória para este desenho", doDesenho=False)
    except Exception as erro:
        dizer(erro=f"{type(erro).__name__}: {erro}", doDesenho=False)
    del app


if __name__ == "__main__":
    main()
