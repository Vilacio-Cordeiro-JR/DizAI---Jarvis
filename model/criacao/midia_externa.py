"""FERRAMENTA DE IMAGEM DE FORA — o encaixe para foto realista, que o SVG não faz. Nada vem ligado, e o Jarvis não escolhe nem paga nada.

Para ligar, em config_agente.json:
  "midia": {"imagem": {"ferramenta": "externa", "externa": {
      "nome": "o nome que a ilha mostra",   "custo": "o que ela cobra, em uma frase, para o cartão do sim",
      "comando": ["C:/caminho/programa.exe", "--prompt", "{pedido}", "--saida", "{saida}", "--tamanho", "{largura}x{altura}"],
      "mcp": ["programa", "do", "servidor"], "ferramentaMcp": "generate_image",      (em vez de comando: um servidor MCP por stdio)
      "chave": "nome da chave no cofre",   "variavel": "a variável de ambiente em que o programa a lê"}}}
A chave não fica na configuração: rode  python -m model.criacao.midia_externa guardar <nome>  nesta pasta, e ela é presa a este Windows (cofre.py).

O programa recebe os argumentos como estão na lista, sem passar pelo cmd, e grava um PNG ou JPEG em {saida}. No MCP, a ferramenta é chamada
com {"prompt", "width", "height"} e devolve uma imagem (ou o caminho de uma, dentro da pasta da criação)."""
import base64
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from model import arquivo
from model.email import cofre

CHAVES = Path(__file__).resolve().parents[2] / "dados" / "midia_chaves.json"
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ESPERA = 300
MAXIMO = 40 * 1024 * 1024
FALTA = ("para foto realista falta uma ferramenta de imagem. O Claude daqui desenha em SVG, que serve para ilustração, logo e cartaz. Para ligar uma, "
         "é preciso escolher o serviço (a maioria é paga), guardar a chave dele no cofre e preencher midia.imagem na configuração; "
         "o README diz como")


class SemFerramenta(Exception):
    pass


_abertos = set()                   # os programas de fora que estão rodando


def matar(p):
    """O processo e os filhos dele: o node de um npx.cmd e o ffmpeg do desenhista continuariam sozinhos."""
    if p.poll() is not None:
        return
    if SEM_JANELA:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=SEM_JANELA)
    p.kill()


def fechar():
    """O Jarvis vai sair: nenhum programa de fora fica rodando."""
    for p in list(_abertos):
        matar(p)


def problema(c):
    """None se há uma ferramenta pronta para usar, ou o que falta. c: a parte "midia" da configuração."""
    i = c.get("imagem") or {}
    e = i.get("externa") or {}
    if i.get("ferramenta") != "externa" or not (e.get("comando") or e.get("mcp") and e.get("ferramentaMcp")):
        return FALTA
    if e.get("comando") and str(e["comando"][0]).rstrip(". ").lower().endswith((".bat", ".cmd")):         # o Windows os abre pelo cmd, que executaria um & do pedido
        return "o programa de imagem configurado é um .bat ou .cmd, e o pedido passaria pelo cmd do Windows. Aponte direto para o .exe"
    if e.get("chave") and e["chave"] not in arquivo.ler(CHAVES, {}):
        return f"a chave '{e['chave']}' não está no cofre. Guarde com: python -m model.criacao.midia_externa guardar {e['chave']}"
    return None


def guardar(nome, valor):
    arquivo.gravar(CHAVES, {**arquivo.ler(CHAVES, {}), nome: cofre.fechar(valor)}, esquecer=True)


def gerar(c, briefing, destino, cancelado=lambda: False):
    """Chama a ferramenta configurada e deixa a imagem em destino. Quem chama já tem o sim da pessoa."""
    if motivo := problema(c):
        raise SemFerramenta(motivo)
    e, destino = c["imagem"]["externa"], Path(destino)
    env = dict(os.environ)
    if e.get("chave"):
        env[e.get("variavel") or "API_KEY"] = cofre.abrir(arquivo.ler(CHAVES, {})[e["chave"]])
    pedido = f"{briefing['pedido']}. Estilo: {briefing['estilo']}".replace("\u2060", "")
    if e.get("comando"):
        troca = {"{pedido}": pedido, "{saida}": str(destino), "{largura}": str(briefing["largura"]), "{altura}": str(briefing["altura"])}
        _comando([_trocar(str(a), troca) for a in e["comando"]], env, destino.parent, cancelado)
    else:
        _mcp(e, env, {"prompt": pedido, "width": briefing["largura"], "height": briefing["altura"]}, destino, cancelado)
    comeco = destino.read_bytes()[:12] if destino.is_file() and destino.stat().st_size <= MAXIMO else b""
    if not comeco.startswith((b"\x89PNG", b"\xff\xd8\xff")):
        destino.unlink(missing_ok=True)
        raise SemFerramenta(f"{e.get('nome') or 'a ferramenta de imagem'} terminou sem entregar um PNG ou JPEG")


