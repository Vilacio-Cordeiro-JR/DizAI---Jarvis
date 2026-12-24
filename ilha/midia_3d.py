# 3D SIMPLES — das formas do modelo.json (ou de um OBJ) aos triângulos, e dos triângulos à figura. Só numpy e QPainter, sem placa de vídeo.
#
# As faces são pintadas da mais longe para a mais perto, com uma luz fixa. Sem mapa de profundidade: onde duas peças se atravessam, a
# emenda é aproximada (por isso as faces grandes são divididas). Serve para mostrar um objeto, e não para um acabamento de estúdio.

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPolygonF, QRadialGradient

from model.criacao.midia_validar import MAX_FACES, ErroMidia

LUZ = np.array([0.45, 0.8, 0.55]) / np.linalg.norm([0.45, 0.8, 0.55])
CONTRALUZ = np.array([-0.7, 0.2, -0.3]) / np.linalg.norm([-0.7, 0.2, -0.3])


# ---------- formas -> (vértices, triângulos) ----------
def _grade(pontos, fechaU, fechaV):
    """Uma malha de linhas x colunas de pontos -> triângulos."""
    n, m = pontos.shape[:2]
    i, j = np.meshgrid(np.arange(n if fechaU else n - 1), np.arange(m if fechaV else m - 1), indexing="ij")
    i, j = i.ravel(), j.ravel()
    a, b, c, d = i * m + j, (i + 1) % n * m + j, (i + 1) % n * m + (j + 1) % m, i * m + (j + 1) % m
    return pontos.reshape(-1, 3), np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])


def _torno(perfil, lados):
    """Gira o perfil [raio, altura] em volta do eixo y."""
    r, y = np.array(perfil, float).T
    t = np.arange(lados) * 2 * math.pi / lados
    return _grade(np.stack([np.outer(r, np.cos(t)), np.repeat(y[:, None], lados, 1), np.outer(r, np.sin(t))], 2), False, True)


def _orelhas(p):
    """Triângulos de um polígono simples, que pode ter reentrâncias."""
    p = np.array(p, float)
    area = np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])
    resta = list(range(len(p))) if area > 0 else list(range(len(p)))[::-1]
    lado = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])  # noqa: E731
    saida = []
    while len(resta) > 3:
        for k in range(len(resta)):
            i, j, m = resta[k - 1], resta[k], resta[(k + 1) % len(resta)]
            a, b, c = p[i], p[j], p[m]
            if lado(a, b, c) > 1e-12 and not any(lado(a, b, p[q]) >= 0 and lado(b, c, p[q]) >= 0 and lado(c, a, p[q]) >= 0
                                                 for q in resta if q not in (i, j, m)):
                saida.append((i, j, m))
                resta.pop(k)
                break
        else:                              # se cruza: fecha em leque, e não fica preso
            return saida + [(resta[0], resta[k], resta[k + 1]) for k in range(1, len(resta) - 1)]
    return saida + [tuple(resta)]


