# SKILL — aplicativos: abrir, trazer para a frente e fechar os apps e jogos instalados, pelo nome.
# A lista é a do menu Iniciar. Segurança em skills/_comum/controle.py.

import re
import sys
import time
import webbrowser
from pathlib import Path

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _comum import controle, janelas  # noqa: E402

ESPERA_ABRIR = 15
EXTRAS = re.compile(r"uninstall|desinstal|\bhelp\b|\bajuda\b|\bfaqs?\b|readme|manual|website|release notes", re.I)
PODEROSOS = re.compile(r"prompt|powershell|terminal|\bcmd\b|\bbash\b|\bwsl\b|ubuntu|^executar$|registro|regedit|"
                       r"gerenciamento|servicos|politica|configuracao do sistema|ferramentas do windows|uninstall|desinstal")


def _procurar(nome):
    """Devolve (o app, []) ou (None, os parecidos)."""
    pedido = janelas.nomeDeApp(nome)
    notas = sorted(((janelas.semelhanca(pedido, a), -len(a), a) for a in janelas.apps()
                    if not EXTRAS.search(a) or EXTRAS.search(nome)), reverse=True)
    notas = [n for n in notas if n[0] > 0]
    if not notas:
        return None, []
    if notas[0][0] == 100 or len(notas) == 1 or notas[1][0] < notas[0][0]:
        return notas[0][2], []
    return None, [n[2] for n in notas[:8]]


def abrirApp(nome):
    achado = {}

    def perigosa(_):
        achado["app"], achado["parecidos"] = _procurar(nome)
        if achado["app"] and PODEROSOS.search(janelas.limpo(achado["app"])):
            return f"'{achado['app']}' pode mudar o sistema ou rodar comandos"
        return None

    def acao(_):
        app = achado["app"]
        if not app:
            if achado["parecidos"]:
                return (f"Há mais de um app parecido com '{nome}': {', '.join(achado['parecidos'])}. "
                        "Nada foi aberto: pergunte qual é.")
            return f"Não há app chamado '{nome}' instalado neste PC."
        antes = janelas.janelas()
        aberta = next((j for j in antes if janelas.ehDoApp(j, app)), None)
        if aberta:
            janelas.focar(aberta)
            return f"{app} já estava aberto. Coloquei na frente a janela '{aberta.titulo}'."
        janelas.iniciar(app)
        fim = time.monotonic() + ESPERA_ABRIR
        while time.monotonic() < fim:
            time.sleep(0.3)
            agora = janelas.janelas()
            nova = next((j for j in agora if janelas.ehDoApp(j, app)), None) \
                or next((j for j in agora if j.hwnd not in {a.hwnd for a in antes}), None)
            if nova:
                time.sleep(0.5)
                janelas.focar(nova)
                return f"Abri {app}. A janela '{nova.titulo}' está na frente."
        return f"Mandei abrir {app}, mas a janela ainda não apareceu. Alguns apps e jogos demoram mais."
    return controle.executar(f"abrir o app {nome}", acao, perigosa)


def fecharApp(nome):
    alvos = []

    def perigosa(_):
        pedido = janelas.nomeDeApp(nome)
        alvos.extend(j for j in janelas.janelas() if janelas.ehDoApp(j, pedido))
        return "fecha " + "; ".join(f"'{j.titulo[:60]}'" for j in alvos) if alvos else None

    def acao(_):
        if not alvos:
            return f"'{nome}' não está aberto."
        for j in alvos:
            janelas.pedirParaFechar(j)
        fim = time.monotonic() + 4
        while time.monotonic() < fim and any(janelas.existe(j) for j in alvos):
            time.sleep(0.2)
        restam = [j for j in alvos if janelas.existe(j)]
        if restam:
            return f"Pedi para fechar, mas '{restam[0].titulo}' continua aberto. Ele pode estar perguntando se é para salvar."
        return f"Fechei {nome}."
    return controle.executar(f"fechar o app {nome}", acao, perigosa)


def abrirSite(endereco):
    endereco = str(endereco).strip()
    if not re.match(r"https?://", endereco, re.I):
        endereco = "https://" + endereco
    if not re.fullmatch(r"https?://[^\s/:@]+\.[^\s/:@]+(:\d+)?([/?#]\S*)?", endereco, re.I):
        return "Não fiz: o endereço deve ser de um site, como youtube.com."

    def acao(_):
        webbrowser.open(endereco, new=2)
        time.sleep(2)
        navegador = janelas.navegadorPadrao()
        for j in [j for j in janelas.janelas() if janelas.ehDoApp(j, navegador)][:1]:
            janelas.focar(j)
        return f"Abri {endereco} numa aba nova do navegador."
    return controle.executar(f"abrir o site {endereco}", acao, precisaGui=False)


def listarApps(busca=""):
    def acao(_):
        nomes = [a for a in janelas.apps() if not EXTRAS.search(a) and janelas.limpo(busca) in janelas.limpo(a)]
        if not nomes:
            return f"Nenhum app com '{busca}' no nome."
        mais = " e outros" if len(nomes) > 60 else ""
        return f"{len(nomes)} apps: {', '.join(sorted(nomes, key=str.lower)[:60])}{mais}."
    return controle.executar("listar apps instalados", acao, precisaGui=False)


# palavras que ligam esta skill (ver skills.py)
QUANDO = r"abr[aei]|inici[ae]|execut|rod[ae]\b|fech|app|aplicativ|programa|jog[oua]|instalad|site|youtube|google|\w\.com"

NOME = {"nome": {"type": "string", "description": "Nome do app, ex.: Calculadora, Spotify, navegador"}}
FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "abrirApp",
        "description": "Abre um app ou jogo instalado no PC, pelo nome, ou traz para a frente se já está aberto.",
        "parameters": {"type": "object", "properties": NOME, "required": ["nome"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "fecharApp", "description": "Fecha um app aberto. Pede confirmação no PC.",
        "parameters": {"type": "object", "properties": NOME, "required": ["nome"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "abrirSite",
        "description": "Abre um site numa aba nova do navegador. Aceita endereços de busca, ex.: youtube.com/results?search_query=gatos",
        "parameters": {"type": "object", "properties": {"endereco": {"type": "string"}}, "required": ["endereco"],
                       "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "listarApps", "description": "Apps instalados no PC, todos ou só os que têm a busca no nome.",
        "parameters": {"type": "object", "properties": {"busca": {"type": "string"}}, "required": [],
                       "additionalProperties": False}}},
]
