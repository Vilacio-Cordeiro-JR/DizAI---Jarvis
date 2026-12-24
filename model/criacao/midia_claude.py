# A SESSÃO DE MÍDIA — o Claude Code aberto só para uma criação, com o mínimo de contexto, e a conta dos tokens enquanto ele trabalha.
#
# O que vai no pedido: um sistema de poucas linhas, as ferramentas Write e Edit e o guia do tipo (skills/midia/plugin). Não vão: as
# instruções padrão do Claude Code, as configurações, a memória, as skills, os plugins, os ganchos e os MCPs da pessoa. Ele não tem como
# rodar nada, e só escreve na pasta de trabalho da criação: o programa claude recusa o resto, e _conferir para a sessão se ele tentar.
# A mensagem vai pela entrada, e não na linha de comando: o que a pessoa disse nunca passa pelo cmd do Windows.

import json
import os
import subprocess
import threading
import uuid
from pathlib import Path

from model.ia import claude_local
from model.pc import fps
from model.ia.claude_local import MANTER, SEM_JANELA
from model.criacao.midia import PLUGIN

SISTEMA = ("Você cria mídia para o Jarvis escrevendo um arquivo de texto na pasta atual. Siga o guia. Não explique, não pergunte e não mostre o "
           "conteúdo na resposta: ela é só o nome do arquivo e uma linha de resumo em português. Gaste pouco: pense pouco e escreva o arquivo de uma vez.")
OBRIGATORIAS = ("--tools", "--system-prompt", "--strict-mcp-config", "--setting-sources", "--plugin-dir", "--include-partial-messages")
TEMPO = 15 * 60                # segundos de uma sessão. No supervisor não há limite de tokens, e este é o único
_ajudas = {}                   # {comando: a ajuda dele}: uma vez por abertura do Jarvis


