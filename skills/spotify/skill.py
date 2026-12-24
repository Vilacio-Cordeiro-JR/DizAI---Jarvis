# SKILL — spotify: tocar uma música, artista, álbum ou playlist pelo nome, no app do Spotify, e dizer o que está tocando.
# Sem a API do Spotify: a busca abre pelo endereço spotify:search e os botões são achados pelos nomes (skills/_comum/janelas.py)
# e acionados sem o mouse. Só diz "Tocando" depois de conferir na barra do player.
# shortcut: os nomes são os do app em português; se a pessoa trocar o idioma do Spotify, acrescente-os em TIPOS, TOCAR e PAUSAR.

import os
import re
import sys
import time
from difflib import get_close_matches
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _comum import controle, janelas  # noqa: E402
from model.texto import semAcento  # noqa: E402

ESPERA_BUSCA, ESPERA_TOCAR = 30, 8      # segundos; com o app fechado, só abrir leva uns 10
TRAZER = 4                              # sem a lista nova depois disto, traz a janela para a frente
MESMA_BUSCA = 4                         # a lista não mudou depois disto: a busca era a mesma de antes
MAX_BUSCA, MAX_NOME = 120, 80
TIPOS = {"musica": "Música", "artista": "Artista", "album": "Álbum|Single|EP|Compilação", "playlist": "Playlist"}
LINHA = re.compile(rf"(?:Explícito )?({'|'.join(TIPOS.values())})(?: • (.+))?")     # "Música • Legião Urbana"
TOCAR, PAUSAR = ("Play",), ("Pausar", "Pause")
PROGRESSO = "Controlar o progresso da reprodução"
ENTRAR = re.compile(r"entrar|log in|inscrev\w+|sign up", re.I)


class Achado(NamedTuple):
    nome: str
    tipo: str
    autor: str
    botao: object           # o botão que toca este resultado (e não o do player)


class Barra(NamedTuple):
    tocando: bool
    musica: str
    artistas: str


def _curto(texto):
    return texto if len(texto) <= MAX_NOME else texto[:MAX_NOME - 3] + "..."


def _janela():
    return next((j for j in janelas.janelas() if j.exe == "spotify"), None)


def _ler():
    """Os controles da janela do Spotify. [] = fechado, ou a lista mudou no meio da leitura."""
    janela = _janela()
    if not janela:
        return []
    try:
        return janelas.controles(janela)
    except controle.Bloqueado:
        raise
    except Exception:           # COMError: o app trocou a lista enquanto era lida
        return []


def _barra(lista):
    """O que a barra do player mostra, ou None. O botão dela é o último antes do controle de progresso."""
    fim = next((i for i, c in enumerate(lista) if c.nome == PROGRESSO), 0)
    botao = next((i for i in range(fim - 1, -1, -1) if lista[i].tipo == "botão" and lista[i].nome in TOCAR + PAUSAR), None)
    if botao is None:
        return None
    links, i = [], botao
    while i >= 0 and lista[i].tipo in ("botão", "link", "caixa"):
        if lista[i].tipo == "link":
            links.insert(0, lista[i].nome)
        i -= 1
    tocando, musica, artistas = lista[botao].nome in PAUSAR, links[0] if links else "", ", ".join(links[1:])
    janela = _janela()
    titulo = janela.titulo if janela else ""
    if " - " in titulo and not titulo.startswith("Spotify"):        # "Artista - Música" é só tocando, e não atrasa com a janela coberta
        tocando = True
        if janelas.limpo(musica) not in janelas.limpo(titulo):
            artistas, musica = titulo.split(" - ", 1)
    return Barra(tocando, _curto(musica), _curto(artistas))


def _daBiblioteca(lista, busca, tipo):
    """A playlist, o álbum ou o artista da biblioteca dele com este nome. Antes de cada botão vem outro: "Metalzão Playlist • Ana"."""
    for ficha, botao in zip(lista, lista[1:]):
        nome = re.sub(r"^(?:Tocar|Pausar) ", "", botao.nome)
        if nome == botao.nome or ficha.tipo != "botão" or botao.tipo != "botão" or not ficha.nome.startswith(nome + " "):
            continue
        resto = re.search(rf"\b({'|'.join(TIPOS.values())})\b(?: • (.+))?", ficha.nome[len(nome):])
        if resto and janelas.semelhanca(busca, nome) == 100 and (not tipo or re.fullmatch(TIPOS[tipo], resto[1])):
            return Achado(nome, resto[1], resto[2] or "", botao)
    return None


