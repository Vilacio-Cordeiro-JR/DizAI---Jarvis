# SKILL — cli: rodar comandos de linha de comando liberados (git, dotnet, python, npm...) e ver a saída.
# Ideias do CLI-Anything (github.com/HKUDS/CLI-Anything, Apache 2.0), sem usar o código nem o cli-hub dele:
#   saída em JSON para o agente, ler antes de mudar, só programas de uma lista, argumentos em lista e nunca shell.
# A lista fica em _AgenteIA/dados/cli.json (criada no primeiro uso; edite para liberar ou proibir mais coisas):
#   "programas": { "git": { "leitura": [...], "leituraExata": [...], "proibidos": [...] }, ... }
#     leitura       começos de comando que só leem e rodam sem perguntar (ex.: "status" vale para "status --short")
#     leituraExata  comandos que só leem quando vêm sozinhos (ex.: "branch" lista, "branch nova" cria)
#     (um comando de leitura que aponte para fora da pasta, ou que com o resto da linha mude algo, pergunta: ver soLeitura)
#     proibidos     nunca rodam: todas as palavras da regra aparecem nos argumentos, em qualquer ordem
#   "tempoMaximo": segundos até desistir do comando.  "manterVariaveis": variáveis com TOKEN/KEY/SECRET no nome que
#   o comando pode ver (as outras com esses nomes são tiradas, para o comando não vazar chaves).
# Tudo o mais pede confirmação no PC, mesmo com "Confirmar ações perigosas" desligado. Com um modelo da nuvem na conversa,
# todo comando pede confirmação, até os de leitura.
# Segurança comum (ligar no painel, usuários permitidos, pastas liberadas, registro) em skills/_comum/controle.py.

import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _comum import cidades, controle  # noqa: E402
from model import arquivo  # noqa: E402
import contexto_agente  # noqa: E402

ARQUIVO_CONFIG = cidades.PASTA_DADOS / "cli.json"
MAX_SAIDA = 6000            # caracteres de saída (e de erro) que voltam para o modelo
MAX_ARGUMENTO = 2000
NOME_PROGRAMA = re.compile(r"[a-z0-9][a-z0-9_.\-]*")
SEGREDO = re.compile(r"token|key|secret|senha|password|passwd|credential|cookie", re.I)
# Um .cmd ou .bat (npm, wrangler...) roda pelo cmd.exe, que lê estes caracteres como comandos
CMD_PERIGOSOS = re.compile(r'[&|<>^%!"\r\n]')
# Em qualquer programa: um destes argumentos faz o comando escrever arquivo ou rodar outro programa
NUNCA_LEITURA = ("--output", "--exec", "--upload-pack", "--receive-pack", "--ext-diff", "--open-files-in-pager", "--no-index", "--contents")
# No pip, estas gravam um registro num arquivo ou rodam outro Python. Ele aceita as opções abreviadas
PIP_MUDA = re.compile(r"--(?:log?|log-file|local-log|pyt?h?o?n?)(?:=.*)?")
# Um caminho de fora da pasta: absoluto, com ~ ou com "..". Vale também depois de "=" ou de uma opção curta (-fC:/x)
DE_FORA = re.compile(r"(?:^|=|^-\w)(?:[a-z]:|[\\/~])|(?:^|[\\/=:])\.\.(?:[\\/]|$)", re.I)
# Estes comandos do git leem ou mudam conforme o resto da linha: "branch -v nova" cria. Só leem com as opções daqui
GIT_LISTA = {"branch": re.compile(r"-(?:[alriv]|vv)|--(?:list|all|remotes|verbose|show-current|ignore-case|no-color|(?:sort|format|color|column|abbrev|"
                                  r"merged|no-merged|contains|no-contains|points-at)(?:=.*)?)"),
             "remote": re.compile(r"-v|--verbose")}

