"""As contas de e-mail que a pessoa liberou para o Jarvis. Usado pelas skills email e limpeza_email."""
from model.email import correio
from model.email.correio_base import Falhou
from model.texto import semAcento

from . import acesso


def erro(e, prefixo="Não fiz"):
    return f"{prefixo}: {str(e).rstrip('.')}."


def soDaqui(modulo, ferramentas):
    """Fecha todas as ferramentas do módulo para quem fala pelo servidor: os e-mails são só de quem está neste PC."""
    acesso.soDaqui(modulo, ferramentas, "Não fiz: os e-mails só podem ser usados por quem está neste PC.")


def liberadas(nome=""):
    """As contas que a pessoa liberou para o Jarvis (ou só a que tem esse nome)."""
    todas = correio.atual.contas()
    if not todas:
        raise Falhou("nenhuma conta foi ligada ainda. A pessoa liga em Apps > E-mail, no painel")
    livres = [c for c in todas if c["jarvis"]]
    if not livres:
        raise Falhou("a pessoa ainda não liberou nenhuma conta para o Jarvis. Ela libera no app E-mail, nos ajustes da conta")
    procurado = semAcento(str(nome or "")).strip()
    achadas = [c for c in livres if procurado in semAcento(f"{c['nome']} {c['endereco']} {c['tipo'].replace('microsoft', 'outlook hotmail')}")]
    if not achadas:
        raise Falhou(f"não há conta liberada com esse nome. As liberadas são: {', '.join(c['endereco'] for c in livres)}")
    return achadas


def permitida(conta):
    c = correio.atual.conta(conta)
    if not c["jarvis"]:
        raise Falhou(f"a pessoa não liberou {c['endereco']} para o Jarvis")
    return c