def _resultados(lista):
    """Os resultados da busca, na ordem do Spotify. O primeiro é o cartão, com um botão "Play"; os outros têm "Tocar <nome>"."""
    achados = []
    for i, c in enumerate(lista):
        m = LINHA.fullmatch(c.nome) if c.tipo == "item" and i else None
        if not m or lista[i - 1].tipo != "link":
            continue
        nome = lista[i - 1].nome
        botao = next((b for b in lista[max(0, i - 6):i] if b.tipo == "botão" and b.nome in (f"Tocar {nome}", f"Pausar {nome}")), None)
        if not botao and not achados:
            botao = next((b for b in lista[i:i + 10] if b.tipo == "botão" and b.nome in TOCAR + PAUSAR), None)
        if botao:
            achados.append(Achado(nome, m[1], m[2] or "", botao))
    return achados


def _temAVer(busca, achado):
    """O Spotify sempre acha alguma coisa, até para letras ao acaso: alguma palavra do pedido tem de estar no resultado."""
    palavras = janelas.limpo(f"{achado.nome} {achado.autor}").split()
    pedido = janelas.limpo(busca).split()
    return any(get_close_matches(p, palavras, 1, 0.75) for p in [p for p in pedido if len(p) > 2] or pedido)


def _buscar(busca, antes):
    """Abre a busca e espera a lista NOVA: o campo muda cerca de 1 s antes dos resultados."""
    pedido = janelas.limpo(busca)
    antigos, ultimos, desde = [a[:3] for a in _resultados(antes)], None, None
    try:
        os.startfile(f"spotify:search:{quote(busca, safe='')}")
    except OSError:
        raise controle.Bloqueado("o Spotify não está instalado neste PC") from None
    lista, fim, frente = [], time.monotonic() + ESPERA_BUSCA, time.monotonic() + TRAZER
    while time.monotonic() < fim:
        if frente and time.monotonic() > frente and _janela():      # coberto por outra janela, ele pode parar de atualizar a lista
            janelas.focar(_janela())
            frente = None
        lista = _ler() or lista
        agora = [a[:3] for a in _resultados(lista)]
        if any(c.escreve and janelas.limpo(c.valor.replace("+", " ")) == pedido for c in lista):
            desde = desde or time.monotonic()
            esperou = time.monotonic() - desde > MESMA_BUSCA
            if agora == ultimos and (agora and agora != antigos or esperou):
                return lista
        ultimos = agora
        time.sleep(0.3)
    if not lista:
        raise controle.Bloqueado("o Spotify não abriu a tempo. Peça de novo quando a janela dele aparecer")
    if not _barra(lista) and any(c.tipo in ("botão", "link") and ENTRAR.match(c.nome) for c in lista):
        raise controle.Bloqueado("o Spotify está sem conta. A pessoa precisa entrar nele primeiro")
    raise controle.Bloqueado("o Spotify não mostrou o resultado da busca a tempo. Pode ser a internet")


def _frase(barra):
    return f"Tocando {barra.musica}" + (f", de {barra.artistas}" if barra.artistas else "")


def _confere(achado, barra, antes):
    """A barra mostra o que foi pedido? Um álbum ou playlist não diz o nome nela: vale ter começado ou trocado de música."""
    if not barra or not barra.tocando or not barra.musica:
        return False
    if achado.tipo == "Música":
        return janelas.semelhanca(_curto(achado.nome), barra.musica) == 100
    if achado.tipo == "Artista":
        return janelas.limpo(achado.nome) in janelas.limpo(barra.artistas)
    return not antes or not antes.tocando or barra[1:] != antes[1:]


def _tocar(achado, antes):
    nome = f"{achado.tipo.lower()} '{_curto(achado.nome)}'"
    if achado.botao.nome.startswith(PAUSAR):        # apertar agora pausaria
        return f"Já estava tocando: {nome}." + (f" {_frase(antes)}." if antes and antes.musica else "")
    if not janelas.acionar(achado.botao):
        raise controle.Bloqueado(f"o Spotify não aceitou o toque em {nome}. Peça de novo")
    fim, barra, anterior = time.monotonic() + ESPERA_TOCAR, None, None
    while time.monotonic() < fim:
        time.sleep(0.4)
        anterior, barra = barra, _barra(_ler()) or barra
        if barra == anterior and _confere(achado, barra, antes):        # duas leituras iguais: a barra já trocou por inteiro
            return f"{_frase(barra)}." + ("" if achado.tipo == "Música" else f" ({nome})")
    if barra and barra.tocando and barra.musica:
        return f"Apertei tocar em {nome}, mas não consegui confirmar: a barra do Spotify mostra {barra.musica}, de {barra.artistas}."
    return f"Apertei tocar em {nome}, mas não consegui confirmar que começou."