PADRAO = {
    "tempoMaximo": 120,
    "manterVariaveis": [],
    "programas": {
        "git": {
            "leitura": ["status", "log", "diff", "show", "rev-parse", "ls-files", "blame", "shortlog", "describe",
                        "branch --list", "branch -a", "branch -r", "branch -v", "branch --show-current",
                        "remote -v", "remote show", "tag --list", "tag -l", "stash list", "config --get",
                        "config --list", "--version"],
            "leituraExata": ["branch", "remote", "tag"],
            # -c e -C mudam a configuração ou a pasta por fora: -c core.sshCommand=... rodaria qualquer programa
            "proibidos": ["-c", "-C", "--git-dir", "--work-tree", "--exec-path", "--config-env", "push --force",
                          "push -f", "push --force-with-lease", "push --mirror", "push --delete", "push -d", "clean",
                          "reset --hard", "branch -D", "filter-branch", "filter-repo", "update-ref", "reflog expire",
                          "gc --prune", "config --global", "config --system", "config --unset", "rm"],
        },
        "dotnet": {
            "leitura": ["--info", "--version", "--list-sdks", "--list-runtimes"],
            "leituraExata": [],
            "proibidos": ["nuget push", "nuget delete", "tool uninstall", "workload uninstall", "workload clean",
                          "dev-certs https --clean", "nuget locals --clear"],
        },
        "python": {
            "leitura": ["--version", "-V", "-m pip list", "-m pip show", "-m pip --version", "-m pip freeze"],
            "leituraExata": [],
            "proibidos": ["-m pip uninstall", "-m pip cache purge"],
        },
        "py": {
            "leitura": ["--version", "-V", "--list", "-0", "-m pip list", "-m pip show", "-m pip --version"],
            "leituraExata": [],
            "proibidos": ["-m pip uninstall", "-m pip cache purge"],
        },
        "node": {"leitura": ["--version", "-v"], "leituraExata": [], "proibidos": []},
        "npm": {
            "leitura": ["--version", "-v", "ls", "list", "outdated", "view", "config list", "audit"],
            "leituraExata": [],
            "proibidos": ["uninstall", "un", "rm", "remove", "r", "publish", "unpublish", "deprecate", "cache clean",
                          "config set", "config delete", "-g", "--global", "token", "login", "logout", "adduser"],
        },
        "winget": {
            "leitura": ["list", "search", "show", "--version", "--info", "source list"],
            "leituraExata": [],
            "proibidos": ["uninstall", "remove", "rm", "source remove", "source reset", "settings"],
        },
        "wrangler": {
            "leitura": ["--version", "-v", "whoami", "deployments list", "versions list", "kv namespace list",
                        "d1 list", "r2 bucket list"],
            "leituraExata": [],
            "proibidos": ["delete", "logout", "login", "secret put", "secret bulk", "rollback"],
        },
        "gh": {
            "leitura": ["--version", "auth status", "repo view", "repo list", "issue list", "issue view",
                        "issue status", "pr list", "pr view", "pr status", "pr diff", "pr checks", "run list",
                        "run view", "release list", "release view", "workflow list"],
            "leituraExata": [],
            "proibidos": ["--show-token", "auth token", "auth logout", "auth refresh", "repo delete", "repo archive",
                          "release delete", "secret", "variable", "ssh-key", "gpg-key", "extension install"],
        },
    },
}

INSTRUCOES = ""
controle.RECURSOS.setdefault("cli", ("ativo", controle.RECURSOS["controle"][1]))


# ---------- configuração ----------
def config():
    """A lista de programas. Sem o arquivo, grava o padrão para a pessoa poder editar."""
    try:
        if not ARQUIVO_CONFIG.exists():
            arquivo.gravar(ARQUIVO_CONFIG, PADRAO, indent=2)
        dados = arquivo.ler(ARQUIVO_CONFIG, PADRAO)
    except OSError:
        dados = PADRAO
    programas = {}
    for nome, regras in (dados.get("programas") or {}).items():
        nome = str(nome).strip().lower()
        if NOME_PROGRAMA.fullmatch(nome) and isinstance(regras, dict):
            programas[nome] = {k: [_palavras(r) for r in regras.get(k) or [] if _palavras(r)]
                               for k in ("leitura", "leituraExata", "proibidos")}
    try:
        tempo = max(5, min(int(dados.get("tempoMaximo", 120)), 1800))
    except (TypeError, ValueError):
        tempo = 120
    manter = {str(v).strip().upper() for v in dados.get("manterVariaveis") or [] if str(v).strip()}
    return {"programas": programas, "tempoMaximo": tempo, "manterVariaveis": manter}


