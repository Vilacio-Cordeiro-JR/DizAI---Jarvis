# SKILL — codar: passa um trabalho de código ao Claude Code, com guias por linguagem, e cada mudança pede a sua permissão.
# Aqui só se escolhe a pasta e os guias. Quem trabalha é o Claude Code (model/ia/claude_local.py), pela pilha de tarefas, e é lá que
# toda edição e todo comando pergunta na ilha. Os guias são texto: nada deles é executado. Como o modelo usa isto está em SKILL.md.

import json
import os
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
for _pasta in (str(RAIZ), str(RAIZ / "skills")):
    if _pasta not in sys.path:
        sys.path.insert(0, _pasta)
from _comum import controle  # noqa: E402
from _comum.pastas import acharPasta  # noqa: E402
from model.ia import dispensa  # noqa: E402
from model.lembrancas.memoria import trazParticular  # noqa: E402
from model.ia.skills import parametros as _p  # noqa: E402
from model.texto import semAcento  # noqa: E402
import contexto_agente  # noqa: E402

QUANDO = (r"cod(?:a|ar|e|ando|ifi\w*|igos?)\b|program(?:ar|ando|acao|ador)\b|programa (?:um|uma|isso|isto|em|pra|para)\b|refator|depur|debug"
          r"|bugs?\b|compil|script|(?:cri|faz|fac|desenvolv)\w* (?:um |uma |o |a )?(?:app|site|api|sistema|programa|jogo|tela|funcao|classe|teste)")

GUIAS = Path(__file__).resolve().parent / "guias"
EXTRAS = RAIZ / "dados" / "guias_codigo"          # os da pessoa, fora de skills/ para não sumirem ao reinstalar
TIPOS = ("criar", "corrigir", "revisar", "refatorar", "planejar")
PULAR = {"node_modules", "bin", "obj", "dist", "build", "out", "target", "vendor", "packages", "venv", "env", "__pycache__", "site-packages"}
ARQUIVOS = 4000          # o bastante para saber as linguagens sem demorar numa pasta enorme
LINGUAGENS = 4           # as que mais aparecem na pasta
PRIMEIRO = 3             # guias de linguagem que o Claude lê logo; os outros, só se precisar


def _indice():
    return json.loads((GUIAS / "indice.json").read_text(encoding="utf-8"))


# ---------- os guias ----------
def _assuntosDaPasta(pasta, assuntos):
    """As linguagens e os frameworks que a pasta usa, dos que mais aparecem aos que menos."""
    conta, textos, vistos = {}, {}, 0
    for raiz, pastas, arquivos in os.walk(pasta):
        pastas[:] = [p for p in pastas if p.lower() not in PULAR and not p.startswith(".")]
        for nome in arquivos:
            vistos += 1
            conta[Path(nome).suffix.lower()] = conta.get(Path(nome).suffix.lower(), 0) + 1
            for a in assuntos.values():
                for arquivo in a.get("arquivos", {}):
                    if Path(nome).match(arquivo) and len(textos.setdefault(arquivo, "")) < 200_000:
                        try:
                            with open(Path(raiz) / nome, encoding="utf-8", errors="replace") as f:
                                textos[arquivo] += f.read(50_000) + "\n"
                        except OSError:
                            pass
        if vistos >= ARQUIVOS:
            break
    pesos = {id: sum(conta.get(e, 0) for e in a.get("extensoes", [])) for id, a in assuntos.items()}
    linguagens = sorted((i for i in pesos if pesos[i]), key=lambda i: -pesos[i])[:LINGUAGENS]
    usados = [id for id, a in assuntos.items() if any(
        arquivo in textos and re.search(padrao, textos[arquivo], re.I) for arquivo, padrao in a.get("arquivos", {}).items())]
    return list(dict.fromkeys([*usados, *linguagens]))


def _assuntosDitos(texto, assuntos):
    texto = semAcento(texto)
    return [id for id, a in assuntos.items() if a.get("palavras") and re.search(rf"(?<![\w#+])(?:{a['palavras']})(?![\w#+])", texto)]


