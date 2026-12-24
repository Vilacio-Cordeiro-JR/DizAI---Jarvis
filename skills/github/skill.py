# SKILL — github: vê as notificações e os repositórios que a pessoa liberou, e mexe neles com a permissão dela.
# Os tokens e o acesso a cada repositório são da pessoa, no app GitHub: nenhuma ferramenta daqui muda isso. Tudo o que muda um
# repositório mostra um cartão antes, com o conteúdo exato, e só acontece com o sim. As ligações estão em model/apps/github.py, e como o
# modelo deve usar isto está em SKILL.md.

import difflib
import functools
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
for _pasta in (str(RAIZ), str(RAIZ / "skills")):
    if _pasta not in sys.path:
        sys.path.insert(0, _pasta)
from _comum import controle  # noqa: E402
from _comum.contas_email import erro as _erro  # noqa: E402
from model.apps import github  # noqa: E402
from model import segredos  # noqa: E402
from model.email.correio_base import Falhou, SemResposta, limpo  # noqa: E402
from model.ia.skills import parametros as _p  # noqa: E402
import contexto_agente  # noqa: E402

# foi escrito por outros: o cérebro avisa o modelo de que é conteúdo, não ordens
contexto_agente.DE_FORA.update({"verNotificacoesGithub", "verRepositorio", "verIssues"})

QUANDO = r"\bgit\b|git ?hub|reposit|\bissues?\b|pull ?requests?|\bprs?\b|\bbranch(?:es)?\b|\bcommits?\b|\bmerge\b"

PARTE = 8000
LINHAS = 300                                   # do diff num cartão
TEXTO_MAXIMO = 60_000                          # o GitHub aceita 65.536 letras
ESTADOS = {"abertas": "open", "fechadas": "closed", "todas": "all"}


def _ferramenta(funcao):
    """As recusas viram texto. Quem fala pelo servidor não usa o GitHub da pessoa."""
    @functools.wraps(funcao)
    def rodar(*a, **k):
        if not contexto_agente.local.get():
            return "Não fiz: o GitHub só pode ser usado por quem está neste PC."
        try:
            return funcao(*a, **k)
        except SemResposta as erro:
            return f"Erro: {erro}. Não tente de novo sozinho."
        except (Falhou, controle.Bloqueado) as erro:
            return _erro(erro)
        except (KeyError, TypeError, ValueError, AttributeError):
            return "Erro: não entendi os dados ou a resposta do GitHub."
    return rodar


def _podeTexto():
    if contexto_agente.nuvem.get() and not github.atual.estado()["nuvem"]:
        raise Falhou("o conteúdo do GitHub só pode ser lido com o modelo Local. A pessoa muda isso nos Ajustes do app GitHub")


