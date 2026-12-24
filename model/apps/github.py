"""GITHUB — as notificações e os repositórios da pessoa. Quem usa: o app GitHub (controller/caixa_github.py) e a skill github.

São dois tokens, porque o GitHub não aceita um só para tudo: o de repositórios (fine-grained, a pessoa escolhe quais) e o de
notificações (clássico, só com o escopo notifications). Ficam em dados/github.json, fechados pelo Windows (cofre.py), junto do que o
Jarvis pode fazer em cada repositório. Tudo começa fechado.

Tudo o que lê ou muda um repositório passa por _repo, que confere a permissão na hora. O cartão é a skill que mostra."""
import base64
import http.client
import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from model import arquivo
from model.email import cofre
from model.email.correio_base import Falhou, SemResposta, _SemDesvio, limpo

DADOS = Path(__file__).resolve().parents[2] / "dados"
API = "https://api.github.com"
TEMPO_LIMITE = 15
MAXIMO = 8 * 1024 * 1024                       # bytes de uma resposta
ARQUIVO_MAXIMO = 200_000                       # bytes de um arquivo que o Jarvis lê ou salva
PAGINAS = 10                                   # de 100 repositórios
TOKENS = {"repos": re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), "notificacoes": re.compile(r"ghp_[A-Za-z0-9]{20,}")}
NIVEIS = ("fechado", "ver", "mexer")
VAZIO = {"tokens": {}, "acessos": {}, "notificacoes": False, "nuvem": False}
NOME = re.compile(r"[A-Za-z0-9_-]{1,40}/(?!\.{1,2}$)[A-Za-z0-9._-]{1,100}")
TIPOS = {"Issue": "Issue", "PullRequest": "Pull request", "Commit": "Commit", "Release": "Versão", "Discussion": "Discussão",
         "CheckSuite": "Actions", "RepositoryVulnerabilityAlert": "Alerta de segurança", "RepositoryInvitation": "Convite"}
MOTIVOS = {"assign": "atribuído a você", "author": "você criou", "comment": "você comentou", "ci_activity": "Actions terminou",
           "invitation": "convite", "manual": "você segue", "mention": "citou você", "review_requested": "pediu a sua revisão",
           "security_alert": "alerta de segurança", "state_change": "mudou de estado", "subscribed": "você acompanha",
           "team_mention": "citou a sua equipe", "approval_requested": "pediu a sua aprovação"}
ERROS = {401: "o GitHub não aceitou o token: ele venceu ou foi revogado. Troque o token nos Ajustes do app GitHub",
         403: "o token não tem permissão para isso",
         404: "não achei isso no GitHub, ou o token não alcança esse repositório",
         405: "o GitHub não deixou: pode haver conflito, faltar uma revisão ou o repositório não aceitar esse tipo de merge",
         409: "algo mudou no GitHub depois que eu li, ou o repositório está vazio",
         410: "isso está desligado ou foi apagado neste repositório",
         422: "o GitHub recusou: já existe, ou algum dos dados não serve"}
INCERTO = "o GitHub não respondeu, então não dá para saber se isso foi feito. Confira no GitHub antes de tentar de novo"

_abrir = urllib.request.build_opener(_SemDesvio).open


def _pedir(token, metodo, caminho, corpo=None, **parametros):
    """Devolve (dados, cabeçalhos). Só fala com a API do GitHub, e não segue desvios: o token não vai para outro lugar."""
    url = API + caminho + ("?" + urllib.parse.urlencode(parametros) if parametros else "")
    pedido = urllib.request.Request(url, method=metodo, data=None if corpo is None else json.dumps(corpo).encode(), headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2026-03-10",
        "User-Agent": "Jarvis", **({} if corpo is None else {"Content-Type": "application/json"})})
    muda = metodo != "GET"
    try:
        with _abrir(pedido, timeout=TEMPO_LIMITE) as r:
            texto, cabecalhos = r.read(MAXIMO + 1), r.headers
        if len(texto) > MAXIMO:
            raise Falhou("a resposta do GitHub é grande demais")
        return (json.loads(texto) if texto else None), cabecalhos
    except urllib.error.HTTPError as erro:
        erro.close()
        if erro.code >= 500:
            falha = SemResposta(INCERTO) if muda else Falhou("o GitHub está com problemas agora. Tente daqui a pouco")
        elif erro.code == 429 or erro.code == 403 and (erro.headers.get("X-RateLimit-Remaining") == "0" or erro.headers.get("Retry-After")):
            falha = Falhou("o GitHub pediu para esperar: muitos pedidos em pouco tempo")
        elif erro.code < 400:
            falha = Falhou("este repositório mudou de nome ou de dono. Atualize a lista no app GitHub e libere de novo")
        else:
            falha = Falhou(ERROS.get(erro.code, f"o GitHub respondeu com o erro {erro.code}"))
        falha.codigo = erro.code
        raise falha from None
    except (OSError, ValueError, http.client.HTTPException):
        raise (SemResposta(INCERTO) if muda else Falhou("não consegui falar com o GitHub (sem internet ou fora do ar)")) from None