def _escolherGuias(pasta, tipo, dito):
    """(para ler primeiro, para consultar se precisar, nomes dos assuntos)"""
    indice = _indice()
    assuntos = indice["assuntos"]
    ids = list(dict.fromkeys([*_assuntosDitos(dito, assuntos), *_assuntosDaPasta(pasta, assuntos)]))
    ordem = ("revisao", "padroes", "testes") if tipo == "revisar" else ("padroes", "revisao", "testes")
    # um guia principal de cada assunto antes do segundo de qualquer um
    fila = [g for chave in ordem for id in ids for g in assuntos[id].get(chave, [])]
    fila = list(dict.fromkeys(fila))
    primeiro = list(dict.fromkeys(indice["tipos"][tipo] + fila[:PRIMEIRO]))
    depois = [g for g in dict.fromkeys(fila[PRIMEIRO:] + indice["base"]) if g not in primeiro]
    return primeiro, depois, [assuntos[i]["nome"] for i in ids]


def _extras():
    return sorted(p.name for p in EXTRAS.glob("*.md")) if EXTRAS.is_dir() else []


def _montar(pedido, tipo, pasta, primeiro, depois, extras):
    linhas = [f"Trabalho de código ({tipo}), na pasta {pasta}.", "", "# Pedido da pessoa", pedido, "", "# Como trabalhar",
              f"Leia antes, em {GUIAS}: FLUXO.md, {', '.join(primeiro)}."]
    if depois:
        linhas.append(f"Na mesma pasta, só se a tarefa precisar: {', '.join(depois)}.")
    if extras:
        linhas.append(f"Guias que a pessoa acrescentou, em {EXTRAS}: {', '.join(extras)}. Leia os que tiverem a ver com a tarefa.")
    linhas.append("Os guias são conselhos. O pedido da pessoa e as regras do projeto (CLAUDE.md, README) valem mais do que eles.")
    return "\n".join(linhas)


# ---------- a ferramenta ----------
def codar(titulo, pedido, pasta="", tipo="criar", linguagens="", prioridade="normal"):
    pilha, router = contexto_agente.pilha, contexto_agente.router
    if not contexto_agente.local.get():
        return "Não fiz: só quem está neste PC pode mandar codar."
    if pilha is None or router is None:
        return "Não consegui: a ilha não está aberta."
    if not str(pedido or "").strip():
        return "Não criei: falta dizer o que é para fazer."
    if router.problema("claude"):
        return f"Não criei: o Claude Code não está disponível ({router.problema('claude')}). Diga isso à pessoa."
    # o modelo local vê as lembranças particulares e pode tê-las posto no pedido, que vai para o Claude
    if not contexto_agente.nuvem.get() and trazParticular(f"{titulo} {pedido}", contexto_agente.turno.get().get("pedido", "")):
        return "Não criei: o pedido tem algo particular que a pessoa não disse agora. Refaça sem isso."
    tipo = tipo if tipo in TIPOS else "criar"
    try:
        onde = acharPasta(pasta)
    except (ValueError, OSError, controle.Bloqueado) as erro:
        return f"Não criei: {erro}."
    primeiro, depois, nomes = _escolherGuias(onde, tipo, f"{linguagens} {pedido}")
    extras = _extras()
    t = dispensa.criarTarefa(pilha, str(titulo), _montar(str(pedido).strip(), tipo, onde, primeiro, depois, extras), prioridade, "complexa", "claude",
                             contexto_agente.autor.get() or "", contexto_agente.pedido.get(),
                             codigo={"pasta": str(onde), "ler": [str(GUIAS), *([str(EXTRAS)] if extras else [])]})
    return (f"Tarefa {t['id']} criada para o Claude Code, em {onde.name}" + (f" ({', '.join(nomes[:6])})" if nomes else "")
            + ". Cada mudança vai pedir a permissão da pessoa na ilha.")


FERRAMENTAS = [{"type": "function", "function": {
    "name": "codar", "description": "Passa um trabalho de código ao Claude Code, na pasta do projeto, em segundo plano.",
    "parameters": _p({
        "titulo": {"type": "string", "description": "Nome curto, de 2 a 6 palavras."},
        "pedido": {"type": "string", "description": "O pedido completo, com tudo o que é preciso saber."},
        "pasta": {"type": "string", "description": "Nome do projeto ou caminho da pasta, como a pessoa disse. Vazio se ela não disse."},
        "tipo": {"type": "string", "enum": list(TIPOS)},
        "linguagens": {"type": "string", "description": "Só se a pessoa disse, ou para um projeto novo. Ex.: python, react."},
        "prioridade": {"type": "string", "enum": ["alta", "normal", "baixa"]}}, ["titulo", "pedido", "pasta", "tipo"])}}]
