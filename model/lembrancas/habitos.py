"""HÁBITOS — como a pessoa já organiza o e-mail: que pastas dela servem para cada categoria e onde guarda cada remetente. Quem usa: model/email/limpeza.py.

Aqui só se olha e se conta. O que sair daqui vai para a sugestão, à vista da pessoa, e só vira regra quando ela aceita."""
from collections import Counter

from model.email import categorias
from model.email.correio_base import limpo
from model.texto import semAcento

MINIMO = 5                                     # e-mails de um assunto só, para uma pasta com outro nome servir de categoria
GUARDOU = 3                                    # vezes que a pessoa guardou o mesmo remetente na mesma pasta (2, se for uma pessoa)
QUASE_SEMPRE = 0.8                             # do que ela guarda desse remetente, quanto vai para essa pasta


def quem(endereco):
    """De quem é o e-mail, para aprender: o domínio, ou o endereço inteiro quando é uma pessoa."""
    return categorias.dono(endereco) or endereco.lower()


def _peloNome(nome):
    ultima = semAcento(nome.rpartition("/")[2])
    palavras = set(ultima.replace("-", " ").replace("_", " ").split())
    return next((c for c, d in categorias.CATEGORIAS.items() if ultima == semAcento(d[0]) or palavras & set(d[4].split())), None)


def olhar(pastas, daRegra=lambda e, nome: False, donas=None):
    """pastas: {nome: [e-mails]} de uma conta. daRegra(e, nome): uma regra já leva este e-mail para lá, então ele não ensina nada.
    donas: {pasta: categoria} que já valem. Devolve ({categoria: pasta que já serve para ela}, {remetente: pasta onde a pessoa o guarda})."""
    adotadas = {c: nome for nome, c in (donas or {}).items() if nome in pastas}
    pontos = []
    for nome, emails in pastas.items():
        c = _peloNome(nome)
        if c:
            pontos.append((1, len(emails), c, nome))
            continue
        assuntos = Counter(categorias.categoria(e["de"], semAcento(limpo(e["assunto"]))) for e in emails)
        c, n = next(((c, n) for c, n in assuntos.most_common(2) if c), (None, 0))
        if n >= MINIMO and n / len(emails) >= 0.6:
            pontos.append((0, n, c, nome))
    for _, _, c, nome in sorted(pontos, reverse=True):       # o nome vale mais do que o conteúdo, e depois a pasta mais cheia
        if c not in adotadas and nome not in adotadas.values():
            adotadas[c] = nome
    guardados = {}
    for nome, emails in pastas.items():
        for e in emails:
            if e["de"] and not daRegra(e, nome):
                guardados.setdefault(quem(e["de"]), Counter())[nome] += 1
    habitos = {}
    for q, onde in guardados.items():
        nome, n = onde.most_common(1)[0]
        if n >= (2 if "@" in q else GUARDOU) and n / sum(onde.values()) >= QUASE_SEMPRE:
            habitos[q] = nome
    return adotadas, habitos