def _palavras(regra):
    return [p.lower() for p in str(regra).split()]


# ---------- regras ----------
def _tem(argumentos, palavra):
    return any(a == palavra or a.startswith(palavra + "=") for a in argumentos)


def proibido(argumentos, regras):
    """A regra que proíbe o comando, ou None. Todas as palavras da regra aparecem, em qualquer ordem."""
    baixos = [a.lower() for a in argumentos]
    for regra in regras["proibidos"]:
        if all(_tem(baixos, p) for p in regra):
            return " ".join(regra)
    return _disfarcado(baixos, regras)


def _disfarcado(baixos, regras):
    """Outros jeitos de escrever o que é proibido: opções juntas (-uf), abreviadas (--forc), o + e o : do git push."""
    juntas = "".join(a[1:] for a in baixos if re.fullmatch(r"-[a-z]{2,4}", a))
    if baixos[:1] == ["push"]:
        longas = [a.partition("=")[0] for a in baixos if a.startswith("--") and len(a) > 4]
        if set("fd") & set(juntas) or any(p.startswith(a) for a in longas for p in ("--force", "--force-with-lease", "--delete", "--mirror")) \
                or any(a[0] in "+:" and len(a) > 1 for a in baixos[1:] if a):
            return "push --force ou --delete"
    if baixos[:2] == ["auth", "status"] and any(re.fullmatch(r"-[a-z]*t[a-z]*", a) for a in baixos):
        return "auth status --show-token"
    if ["-g"] in regras["proibidos"] and ("g" in juntas or "global" in baixos or "--location=global" in baixos):
        return "-g"
    return None


def soLeitura(argumentos, regras):
    baixos = [a.lower() for a in argumentos]
    if any(a.startswith(NUNCA_LEITURA) or DE_FORA.search(a) for a in baixos):
        return False
    if baixos[:2] == ["-m", "pip"] and any(PIP_MUDA.fullmatch(a) for a in baixos):
        return False
    if baixos[:1] == ["audit"] and "fix" in baixos:           # npm audit só lê; npm audit fix muda o projeto
        return False
    lista = GIT_LISTA.get(baixos[0]) if len(baixos) > 1 else None
    if lista and baixos[:2] != ["remote", "show"]:
        resto = [a for a in baixos[1:] if not lista.fullmatch(a)]
        if any(a.startswith("-") for a in resto) or resto and not {"--list", "-l", "--contains", "--merged", "--no-merged", "--no-contains"} & set(baixos):
            return False
    if any(baixos == r for r in regras["leituraExata"]):
        return True
    return any(baixos[:len(r)] == r for r in regras["leitura"])


def _validar(programa, argumentos):
    """Devolve (nome, argumentos) limpos, ou levanta controle.Bloqueado."""
    nome = str(programa or "").strip().lower().removesuffix(".exe")
    if not NOME_PROGRAMA.fullmatch(nome):
        raise controle.Bloqueado("o programa deve ser só o nome, como git ou dotnet, sem caminho nem argumentos")
    if isinstance(argumentos, str):
        raise controle.Bloqueado("os argumentos devem vir numa lista, um por item, como [\"status\", \"--short\"]")
    argumentos = [str(a) for a in (argumentos or [])]
    if len(argumentos) > 60:
        raise controle.Bloqueado("argumentos demais")
    for a in argumentos:
        if len(a) > MAX_ARGUMENTO or any(c in a for c in "\x00\r\n"):
            raise controle.Bloqueado("um argumento é longo demais ou tem quebra de linha")
        if SEGREDO.search(a) and re.search(r"[=:]\s*\S{12,}", a):
            raise controle.Bloqueado("um argumento parece ter uma chave ou senha, e elas não passam por aqui")
    return nome, argumentos


