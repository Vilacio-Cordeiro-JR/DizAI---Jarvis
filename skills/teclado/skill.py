# SKILL — teclado: digitar textos, apertar teclas e usar atalhos neste PC.
# Segurança em skills/_comum/controle.py: desligado por padrão, só usuários autorizados,
# confirmação no PC para ações perigosas, failsafe e registro.

import ctypes
import re
import sys
from pathlib import Path

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _comum import controle  # noqa: E402
import contexto_agente  # noqa: E402

APELIDOS = {"control": "ctrl", "controle": "ctrl", "windows": "win", "super": "win", "cmd": "win",
            "command": "win", "meta": "win", "winleft": "win", "winright": "win", "ctrlleft": "ctrl", "ctrlright": "ctrl",
            "altleft": "alt", "altright": "alt", "shiftleft": "shift", "shiftright": "shift", "option": "alt", "return": "enter", "esc": "escape",
            "del": "delete", "apagar": "backspace", "espaco": "space", "espaço": "space", "pgup": "pageup",
            "pgdn": "pagedown", "seta para cima": "up", "seta para baixo": "down", "seta para esquerda": "left",
            "seta para direita": "right", "cima": "up", "baixo": "down", "esquerda": "left", "direita": "right"}

# Combinações que fecham programas, apagam sem lixeira, bloqueiam ou abrem execução de comandos.
ATALHOS_PERIGOSOS = {
    frozenset({"alt", "f4"}): "fecha o programa aberto",
    frozenset({"ctrl", "alt", "delete"}): "abre a tela de segurança do Windows",
    frozenset({"ctrl", "shift", "escape"}): "abre o Gerenciador de Tarefas",
    frozenset({"win", "r"}): "abre o Executar (roda comandos)",
    frozenset({"win", "x"}): "abre o menu de administração",
    frozenset({"win", "l"}): "bloqueia o computador",
    frozenset({"shift", "delete"}): "apaga sem mandar para a lixeira",
    frozenset({"ctrl", "w"}): "fecha a aba ou janela",
    frozenset({"ctrl", "q"}): "fecha o programa",
    frozenset({"ctrl", "shift", "delete"}): "apaga dados de navegação",
}


def _tecla(nome):
    t = str(nome).strip().lower()
    return APELIDOS.get(t, t)


def _validar(g, teclas):
    invalidas = [t for t in teclas if t not in g.KEYBOARD_KEYS]
    if invalidas:
        raise controle.Bloqueado(f"tecla(s) desconhecida(s): {', '.join(invalidas)}")


def _motivoTerminal(g):
    titulo = controle.janelaAtiva(g)
    if controle.janelaEhTerminal(titulo):
        return f"a janela ativa parece um terminal ('{titulo}'), onde o texto pode virar um comando"
    return None


def _motivoEnvio(g):
    """Enter num app de mensagens envia: pergunta sempre."""
    titulo = controle.janelaAtiva(g)
    return controle.Envio(f"o Enter envia a mensagem em '{titulo}'") if controle.ehMensageiro(titulo) else None


def _motivoEnter(g):
    """O que um Enter faria na janela da frente: enviar uma mensagem (pergunta sempre) ou rodar um comando."""
    return _motivoEnvio(g) or _motivoTerminal(g)


def _mesmaJanela(g, antes):
    """Logo antes de escrever ou apertar Enter: a janela da frente pode ter virado um app de mensagens, a conversa de outra pessoa ou
    um terminal, e ninguém foi perguntado sobre isso. antes: o motivo que valia na hora de perguntar (None = nenhum)."""
    def letras(motivo):                      # "(2) WhatsApp" e "(3) WhatsApp" são a mesma janela
        return re.sub(r"[\W\d_]+", "", motivo or "") if isinstance(motivo, controle.Envio) else type(motivo)
    agora = _motivoEnter(g)
    if agora and letras(agora) != letras(antes):
        raise controle.Bloqueado(f"a janela da frente mudou para '{controle.janelaAtiva(g)}' enquanto eu esperava. Peça de novo")


