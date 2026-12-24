# MÍDIA — o que se sabe de uma criação antes de gastar: o tipo, o briefing, a estimativa, o limite e a pasta.
#
# Não chama ninguém. Quem conduz é controller/midia.py; quem fala com o Claude é model/criacao/midia_claude.py; quem confere o que ele
# escreveu é model/criacao/midia_validar.py; quem desenha é ilha/desenhar_midia.py, em outro processo.

import ctypes
import re
import sys
import unicodedata
import uuid
from datetime import date
from pathlib import Path

from model.configuracao import PADRAO
from model.segredos import limpar
from model.texto import semAcento

RAIZ = Path(__file__).resolve().parents[2]
PLUGIN = RAIZ / "skills" / "midia" / "plugin"          # os guias de mídia do Claude: só estes entram na sessão
MAX_PEDIDO = 1500

# arquivo: o que o Claude escreve. saida: (prévia, final) em tokens, e kb: o maior arquivo aceito em cada uma
TIPOS = {
    "imagem": {"nome": "Imagem", "arquivo": "arte.svg", "saida": (1500, 3500), "kb": (8, 40), "tamanho": (1024, 1024), "onde": "imagens"},
    "video": {"nome": "Vídeo", "arquivo": "roteiro.json", "saida": (1800, 3500), "kb": (12, 48), "tamanho": (1280, 720), "onde": "videos"},
    "3d": {"nome": "Objeto 3D", "arquivo": "modelo.json", "saida": (900, 2000), "kb": (12, 48), "tamanho": (1280, 720), "onde": "imagens"},
}
# A estimativa, em tokens novos (entrada + saída + criação de cache). O pedido vazio foi medido com o programa claude 2.1.357 e um
# servidor falso: uns 4.200 caracteres (ferramentas, sistema e ambiente), perto de 1.400 tokens. O resto é suposição:
PEDIDO_VAZIO, PENSAR, RESUMO = 1400, 600, 60           # PENSAR: o raciocínio no esforço baixo. RESUMO: a linha final
LETRAS_POR_TOKEN = 3                                   # português e código misturados

FORMATOS = {"quadrado": (1024, 1024), "retrato": (1024, 1536), "paisagem": (1536, 1024), "vertical": (1080, 1920), "horizontal": (1920, 1080),
            "story": (1080, 1920), "hd": (1280, 720), "full hd": (1920, 1080), "fullhd": (1920, 1080)}
REALISTA = re.compile(r"\b(?:foto(?:s|grafias?|graficas?|graficos?)?|foto-?r{1,2}ealis\w*|ultra-?realis\w*|realis(?:ta|tas|mo)|hiper-?realis\w*)\b")
# "liga o modo supervisor", "no modo supervisor", "deixa no supervisor". Só "supervisor" pode ser o assunto do desenho.
_ALVO = r"(?=\s*(?:$|[.,;!]|e\b|n?es[st][ae]\b|n?iss?t?o\b|nel[ae]\b|agora\b|por favor\b|para\b|pra\b|que\b|d[ae]ssa\b|ligado\b|ativado\b))"
SUPERVISOR = re.compile(r"\bmodo (?:de )?supervisor\b|\b(?:lig\w*|ativ\w*|us[ae]r?) (?:o |com o )?supervisor\b" + _ALVO
                        + r"|\b(?:deix\w*|coloc\w*|po(?:e|nha)|bot\w*|faz|faca|cri\w*|pass\w*|vai) (?:\w+ ){0,12}?no supervisor\b" + _ALVO)
SEM_SUPERVISOR = re.compile(r"\b(?:sem|nao|nem|deslig\w*|desativ\w*|tir\w*|sai\w*|par[ae]|cancel\w*|o que e|o que faz|como funciona|quanto|existe|explic\w*)\b[^.,;!?]*\bsupervisor\b"
                            r"|\bsupervisor\b[^.,;!]*\?")


def configuracao(config):
    """A parte "midia" da configuração, com o padrão no que faltar."""
    dela, padrao = config.get("midia") or {}, PADRAO["midia"]
    return {**padrao, **dela, "limites": {**padrao["limites"], **(dela.get("limites") or {})}}


def mil(n):
    return f"{n / 1000:.0f} mil" if n >= 10_000 else f"{n / 1000:.1f} mil".replace(".", ",").replace(",0 ", " ") if n >= 1000 else str(int(n))


def limite(c, tipo):
    """X: ao passar dele a criação para e pergunta. O do tipo vale mais que o geral."""
    return max(1000, int(c["limites"].get(tipo) or c["limiteTokens"]))


