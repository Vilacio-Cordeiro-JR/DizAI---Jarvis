# SKILL — mouse: mover, clicar, arrastar e rolar neste PC.
# Segurança em skills/_comum/controle.py.

import sys
from pathlib import Path

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _comum import controle  # noqa: E402
from model.ia.skills import parametros as _p  # noqa: E402

BOTOES = {"esquerdo": "left", "left": "left", "direito": "right", "right": "right", "meio": "middle", "middle": "middle"}


def _ponto(g, x, y):
    """Confere se o ponto está na tela. Afasta 1 px das bordas para não disparar o failsafe dos cantos."""
    largura, altura = g.size()
    x, y = int(x), int(y)
    if not (0 <= x < largura and 0 <= y < altura):
        raise controle.Bloqueado(f"o ponto ({x}, {y}) está fora da tela ({largura}x{altura})")
    return min(max(x, 1), largura - 2), min(max(y, 1), altura - 2)


def posicaoDoMouse():
    def acao(g):
        x, y = g.position()
        largura, altura = g.size()
        return f"O mouse está em ({x}, {y}). Tela de {largura}x{altura}."
    return controle.executar("ler posição do mouse", acao)


def moverMouse(x, y, duracao=0.3):
    def acao(g):
        px, py = _ponto(g, x, y)
        g.moveTo(px, py, duration=max(0.0, min(float(duracao), 3.0)))
        return f"Mouse movido para ({px}, {py})."
    return controle.executar(f"mover mouse para ({x}, {y})", acao)


def clicar(x=None, y=None, botao="esquerdo", cliques=1):
    b = BOTOES.get(str(botao).lower())
    cliques = int(cliques)
    if not b:
        return "Não fiz: botão deve ser esquerdo, direito ou meio."
    if not 1 <= cliques <= 3:
        return "Não fiz: cliques deve ser 1, 2 ou 3."
    if (x is None) != (y is None):
        return "Não fiz: informe x e y juntos, ou nenhum dos dois para clicar onde o mouse está."

    def acao(g):
        if x is None:
            px, py = g.position()
        else:
            px, py = _ponto(g, x, y)
        controle.naoMexerEmMim((px, py))
        g.click(px, py, clicks=cliques, interval=0.1, button=b)
        tipo = {1: "Clique", 2: "Clique duplo", 3: "Clique triplo"}[cliques]
        return f"{tipo} com o botão {botao} em ({px}, {py})."

    onde = "na posição atual" if x is None else f"em ({x}, {y})"
    return controle.executar(f"clicar ({botao}, {cliques}x) {onde}", acao)


def arrastar(xInicio, yInicio, xFim, yFim, botao="esquerdo", duracao=0.5):
    b = BOTOES.get(str(botao).lower())
    if not b:
        return "Não fiz: botão deve ser esquerdo, direito ou meio."

    def acao(g):
        x1, y1 = _ponto(g, xInicio, yInicio)
        x2, y2 = _ponto(g, xFim, yFim)
        controle.naoMexerEmMim((x1, y1))
        controle.naoMexerEmMim((x2, y2))
        g.moveTo(x1, y1)
        g.dragTo(x2, y2, duration=max(0.1, min(float(duracao), 3.0)), button=b)
        return f"Arrastei de ({x1}, {y1}) até ({x2}, {y2})."

    return controle.executar(f"arrastar de ({xInicio}, {yInicio}) até ({xFim}, {yFim})", acao)


def rolar(quantidade, x=None, y=None):
    quantidade = int(quantidade)
    if not -50 <= quantidade <= 50 or quantidade == 0:
        return "Não fiz: quantidade deve ser de -50 a 50 (positivo sobe, negativo desce), sem zero."

    def acao(g):
        if x is not None and y is not None:
            px, py = _ponto(g, x, y)
            g.scroll(quantidade * 100, x=px, y=py)
        else:
            g.scroll(quantidade * 100)
        return f"Rolei {'para cima' if quantidade > 0 else 'para baixo'} ({abs(quantidade)})."

    return controle.executar(f"rolar {quantidade}", acao)


INT = {"type": "integer"}
BOTAO = {"type": "string", "enum": ["esquerdo", "direito", "meio"]}
QUANDO = r"mouse|arrast|rol[ae]|cursor|pixel|coordenad|cli[cq].{0,20}\d{2,}\D{1,5}\d{2,}"   # palavras que ligam esta skill (ver skills.py)

FERRAMENTAS = [
    {"type": "function", "function": {"name": "posicaoDoMouse", "description": "Posição atual do mouse e tamanho da tela.",
                                      "parameters": _p({}, [])}},
    {"type": "function", "function": {"name": "moverMouse", "description": "Move o mouse para (x, y) em pixels; (0, 0) é o canto superior esquerdo.",
                                      "parameters": _p({"x": INT, "y": INT, "duracao": {"type": "number"}}, ["x", "y"])}},
    {"type": "function", "function": {"name": "clicar", "description": "Clica num ponto em pixels (x, y), ou onde o mouse está se não vier x e y. Cliques: 1, 2 (duplo) ou 3.",
                                      "parameters": _p({"x": INT, "y": INT, "botao": BOTAO, "cliques": INT}, [])}},
    {"type": "function", "function": {"name": "arrastar", "description": "Arrasta com o botão apertado de um ponto a outro.",
                                      "parameters": _p({"xInicio": INT, "yInicio": INT, "xFim": INT, "yFim": INT, "botao": BOTAO},
                                                       ["xInicio", "yInicio", "xFim", "yFim"])}},
    {"type": "function", "function": {"name": "rolar", "description": "Rola a roda do mouse: positivo sobe, negativo desce (1 a 50).",
                                      "parameters": _p({"quantidade": INT, "x": INT, "y": INT}, ["quantidade"])}},
]
