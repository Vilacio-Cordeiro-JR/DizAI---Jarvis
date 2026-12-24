# APP DO CLAUDE — escreve e envia uma mensagem no app do Claude para desktop. Usado pelas skills claude_app e assistente.
# Acha a caixa de texto pelo leitor de tela do Windows (UI Automation), sem depender de onde ela está na tela,
# cola o texto e aperta Enter. Depois volta para a janela em que a pessoa estava.
# Segurança em controle.py: só com o controle do PC ligado no painel, com confirmação, e fica no registro.
# No modo Ultron (model/ia/dispensa.py) a mensagem que a pessoa pediu agora vai sem confirmar, se não houver dúvida de onde ela cai.

import ctypes
import re
import time
from ctypes import wintypes
from types import SimpleNamespace

import contexto_agente
from model.ia import dispensa
from model.lembrancas.memoria import trazParticular
from model.texto import semAcento

from . import controle, janelas
from .controle import Bloqueado

APP = "claude"
ESPERA_ENVIO = 2.0
ESPERA_ABRIR = 4.0         # segundos para a conversa clicada na lista aparecer
NOMES = {"chat": ("instru", "mensagem", "message", "reply to claude"), "conversa": ("resposta", "responder", "reply")}
# a frase da pessoa manda escrever para o Claude (por voz, às vezes "Cloud" ou "Cláudio"). "O que o Claude respondeu?" não manda nada
_MANDAR = (r"\b(?:(?:mand|fal|digit|envi|pass|pergunt|avis|rod)(?:a|e|ar)|(?:respond|escrev)(?:e|a|er)|diz|diga|dizer)\b")
_AO_CLAUDE = r"\b(?:pr[oa]|para [oa]|ao|n[oa]) (?:(?:app|chat|conversa|thread|tarefa)(?: abert[oa])? (?:d|n)[oa] )?(?:claude|cloud|clode|claudio)\b"
PEDIU = re.compile(rf"{_MANDAR}[^.?!]*{_AO_CLAUDE}|{_AO_CLAUDE}[^.?!]*{_MANDAR}")
PROIBIU = re.compile(rf"\b(?:nao|nem|nunca)(?: \w+)? {_MANDAR}[^.?!]*{_AO_CLAUDE}|{_AO_CLAUDE}[^.?!]*\bnada\b")
NA_CONVERSA = re.compile(r"\bn(?:a|essa|esta) (?:conversa|thread|tarefa)\b")


def _janela():
    achada = next((j for j in janelas.janelas() if (j.exe or "").lower() == APP), None)
    if not achada:
        raise Bloqueado("o app do Claude não está aberto. Abra ele e peça de novo")
    return achada


def _valor(campo):
    try:
        return str(campo.el.GetCurrentPropertyValue(30045) or "")
    except Exception:
        return None


def _campo(janela, lugar):
    """As caixas de texto do app: a do chat (à esquerda, "Escreva as instruções...") e, com uma conversa aberta ao
    lado, a dela ("Escreva sua resposta..."). Escolhe pelo nome e, se o app mudar os nomes, pela posição."""
    campos = [c for c in janelas.controles(janela) if c.escreve and c.tipo in ("campo", "documento") and not c.fora
              and not c.senha and c.ativo]
    if not campos:
        raise Bloqueado("não achei a caixa de texto do Claude. Ele está numa tela de conversa?")
    porNome = [c for c in campos if any(n in c.nome.lower() for n in NOMES[lugar])]
    if porNome:
        return porNome[0]
    if lugar == "conversa" and len(campos) < 2:
        raise Bloqueado("não há nenhuma conversa aberta ao lado do chat")
    return sorted(campos, key=lambda c: c.ret[0])[0 if lugar == "chat" else -1]


def _campoDe(janela, titulo):
    """A caixa da conversa com este título: a que tem, no alto da mesma coluna, o botão com o título exato. None se não dá para ter certeza.
    O título também aparece na lista lateral e no meio do chat, e ali não diz qual conversa está aberta."""
    vistos = [c for c in janelas.controles(janela) if not c.fora]
    r = wintypes.RECT()
    janelas._api().GetWindowRect(wintypes.HWND(janela.hwnd), ctypes.byref(r))
    topo = r.top                   # o da janela: uma mensagem rolada para cima fica acima dele
    achados = [c for c in vistos if c.escreve and c.tipo in ("campo", "documento") and not c.senha and c.ativo and any(
        b.tipo == "botão" and b.nome == titulo and c.ret[0] - 40 <= b.centro[0] <= c.ret[2] + 40
        and b.ret[3] <= c.ret[1] and b.ret[1] - topo < (c.ret[1] - topo) / 4 for b in vistos)]
    return achados[0] if len(achados) == 1 else None


def _naLista(janela, titulo):
    return next((c for c in janelas.controles(janela) if c.tipo in ("botão", "item", "link") and c.nome == titulo and c.ativo), None)


def _semDuvida(janela, campo, lugar):
    """Há um app do Claude só, uma caixa só com o nome desse lugar, e deu para ler que ela está vazia?"""
    certas = [c for c in janelas.controles(janela) if c.escreve and c.tipo in ("campo", "documento") and not c.fora and not c.senha and c.ativo
              and any(n in c.nome.lower() for n in NOMES[lugar])]
    return sum((j.exe or "").lower() == APP for j in janelas.janelas()) == 1 and len(certas) == 1 and certas[0].ret == campo.ret and _valor(campo) == ""


