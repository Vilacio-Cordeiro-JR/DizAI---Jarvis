# CLAUDE NA ILHA — conversa com o Claude Code instalado neste PC e lê os limites de uso do plano.
#
# Usa o programa oficial `claude` com a conta em que a pessoa entrou por ele. Este arquivo não lê, não
# guarda e não repassa senha nem token. As permissões continuam valendo: cada pedido aparece na ilha
# (ilha/gancho_claude.py) e, sem resposta, é negado.

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

PASTA = Path(__file__).resolve().parents[2]
if str(PASTA / "ilha") not in sys.path:
    sys.path.insert(0, str(PASTA / "ilha"))
import instalar_claude  # noqa: E402
from model.segredos import limpar  # noqa: E402
from model.tarefas import Cancelada  # noqa: E402

SEM_CONSULTA = "Não consegui consultar o Claude"
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
JANELA_NOVA = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
MANTER = {"CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_GIT_BASH_PATH"}
JEITO = ("Você está conversando pela ilha, uma janela pequena no topo do monitor. Responda em português, "
         "direto e curto, em texto simples, sem tabelas. Mensagens que começam com \"(voz)\" foram faladas, e a sua "
         "resposta será lida em voz alta: responda em uma a três frases, sem listas, código nem links.")
# Numa tarefa de código (skill codar), tudo o que pode mudar um arquivo pergunta na ilha, mesmo o que a pessoa já tinha liberado
# para sempre no Claude Code: uma regra "ask" vale mais do que qualquer "allow", de qualquer arquivo de configuração.
SEMPRE_PERGUNTAR = ["Edit", "Write", "NotebookEdit", "Bash", "PowerShell", "mcp__*"]

DO_JARVIS = ("dados", "config_agente.*", ".env*")         # memórias, conversas, contas, agenda e chaves de API


def negadas(*usa):
    """As regras "deny" de toda sessão que o Jarvis abre: as ferramentas de arquivo do Claude não leem nem escrevem o que é dele, nem os logins
    e a voz em ~/.dizai. "deny" vale mais do que qualquer "allow" e do que um sim na ilha. usa: pastas de que a sessão precisa. Se uma fica em
    dados/ (os guias que a pessoa ativou, o rascunho do Escritório), só ela fica aberta.
    Não cobre um comando que a pessoa aprova: um programa aberto pelo Bash lê o que quiser, e só o "cat" e parecidos passam por estas regras."""
    dados, alvos = PASTA / "dados", [PASTA / a for a in DO_JARVIS]
    abertas = {p.relative_to(dados).parts[0] for p in map(Path, usa) if dados in p.parents}
    if abertas:          # uma regra "deny" não aceita exceção dentro da pasta: em vez dela inteira, os arquivos e cada uma das outras pastas
        outras = {"capturas", "midias", "guias_codigo", "escritorio", *(p.name for p in (dados.iterdir() if dados.is_dir() else ()) if p.is_dir())}
        alvos = [dados / "*.*", *(dados / n for n in sorted(outras - abertas)), *alvos[1:]]
    # no Claude Code, C:/x é //c/x. Um colchete no nome da pasta seria lido como padrão
    regras = [re.sub(r"[\[\]]", "?", "//" + re.sub(r"^([A-Za-z]):", lambda m: m[1].lower(), a.as_posix()).lstrip("/")) for a in alvos] + ["~/.dizai"]
    return [f"{ferramenta}({r})" for r in regras for ferramenta in ("Read", "Edit")]


def encontrar():
    """Caminho do programa claude: o instalado no sistema ou o que vem com o app do Claude."""
    achado = shutil.which("claude")
    if achado:
        return achado
    candidatos = [Path.home() / ".local" / "bin" / "claude.exe"]
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Claude-Data"
    candidatos += sorted(base.glob("*/claude-code/*/*/claude.exe"), key=lambda p: p.stat().st_mtime, reverse=True)
    return next((str(c) for c in candidatos if c.exists()), None)


def _dadosDoApp():
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Claude-Data"