class Contador:
    """Tokens novos = entrada + criação de cache + saída. A leitura de cache fica à parte: custa quase nada da cota.
    O mesmo id de mensagem vem em vários eventos (um por bloco): conta uma vez, com os maiores números dele. Enquanto uma resposta está
    sendo escrita a saída é estimada pelo tamanho do texto, e o número certo entra no fim dela."""

    def __init__(self):
        self.mensagens, self._atual, self.total = {}, None, None

    def evento(self, ev):
        if ev.get("type") == "result":
            u = ev.get("usage") or {}
            if any(u.get(k) for k in ("input_tokens", "cache_creation_input_tokens", "output_tokens")):
                self.total = self._usar({}, u)             # a soma de verdade desta sessão
            return
        if ev.get("type") == "assistant":
            m = ev.get("message") or {}
            uso = self._de(m.get("id"))
            self._usar(uso, m.get("usage") or {})
            if not uso.get("parcial"):                     # sem os eventos parciais, o tamanho do texto é o que há
                uso["letras"] = uso.get("letras", 0) + len(json.dumps(m.get("content"), ensure_ascii=False))
        elif ev.get("type") == "stream_event":
            e = ev.get("event") or {}
            if e.get("type") == "message_start":
                m = e.get("message") or {}
                self._atual = m.get("id")
                self._usar(self._de(self._atual), m.get("usage") or {})
                self._de(self._atual)["parcial"] = True
            elif e.get("type") == "content_block_delta":
                d = e.get("delta") or {}
                uso = self._de(self._atual)
                uso["letras"] = uso.get("letras", 0) + sum(len(str(d.get(k) or "")) for k in ("partial_json", "text", "thinking"))
            elif e.get("type") == "message_delta":
                uso = self._de(self._atual)
                self._usar(uso, e.get("usage") or {})
                uso["certa"] = True

    def _de(self, id):
        return self.mensagens.setdefault(id or "?", {})

    @staticmethod
    def _usar(uso, u):
        for k, nome in (("input_tokens", "entrada"), ("cache_creation_input_tokens", "criada"), ("cache_read_input_tokens", "lida"), ("output_tokens", "saida")):
            uso[nome] = max(uso.get(nome, 0), int(u.get(k) or 0))
        return uso

    def _somar(self, *nomes):
        return sum(m.get(n, 0) for m in self.mensagens.values() for n in nomes)

    @property
    def novos(self):
        if self.total:
            return sum(self.total[k] for k in ("entrada", "criada", "saida"))
        escrevendo = sum(max(m.get("letras", 0) // 3 - m.get("saida", 0), 0) for m in self.mensagens.values() if not m.get("certa"))
        return self._somar("entrada", "criada", "saida") + escrevendo

    @property
    def lidos(self):
        return self.total["lida"] if self.total else self._somar("lida")

    @property
    def exato(self):
        return bool(self.total) or all(m.get("certa") for m in self.mensagens.values())


def _ajuda(comando):
    chave = tuple(comando)
    if chave not in _ajudas:
        r = subprocess.run([*comando, "--help"], capture_output=True, timeout=60, stdin=subprocess.DEVNULL, creationflags=SEM_JANELA, env=_ambiente())
        _ajudas[chave] = r.stdout.decode("utf-8", "replace")
    return _ajudas[chave]


def _ambiente():
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE" and (not k.startswith("CLAUDE_CODE_") or k in MANTER)}
    return {**env, "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}


class Sessao:
    """Uma rodada: abre, manda uma mensagem, lê até o fim e fecha. rodar() espera; parar() pode vir de outra thread."""

    def __init__(self, comando, trabalho, modelo="", esforco="", plugins=()):
        self.comando, self.trabalho = list(comando), Path(trabalho).resolve()
        self.modelo, self.esforco = modelo, esforco
        self.plugins = [str(Path(p).expanduser().resolve()) for p in plugins if p and Path(p).expanduser().is_dir()]
        self.contador, self._processo, self._job = Contador(), None, None
        self._motivo, self._trava = "", threading.Lock()

    def argumentos(self, sessao, retomar):
        ajuda = _ajuda(self.comando)
        if faltam := [o for o in OBRIGATORIAS if o not in ajuda]:
            _ajudas.pop(tuple(self.comando), None)             # atualizado, ele serve sem reabrir o Jarvis
            raise OSError(f"o Claude Code deste PC é antigo e não tem {', '.join(faltam)}. Atualize com: claude update")
        config = self.trabalho.parent / "trabalho_claude.json"          # fora da pasta em que ele escreve
        # um plugin de fora pode ter guias em arquivos: aí ele também lê, mas continua só escrevendo aqui
        config.write_text(json.dumps({"permissions": {"allow": ["Edit(./**)", *(["Read"] if self.plugins else [])],
                                                          "deny": claude_local.negadas(self.trabalho, *self.plugins)}}), encoding="utf-8")
        args = ["-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages", "--system-prompt", SISTEMA, "--setting-sources", "",
                "--strict-mcp-config", "--tools", "Write,Edit" + (",Read,Skill" if self.plugins else ""), "--permission-mode", "dontAsk",
                "--settings", str(config), "--plugin-dir", str(PLUGIN)]
        for p in self.plugins:
            args += ["--plugin-dir", p, "--add-dir", p]
        if "--restricted" in ajuda:
            args.append("--restricted")
        if self.modelo:
            args += ["--model", self.modelo]
        if self.esforco and "--effort" in ajuda:
            args += ["--effort", self.esforco]
        return args + (["--resume", sessao] if retomar else ["--session-id", sessao])

    def rodar(self, texto, sessao, retomar=False, aoGastar=lambda contador: None, passou=lambda novos: False):
        """{"motivo", "texto"}. motivo: "fim", "limite" (passou() disse que sim), "parado", "tempo", "fora" (tentou escrever fora da
        pasta), "conta" (falta entrar), "semSessao" (não há o que retomar) ou "erro"."""
        args = self.argumentos(sessao, retomar)
        with self._trava:
            if self._motivo:
                return {"motivo": self._motivo, "texto": ""}
            self._processo = p = subprocess.Popen([*self.comando, *args], cwd=self.trabalho, env=_ambiente(), stdin=subprocess.PIPE,
                                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=SEM_JANELA)
            try:
                self._job = fps._amarrar(p)               # no Windows, ele morre junto com o Jarvis
            except Exception:
                self._job = None
        relogio = threading.Timer(TEMPO, self.parar, ("tempo",))
        relogio.daemon = True
        relogio.start()
        fim, solto = None, []
        try:
            try:
                p.stdin.write(texto.encode("utf-8"))
                p.stdin.close()
            except OSError:
                pass                                       # fechou antes de ler: o motivo está na saída dele
            for linha in p.stdout:
                ev = claude_local._json(linha)
                if not ev:
                    solto.append(linha.decode("utf-8", "replace").strip())
                    continue
                self.contador.evento(ev)
                aoGastar(self.contador)
                if ev.get("type") == "assistant":
                    if ev.get("error") == "authentication_failed":
                        self.parar("conta")
                    self._conferir(ev)
                if ev.get("type") == "result":
                    fim = ev
                elif passou(self.contador.novos):
                    self.parar("limite")
        finally:
            relogio.cancel()
            self._matar()
            p.stdout.close()
        if self._motivo and not (fim and self._motivo == "limite"):
            return {"motivo": self._motivo, "texto": ""}
        if fim and not fim.get("is_error"):
            return {"motivo": "fim", "texto": str(fim.get("result") or "").strip()}
        dito = " ".join([*solto, str((fim or {}).get("result") or "")]).strip()
        if "No conversation found" in dito:
            return {"motivo": "semSessao", "texto": ""}
        if "Not logged in" in dito or "/login" in dito:
            return {"motivo": "conta", "texto": ""}
        return {"motivo": "erro", "texto": dito[:300] or "o Claude fechou antes de responder"}

    def _conferir(self, ev):
        """Nosso lado da regra da pasta: um Write ou Edit para fora encerra a sessão, mesmo com o programa claude já recusando."""
        for parte in (ev.get("message") or {}).get("content") or []:
            if parte.get("type") == "tool_use" and parte.get("name") in ("Write", "Edit", "NotebookEdit"):
                alvo = str((parte.get("input") or {}).get("file_path") or "")
                if self.trabalho not in (self.trabalho / alvo).resolve().parents:
                    self.parar("fora")

    def parar(self, motivo="parado"):
        with self._trava:
            self._motivo = self._motivo or motivo
        self._matar()

    def _matar(self):
        with self._trava:
            p, job, self._job = self._processo, self._job, None
        if p and p.poll() is None:
            if SEM_JANELA:                                 # o claude do npm é um .cmd: o node dele só sai pela árvore
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=SEM_JANELA)
            else:
                p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        if job:
            import ctypes
            ctypes.WinDLL("kernel32").CloseHandle(ctypes.c_void_p(job))


def novaSessao():
    return str(uuid.uuid4())
