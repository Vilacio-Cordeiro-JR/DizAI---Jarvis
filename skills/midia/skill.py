# SKILL — midia: cria imagens, vídeos curtos e objetos 3D com o Claude Code, com a sua permissão (no modo Ultron, só avisa) e um limite de tokens.
# Aqui só se confere o pedido e a frase da pessoa. O cartão, o limite e o trabalho são de controller/midia.py; os guias que o Claude
# recebe estão em plugin/. O uso está em SKILL.md.

import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
for _pasta in (str(RAIZ), str(RAIZ / "skills")):
    if _pasta not in sys.path:
        sys.path.insert(0, _pasta)
from model.criacao import midia  # noqa: E402
from model.lembrancas.memoria import trazParticular  # noqa: E402
from model.ia.skills import parametros as _p  # noqa: E402
from model.texto import semAcento  # noqa: E402
import contexto_agente  # noqa: E402

_COISA = r"(?:imagen?s?|imagem|desenhos?|ilustra\w*|logos?|logotipos?|cartaz\w*|posters?|banners?|icones?|figuras?|videos?|animac\w*|animad\w*|objetos? 3d|modelos? 3d|fotos?)\b"
QUANDO = (r"(?:cri|faz|fac|ger|desenh|produz|mont|quer)\w*\b[^.?!]{0,60}?\b" + _COISA + r"|desenh(?:a|e|ar)\b|ilustr(?:a|e|ar)\b|3d\b|modo supervisor|supervisor\b|midia\b"
          r"|(?:a )?previa\b|versao final|acab(?:a|ar|e) logo")
TIPOS = tuple(midia.TIPOS)

# o que a pessoa tem de ter dito para uma ação que gasta tokens: quem decide é ela, e não o modelo
DISSE = {
    "final": r"\b(?:aprov\w*|sim|pode\w*|faz\w*|faca|mand\w*|final|gostei|quero|segu\w*|continu\w*|ok|beleza|bora|vamos)\b",
    "continuar": r"\b(?:continu\w*|segu\w*|pode\w*|sim|prossig\w*|vai|deixa|bora|retom\w*)\b",
    "acabar": r"\b(?:acab\w*|termin\w*|agiliz\w*|finaliz\w*|conclu\w*|encerr\w*|logo)\b",
}
NAO = re.compile(r"\b(?:nao|nem|cancel\w*|esper\w*|depois)\b")


def _fora():
    if not contexto_agente.local.get():
        return "Não fiz: só quem está neste PC pode criar mídia, porque gasta o plano dela."
    if contexto_agente.midia is None:
        return "Não consegui: a ilha não está aberta."


def criarMidia(tipo, pedido, titulo="", estilo="", tamanho="", duracao=0, narracao=False, realista=False, ferramenta="claude"):
    if motivo := _fora():
        return motivo
    if str(ferramenta).strip().lower() == "local":
        from controller.midia import STAND_BY
        return f"Não fiz. {STAND_BY} Diga isso à pessoa e pergunte se pode ser com o Claude."
    tipo = {"vídeo": "video", "objeto 3d": "3d", "objeto": "3d", "modelo 3d": "3d"}.get(str(tipo).strip().lower(), str(tipo).strip().lower())
    if tipo not in TIPOS:
        return f"Não fiz: tipo tem de ser {', '.join(TIPOS)}."
    pedido = str(pedido or "").strip()
    if len(pedido) < 3:
        return "Não fiz: falta dizer o que criar. Pergunte à pessoa."
    # o modelo local vê as lembranças particulares e pode tê-las posto no pedido, que vai para o Claude
    if not contexto_agente.nuvem.get() and trazParticular(f"{titulo} {pedido} {estilo}", contexto_agente.turno.get().get("pedido", "")):
        return "Não fiz: o pedido tem algo particular que a pessoa não disse agora. Refaça sem isso."
    frase = contexto_agente.pedido.get()
    try:
        duracao = int(float(duracao or 0))
    except (TypeError, ValueError):
        duracao = 0
    return contexto_agente.midia.criar(tipo, titulo or " ".join(pedido.split()[:5]), pedido, estilo, tamanho, duracao, narracao is True, midia.pedeSupervisor(frase),
                                       realista is True or midia.realista(f"{pedido} {estilo}"), str(frase).startswith("(voz)"))


