# SKILL — texto: contagens e transformações que a IA costuma errar.

import re
import unicodedata


def contarTexto(texto, procurar=None):
    texto = str(texto)
    palavras = re.findall(r"\w+(?:[-']\w+)*", texto)
    frases = [f for f in re.split(r"[.!?]+", texto) if f.strip()]
    partes = [f"{len(texto)} caracteres ({len(texto.replace(' ', ''))} sem espaços)",
              f"{len(palavras)} palavras", f"{len(frases)} frase(s)", f"{texto.count(chr(10)) + 1} linha(s)"]
    if procurar:
        n = texto.lower().count(str(procurar).lower())
        partes.append(f"'{procurar}' aparece {n} vez(es) (sem diferenciar maiúsculas)")
    return ", ".join(partes) + "."


def _semAcentos(t):
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))


OPERACOES = {
    "maiusculas": str.upper, "minusculas": str.lower, "titulo": lambda t: t.title(),
    "inverter": lambda t: t[::-1], "sem_acentos": _semAcentos,
    "slug": lambda t: re.sub(r"[^a-z0-9]+", "-", _semAcentos(t).lower()).strip("-"),
    "sem_espacos_extras": lambda t: " ".join(t.split()),
}


def transformarTexto(texto, operacao):
    funcao = OPERACOES.get(str(operacao).lower())
    if not funcao:
        return f"Erro: operação deve ser uma destas: {', '.join(OPERACOES)}."
    return funcao(str(texto))


def ehPalindromo(texto):
    limpo = re.sub(r"[^a-z0-9]", "", _semAcentos(str(texto)).lower())
    return "Sim, é palíndromo." if limpo and limpo == limpo[::-1] else "Não é palíndromo."


QUANDO = r"letra|palavra|maiuscul|minuscul|palindrom|texto|caracter"   # palavras que ligam esta skill (ver skills.py)

FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "contarTexto",
        "description": "Conta caracteres, palavras, frases e linhas de um texto; opcionalmente quantas vezes algo aparece.",
        "parameters": {"type": "object", "properties": {"texto": {"type": "string"}, "procurar": {"type": "string"}},
                       "required": ["texto"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "transformarTexto",
        "description": "Transforma um texto: maiusculas, minusculas, titulo, inverter, sem_acentos, slug, sem_espacos_extras.",
        "parameters": {"type": "object", "properties": {"texto": {"type": "string"},
                                                        "operacao": {"type": "string", "enum": list(OPERACOES)}},
                       "required": ["texto", "operacao"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "ehPalindromo",
        "description": "Diz se uma palavra ou frase é palíndromo (ignora acentos, espaços e pontuação).",
        "parameters": {"type": "object", "properties": {"texto": {"type": "string"}},
                       "required": ["texto"], "additionalProperties": False}}},
]