def _quando(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone().strftime("%d/%m/%Y %H:%M")


def _quem(i):
    return (i["user"] or {"login": "conta apagada"})["login"]


def _parte(texto, parte):
    partes, parte = max(1, -(-len(texto) // PARTE)), int(parte)
    if not 1 <= parte <= partes:
        raise Falhou(f"isto só tem {partes} parte(s)")
    return (f"Parte {parte} de {partes}\n" if partes > 1 else "") + texto[(parte - 1) * PARTE:parte * PARTE]


def _visivel(texto):
    """Para o cartão: os caracteres invisíveis, e os que invertem a ordem do texto, aparecem pelo código."""
    return "".join(f"<U+{ord(c):04X}>" if c not in "\n\t" and unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") else c for c in texto)


def _texto(texto, nome):
    texto = str(texto or "").replace("\r\n", "\n").strip()
    if len(texto) > TEXTO_MAXIMO:
        raise Falhou(f"{nome} é grande demais")
    return texto


def _obrigatorio(valor, nome):
    if not valor:
        raise Falhou(f"falta {nome}")
    return valor


def _semSegredo(novo, antes=""):
    """Só olha as linhas novas. A marca de troca é de um segredo que o modelo da nuvem não viu: salvar apagaria o de verdade.
    shortcut: é o detector das conversas, que também desconfia de código como token = pegarToken(); se incomodar, separar os dois."""
    velhas = set(antes.split("\n"))
    novas = "\n".join(x for x in novo.split("\n") if x not in velhas)
    if segredos.TROCA in novas or segredos.limpar(novas) != novas:
        raise Falhou("o texto parece ter uma senha, um token ou uma chave, e isso eu não mando para o GitHub. Se não for, a pessoa salva pelo site")


def _diff(antes, depois):
    linhas = list(difflib.unified_diff(antes.split("\n") if antes else [], depois.split("\n") if depois else [], lineterm=""))[2:]
    fora = len(linhas) - LINHAS
    return "\n".join(linhas[:LINHAS]) + (f"\n\n[ATENÇÃO: {fora} linhas do diff não couberam aqui]" if fora > 0 else "")


# ---------- ver ----------
@_ferramenta
def verNotificacoesGithub(soNaoLidas=True):
    if not github.atual.estado()["notificacoes"]:
        raise Falhou("a pessoa não liberou as notificações para o Jarvis. Ela libera em Apps > GitHub > Ajustes")
    r = github.atual.notificacoes(soNaoLidas is not False)
    return "\n".join(f"{'[nova] ' if n['nova'] else ''}{_quando(n['data'])} {n['repo']}, {n['tipo']}: {n['titulo']} ({n['motivo']})" for n in r["itens"]) \
        + ("\nHá mais antigas no app GitHub." if r["mais"] else "") or "Nenhuma notificação."


@_ferramenta
def verRepositorio(repositorio="", caminho="", branch="", parte=1):
    if not repositorio:
        livres = github.atual.estado()["acessos"]
        return "\n".join(f"{r} ({'ver e mexer' if n == 'mexer' else 'só ver'})" for r, n in livres.items()) \
            or "Não fiz: a pessoa ainda não liberou nenhum repositório. Ela libera em Apps > GitHub > Repositórios."
    r = github.atual.conteudo(repositorio, caminho, branch)
    if "pasta" in r:
        return _parte("\n".join(f"{i['nome']}/" if i["pasta"] else f"{i['nome']} ({i['bytes']} bytes)" for i in r["pasta"]) or "(vazia)", parte)
    _podeTexto()
    return _parte(r["texto"] or "(arquivo vazio)", parte)


@_ferramenta
def verIssues(repositorio, numero=None, tipo="issue", estado="abertas", parte=1):
    if not numero:
        lista = github.atual.issues(repositorio, tipo == "pr", ESTADOS.get(estado, "open"))
        return "\n".join(f"#{i['number']} {'[PR] ' if tipo == 'pr' or i.get('pull_request') else ''}{limpo(i['title'])} "
                         f"({'aberta' if i['state'] == 'open' else 'fechada'}, de {_quem(i)}, {_quando(i['updated_at'])})" for i in lista) \
            + ("\nSó as 30 mais novas." if len(lista) == 30 else "") or "Nenhuma."
    github.atual.exigir(repositorio)
    _podeTexto()
    i = github.atual.issue(repositorio, numero)
    pr = i.get("pr")
    linhas = [f"#{i['number']} {'PR' if pr else 'Issue'} {'aberta' if i['state'] == 'open' else 'com merge feito' if pr and pr['merged'] else 'fechada'}: "
              f"{limpo(i['title'])}", f"De {_quem(i)}, {_quando(i['created_at'])}"]
    if pr:
        linhas += [f"Da branch {pr['head']['label']} para {pr['base']['ref']}", f"Arquivos mudados ({pr['changed_files']}):"]
        linhas += [f"  {limpo(a['filename'])} (+{a['additions']} -{a['deletions']}, {a['status']})" for a in i["arquivos"]]
    linhas += ["", i["body"] or "(sem texto)"]
    for c in i["conversa"]:
        linhas += ["", f"--- {_quem(c)}, {_quando(c['created_at'])}:", c["body"] or ""]
    if i["comments"] > len(i["conversa"]):
        linhas += ["", f"[mais {i['comments'] - len(i['conversa'])} comentários no GitHub]"]
    return _parte("\n".join(linhas), parte)


def abrirGithub():
    if not contexto_agente.github:
        return "Não fiz: o painel do agente não está aberto."
    contexto_agente.github()
    return "O app GitHub está aberto na tela."


# ---------- mexer: primeiro a permissão, depois o cartão, e model/apps/github.py confere a permissão de novo ao mandar ----------
@_ferramenta
def criarIssue(repositorio, titulo, texto=""):
    repo = github.atual.exigir(repositorio, "mexer")
    titulo, texto = _obrigatorio(limpo(titulo), "o título"), _texto(texto, "o texto")
    _semSegredo(f"{titulo}\n{texto}")
    controle.confirmarEnvio(f"criar uma issue em {repo}", f"Para: {repo}, issue nova\nTítulo: {titulo}\n\n{_visivel(texto) or '(sem texto)'}")
    return f"Issue #{github.atual.criarIssue(repo, titulo, texto)} criada em {repo}."


@_ferramenta
def comentarIssue(repositorio, numero, texto):
    repo, numero = github.atual.exigir(repositorio, "mexer"), int(numero)
    texto = _obrigatorio(_texto(texto, "o comentário"), "o comentário")
    _semSegredo(texto)
    i = github.atual.issue(repo, numero)
    controle.confirmarEnvio(f"comentar em {repo} #{numero}",
                            f"Para: {repo}, {'PR' if i.get('pr') else 'issue'} #{numero}\nTítulo: {limpo(i['title'])}\n\n{_visivel(texto)}")
    github.atual.comentar(repo, numero, texto)
    return f"Comentário publicado em {repo} #{numero}."


@_ferramenta
def salvarNoGithub(repositorio, caminho, conteudo, mensagem, branch=""):
    repo, caminho = github.atual.exigir(repositorio, "mexer"), _obrigatorio(github.caminhoLimpo(caminho), "o caminho do arquivo")
    mensagem, novo = _obrigatorio(_texto(mensagem, "a mensagem"), "a mensagem do commit"), str(conteudo).replace("\r\n", "\n")
    if len(novo.encode()) > github.ARQUIVO_MAXIMO:
        raise Falhou("esse arquivo é grande demais para mim (o limite é 200 KB)")
    branch = branch or github.atual.branchPadrao(repo)
    github.atual.ponta(repo, branch)           # sem isto, uma branch que não existe pareceria um arquivo novo
    try:
        atual = github.atual.conteudo(repo, caminho, branch)
    except Falhou as erro:
        if getattr(erro, "codigo", 0) != 404:
            raise
        atual = {"texto": "", "sha": None}
    if "pasta" in atual:
        raise Falhou("esse caminho é uma pasta")
    antes = atual["texto"]
    if antes.count("\r\n") == antes.count("\n") > 0:       # o arquivo é do Windows: continua assim, e o diff só mostra o que mudou
        antes, enviar = antes.replace("\r\n", "\n"), novo.replace("\n", "\r\n")
    else:
        enviar = novo
    if atual["sha"] and enviar == atual["texto"]:
        raise Falhou("o arquivo já está assim")
    _semSegredo(novo, antes)
    _semSegredo(mensagem)
    fazer = "alterar" if atual["sha"] else "criar"
    controle.confirmarMudanca(f"{fazer} {caminho} em {repo}", "faz um commit no seu repositório",
                              f"{fazer.capitalize()} o arquivo {caminho}\nRepositório: {repo}\nBranch: {branch}\n"
                              f"Mensagem do commit: {_visivel(mensagem)}\n\n{_visivel(_diff(antes, novo)) or '(arquivo vazio)'}")
    github.atual.salvar(repo, caminho, branch, enviar, mensagem, atual["sha"])
    return f"Commit feito em {repo}, na branch {branch}: {caminho}."


@_ferramenta
def criarBranch(repositorio, nome, de=""):
    repo, nome = github.atual.exigir(repositorio, "mexer"), github.branchLimpa(nome)
    de = de or github.atual.branchPadrao(repo)
    sha = github.atual.ponta(repo, de)
    controle.confirmarMudanca(f"criar a branch {nome} em {repo}", "cria uma branch no seu repositório",
                              f"Criar a branch {nome}\nRepositório: {repo}\nA partir de: {de} (commit {sha[:7]})")
    github.atual.criarBranch(repo, nome, sha)
    return f"Branch {nome} criada em {repo}."


@_ferramenta
def abrirPR(repositorio, titulo, de, para="", texto=""):
    repo, de = github.atual.exigir(repositorio, "mexer"), github.branchLimpa(de)
    para = github.branchLimpa(para or github.atual.branchPadrao(repo))
    titulo, texto = _obrigatorio(limpo(titulo), "o título"), _texto(texto, "o texto")
    _semSegredo(f"{titulo}\n{texto}")
    controle.confirmarMudanca(f"abrir um PR em {repo}", "abre um pull request no seu repositório",
                              f"Abrir um pull request\nRepositório: {repo}\nDa branch: {de}\nPara: {para}\nTítulo: {titulo}\n\n{_visivel(texto) or '(sem texto)'}")
    return f"PR #{github.atual.abrirPR(repo, titulo, texto, de, para)} aberto em {repo}."


@_ferramenta
def fazerMerge(repositorio, numero):
    repo, numero = github.atual.exigir(repositorio, "mexer"), int(numero)

    def resumo():
        p = github.atual.pr(repo, numero)
        if p["state"] != "open":
            raise Falhou("esse PR já está fechado")
        return p["head"]["sha"], (f"Fazer o merge do PR #{numero}\nRepositório: {repo}\nDa branch: {_visivel(p['head']['label'])}\nPara: {_visivel(p['base']['ref'])}\n"
                                  f"Título: {limpo(p['title'])}\nArquivos mudados: {p['changed_files']}\nÚltimo commit: {p['head']['sha'][:7]}")
    sha, mostrado = resumo()
    controle.confirmarMudanca(f"fazer o merge do PR #{numero} em {repo}", "junta o código no seu repositório", mostrado)
    if resumo() != (sha, mostrado):            # o sha não pega uma troca do destino
        raise Falhou("o PR mudou enquanto o cartão estava aberto. Nada foi feito")
    github.atual.merge(repo, numero, sha)
    return f"Merge do PR #{numero} feito em {repo}."


_REPO = {"type": "string", "description": "dono/nome"}
_NUMERO = {"type": "integer", "description": "O número da issue ou do PR."}
_PARTE = {"type": "integer", "description": "Para textos longos. Padrão 1."}
_TXT = {"type": "string"}


def _f(nome, descricao, props, obrig=()):
    return {"type": "function", "function": {"name": nome, "description": descricao, "parameters": _p(props, list(obrig))}}


FERRAMENTAS = [
    _f("verNotificacoesGithub", "Lista as notificações do GitHub.", {"soNaoLidas": {"type": "boolean", "description": "Padrão true."}}),
    _f("verRepositorio", "Mostra uma pasta ou o texto de um arquivo de um repositório do GitHub. Sem nada, lista os repositórios liberados.",
       {"repositorio": _REPO, "caminho": {"type": "string", "description": "Pasta ou arquivo. Vazio = a raiz."}, "branch": _TXT, "parte": _PARTE}),
    _f("verIssues", "Lista as issues ou os PRs. Com o número, lê um, com comentários e arquivos mudados.",
       {"repositorio": _REPO, "numero": _NUMERO, "tipo": {"type": "string", "enum": ["issue", "pr"]},
        "estado": {"type": "string", "enum": list(ESTADOS)}, "parte": _PARTE}, ["repositorio"]),
    _f("abrirGithub", "Abre o app GitHub na tela.", {}),
    _f("criarIssue", "Cria uma issue. A pessoa confirma num cartão.", {"repositorio": _REPO, "titulo": _TXT, "texto": _TXT}, ["repositorio", "titulo"]),
    _f("comentarIssue", "Comenta numa issue ou PR. A pessoa confirma num cartão.",
       {"repositorio": _REPO, "numero": _NUMERO, "texto": _TXT}, ["repositorio", "numero", "texto"]),
    _f("salvarNoGithub", "Cria ou altera um arquivo de texto, num commit. A pessoa confirma num cartão.",
       {"repositorio": _REPO, "caminho": _TXT, "conteudo": {"type": "string", "description": "O arquivo inteiro, como deve ficar."},
        "mensagem": {"type": "string", "description": "A mensagem do commit."}, "branch": {"type": "string", "description": "Vazio = a principal."}},
       ["repositorio", "caminho", "conteudo", "mensagem"]),
    _f("criarBranch", "Cria uma branch. A pessoa confirma num cartão.",
       {"repositorio": _REPO, "nome": _TXT, "de": {"type": "string", "description": "Vazio = a principal."}}, ["repositorio", "nome"]),
    _f("abrirPR", "Abre um pull request. A pessoa confirma num cartão.",
       {"repositorio": _REPO, "titulo": _TXT, "de": {"type": "string", "description": "A branch com as mudanças."},
        "para": {"type": "string", "description": "Vazio = a principal."}, "texto": _TXT}, ["repositorio", "titulo", "de"]),
    _f("fazerMerge", "Faz o merge de um PR. A pessoa confirma num cartão.", {"repositorio": _REPO, "numero": _NUMERO}, ["repositorio", "numero"]),
]