def _forma(p, lados):
    f = p["forma"]
    if f == "caixa":
        x, y, z = (np.array(p["tam"]) / 2)
        v = np.array([[sx * x, sy * y, sz * z] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)])
        q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        return v, np.array([t for a, b, c, d in q for t in ((a, b, c), (a, c, d))])
    if f == "esfera":
        t = np.linspace(-math.pi / 2, math.pi / 2, max(6, lados // 2) + 1)
        return _torno(np.stack([np.cos(t).clip(0) * p["raio"], np.sin(t) * p["raio"]], 1), lados)
    if f == "cilindro":
        a, r2 = p["altura"] / 2, p.get("raio2", p["raio"])
        return _torno([[0, -a], [p["raio"], -a], [r2, a], [0, a]], lados)
    if f == "torno":
        return _torno(p["perfil"], lados)
    if f == "toro":
        t, u = (np.arange(n) * 2 * math.pi / n for n in (lados, max(6, lados // 2)))
        r = p["raio"] + p["tubo"] * np.cos(u)
        return _grade(np.stack([np.outer(np.cos(t), r), np.tile(p["tubo"] * np.sin(u), (len(t), 1)), np.outer(np.sin(t), r)], 2), True, True)
    if f == "extrusao":
        q, a, n = np.array(p["pontos"], float), p["altura"] / 2, len(p["pontos"])
        v = np.concatenate([np.column_stack([q, np.full(n, z)]) for z in (-a, a)])
        tampa = np.array(_orelhas(q))
        i = np.arange(n)
        j = (i + 1) % n
        return v, np.concatenate([tampa[:, ::-1], tampa + n, np.stack([i, j, j + n], 1), np.stack([i, j + n, i + n], 1)])
    v = np.array(p["v"], float)
    return v, np.array([t for face in p["f"] for t in ((face[0], face[k], face[k + 1]) for k in range(1, len(face) - 1))])


def _giro(graus):
    x, y, z = np.radians(graus)
    rx = np.array([[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]])
    ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    rz = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
    return ry @ rx @ rz


def montar(modelo, lados):
    """[(vértices, triângulos, cor, fechada)], uma malha por cópia de peça, já no lugar dela. fechada: as faces olham para fora, e as de
    trás não precisam ser pintadas."""
    malhas, total = [], 0
    for p in modelo["pecas"]:
        v, t = _forma(p, lados)
        v = (v * p["escala"]) @ _giro(p["giro"]).T + p["pos"]
        v2 = v[t]                          # sem os triângulos de área zero, dos polos e das pontas
        t = t[np.linalg.norm(np.cross(v2[:, 1] - v2[:, 0], v2[:, 2] - v2[:, 0]), axis=1) > 1e-12]
        fechada = p["forma"] in ("caixa", "esfera", "cilindro", "toro", "extrusao")
        if fechada and np.einsum("ij,ij->i", v[t[:, 0]] - v.mean(0), np.cross(v[t[:, 1]] - v.mean(0), v[t[:, 2]] - v.mean(0))).sum() < 0:
            t = t[:, ::-1]                 # o volume deu negativo: as faces olhavam para dentro
        r = p.get("repete") or {"n": 1, "passo": [0, 0, 0], "giro": [0, 0, 0]}
        for k in range(r["n"]):
            total += len(t)
            if total > MAX_FACES:
                raise ErroMidia(f"o modelo passou de {MAX_FACES} triângulos: use menos peças ou menos cópias")
            malhas.append((v @ _giro(np.array(r["giro"]) * k).T + np.array(r["passo"]) * k, t, p["cor"], fechada))
    if not total:
        raise ErroMidia("o modelo não tem nenhuma face com tamanho")
    return malhas


def gravarObj(malhas, caminho):
    """O modelo em OBJ e MTL, que abrem em qualquer programa de 3D."""
    cores = {c: f"cor{i}" for i, c in enumerate(dict.fromkeys(m[2] for m in malhas), 1)}
    linhas, base = [f"mtllib {caminho.stem}.mtl"], 1
    for n, (v, t, cor, _) in enumerate(malhas, 1):
        linhas += [f"o peca{n}", f"usemtl {cores[cor]}", *("v %.5g %.5g %.5g" % tuple(p) for p in v), *("f %d %d %d" % tuple(f + base) for f in t)]
        base += len(v)
    caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    caminho.with_suffix(".mtl").write_text("".join(
        "newmtl {}\nKd {:.4f} {:.4f} {:.4f}\nd 1\n\n".format(nome, *(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))) for c, nome in cores.items()), encoding="utf-8")


# ---------- a figura ----------
class Cena:
    """Prepara uma vez e pinta de qualquer lado."""

    def __init__(self, modelo, lados):
        self.malhas, self.fundo = montar(modelo, lados), QColor(modelo["fundo"])
        t = np.concatenate([v[f] for v, f, _, _ in self.malhas])
        cor = np.concatenate([np.tile([int(c[i:i + 2], 16) for i in (1, 3, 5)], (len(f), 1)) for _, f, c, _ in self.malhas]).astype(float)
        fechada = np.concatenate([np.full(len(f), sim) for _, f, _, sim in self.malhas])
        cor = np.column_stack([cor, fechada])          # a quarta coluna vai junto quando uma face é dividida
        baixo, alto = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0)
        centro = (baixo + alto) / 2
        self.raio = float(np.linalg.norm(t.reshape(-1, 3) - centro, axis=1).max()) or 1.0
        self.t, cor = self._dividir((t - centro) / self.raio, cor)
        self.cor, self.fechada = cor[:, :3], cor[:, 3] > 0
        self.chao = float((baixo[1] - centro[1]) / self.raio)
        self.pegada = float(np.linalg.norm((alto - baixo)[[0, 2]]) / 2 / self.raio)

    @staticmethod
    def _dividir(t, cor, maior=0.4):
        """Uma face grande atravessa a ordem das pequenas: corta o lado mais longo até caber."""
        for _ in range(10):
            lados = np.linalg.norm(t - np.roll(t, -1, 1), axis=2)
            grandes = lados.max(1) > maior
            if not grandes.any() or len(t) + grandes.sum() > 2 * MAX_FACES:
                break
            g, k = t[grandes], lados[grandes].argmax(1)
            i = np.arange(len(g))
            a, b, c = g[i, k], g[i, (k + 1) % 3], g[i, (k + 2) % 3]
            meio = (a + b) / 2
            t = np.concatenate([t[~grandes], np.stack([a, meio, c], 1), np.stack([meio, b, c], 1)])
            cor = np.concatenate([cor[~grandes], cor[grandes], cor[grandes]])
        return t, cor

    def pintar(self, p, largura, altura, graus, inclinar=20):
        ceu = QLinearGradient(0, 0, 0, altura)
        ceu.setColorAt(0, self.fundo.lighter(135))
        ceu.setColorAt(1, self.fundo.darker(135))
        p.fillRect(QRectF(0, 0, largura, altura), ceu)
        p.setRenderHint(QPainter.Antialiasing)
        distancia, foco = 3.6, min(largura, altura) * 1.62
        camera = _giro([inclinar, 0, 0]) @ _giro([0, graus, 0])
        t = self.t @ camera.T
        fundo = distancia - t[:, :, 2]
        tela = np.stack([largura / 2 + foco * t[:, :, 0] / fundo, altura / 2 - foco * t[:, :, 1] / fundo], 2)
        # a sombra no chão
        c = camera @ np.array([0, self.chao, 0])
        x, y, e = largura / 2 + foco * c[0] / (distancia - c[2]), altura / 2 - foco * c[1] / (distancia - c[2]), foco / (distancia - c[2]) * self.pegada * 1.25
        p.save()
        p.translate(x, y)
        p.scale(1, max(0.05, math.sin(math.radians(inclinar))))
        sombra = QRadialGradient(0, 0, max(1, e))
        sombra.setColorAt(0, QColor(0, 0, 0, 120))
        sombra.setColorAt(0.6, QColor(0, 0, 0, 60))
        sombra.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(sombra)
        p.drawEllipse(QPointF(0, 0), e, e)
        p.restore()
        # a luz: fica parada em relação à câmera, e o objeto gira
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        n /= np.linalg.norm(n, axis=1)[:, None] + 1e-12
        costas = np.einsum("ij,ij->i", n, np.array([0, 0, distancia]) - t.mean(1)) < 0
        n[costas] *= -1                    # numa malha aberta, a face vale dos dois lados
        ve = ~(costas & self.fechada)
        n, tela, fundo, corDaFace = n[ve], tela[ve], fundo[ve], self.cor[ve]
        brilho = 0.34 + 0.62 * (n @ LUZ).clip(0) + 0.16 * (n @ CONTRALUZ).clip(0)
        reflexo = 70 * (n @ ((LUZ + [0, 0, 1]) / np.linalg.norm(LUZ + [0, 0, 1]))).clip(0) ** 24
        cores = (corDaFace * brilho[:, None] + reflexo[:, None]).clip(0, 255).astype(int)
        ordem = np.argsort(-fundo.mean(1))
        for (a, b, c), (r, g, z) in zip(tela[ordem].tolist(), cores[ordem].tolist()):
            cor = QColor(r, g, z)
            p.setBrush(cor)
            p.setPen(QPen(cor, 0.8))       # fecha a fresta entre duas faces vizinhas
            p.drawPolygon(QPolygonF([QPointF(*a), QPointF(*b), QPointF(*c)]))