def tocarNoSpotify(busca, tipo=""):
    # sem % e +: o endereço de busca do Spotify se perde com eles
    busca, tipo = " ".join(re.sub(r"[%+]", " ", str(busca or "")).split()), semAcento(tipo or "").strip()
    if not janelas.limpo(busca):
        return "Não fiz: diga o nome da música, do artista, do álbum ou da playlist."
    if len(busca) > MAX_BUSCA:
        return f"Não fiz: nome longo demais (máximo {MAX_BUSCA} caracteres)."
    if tipo and tipo not in TIPOS:
        return f"Não fiz: tipo deve ser {', '.join(TIPOS)} ou vazio."

    def acao(_):
        lista = _ler()
        achado = _daBiblioteca(lista, busca, tipo)
        if not achado:
            antes, lista = lista, _buscar(busca, lista)
            achado = None if antes else _daBiblioteca(lista, busca, tipo)       # o app estava fechado: a biblioteca só apareceu agora
        if not achado:
            todos = _resultados(lista)
            achado = next((a for a in todos if (not tipo or re.fullmatch(TIPOS[tipo], a.tipo)) and _temAVer(busca, a)), None)
            if not achado:
                perto = next((f" O mais perto foi {a.tipo.lower()} '{_curto(a.nome)}'." for a in todos if _temAVer(busca, a)), "")
                return f"Não achei {tipo or 'nada'} com o nome '{busca}' no Spotify.{perto} Nada foi tocado."
        return _tocar(achado, _barra(lista))
    return controle.executar(f"tocar no Spotify: {busca}" + (f" ({tipo})" if tipo else ""), acao, precisaGui=False)


def tocandoAgora():
    def acao(_):
        if not _janela():
            return "O Spotify não está aberto."
        barra = _barra(_ler() or _ler())
        if not barra:
            return "Não consegui ver a barra do Spotify. Ele pode estar abrindo ou sem conta."
        if not barra.musica:
            return "O Spotify está tocando algo sem nome na barra, talvez um anúncio." if barra.tocando else "Nada tocando no Spotify."
        return f"{_frase(barra)}." if barra.tocando else f"O Spotify está pausado em {barra.musica}, de {barra.artistas}."
    return controle.executar("ver o que toca no Spotify", acao, precisaGui=False)


INSTRUCOES = """Para tocar algo pelo nome ("toca Legião Urbana", "põe a playlist Metalzão"), use tocarNoSpotify, e não abrirApp nem clicarEm.
Passe só o nome, com o artista se a pessoa disse; passe tipo só se ela falou em música, artista, álbum ou playlist.
Pausar, continuar, pular e volume são com pressionarTecla, da skill teclado.
Só diga que está tocando se a ferramenta respondeu "Tocando". Se ela não confirmou ou não achou, diga isso."""

# palavras que ligam esta skill (ver skills.py)
QUANDO = (r"spotify|playlist|music|cancao|cancoes|banda\b|artista|album\b(?! de foto)|faixa|ouvir\b|escutar\b|tocar?\b(?! (?:no|nesse) assunto)"
          r"|toque\b|tocando|(?:poe|bota|coloca)\b(?= .*\b(?:som|rock|samba|sertanejo|pagode|funk|jazz|pra tocar)\b)"
          r"|(?:(?:poe|bota) (?!(?:na|no|uma?|isso|o|a|os|as|em|meu|minha)\b))")

FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "tocarNoSpotify",
        "description": "Procura no Spotify pelo nome e toca: música, artista, álbum ou playlist (as da pessoa também).",
        "parameters": {"type": "object", "properties": {
            "busca": {"type": "string", "description": "O nome, ex.: Tempo Perdido Legião Urbana"},
            "tipo": {"type": "string", "enum": list(TIPOS), "description": "Só se a pessoa disse o que é."}},
            "required": ["busca"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "tocandoAgora", "description": "Diz a música e o artista que estão na barra do Spotify, e se está pausado.",
        "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}}},
]
