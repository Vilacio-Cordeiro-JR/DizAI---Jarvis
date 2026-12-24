# CHAMAR PELO NOME — decide se uma frase transcrita começa chamando o agente.

import re
from difflib import SequenceMatcher

from model.lembrancas import personalidades
from model.texto import semAcento as normalizar

CHAMADOS = {"ei", "hey", "oi", "ola", "ok", "opa", "e", "ai", "fala", "bom", "boa", "dia", "tarde", "noite", "acorda"}
COLADOS = ("ei", "oi", "e", "o")
PARECIDO = 0.8
# como a transcrição escreve cada palavra, além do que já é parecido com ela: vale para qualquer voz, e só se bater por inteiro. Medido com a
# voz Faber e o Whisper base (o do agente é o Parakeet). As de duas palavras ("O tron, que horas são?") só valem com uma pausa logo depois
GRAFIAS = {"ultron": ("ultrao", "ultrom", "ultrum", "ultram", "ultrong", "ultrongo", "ultro", "utro", "utrum", "altron", "altrom", "altrum", "altram", "altrao",
                      "altro", "atron", "aatron", "outron", "outrun", "outroom", "otrao", "otram", "o tron", "o trom", "o trum")}
# palavras de todo dia que soam como "Ultron": nunca acordam por serem parecidas, nem se aprendem
COMUNS = {"outro", "outra", "outros", "outras", "outrora", "ultra", "ultras", "ultrassom", "ultrasom", "ultraje", "ultimo", "ultima", "ultimos", "ultimas", "ultimamente",
          "trono", "tronco", "tom", "trem"}


def chave(nome):
    """O nome sem acento, espaço nem maiúscula: "Tia Benta" -> "tiabenta"."""
    return re.sub(r"\W+", "", normalizar(nome))


def nomes(nome=""):
    """Pedaço de expressão regular com o que a pessoa pode chamar o agente agora, para as listas de frases ("sim, Jarvis", "valeu, Ultron").
    Montado na hora: a palavra muda com o relógio."""
    todos = {" ".join(re.findall(r"\w+", normalizar(n))): chave(n) for n in ("jarvis", nome, personalidades.chamada())}
    grafias = [g for c in todos.values() for g in GRAFIAS.get(c, ()) if " " not in g]
    return "|".join(re.escape(n) for n in (*todos, *grafias) if n)


def _parece(a, b):
    if a == b:
        return True
    if a in COMUNS:
        return False
    # nomes curtos têm de bater por inteiro; nos outros, um erro pequeno da transcrição passa
    return len(b) >= 5 and a[:1] == b[:1] and SequenceMatcher(None, a, b).ratio() >= PARECIDO


def chamou(texto, nome, apelidos=()):
    """Devolve o que foi dito depois do nome ("" se só chamou) ou None se não chamou.
    apelidos: como a transcrição costuma escrever o nome na voz desta pessoa (ver ControladorVoz.ensinarNome).
    O nome tem de estar no começo: "ei Jarvis, que horas são?". Citar o nome no meio não acorda."""
    alvo, tamanho = chave(nome), len(re.findall(r"\w+", nome))
    if not alvo:
        return None
    palavras = list(re.finditer(r"\w+", texto))
    soltas = [normalizar(p.group()) for p in palavras]
    for i in range(min(4, len(palavras))):
        if any(p not in CHAMADOS for p in soltas[:i]):
            return None
        for apelido in apelidos:
            partes = apelido.split()
            if soltas[i:i + len(partes)] == partes or (len(partes) == 1 and len(apelido) >= 5 and _parece(soltas[i], apelido)):
                return texto[palavras[i + len(partes) - 1].end():].strip(" ,.;:!?-…")
        for grafia in GRAFIAS.get(alvo, ()):
            partes = grafia.split()
            if soltas[i:i + len(partes)] == partes:
                resto = texto[palavras[i + len(partes) - 1].end():]
                if len(partes) == 1 or not resto.strip() or re.match(r"\s*[,.;:!?…]", resto):
                    return resto.strip(" ,.;:!?-…")
        colada = "" if soltas[i] in COMUNS else next((soltas[i][len(c):] for c in COLADOS if soltas[i].startswith(c)), "")      # "ei Jarvis" -> "Ejarvis"
        if _parece(soltas[i], alvo) or (len(alvo) >= 5 and _parece(colada, alvo)):
            return texto[palavras[i].end():].strip(" ,.;:!?-…")
        # nome de várias palavras ("Tia Benta"): igual, vale sempre; só parecido ("tia venta"), com uma pausa logo depois
        if tamanho > 1 and i + tamanho <= len(palavras) and _parece(junto := "".join(soltas[i:i + tamanho]), alvo):
            resto = texto[palavras[i + tamanho - 1].end():]
            if junto == alvo or not resto.strip() or re.match(r"\s*[,.;:!?…]", resto):
                return resto.strip(" ,.;:!?-…")
        # nome transcrito em duas palavras ("a gente", "já viis"): só vale com uma pausa logo depois
        if i + 1 < len(palavras) and _parece(soltas[i] + soltas[i + 1], alvo):
            resto = texto[palavras[i + 1].end():]
            if not resto.strip() or re.match(r"\s*[,.;:!?…]", resto):
                return resto.strip(" ,.;:!?-…")
    return None