def recentes(n=8, app=None, projetos=None):
    """Conversas de código recentes deste PC, as do app do Claude (aba Code) e as do terminal:
    [{id, titulo, pasta, quando (ms), app}]. Só lê; nada é mudado."""
    app = Path(app) if app else _dadosDoApp()
    projetos = Path(projetos) if projetos else Path.home() / ".claude" / "projects"
    achadas = {}
    for arquivo in app.glob("*/claude-code-sessions/*/*/local_*.json"):     # o app guarda o título e a pasta
        try:
            d = json.loads(arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        id = d.get("cliSessionId") if isinstance(d, dict) else None
        if not id or d.get("isArchived") or not d.get("cwd"):
            continue
        achadas[id] = {"id": id, "titulo": str(d.get("title") or "Conversa sem título"), "pasta": d["cwd"],
                       "quando": int(d.get("lastActivityAt") or 0), "app": True}
    for arquivo in projetos.glob("*/*.jsonl"):                               # as do terminal e da própria ilha
        if arquivo.stem in achadas:
            continue
        titulo = pasta = None
        try:
            with arquivo.open(encoding="utf-8") as f:
                for _, linha in zip(range(40), f):
                    ev = _json(linha)
                    if ev.get("type") == "user" and isinstance((ev.get("message") or {}).get("content"), str):
                        pasta, titulo = ev.get("cwd"), ev["message"]["content"]
                        break
            quando = int(arquivo.stat().st_mtime * 1000)
        except (OSError, ValueError):
            continue
        if pasta and titulo and not titulo.startswith("<"):
            titulo = " ".join(titulo.removeprefix("(voz)").split())
            achadas[arquivo.stem] = {"id": arquivo.stem, "titulo": titulo[:70] + ("…" if len(titulo) > 70 else ""),
                                     "pasta": pasta, "quando": quando, "app": False}
    return sorted(achadas.values(), key=lambda c: -c["quando"])[:n]


def lerLimites(relatorio):
    """usage_report do comando /usage -> [{rotulo, porcento, volta, nivel}]."""
    saida = []
    for l in ((relatorio or {}).get("rate_limits") or {}).get("limits") or []:
        escopo = l.get("scope") or {}
        dono = (escopo.get("model") or escopo.get("surface") or {}).get("display_name")
        rotulo = {"session": "5 horas", "weekly": "Semana"}.get(l.get("group")) or str(l.get("kind") or "Limite")
        saida.append({"rotulo": f"{rotulo} · {dono}" if dono else rotulo, "porcento": float(l.get("percent") or 0),
                      "volta": l.get("resets_at") or "", "nivel": l.get("severity") or "normal"})
    return saida


def _json(linha):
    try:
        ev = json.loads(linha)
        return ev if isinstance(ev, dict) else {}
    except ValueError:
        return {}


class ClaudeLocal:
    """avisar(acao, dados): manda para a ilha.  aoResponder(texto): o Claude terminou uma resposta."""
    VALIDADE = 60          # segundos até consultar os limites de novo

    def __init__(self, avisar, pasta, arquivoPonte, aoResponder=lambda t: None, comando=None):
        self.avisar, self.pasta, self.arquivoPonte = avisar, pasta, Path(arquivoPonte)
        self.aoResponder = aoResponder
        self.jeito = lambda: ""        # a personalidade do relógio, só na conversa da ilha (personalidades.noClaude)
        self._jeito = ""               # a que o processo aberto recebeu
        self._comando = comando        # lista; nos testes é um Claude falso
        self.logado = None             # None = ainda não conferi
        self.ocupado = False
        self.limites = []
        self.limitesEm = 0.0
        self.erro = ""
        self._processo = None
        self._sessao = None
        self._pastaConversa = None     # pasta de uma conversa retomada (continuar), se não for a do agente
        self._copiar = False           # a próxima abertura copia a conversa (--fork-session), em vez de escrever nela
        self._codigo = None            # tarefa de código: as pastas de guias que ela também lê. None = conversa comum
        self.conversa = ""             # título da conversa retomada
        self._consultando = False
        self._resposta = None          # texto da última resposta inteira
        self._livre = threading.Event()
        self._andar = lambda t: None
        self._trava = threading.RLock()
        self._vez = threading.Lock()   # um perguntar() por vez: dois juntos fechariam o Claude um do outro

    # ---- estado ----
    def comando(self):
        if self._comando:
            return self._comando
        exe = encontrar()
        return [exe] if exe else None

    def resumo(self):
        return {"instalado": self.comando() is not None, "logado": self.logado, "ocupado": self.ocupado,
                "limites": self.limites, "limitesEm": self.limitesEm, "erro": self.erro, "pasta": str(self.pasta),
                "avisos": instalar_claude.ligado(), "conversa": self.conversa}

    def _mudou(self):
        self.avisar("CLAUDE", self.resumo())

    def _ambiente(self):
        env = {k: v for k, v in os.environ.items()
               if k != "CLAUDECODE" and (not k.startswith("CLAUDE_CODE_") or k in MANTER)}
        return {**env, "ILHA_PONTE": str(self.arquivoPonte), "ILHA_CONVERSA": "1"}

    def _rodar(self, *args):
        return subprocess.run([*self.comando(), *args], cwd=self.pasta, env=self._ambiente(), timeout=60,
                              stdin=subprocess.DEVNULL, capture_output=True, creationflags=SEM_JANELA
                              ).stdout.decode("utf-8", "replace")

    # ---- conta e limites ----
    def atualizar(self, forcar=False):
        """Confere a conta e os limites, em segundo plano. O comando /usage não chama o modelo."""
        with self._trava:
            if self._consultando:
                return
            if not self.comando() or (not forcar and self.logado and time.time() - self.limitesEm < self.VALIDADE):
                return self._mudou()
            self._consultando = True
        threading.Thread(target=self._consultar, daemon=True).start()

    def _consultar(self):
        try:
            self.logado = bool(json.loads(self._rodar("auth", "status")).get("loggedIn"))
            if self.erro.startswith(SEM_CONSULTA):
                self.erro = ""
            if self.logado:
                saida = self._rodar("-p", "/usage", "--output-format", "stream-json", "--verbose",
                                    "--no-session-persistence")
                for ev in map(_json, saida.splitlines()):
                    if ev.get("usage_report"):
                        self.limites, self.limitesEm = lerLimites(ev["usage_report"]), time.time()
        except (OSError, ValueError, subprocess.TimeoutExpired) as erro:
            self.erro = f"{SEM_CONSULTA}: {erro}"
        finally:
            self._consultando = False
            self._mudou()

    def entrar(self):
        """Abre o login oficial numa janela. A pessoa entra no navegador, e a conta fica com o programa claude."""
        if not self.comando():
            return

        def rodar():
            try:
                subprocess.run([*self.comando(), "auth", "login"], env=self._ambiente(), creationflags=JANELA_NOVA)
                self.erro = ""
            except OSError as erro:
                self.erro = f"Não consegui abrir o login: {erro}"
            self.atualizar(forcar=True)
        threading.Thread(target=rodar, daemon=True).start()

    # ---- conversa ----
    def enviar(self, texto):
        """Devolve None ou o motivo de não ter enviado. A fala na ilha mostra o texto como saiu, sem os segredos."""
        texto = limpar(texto)
        if not self.comando():
            return "o Claude Code não está instalado neste PC."
        if self.logado is False:
            return "falta entrar na sua conta, na ilha."
        with self._trava:
            if self.ocupado:
                return "o Claude ainda está respondendo."
            try:
                if (jeito := self.jeito()) != self._jeito and self._codigo is None:
                    velho, self._processo, self._jeito = self._processo, None, jeito      # mudou de personalidade: reabre e retoma a conversa
                    if velho and velho.poll() is None:
                        velho.terminate()
                if self._processo is None or self._processo.poll() is not None:
                    self._abrir()
                linha = {"type": "user", "message": {"role": "user", "content": texto}}
                self.ocupado, self.erro, self._resposta = True, "", None
                self._livre.clear()
                self._fala("usuario", texto)
                self._processo.stdin.write((json.dumps(linha, ensure_ascii=False) + "\n").encode("utf-8"))
                self._processo.stdin.flush()
            except OSError as erro:
                self.ocupado, self.erro = False, f"Não consegui falar com o Claude: {erro}"
                self._mudou()
                return self.erro
        self._mudou()
        return None

    def _argumentos(self):
        # as configurações da pessoa também valem aqui: com os ganchos dela já ligados, os da sessão repetiriam cada pedido
        ganchos = {} if instalar_claude.ligado() else instalar_claude.daSessao()
        config = self.arquivoPonte.with_name("claude_ilha.json" if self._codigo is None else "claude_codigo.json")
        regras = {"deny": negadas(self._pastaConversa or self.pasta, *(self._codigo or ())), **({} if self._codigo is None else {"ask": SEMPRE_PERGUNTAR})}
        dados = {"hooks": ganchos, "permissions": regras}
        config.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
        args = ["-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                "--permission-mode", "default", "--settings", str(config), "--append-system-prompt", JEITO + self._jeito]
        for guias in self._codigo or ():
            args += ["--add-dir", guias]
        if self._sessao:
            args += ["--resume", self._sessao] + (["--fork-session"] if self._copiar else [])
        return args

    _comoAbrir = SEM_JANELA

    def _abrir(self):
        self._processo = subprocess.Popen([*self.comando(), *self._argumentos()], cwd=self._pastaConversa or self.pasta, env=self._ambiente(),
                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                          creationflags=self._comoAbrir)
        threading.Thread(target=self._ler, args=(self._processo,), daemon=True).start()

    def _ler(self, processo):
        for linha in processo.stdout:
            if processo is self._processo:
                self._evento(_json(linha))
        processo.wait()
        processo.stdout.close()
        try:
            processo.stdin.close()
        except OSError:
            pass
        if processo is self._processo:
            self._processo = None
            if self.ocupado:
                self.ocupado, self.erro = False, "O Claude fechou antes de responder."
                self._livre.set()
                self._mudou()

    def _evento(self, ev):
        tipo = ev.get("type")
        if tipo == "assistant" and not ev.get("parent_tool_use_id"):
            if ev.get("error") == "authentication_failed":
                self.logado = False
                return
            for parte in (ev.get("message") or {}).get("content") or []:
                if parte.get("type") == "text" and parte["text"].strip():
                    self._fala("claude", parte["text"].strip())
                elif parte.get("type") == "tool_use":
                    entrada = parte.get("input") or {}
                    alvo = entrada.get("command") or entrada.get("file_path") or entrada.get("pattern") or ""
                    self._fala("ferramenta", f"{parte.get('name')}: {alvo}"[:300])
                    self._andar(f"{parte.get('name')}: {alvo}"[:200])
        elif tipo == "result":
            self.ocupado = False
            if ev.get("is_error"):
                self.erro = "Entre na sua conta para conversar com o Claude." if self.logado is False \
                    else str(ev.get("result") or "O Claude parou com um erro.")[:400]
                self._mudou()
            else:
                self.logado, self._sessao = True, ev.get("session_id") or self._sessao
                self._copiar = False           # a cópia já existe: as próximas mensagens continuam nela
                self._resposta = str(ev.get("result") or "")
                self._mudou()
                self.aoResponder(self._resposta)
                self.atualizar()
            self._livre.set()

    def _fala(self, quem, texto):
        self.avisar("CLAUDE_FALA", {"quem": quem, "texto": texto})

    def perguntar(self, texto, cancelado=lambda: False, aoAndar=lambda t: None, codigo=None):
        """Uma tarefa numa conversa nova. Espera a vez, e devolve a resposta inteira.
        codigo: {"pasta": onde trabalhar, "ler": pastas de guias}, das tarefas da skill codar."""
        while not self._vez.acquire(timeout=0.3):       # a tarefa pausada ainda não percebeu que é para parar
            if cancelado():
                raise Cancelada()
        try:
            self.novaConversa()
            if codigo:
                if not Path(codigo["pasta"]).is_dir():
                    raise OSError(f"a pasta não existe mais: {codigo['pasta']}")
                self._pastaConversa = codigo["pasta"]
                self._codigo = [p for p in codigo.get("ler") or [] if Path(p).is_dir()]
            self._andar = aoAndar
            return self.turno(texto, cancelado)
        finally:
            self._vez.release()

    def turno(self, texto, cancelado=lambda: False):
        """Manda na conversa atual, espera e devolve a resposta inteira."""
        motivo = self.enviar(texto)
        if motivo:
            raise OSError(motivo)
        while not self._livre.wait(0.3):
            if cancelado():
                self.parar()
                raise Cancelada()
        if self._resposta is None:
            raise OSError(self.erro or "o Claude não respondeu")
        return self._resposta

    def ligarAvisos(self, ligar):
        """Liga ou desliga os ganchos para as outras sessões do Claude Code (instalar_claude.py)."""
        try:
            instalar_claude.aplicar(remover_=not ligar)
            if not self.ocupado:           # a sessão aberta tem os ganchos de antes: a próxima mensagem a reabre, na mesma conversa
                self.parar()
            self.erro = ""
        except (OSError, ValueError) as erro:
            self.erro = f"Não mudei as configurações do Claude: {erro}"
        self._mudou()

    def parar(self):
        """Interrompe a resposta. A próxima mensagem continua a mesma conversa."""
        with self._trava:
            processo, self._processo, self.ocupado = self._processo, None, False
        if processo and processo.poll() is None:
            processo.terminate()
        self._mudou()

    def novaConversa(self):
        self.parar()
        self._sessao, self.erro, self._pastaConversa, self._copiar, self.conversa = None, "", None, False, ""
        self._codigo = None
        self._mudou()

    def continuar(self, id, lista=None):
        """Retoma uma conversa de código deste PC (do app do Claude ou do terminal). Ela é copiada na primeira
        mensagem: o que for feito pela ilha não aparece na conversa original."""
        achada = next((c for c in (lista if lista is not None else recentes(50)) if c["id"] == id), None)
        if not achada:
            return "não achei essa conversa."
        if not Path(achada["pasta"]).is_dir():
            return f"a pasta dela não existe mais: {achada['pasta']}"
        self.parar()
        self._sessao, self._pastaConversa, self._copiar, self._codigo = id, achada["pasta"], True, None
        self.conversa, self.erro = achada["titulo"], ""
        self._mudou()
        return None