def _trocar(texto, troca):
    for k, v in troca.items():
        if k in texto:             # um valor por argumento já trocado: o pedido não pode trazer outra marca
            return _trocar(texto.partition(k)[0], troca) + v + _trocar(texto.partition(k)[2], troca)
    return texto


def _esperar(p, cancelado):
    fim = time.monotonic() + ESPERA
    while p.poll() is None:
        if cancelado() or time.monotonic() > fim:
            matar(p)
            raise SemFerramenta("parei a pedido" if cancelado() else "a ferramenta de imagem demorou demais")
        time.sleep(0.1)


def _comando(args, env, pasta, cancelado):
    try:
        with open(pasta / "ferramenta.log", "wb") as log:
            p = subprocess.Popen(args, cwd=pasta, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=SEM_JANELA)
            _abertos.add(p)
            try:
                _esperar(p, cancelado)
            finally:
                _abertos.discard(p)
    except OSError as erro:
        raise SemFerramenta(f"a ferramenta de imagem não abriu ({erro})") from erro
    if p.returncode:
        raise SemFerramenta(f"a ferramenta de imagem deu erro (código {p.returncode}). O que ela disse está em ferramenta.log")


def _mcp(e, env, argumentos, destino, cancelado):
    try:
        p = subprocess.Popen([str(a) for a in e["mcp"]], cwd=destino.parent, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, creationflags=SEM_JANELA)
    except OSError as erro:
        raise SemFerramenta(f"o servidor MCP não abriu ({erro})") from erro
    _abertos.add(p)
    saida = {}

    def conversar():
        def mandar(**m):
            p.stdin.write((json.dumps({"jsonrpc": "2.0", **m}) + "\n").encode())
            p.stdin.flush()

        def pedir(id, metodo, params):
            mandar(id=id, method=metodo, params=params)
            for linha in p.stdout:
                try:
                    r = json.loads(linha)
                except ValueError:
                    continue
                if isinstance(r, dict) and r.get("id") == id:
                    if "error" in r:
                        raise SemFerramenta(str((r["error"] or {}).get("message"))[:200])
                    return r.get("result") or {}
            raise SemFerramenta("o servidor MCP fechou no meio")
        try:
            pedir(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "jarvis", "version": "1"}})
            mandar(method="notifications/initialized")
            saida["r"] = pedir(2, "tools/call", {"name": e["ferramentaMcp"], "arguments": argumentos})
        except (OSError, SemFerramenta) as erro:
            saida["erro"] = str(erro)
    t = threading.Thread(target=conversar, daemon=True)
    t.start()
    fim = time.monotonic() + ESPERA
    try:
        while t.is_alive() and time.monotonic() < fim and not cancelado():
            t.join(0.1)
    finally:
        matar(p)
        _abertos.discard(p)
        t.join(2)
        p.wait(5)
        try:
            p.stdin.close()
        except OSError:            # ele fechou sem ler o que faltava
            pass
        p.stdout.close()
    if "r" not in saida:
        raise SemFerramenta(saida.get("erro") or ("parei a pedido" if cancelado() else "a ferramenta de imagem demorou demais"))
    for parte in saida["r"].get("content") or []:
        if parte.get("type") == "image":
            destino.write_bytes(base64.b64decode(parte.get("data") or ""))
            return
        caminho = destino.parent / str(parte.get("text") or "").strip()[:300]
        try:
            if parte.get("type") == "text" and caminho.is_file() and destino.parent.resolve() in caminho.resolve().parents:
                destino.write_bytes(caminho.read_bytes())
                return
        except OSError:
            pass


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "guardar":
        sys.exit("Use: python -m model.criacao.midia_externa guardar <nome>")
    import getpass
    guardar(sys.argv[2], getpass.getpass("Cole a chave (não aparece na tela): ").strip())
    print("Guardada, só para este usuário do Windows.")