def _executavel(nome, pasta):
    """O caminho do programa pelo PATH. Um programa de mesmo nome dentro da pasta do comando não vale."""
    caminho = shutil.which(nome)
    if not caminho:
        raise controle.Bloqueado(f"'{nome}' não está instalado ou não está no PATH deste PC")
    try:
        caminho = Path(caminho).resolve()
    except (OSError, RuntimeError):
        caminho = Path(caminho).absolute()
    if caminho == pasta or pasta in caminho.parents:
        raise controle.Bloqueado(f"o '{nome}' encontrado está dentro da própria pasta do comando, e esse não vale")
    return caminho


def _pasta(pasta):
    if not str(pasta or "").strip():
        liberadas = controle.config()["pastasPermitidas"]
        if not liberadas:
            raise controle.Bloqueado("nenhuma pasta está liberada. Quem estiver no PC pode liberar uma no painel "
                                     "do agente (Pastas liberadas).")
        pasta = liberadas[0]
    alvo = controle.caminhoLiberado(pasta)
    if not alvo.is_dir():
        raise controle.Bloqueado(f"'{alvo}' não é uma pasta")
    return alvo


def _ambiente(manter):
    env = {k: v for k, v in os.environ.items() if not SEGREDO.search(k) or k.upper() in manter}
    # sem perguntas nem paginador: o comando não pode ficar esperando alguém digitar
    env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_PAGER": "cat", "PAGER": "cat", "GCM_INTERACTIVE": "never",
                "NO_COLOR": "1", "PYTHONIOENCODING": "utf-8", "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
                "DOTNET_NOLOGO": "1", "WRANGLER_SEND_METRICS": "false", "GH_PROMPT_DISABLED": "1"})
    return env


def _cortar(texto):
    texto = texto.strip()
    if len(texto) <= MAX_SAIDA:
        return texto, False
    metade = MAX_SAIDA // 2
    return f"{texto[:metade]}\n[... {len(texto) - MAX_SAIDA} caracteres cortados ...]\n{texto[-metade:]}", True


def _decodificar(dados):
    try:
        return dados.decode("utf-8")
    except UnicodeDecodeError:
        return dados.decode("cp850" if sys.platform == "win32" else "latin-1", errors="replace")


def _linha(nome, argumentos):
    return subprocess.list2cmdline([nome, *argumentos])


def _executar(comando, tempo, **opcoes):
    """subprocess.run que, no fim do tempo, para também os filhos: npm e wrangler rodam por um .cmd, e o node ficaria vivo
    segurando a saída, com o agente preso à espera dele."""
    janela = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {"start_new_session": True}
    p = subprocess.Popen(comando, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **opcoes, **janela)
    try:
        saida, erro = p.communicate(timeout=tempo)
    except subprocess.TimeoutExpired:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, **janela)
        else:
            os.killpg(p.pid, signal.SIGKILL)
        p.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):        # recolhe a saída, sem esperar para sempre
            p.communicate(timeout=5)
        raise
    return subprocess.CompletedProcess(comando, p.returncode, saida, erro)


def _rodar(caminho, argumentos, pasta, tempo, manter, leitura=False):
    env = _ambiente(manter)
    if leitura:                         # python -m pip rodaria antes um pip.py que estivesse na pasta
        env["PYTHONSAFEPATH"] = "1"
    try:
        r = _executar([str(caminho), *argumentos], tempo, cwd=str(pasta), env=env, shell=False)
    except subprocess.TimeoutExpired:
        return {"ok": False, "codigo": None, "saida": "", "erro": f"o comando passou de {tempo} s e foi parado"}
    except OSError as erro:
        return {"ok": False, "codigo": None, "saida": "", "erro": f"não consegui iniciar: {erro}"}
    saida, cortouSaida = _cortar(_decodificar(r.stdout))
    erro, cortouErro = _cortar(_decodificar(r.stderr))
    resposta = {"ok": r.returncode == 0, "codigo": r.returncode, "saida": saida, "erro": erro}
    if cortouSaida or cortouErro:
        resposta["cortado"] = True
    return resposta


