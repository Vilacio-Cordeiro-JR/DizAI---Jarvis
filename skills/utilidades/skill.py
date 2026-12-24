# SKILL — utilidades: sorteios e senhas com aleatoriedade de verdade.

import secrets
import string
import uuid

import contexto_agente
from model.ia.skills import parametros as _p

_aleatorio = secrets.SystemRandom()


def sortearNumero(minimo=1, maximo=100, quantidade=1, semRepetir=True):
    minimo, maximo, quantidade = int(minimo), int(maximo), int(quantidade)
    if minimo > maximo:
        minimo, maximo = maximo, minimo
    if not 1 <= quantidade <= 1000:
        return "Erro: quantidade deve ser de 1 a 1000."
    if semRepetir and quantidade > maximo - minimo + 1:
        return "Erro: não há números suficientes no intervalo para sortear sem repetir."
    if semRepetir:
        numeros = _aleatorio.sample(range(minimo, maximo + 1), quantidade)
    else:
        numeros = [_aleatorio.randint(minimo, maximo) for _ in range(quantidade)]
    return ", ".join(map(str, numeros))


def rolarDados(quantidade=1, lados=6):
    quantidade, lados = int(quantidade), int(lados)
    if not (1 <= quantidade <= 100 and 2 <= lados <= 1000):
        return "Erro: de 1 a 100 dados, com 2 a 1000 lados."
    valores = [_aleatorio.randint(1, lados) for _ in range(quantidade)]
    return f"{quantidade}d{lados}: {', '.join(map(str, valores))} (total {sum(valores)})"


def caraOuCoroa():
    return _aleatorio.choice(["Cara", "Coroa"])


def escolherOpcao(opcoes):
    lista = [str(o).strip() for o in (opcoes if isinstance(opcoes, list) else str(opcoes).split(",")) if str(o).strip()]
    if not lista:
        return "Erro: informe pelo menos uma opção."
    return f"Escolhido: {_aleatorio.choice(lista)}"


def gerarSenha(tamanho=16, simbolos=True):
    tamanho = int(tamanho)
    if not 8 <= tamanho <= 128:
        return "Erro: tamanho deve ser de 8 a 128."
    grupos = [string.ascii_lowercase, string.ascii_uppercase, string.digits] + (["!@#$%&*-_=+?"] if simbolos else [])
    todos = "".join(grupos)
    senha = [secrets.choice(g) for g in grupos] + [secrets.choice(todos) for _ in range(tamanho - len(grupos))]
    _aleatorio.shuffle(senha)
    return contexto_agente.Sigilosa("Senha: " + "".join(senha))


def gerarId():
    return str(uuid.uuid4())


QUANDO = r"sorte|dados?\b|moeda|senha|escolh|aleator|cara ou"   # palavras que ligam esta skill (ver skills.py)

FERRAMENTAS = [
    {"type": "function", "function": {"name": "sortearNumero", "description": "Sorteia número(s) inteiro(s) num intervalo.",
        "parameters": _p({"minimo": {"type": "integer"}, "maximo": {"type": "integer"},
                          "quantidade": {"type": "integer"}, "semRepetir": {"type": "boolean"}}, ["minimo", "maximo"])}},
    {"type": "function", "function": {"name": "rolarDados", "description": "Rola dados (ex.: 2 dados de 6 lados).",
        "parameters": _p({"quantidade": {"type": "integer"}, "lados": {"type": "integer"}}, [])}},
    {"type": "function", "function": {"name": "caraOuCoroa", "description": "Joga uma moeda.", "parameters": _p({}, [])}},
    {"type": "function", "function": {"name": "escolherOpcao", "description": "Escolhe uma opção ao acaso de uma lista.",
        "parameters": _p({"opcoes": {"type": "array", "items": {"type": "string"}}}, ["opcoes"])}},
    {"type": "function", "function": {"name": "gerarSenha", "description": "Gera uma senha forte aleatória.",
        "parameters": _p({"tamanho": {"type": "integer"}, "simbolos": {"type": "boolean"}}, [])}},
    {"type": "function", "function": {"name": "gerarId", "description": "Gera um identificador único (UUID).", "parameters": _p({}, [])}},
]