def _nome(repo):
    repo = str(repo or "").strip()
    if not NOME.fullmatch(repo):
        raise Falhou("diga o repositório como dono/nome")
    return repo


def caminhoLimpo(caminho):
    """O caminho de um arquivo ou pasta dentro do repositório. Vazio = a raiz."""
    caminho = str(caminho or "").strip().strip("/")
    if caminho and (any(p.strip() in ("", ".", "..") for p in caminho.split("/")) or "\\" in caminho or not caminho.isprintable()):
        raise Falhou("esse caminho não serve. Use algo como pasta/arquivo.txt")
    return caminho


def branchLimpa(branch):
    branch = str(branch or "").strip()
    if not branch or branch[0] in "-/" or branch[-1] in "/." or ".." in branch or "//" in branch or "@{" in branch \
            or not branch.isprintable() or re.search(r"[\s~^:?*\[\\]", branch):
        raise Falhou("esse nome de branch não serve")
    return branch


def _url(texto):
    return urllib.parse.quote(texto, safe="/")


def _pagina(n):
    """A página no site, a partir do endereço que a API dá. Sem um que eu conheça, a do repositório."""
    site = str(n["repository"].get("html_url") or "")
    achado = re.fullmatch(re.escape(API) + r"/repos/([\w.-]+/[\w.-]+)/(issues|pulls|commits)/(\w+)", str(n["subject"].get("url") or ""))
    if achado:
        site = f"https://github.com/{achado[1]}/{({'pulls': 'pull', 'commits': 'commit'}).get(achado[2], achado[2])}/{achado[3]}"
    return site if site.startswith("https://github.com/") else ""