# ---------- ferramentas ----------
def rodarComando(programa, argumentos=None, pasta=""):
    try:
        c = config()
        nome, argumentos = _validar(programa, argumentos)
        regras = c["programas"].get(nome)
        if regras is None:
            raise controle.Bloqueado(f"'{nome}' não está na lista de programas liberados "
                                     f"({', '.join(sorted(c['programas'])) or 'nenhum'}). A pessoa pode liberar em "
                                     "_AgenteIA/dados/cli.json")
        regra = proibido(argumentos, regras)
        if regra:
            raise controle.Bloqueado(f"'{nome} {regra}' é proibido nesta skill. Se for preciso, a pessoa faz no "
                                     "terminal dela")
        alvo = _pasta(pasta)
        caminho = _executavel(nome, alvo)
        if caminho.suffix.lower() in (".cmd", ".bat") and any(CMD_PERIGOSOS.search(a) for a in argumentos):
            raise controle.Bloqueado(f"'{nome}' roda pelo cmd.exe, e os argumentos não podem ter & | < > ^ % ! nem aspas")
    except controle.Bloqueado as erro:
        return f"Não fiz: {erro}"

    linha = _linha(nome, argumentos)
    leitura = soLeitura(argumentos, regras)
    if not leitura:
        motivo = "roda um comando que pode mudar arquivos, instalar coisas ou usar a rede"
    elif contexto_agente.nuvem.get():
        # com um modelo da nuvem, até a leitura pede permissão: o que o comando mostrar vai para fora do PC
        motivo = "a conversa está num modelo da nuvem, e a saída do comando vai para ele"
    else:
        motivo = None

    def acao(_):
        resposta = {"comando": linha, "pasta": str(alvo), **_rodar(caminho, argumentos, alvo, c["tempoMaximo"],
                                                                   c["manterVariaveis"], leitura)}
        controle.registrar(f"cli: código {resposta['codigo']}: {linha}")
        return json.dumps(resposta, ensure_ascii=False)
    return controle.executar(f"rodar comando: {linha} (em {alvo})", acao, motivo, recurso="cli", precisaGui=False,
                             sempreConfirmar=True, detalhe=f"Rodar no terminal, na pasta {alvo}:\n\n{linha}")


def verComandosCli():
    def acao(_):
        c = config()
        programas = {}
        for nome, regras in sorted(c["programas"].items()):
            achado = shutil.which(nome)
            programas[nome] = {"instalado": bool(achado),
                               "semPerguntar": [" ".join(r) for r in regras["leitura"] + regras["leituraExata"]],
                               "proibidos": [" ".join(r) for r in regras["proibidos"]]}
        pastas = controle.config()["pastasPermitidas"]
        return json.dumps({"programas": programas, "pastasLiberadas": pastas, "tempoMaximo": c["tempoMaximo"],
                           "outrosComandos": "pedem confirmação no PC"}, ensure_ascii=False)
    return controle.executar("ver os comandos de terminal liberados", acao, recurso="cli", precisaGui=False)


# palavras que ligam esta skill (ver skills.py)
QUANDO = (r"\bgit\b|dotnet|python|\bpy\b|\bpip\b|\bnode\b|\bnpm\b|winget|wrangler|\bgh\b|comando|terminal|\bcli\b|"
          r"linha de comando|prompt|powershell|compil|\bbuild|\bnuget|\bpytest|\bversao d[oa]s?\b")

FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "rodarComando",
        "description": "Roda um programa de linha de comando liberado (git, dotnet, python, npm, winget, wrangler, gh...) "
                       "numa pasta liberada, sem shell, e devolve JSON com ok, codigo, saida e erro. Comandos que só "
                       "leem rodam direto; os outros pedem confirmação no PC.",
        "parameters": {"type": "object", "properties": {
            "programa": {"type": "string", "description": "Só o nome do programa, ex.: git"},
            "argumentos": {"type": "array", "items": {"type": "string"},
                           "description": "Um argumento por item, ex.: [\"log\", \"--oneline\", \"-5\"]"},
            "pasta": {"type": "string", "description": "Pasta onde rodar (liberada no painel). Vazio = a primeira liberada"},
        }, "required": ["programa", "argumentos"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "verComandosCli",
        "description": "Lista os programas de terminal liberados, se estão instalados, o que roda sem perguntar, o que "
                       "é proibido e as pastas liberadas.",
        "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}}},
]
