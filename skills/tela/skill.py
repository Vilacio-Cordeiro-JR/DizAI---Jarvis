# SKILL — tela: capturas, cor de um pixel e janelas abertas.
# Segurança em skills/_comum/controle.py.

import sys
from datetime import datetime
from pathlib import Path

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _comum import cidades, controle  # noqa: E402
from model.ia.skills import parametros as _p  # noqa: E402

PASTA_CAPTURAS = cidades.PASTA_DADOS / "capturas"
MAX_CAPTURAS = 30


def tamanhoDaTela():
    def acao(g):
        largura, altura = g.size()
        return f"A tela tem {largura}x{altura} pixels. (0, 0) é o canto superior esquerdo."
    return controle.executar("ler tamanho da tela", acao)


def capturarTela():
    def acao(g):
        controle.telaLivre()
        PASTA_CAPTURAS.mkdir(parents=True, exist_ok=True)
        caminho = PASTA_CAPTURAS / f"captura_{datetime.now():%Y%m%d_%H%M%S}.png"
        g.screenshot(str(caminho))
        antigas = sorted(PASTA_CAPTURAS.glob("captura_*.png"))[:-MAX_CAPTURAS]
        for a in antigas:
            a.unlink(missing_ok=True)
        return f"Captura salva em {caminho} (só ficam as {MAX_CAPTURAS} últimas)."
    return controle.executar("capturar a tela e salvar no PC", acao,
                             perigosa="salva uma imagem da tela no disco", sempreConfirmar=True)


def corDoPixel(x, y):
    def acao(g):
        largura, altura = g.size()
        if not (0 <= int(x) < largura and 0 <= int(y) < altura):
            return f"Não fiz: ({x}, {y}) está fora da tela ({largura}x{altura})."
        r, gr, b = g.pixel(int(x), int(y))[:3]
        return f"Cor em ({x}, {y}): RGB({r}, {gr}, {b}) = #{r:02x}{gr:02x}{b:02x}."
    return controle.executar(f"ler cor do pixel ({x}, {y})", acao)


def listarJanelas():
    def acao(g):
        titulos = [t.strip() for t in g.getAllTitles() if t and t.strip()]
        vistos, unicos = set(), []
        for t in titulos:
            if t not in vistos:
                vistos.add(t)
                unicos.append(t)
        ativa = controle.janelaAtiva(g)
        if not unicos:
            return "Não encontrei janelas abertas."
        lista = "\n".join(("* " if t == ativa else "- ") + t for t in unicos[:40])
        return f"Janelas abertas (* = em foco):\n{lista}"
    return controle.executar("listar janelas", acao)


def focarJanela(titulo):
    titulo = str(titulo).strip()
    if not titulo:
        return "Não fiz: informe parte do título da janela."

    def acao(g):
        janelas = [j for j in g.getWindowsWithTitle(titulo) if j.title.strip()]
        if not janelas:
            return f"Não encontrei janela com '{titulo}' no título. Use listarJanelas para ver os títulos."
        janela = janelas[0]
        if getattr(janela, "isMinimized", False):
            janela.restore()
        janela.activate()
        return f"Janela em foco: '{janela.title}'."
    return controle.executar(f"focar janela '{titulo}'", acao)


QUANDO = r"janela|tela|captur|print|foco|foca|minimiz|pixel"   # palavras que ligam esta skill (ver skills.py)

FERRAMENTAS = [
    {"type": "function", "function": {"name": "tamanhoDaTela", "description": "Largura e altura da tela em pixels.",
                                      "parameters": _p({}, [])}},
    {"type": "function", "function": {"name": "capturarTela", "description": "Salva uma captura da tela no PC (pasta dados/capturas). Sempre pede permissão no PC. Para só olhar a tela, use verTela.",
                                      "parameters": _p({}, [])}},
    {"type": "function", "function": {"name": "corDoPixel", "description": "Cor RGB de um ponto da tela.",
                                      "parameters": _p({"x": {"type": "integer"}, "y": {"type": "integer"}}, ["x", "y"])}},
    {"type": "function", "function": {"name": "listarJanelas", "description": "Títulos das janelas abertas e qual está em foco.",
                                      "parameters": _p({}, [])}},
    {"type": "function", "function": {"name": "focarJanela", "description": "Traz para a frente a janela cujo título contém o texto.",
                                      "parameters": _p({"titulo": {"type": "string"}}, ["titulo"])}},
]