def _dispensa(texto, lugar, titulo):
    """A pessoa pediu agora esta mensagem, para este lugar? A resposta a um aviso (titulo) sempre pergunta: nasce de um texto de fora."""
    pedido = semAcento(contexto_agente.pedido.get())
    return not titulo and dispensa.vale() and bool(PEDIU.search(pedido)) and not PROIBIU.search(pedido) \
        and bool(NA_CONVERSA.search(pedido)) == (lugar == "conversa") and not trazParticular(texto, contexto_agente.turno.get().get("pedido", ""))


def enviar(texto, lugar="chat", titulo=""):
    """lugar: a caixa do chat ou a da conversa ao lado. titulo: só na conversa com este título exato; na dúvida, não envia."""
    texto = str(texto).strip()
    if not texto:
        return "Nada para mandar."
    if len(texto) > controle.MAX_TEXTO:
        return f"Não fiz: texto longo demais (máximo {controle.MAX_TEXTO} caracteres)."
    livre = _dispensa(texto, lugar, titulo)

    def caixa(janela, abrir):
        if not titulo:
            return _campo(janela, lugar)
        campo = _campoDe(janela, titulo)
        if campo or not (item := _naLista(janela, titulo)):
            if not campo:
                raise Bloqueado(f"não tenho certeza de que a conversa “{titulo}” é a que está aberta no app do Claude. Abra ela e peça de novo")
            return campo
        if not abrir:                  # ainda não confirmaram: só sabe que dá para abrir
            return None
        janelas.acionar(item)
        fim = time.time() + ESPERA_ABRIR
        while not (campo := _campoDe(janela, titulo)) and time.time() < fim:
            time.sleep(0.3)
        if not campo:
            raise Bloqueado(f"tentei abrir a conversa “{titulo}” no app do Claude e não tive certeza de que abriu. Abra ela e peça de novo")
        return campo

    def conferir(abrir=False):
        janela = _janela()
        campo = caixa(janela, abrir)
        if campo and (_valor(campo) or "").strip():
            raise Bloqueado("já tem um texto escrito nessa caixa do Claude, e eu não apago o que você escreveu")
        return janela, campo

    def perigosa(g):
        nonlocal livre
        janela, campo = conferir()     # antes de perguntar: não pede confirmação do que nem daria para fazer
        livre = livre and _semDuvida(janela, campo, lugar)
        if livre:
            controle.registrar("SEM PERGUNTAR (modo Ultron): mensagem no app do Claude")
            return None
        return controle.Envio("envia uma mensagem no app do Claude")

    def acao(g):
        janela, campo = conferir(abrir=True)
        if livre and not _semDuvida(janela, campo, lugar):
            raise Bloqueado("a tela do Claude mudou, e não tenho mais certeza da caixa certa. Peça de novo")
        u = janelas._api()
        anterior = u.GetForegroundWindow()
        if not janelas.focar(janela):
            raise Bloqueado("o Windows não deixou trazer o Claude para a frente")
        if not janelas.porCursor(campo):
            x, y = (campo.ret[0] + campo.ret[2]) // 2, (campo.ret[1] + campo.ret[3]) // 2
            controle.naoMexerEmMim((x, y))
            g.click(x, y)
            time.sleep(0.2)
        controle.naoMexerEmMim()
        aviso = controle.colar(g, texto) if "\n" in texto else controle.escrever(g, texto)
        escrito = _valor(campo)
        if escrito is not None and texto[:20].split()[0] not in escrito:
            raise Bloqueado("o texto não entrou na caixa do Claude, então não enviei")
        depois = _campoDe(janela, titulo) if titulo else None
        if titulo and (not depois or texto[:20].split()[0] not in depois.valor):      # trocaram de conversa enquanto ele escrevia
            raise Bloqueado("a conversa aberta mudou enquanto eu escrevia, então não enviei. O texto ficou na caixa")
        controle.naoMexerEmMim()
        g.press("enter")
        fim = time.time() + ESPERA_ENVIO
        while time.time() < fim and (_valor(campo) or "").strip():
            time.sleep(0.2)
        enviado = not (_valor(campo) or "").strip()
        if anterior and anterior != janela.hwnd:
            janelas.focar(SimpleNamespace(hwnd=anterior))
        onde = f"na conversa “{titulo}”" if titulo else "na conversa aberta" if lugar == "conversa" else "no chat"
        if not enviado:
            return f"Escrevi {onde} do Claude, mas parece que não foi enviado: o texto continua na caixa." + aviso
        return f"Mandei {onde} do Claude: {texto[:80]}{'...' if len(texto) > 80 else ''}" + (" (sem perguntar antes)" if livre else "") + aviso

    onde = f"a conversa “{titulo}”" if titulo else "a conversa aberta" if lugar == "conversa" else "o chat do projeto"
    return controle.executar(f"escrever no Claude ({titulo or lugar}): {len(texto)} letra(s)", acao, perigosa,
                             detalhe=f"Para: Claude, {onde}\n\n{texto}")