def digitarTexto(texto, apertarEnter=False):
    texto = str(texto)
    if not texto:
        return "Nada para digitar."
    if len(texto) > controle.MAX_TEXTO:
        return f"Não fiz: texto longo demais (máximo {controle.MAX_TEXTO} caracteres)."

    visto = {}

    def perigosa(g):
        visto["motivo"] = _motivoEnter(g)
        if apertarEnter and _motivoEnvio(g):
            return _motivoEnvio(g)
        if "\n" in texto and _motivoEnvio(g):        # cada quebra de linha é um Enter, que envia no meio do texto (regra do freefall)
            return controle.Envio(f"o texto tem quebra de linha, e cada Enter envia um pedaço em '{controle.janelaAtiva(g)}'")
        if _motivoTerminal(g):
            return _motivoTerminal(g)
        if apertarEnter and "\n" in texto:
            return "o texto tem várias linhas e termina com Enter"
        return None

    def acao(g):
        controle.naoMexerEmMim()
        _mesmaJanela(g, visto["motivo"])
        aviso = controle.escrever(g, texto)
        if apertarEnter:
            controle.naoMexerEmMim()         # digitar demora: a janela da frente pode ter mudado
            _mesmaJanela(g, visto["motivo"])
            g.press("enter")
        janela = controle.janelaAtiva(g)
        onde = f" na janela '{janela}'" if janela else ""
        return f"Digitei {len(texto)} caractere(s){onde}" + (" e apertei Enter" if apertarEnter else "") + aviso + "."

    enter = " + Enter" if apertarEnter else ""
    return controle.executar(f"digitar {len(texto)} letra(s){enter}", acao, perigosa, detalhe=("digitar e apertar Enter" if apertarEnter else "digitar") + f":\n{texto}")


def pressionarTecla(tecla, vezes=1):
    t = _tecla(tecla)
    vezes = int(vezes)
    if not 1 <= vezes <= 50:
        return "Não fiz: vezes deve ser de 1 a 50."
    visto = {}

    def perigosa(g):
        visto["motivo"] = _motivoEnter(g) if t == "enter" else None
        return visto["motivo"]

    def acao(g):
        _validar(g, [t])
        if not t.startswith(("volume", "playpause", "nexttrack", "prevtrack", "win")):
            controle.naoMexerEmMim()
        if t == "enter":
            _mesmaJanela(g, visto["motivo"])
        g.press(t, presses=vezes, interval=0.05)
        return f"Apertei {t}" + (f" {vezes} vezes" if vezes > 1 else "") + "."

    return controle.executar(f"apertar {t} x{vezes}", acao, perigosa)


def atalho(teclas):
    if isinstance(teclas, str):
        teclas = teclas.replace("+", " ").split()
    lista = [_tecla(t) for t in teclas if str(t).strip()]
    if not 1 <= len(lista) <= 4:
        return "Não fiz: um atalho tem de 1 a 4 teclas."
    motivo = ATALHOS_PERIGOSOS.get(frozenset(lista))
    nome = "+".join(lista)

    def acao(g):
        _validar(g, lista)
        if "win" not in lista and set(lista) != {"alt", "tab"}:
            controle.naoMexerEmMim()
        g.hotkey(*lista)
        return f"Atalho {nome} enviado."

    def perigosa(g):
        if "enter" in lista and "shift" not in lista and _motivoEnter(g):
            return _motivoEnter(g)
        return f"o atalho {nome} {motivo}" if motivo else None

    return controle.executar(f"atalho {nome}", acao, perigosa)


def bloquearTela():
    """O Windows não aceita Win+L apertado por um programa."""
    def acao(_):
        if not ctypes.windll.user32.LockWorkStation():
            raise controle.Bloqueado("o Windows não deixou bloquear a tela")
        return "Bloqueei a tela."

    # quem está neste PC entra de novo com a própria senha; de fora, trancar o PC de alguém pede confirmação
    return controle.executar("bloquear a tela", acao, None if contexto_agente.local.get() else "bloqueia o computador", precisaGui=False)


QUANDO = (r"digit|tecla|atalho|apert|pression|enter\b|ctrl|alt\b|deslig|volume|\bsom\b|musica|\bfaixa|\bmut[ae]|desmut|\bmudo\b|\bpaus[ae]|\bplay\b"
          r"|bloque|\btranc")   # palavras que ligam esta skill (ver skills.py)

FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "digitarTexto",
        "description": "Digita um texto na janela que está em foco no PC (aceita acentos). Opcionalmente aperta Enter no fim.",
        "parameters": {"type": "object", "properties": {
            "texto": {"type": "string"}, "apertarEnter": {"type": "boolean"}},
            "required": ["texto"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "pressionarTecla",
        "description": "Aperta uma tecla (enter, tab, escape, backspace, delete, up, down, left, right, home, end, "
                       "pageup, pagedown, f1..f12, space, volumeup, volumedown, volumemute, playpause, nexttrack, prevtrack...).",
        "parameters": {"type": "object", "properties": {
            "tecla": {"type": "string"}, "vezes": {"type": "integer", "minimum": 1, "maximum": 50}},
            "required": ["tecla"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "atalho",
        "description": "Aperta uma combinação de teclas ao mesmo tempo, ex.: ['ctrl','c'], ['alt','tab'], ['win','d'].",
        "parameters": {"type": "object", "properties": {
            "teclas": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 4}},
            "required": ["teclas"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "bloquearTela",
        "description": "Bloqueia a tela do Windows (o mesmo que Win+L).",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
]