def proximoLimite(gasto, x):
    """O próximo múltiplo de X depois do que já foi gasto: 2X, 3X..."""
    return (gasto // x + 1) * x


def realista(texto):
    return bool(REALISTA.search(semAcento(texto)))


def pedeSupervisor(frase):
    """A pessoa, na frase dela, mandou ligar o modo supervisor? O que está entre aspas é texto do desenho, e não ordem."""
    f = re.sub(r"[\"“][^\"”]*[\"”]", " ", semAcento(frase).lower())
    return bool(SUPERVISOR.search(f) and not SEM_SUPERVISOR.search(f))


def tamanho(texto, tipo):
    """(largura, altura) do que a pessoa disse: "1920x1080", "retrato"... Par e dentro do que dá para desenhar."""
    t = semAcento(texto or "").strip().lower()
    m = re.search(r"(\d{2,5})\s*(?:x|por)\s*(\d{2,5})", t)
    achado = (int(m[1]), int(m[2])) if m else next((v for k, v in FORMATOS.items() if k in t), TIPOS[tipo]["tamanho"])
    maximo = 4096 if tipo == "imagem" else 1920
    fator = min(1, maximo / max(achado))
    return tuple(max(64, int(v * fator)) // 2 * 2 for v in achado)


def _linha(texto, maximo):
    """Uma linha só, sem segredos, e sem o que o Claude Code trata como comando: `código` e @arquivo (que ele abriria e leria)."""
    texto = "".join(c if c.isprintable() else " " for c in limpar(texto or ""))
    return " ".join(texto.replace("`", "'").replace("@", "@\u2060").split())[:maximo]


def briefing(tipo, pedido, estilo="", medida=(0, 0), duracao=0, narracao=False):
    """O que vai para o Claude, curto e sempre igual. É também o que a ilha mostra antes do sim."""
    b = {"tipo": tipo, "pedido": _linha(pedido, MAX_PEDIDO), "estilo": _linha(estilo, 120) or "o que combinar com o pedido",
         "largura": medida[0], "altura": medida[1]}
    if tipo == "video":
        b |= {"duracao": duracao, "narracao": bool(narracao)}
    return b


def texto(b, fase="previa"):
    """O briefing como mensagem. A barra no começo põe o guia do tipo na conversa sem gastar uma volta de ferramenta."""
    t = TIPOS[b["tipo"]]
    linhas = [f"/jarvis-midia:{ {'imagem': 'imagem', 'video': 'video', '3d': 'objeto3d'}[b['tipo']]} fase: {fase}", f"pedido: {b['pedido']}",
              f"estilo: {b['estilo']}", f"tamanho: {b['largura']}x{b['altura']}"]
    if b["tipo"] == "video":
        linhas += [f"duracao: {b['duracao']} s", f"narracao: {'sim' if b['narracao'] else 'nao'}"]
    return "\n".join([*linhas, f"arquivo: {t['arquivo']}, na pasta atual, com ate {t['kb'][0]} KB"])


def _guia(tipo):
    try:
        return len((PLUGIN / "skills" / {"imagem": "imagem", "video": "video", "3d": "objeto3d"}[tipo] / "SKILL.md").read_text(encoding="utf-8")) // LETRAS_POR_TOKEN
    except OSError:
        return 700


def estimar(tipo):
    """(prévia, final) em tokens novos. Cada arquivo conta duas vezes: quando é escrito e quando volta como contexto. A final supõe
    que a prévia saiu do cache (ela pode ter esperado o sim por muito tempo) e conta de novo a conversa inteira."""
    rascunho, pronta = TIPOS[tipo]["saida"]
    base = PEDIDO_VAZIO + _guia(tipo) + 200
    previa = base + PENSAR + 2 * rascunho + RESUMO
    final = base + rascunho + RESUMO + PENSAR + 2 * pronta + RESUMO
    return tuple(round(n / 500) * 500 for n in (previa, final))


# ---------- a pasta ----------
_CONHECIDAS = {"imagens": ("33E28130-4E1E-4676-835A-98395C3BC3BB", "Pictures"), "videos": ("18989B1D-99B5-455B-841C-AB7C74E4DDFC", "Videos")}
_RESERVADOS = re.compile(r"(?:con|prn|aux|nul|com\d|lpt\d)$")


def raiz(c, tipo):
    """A pasta configurada, ou Imagens\\Jarvis e Vídeos\\Jarvis no lugar em que o Windows diz que elas estão (pode ser no OneDrive)."""
    if str(c.get("pasta") or "").strip():
        return Path(c["pasta"]).expanduser()
    id, nome = _CONHECIDAS[TIPOS[tipo]["onde"]]
    pasta = Path.home() / nome
    if sys.platform == "win32":
        qual = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(id).bytes_le)
        caminho = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(qual), 0, None, ctypes.byref(caminho)) == 0:
            pasta = Path(caminho.value)
        ctypes.windll.ole32.CoTaskMemFree(caminho)
    return pasta / "Jarvis"


def nomeDeArquivo(titulo):
    """O título em letras simples: o opencv e o ffmpeg do Windows se perdem com acentos."""
    nome = unicodedata.normalize("NFKD", str(titulo)).encode("ascii", "ignore").decode().lower()
    nome = re.sub(r"[^a-z0-9]+", "-", nome).strip("-")[:40].strip("-") or "criacao"
    return f"midia-{nome}" if _RESERVADOS.match(nome) else nome


def criarPasta(c, tipo, titulo):
    """A pasta só desta criação, com a subpasta "trabalho", a única em que o Claude escreve."""
    base, nome = raiz(c, tipo), f"{date.today():%Y-%m-%d} {nomeDeArquivo(titulo)}"
    base.mkdir(parents=True, exist_ok=True)
    for n in range(1, 1000):
        pasta = base / (nome if n == 1 else f"{nome} ({n})")
        try:
            pasta.mkdir()
        except FileExistsError:
            continue
        (pasta / "trabalho").mkdir()
        return pasta.resolve()
    raise OSError("há criações demais com esse nome hoje")
