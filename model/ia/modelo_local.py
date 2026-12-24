# MODELO LOCAL — cuida do Ollama: cria o perfil do agente, carrega e descarrega o modelo.
#
# Quem decide a hora de carregar e descarregar é repouso.py.

import json
import re
import urllib.request

PERFIL, BASE = "qwen3.5-dizai", "qwen3.5:9b"
# contexto maior que o padrão (4096 cortaria instruções e ferramentas) e respostas menos criativas
# num_gpu 99: todas as camadas na placa. Deixando por conta do Ollama, uma fica no processador, e ele escreve 25% mais devagar
PARAMETROS = {"num_ctx": 8192, "num_gpu": 99, "temperature": 0.3, "presence_penalty": 0}
FICAR = "90m"         # só uma garantia, se o agente fechar sem avisar: quem descarrega antes é repouso.py


def endereco(url):
    """No Windows, "localhost" tenta primeiro o IPv6, onde o Ollama não escuta, e cada conexão nova perde 2 segundos."""
    return re.sub(r"(?i)^(https?://)localhost(?=[:/]|$)", r"\g<1>127.0.0.1", (url or "").strip())


def _pedir(raiz, rota, dados=None, espera=300):
    corpo = None if dados is None else json.dumps(dados).encode()
    with urllib.request.urlopen(urllib.request.Request(endereco(raiz) + rota, corpo), timeout=espera) as r:
        return json.loads(r.read() or b"{}")


def _criar(raiz):
    _pedir(raiz, "/api/create", {"model": PERFIL, "from": BASE, "parameters": PARAMETROS, "stream": False})


def _emDia(raiz):
    """O perfil guardado no Ollama tem os parâmetros de agora?"""
    linhas = [x.split() for x in _pedir(raiz, "/api/show", {"model": PERFIL}, espera=5).get("parameters", "").splitlines()]
    atuais = {x[0]: x[1] for x in linhas if len(x) == 2}
    try:
        return all(float(atuais[k]) == v for k, v in PARAMETROS.items())
    except (KeyError, ValueError):
        return False


def garantir(url, modelo):
    """Confere se o modelo existe e cria ou atualiza o perfil, sem carregar nada. url: a da API (http://127.0.0.1:11434/v1). Levanta OSError ou ValueError."""
    raiz = url.rstrip("/").removesuffix("/v1")
    nomes = {m["name"].removesuffix(":latest") for m in _pedir(raiz, "/api/tags", espera=5).get("models", [])}
    if modelo not in nomes:
        if modelo != PERFIL or BASE not in nomes:
            raise ValueError(f"o modelo não está no Ollama. Rode: ollama pull {BASE if modelo == PERFIL else modelo}")
        _criar(raiz)
    elif modelo == PERFIL and BASE in nomes and not _emDia(raiz):
        _criar(raiz)
    return raiz


def preparar(url, modelo):
    """Deixa o modelo carregado."""
    _pedir(garantir(url, modelo), "/api/generate", {"model": modelo, "keep_alive": FICAR})


def descarregar(url, modelo):
    """Tira o modelo da memória e da placa de vídeo."""
    _pedir(url.rstrip("/").removesuffix("/v1"), "/api/generate", {"model": modelo, "keep_alive": 0}, espera=5)