class Github:
    def __init__(self, pasta=DADOS):
        self.arquivo, self._trava = Path(pasta) / "github.json", threading.RLock()

    # ---- o que fica guardado ----
    def _dados(self):
        try:
            return {**VAZIO, **arquivo.ler(self.arquivo, {}, lambda d: isinstance(d.get("tokens", {}), dict) and isinstance(d.get("acessos", {}), dict))}
        except OSError as erro:
            raise Falhou("não consegui abrir os dados do GitHub agora") from erro

    def _mudar(self, **campos):
        with self._trava:
            try:                               # esquecer: a cópia .bak não fica com um token ou uma permissão que a pessoa tirou
                arquivo.gravar(self.arquivo, {**self._dados(), **campos}, indent=2, esquecer=True)
            except OSError as erro:
                raise Falhou("não consegui salvar os dados do GitHub") from erro

    def estado(self):
        """O que a janela mostra. Os tokens não saem daqui."""
        d = self._dados()
        return {"contas": {t: str((d["tokens"].get(t) or {}).get("conta", "")) for t in TOKENS}, "acessos": d["acessos"],
                "notificacoes": d["notificacoes"] is True, "nuvem": d["nuvem"] is True}

    def ligar(self, tipo, token):
        """Confere o token no GitHub antes de guardar."""
        token = str(token or "").strip()
        if not TOKENS[tipo].fullmatch(token):
            raise Falhou("aqui vai o token de repositórios, que começa com github_pat_" if tipo == "repos" else
                         "aqui vai o token clássico, que começa com ghp_")
        quem, cabecalhos = _pedir(token, "GET", "/user")
        if tipo == "notificacoes":
            escopos = {e.strip() for e in (cabecalhos.get("X-OAuth-Scopes") or "").split(",")} - {""}
            if "notifications" not in escopos:
                raise Falhou("esse token não tem o escopo notifications. Crie outro e marque só ele")
            if len(escopos) > 1:
                raise Falhou("esse token pode mais do que ver notificações. Crie outro e marque só notifications")
            _pedir(token, "GET", "/notifications", per_page=1)
        conta = limpo(quem["login"])
        try:
            fechado = cofre.fechar(token)
        except OSError as erro:
            raise Falhou(str(erro)) from erro
        with self._trava:
            d = self._dados()
            trocou = (d["tokens"].get(tipo) or {}).get("conta") != conta
            self._mudar(tokens={**d["tokens"], tipo: {"segredo": fechado, "conta": conta}}, **(self._fechado(tipo) if trocou else {}))
        return conta

    @staticmethod
    def _fechado(tipo):
        return {"acessos": {}} if tipo == "repos" else {"notificacoes": False}

    def remover(self, tipo):
        """Tira o token deste PC, com as permissões dele. No GitHub ele continua valendo até a pessoa apagar lá."""
        with self._trava:
            self._mudar(tokens={t: v for t, v in self._dados()["tokens"].items() if t != tipo}, **self._fechado(tipo))

    def permitir(self, chave, sim):
        if chave in ("notificacoes", "nuvem"):
            self._mudar(**{chave: sim is True})

    def definirAcesso(self, repo, nivel):
        repo = _nome(repo).lower()             # para o GitHub, Dono/Nome e dono/nome são o mesmo
        if nivel not in NIVEIS:
            raise Falhou("esse acesso não existe")
        with self._trava:
            acessos = {r: n for r, n in self._dados()["acessos"].items() if r != repo}
            self._mudar(acessos=acessos if nivel == "fechado" else {**acessos, repo: nivel})

    def _token(self, tipo):
        guardado = self._dados()["tokens"].get(tipo)
        if not guardado:
            raise Falhou(f"o token de {'repositórios' if tipo == 'repos' else 'notificações'} não está ligado. A pessoa liga em Apps > GitHub > Ajustes")
        try:
            return cofre.abrir(guardado["segredo"])
        except (OSError, ValueError) as erro:
            raise Falhou("não consegui abrir o token guardado: remova e ligue de novo nos Ajustes do app GitHub") from erro

    # ---- para a janela ----
    def notificacoes(self, soNovas=False, pagina=1):
        lista, _ = _pedir(self._token("notificacoes"), "GET", "/notifications", all="false" if soNovas else "true", per_page=50, page=int(pagina))
        return {"itens": [{"id": str(n["id"]), "repo": n["repository"]["full_name"], "titulo": limpo(n["subject"]["title"]),
                           "tipo": TIPOS.get(n["subject"]["type"], limpo(n["subject"]["type"])), "motivo": MOTIVOS.get(n["reason"], limpo(n["reason"])),
                           "data": n["updated_at"], "nova": n["unread"] is True, "pagina": _pagina(n)} for n in lista], "mais": len(lista) == 50}

    def lida(self, id):
        _pedir(self._token("notificacoes"), "PATCH", f"/notifications/threads/{int(id)}")

    def repositorios(self):
        token, todos = self._token("repos"), []
        for pagina in range(1, PAGINAS + 1):
            lista, _ = _pedir(token, "GET", "/user/repos", per_page=100, sort="updated", page=pagina)
            todos += [{"nome": r["full_name"], "privado": r["private"] is True, "descricao": limpo(r["description"]), "data": r["updated_at"],
                       "pagina": f"https://github.com/{_nome(r['full_name'])}"} for r in lista]
            if len(lista) < 100:
                break
        return {"lista": todos, "cortado": len(lista) == 100}

    # ---- para o Jarvis: só o que a pessoa liberou ----
    def exigir(self, repo, nivel="ver"):
        repo = _nome(repo)
        tem = self._dados()["acessos"].get(repo.lower())
        if tem not in ("ver", "mexer"):
            raise Falhou(f"a pessoa não liberou {repo} para o Jarvis. Ela libera em Apps > GitHub > Repositórios")
        if nivel == "mexer" and tem != "mexer":
            raise Falhou(f"{repo} está em Só ver. A pessoa muda para Ver e mexer em Apps > GitHub > Repositórios")
        return repo

    def _repo(self, metodo, repo, caminho, corpo=None, **parametros):
        repo = self.exigir(repo, "ver" if metodo == "GET" else "mexer")
        return _pedir(self._token("repos"), metodo, f"/repos/{repo}{caminho}", corpo, **parametros)[0]

    def branchPadrao(self, repo):
        return self._repo("GET", repo, "")["default_branch"]

    def ponta(self, repo, branch):
        """O commit em que a branch está."""
        try:
            return self._repo("GET", repo, f"/git/ref/heads/{_url(branchLimpa(branch))}")["object"]["sha"]
        except Falhou as erro:
            if getattr(erro, "codigo", 0) == 404:
                raise Falhou(f"não achei a branch {branch} nesse repositório") from erro
            raise

    def conteudo(self, repo, caminho, branch=""):
        """{"pasta": [...]} ou {"texto", "sha"}."""
        r = self._repo("GET", repo, f"/contents/{_url(caminhoLimpo(caminho))}", **({"ref": branchLimpa(branch)} if branch else {}))
        if isinstance(r, list):
            return {"pasta": [{"nome": limpo(i["name"]), "pasta": i["type"] == "dir", "bytes": i["size"]} for i in r]}
        if r["type"] != "file":
            raise Falhou("isso é um atalho para outro lugar, e não um arquivo")
        if r["size"] > ARQUIVO_MAXIMO:
            raise Falhou("esse arquivo é grande demais para mim (o limite é 200 KB)")
        try:
            texto = base64.b64decode(r["content"]).decode("utf-8")
        except ValueError as erro:
            raise Falhou("esse arquivo não é de texto") from erro
        if "\0" in texto:
            raise Falhou("esse arquivo não é de texto")
        return {"texto": texto, "sha": r["sha"]}

    def issues(self, repo, prs=False, estado="open"):
        return self._repo("GET", repo, "/pulls" if prs else "/issues", state=estado, per_page=30)

    def issue(self, repo, n):
        """Uma issue ou PR, com os comentários. No PR vem também "pr" e "arquivos"."""
        i = self._repo("GET", repo, f"/issues/{int(n)}")
        i["conversa"] = self._repo("GET", repo, f"/issues/{int(n)}/comments", per_page=100) if i["comments"] else []
        if i.get("pull_request"):
            i["pr"], i["arquivos"] = self.pr(repo, n), self._repo("GET", repo, f"/pulls/{int(n)}/files", per_page=100)
        return i

    def pr(self, repo, n):
        return self._repo("GET", repo, f"/pulls/{int(n)}")

    # cada uma destas muda o repositório: a skill mostra o cartão antes
    def criarIssue(self, repo, titulo, texto):
        return self._repo("POST", repo, "/issues", {"title": titulo, "body": texto})["number"]

    def comentar(self, repo, n, texto):
        self._repo("POST", repo, f"/issues/{int(n)}/comments", {"body": texto})

    def salvar(self, repo, caminho, branch, texto, mensagem, sha=None):
        """sha: o do arquivo que foi mostrado (None = ele não existia). Se mudou no meio, o GitHub recusa."""
        caminho = caminhoLimpo(caminho)
        if f"{caminho.lower()}/".startswith(".github/workflows/"):
            raise Falhou("não mexo nos workflows do repositório")
        try:
            self._repo("PUT", repo, f"/contents/{_url(caminho)}", {"message": mensagem, "content": base64.b64encode(texto.encode()).decode(),
                                                                   "branch": branch, **({"sha": sha} if sha else {})})
        except Falhou as erro:
            if getattr(erro, "codigo", 0) in (409, 422):
                raise Falhou("o arquivo mudou no GitHub depois que eu li, ou a branch é protegida. Nada foi salvo") from erro
            raise

    def criarBranch(self, repo, nome, sha):
        self._repo("POST", repo, "/git/refs", {"ref": f"refs/heads/{branchLimpa(nome)}", "sha": sha})

    def abrirPR(self, repo, titulo, texto, de, para):
        return self._repo("POST", repo, "/pulls", {"title": titulo, "body": texto, "head": de, "base": para})["number"]

    def merge(self, repo, n, sha):
        """sha: o último commit que foi mostrado. Se entrou outro no meio, o GitHub recusa."""
        self._repo("PUT", repo, f"/pulls/{int(n)}/merge", {"sha": sha})


atual = Github()