def mudarMidia(acao, ajuste=""):
    if motivo := _fora():
        return motivo
    m, frase = contexto_agente.midia, contexto_agente.pedido.get()
    dito = semAcento(frase)
    if acao == "ver":
        m.mostrar()
        return m.resumo()
    if acao in DISSE and (not re.search(DISSE[acao], dito) or NAO.search(dito)):
        return "Não fiz: isso gasta tokens, e a pessoa não disse claramente que quer. Pergunte a ela, ou diga para usar os botões na ilha."
    if acao == "supervisor":
        if not midia.pedeSupervisor(frase):
            return "Não liguei: o modo supervisor só liga quando a pessoa manda, com as palavras dela. Não o sugira."
        parada = m.item and m.item["estado"] == "pausada"
        return m.supervisor(True) or (m.continuar() if parada else None) or "Liguei o modo supervisor só nesta criação: ela não para no limite. Dá para parar na ilha."
    fazer = {"final": lambda: m.aprovar(str(ajuste or "")), "aceitar": m.aceitar, "continuar": m.continuar, "acabar": m.acabar, "parar": m.parar,
             "cancelar": m.cancelar, "abrir": m.abrir, "mostrar": m.mostrar, "normal": lambda: m.supervisor(False)}.get(acao)
    if fazer is None:
        return "Não fiz: não conheço essa ação."
    certo = {"final": "Começou a versão final, em segundo plano. Ela aparece na ilha.", "aceitar": "A prévia vai virar a versão final, sem gastar mais tokens.",
             "continuar": "Continuei, até o próximo limite.", "acabar": "Mandei acabar logo, só com o essencial.", "parar": "Parei. Dá para continuar depois.",
             "cancelar": "Cancelei a criação.", "abrir": "Abri o arquivo.", "mostrar": "Está na ilha.", "normal": "Desliguei o modo supervisor: o limite voltou a valer."}[acao]
    return (f"Não fiz: {motivo}" if (motivo := fazer()) else certo)


FERRAMENTAS = [{"type": "function", "function": {
    "name": "criarMidia", "description": "Passa ao Claude Code um pedido de imagem, vídeo curto ou objeto 3D. O retorno diz se começou ou se a pessoa recusou.",
    "parameters": _p({
        "tipo": {"type": "string", "enum": list(TIPOS)},
        "titulo": {"type": "string", "description": "Nome curto, de 1 a 5 palavras."},
        "pedido": {"type": "string", "description": "O que a pessoa quer, com as palavras dela."},
        "estilo": {"type": "string", "description": "Só se ela disse. Ex.: minimalista, desenho animado."},
        "tamanho": {"type": "string", "description": "Só se ela disse. Ex.: quadrado, retrato, paisagem, 1920x1080."},
        "duracao": {"type": "integer", "description": "Segundos do vídeo, só se ela disse."},
        "narracao": {"type": "boolean", "description": "true só se ela pediu voz no vídeo."},
        "realista": {"type": "boolean", "description": "true se ela quer foto ou algo com cara de foto."},
        "ferramenta": {"type": "string", "enum": ["claude", "local"]}}, ["tipo", "titulo", "pedido"])}},
    {"type": "function", "function": {
        "name": "mudarMidia", "description": "Vê, aprova, continua, para, cancela ou abre a criação de mídia atual.",
        "parameters": _p({
            "acao": {"type": "string", "enum": ["ver", "final", "aceitar", "continuar", "acabar", "parar", "cancelar", "abrir", "mostrar", "supervisor", "normal"]},
            "ajuste": {"type": "string", "description": "Só com final: o que a pessoa quer diferente da prévia."}}, ["acao"])}}]
