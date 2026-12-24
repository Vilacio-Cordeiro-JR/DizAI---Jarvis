# PONTE LOCAL — canal entre o agente e quem está neste mesmo PC (a ilha e os ganchos do Claude Code).
#
# Só escuta em 127.0.0.1, numa porta livre, e exige uma chave. O formato é o do servidor: um envelope
# JSON por linha, {"action": ..., "data": {...}}. A primeira linha tem de ser ENTRAR com a chave.
#
# Quem é quem se decide pela chave, e não pelo que o cliente diz:
#   - a de dados/ponte_local.json (com a porta, sorteada a cada abertura e apagada ao fechar) é a dos ganchos do Claude Code, "gancho":
#     só PEDIR e AVISAR. Quem lê o arquivo não vira janela. Com ela e o segredo daquela tarefa entra também o "escritorio" (o MCP do
#     chefe da equipe, ilha/mcp_escritorio.py): só CHAMAR.
#   - cada janela que o agente abre recebe a dela numa variável de ambiente (ambiente()), que vale uma vez e já diz o papel: "ilha" (recebe
#     tudo e responde aos pedidos: ACOES_DA_ILHA), "painel" (Painel.ACOES, em painel.py), "app" (só o que é do app dela: ACOES_POR_APP) e
#     "relogio" (só recebe, ver relogio.py).
# Isto não segura um programa que rode na mesma conta do Windows e leia a memória dos outros: ali não há parede.

import hmac
import json
import os
import queue
import secrets
import socket
import threading
import time
import uuid
from pathlib import Path

import contexto_agente
from model.arquivo import _insistir

ARQUIVO = Path(__file__).resolve().parents[1] / "dados" / "ponte_local.json"
MAX_LINHA = 2 * 1024 * 1024
SEM_ILHA = "sem_ilha"      # ninguém para responder: quem pediu deve usar outro caminho
EXPIROU = "expirou"
CANCELADO = "cancelado"
CHAVE_DA_JANELA = "JARVIS_CHAVE_DA_JANELA"      # a variável de ambiente. Os nomes em ilha/ilha.py e ilha/overlay_relogio.py são este
ACOES_DA_ILHA = {"RESPONDER", "MENSAGEM", "CARTAO_ABRIR", "CARTAO_PASTA", "MIDIA_APROVAR", "MIDIA_ACEITAR", "MIDIA_CONTINUAR", "MIDIA_ACABAR",
                 "MIDIA_PARAR", "MIDIA_CANCELAR", "MIDIA_FECHAR", "MIDIA_VER", "MIDIA_ABRIR", "MIDIA_PASTA", "AGENTE_CONECTAR", "AGENTE_DESCONECTAR",
                 "ABRIR_HUD", "APP_ENCAIXE", "APP_SOLTAR", "APP_LARGO", "ILHA_ABERTA", "ILHA_APP", "APP_ABRIR", "MONITOR_LIGAR", "RELOGIO_LIGAR",
                 "VOZ_LIGAR", "VOZ_BAIXAR", "VOZ_NOME", "VOZ_FALA", "VOZ_MICROFONE", "VOZ_LER_ESCRITAS", "VOZ_CALAR", "VOZ_ENSINAR",
                 "VOZ_ENSINAR_VOZ", "VOZ_ESQUECER_VOZ", "CONVERSA_MODELO", "CONVERSA_VER", "CONVERSA_NOVA", "CONVERSA_INICIAR", "CONVERSA_ENCERRAR",
                 "CLAUDE_PARAR", "CLAUDE_ENTRAR", "CLAUDE_AVISOS", "CLAUDE_RECENTES", "CLAUDE_CONTINUAR", "TAREFA_MUDAR", "TAREFAS_LIMPAR",
                 "TAREFAS_VER", "SERVIDOR_CONECTAR", "SERVIDOR_DESCONECTAR", "CHAT_ABRIR", "CHAT_ENVIAR", "CHAT_CRIAR"}
DE_TODO_APP = {"APP_PRONTO", "APP_ESCONDEU"}
ACOES_POR_APP = {
    "calendario": {"CALENDARIO_VER", "CALENDARIO_APAGAR", "CALENDARIO_GRAVAR"},
    "email": {"EMAIL_ADICIONAR", "EMAIL_MICROSOFT", "EMAIL_CANCELAR", "EMAIL_REMOVER",
              "EMAIL_PERMITIR", "EMAIL_LISTAR", "EMAIL_LER", "EMAIL_MARCAR", "EMAIL_MOVER", "EMAIL_ANEXO", "EMAIL_REDIGIR",
              "EMAIL_ENVIAR", "EMAIL_DESCARTAR", "EMAIL_PASTAS",
              "EMAIL_LIMPEZA_VER", "EMAIL_LIMPEZA_REGRA", "EMAIL_LIMPEZA_APAGAR", "EMAIL_LIMPEZA_PROTEGER", "EMAIL_LIMPEZA_SIMULAR",
              "EMAIL_LIMPEZA_LIMPAR", "EMAIL_LIMPEZA_DESFAZER", "EMAIL_CATEGORIAS_SUGERIR", "EMAIL_CATEGORIAS_CRIAR", "EMAIL_CATEGORIAS_DESCARTAR",
              "EMAIL_APRENDIDO_ESQUECER", "EMAIL_APRENDIDO_LIGAR", "EMAIL_LIMPEZA_PARAR"},
    "github": {"GITHUB_LIGAR", "GITHUB_REMOVER", "GITHUB_PERMITIR", "GITHUB_ACESSO", "GITHUB_REPOS", "GITHUB_NOTIFICACOES", "GITHUB_LIDA",
               "GITHUB_ABRIR"},
    "escritorio": {"ESCRITORIO_PARAR"},
    "navegador": {"NAVEGADOR_PRONTO", "NAVEGADOR_EDGE"},
    # nenhuma destas escreve ou envia mensagem: isso é com a pessoa, na página
    "whatsapp": {"WHATSAPP_MENSAGEM", "WHATSAPP_JANELA", "WHATSAPP_SILENCIO", "WHATSAPP_AJUSTE", "WHATSAPP_IMPORTANTE", "WHATSAPP_ESCONDEU",
                 "WHATSAPP_APAGAR"}}
ACOES_DOS_APPS = DE_TODO_APP.union(*ACOES_POR_APP.values())
# o que um gancho pode dizer de um pedido ou de um aviso: nada de botões, cartões ou de se passar por outra parte do Jarvis
DO_GANCHO = {"conversa", "pasta", "tipo", "titulo", "texto", "autor", "motivo", "descricao", "perguntas", "agente"}


def _doGancho(dados):
    return {**{k: v for k, v in dados.items() if k in DO_GANCHO}, "origem": "claude"}


class Cliente:
    def __init__(self, sock):
        self.sock = sock
        self.papel, self.app = None, ""          # app: qual, se for a janela de um
        self.aberto = True
        self._saida = queue.Queue()
        self._ordem, self._entrando, self._depois = threading.Lock(), None, []
        threading.Thread(target=self._escrever, daemon=True).start()

    def enviar(self, acao, dados=None):
        dono = acao.partition("_")[0].lower()
        if self.papel == "app" and dono in ACOES_POR_APP and dono != self.app:        # os e-mails não passam pela janela do navegador
            return
        linha = json.dumps({"action": acao, "data": dados or {}}, ensure_ascii=False) + "\n"
        with self._ordem:
            if self._entrando not in (None, threading.get_ident()):
                self._depois.append(linha)
            else:
                self._saida.put(linha)

    def segurar(self):
        """Até soltar(), só esta thread fala com a janela: o que os outros mandam espera o estado de entrada ir primeiro."""
        self._entrando = threading.get_ident()

    def soltar(self):
        with self._ordem:
            self._entrando = None
            for linha in self._depois:
                self._saida.put(linha)
            self._depois = []

    def _escrever(self):
        while True:
            linha = self._saida.get()
            if linha is None:
                return
            try:
                self.sock.sendall(linha.encode("utf-8"))
            except OSError:
                self.fechar()
                return

    def fechar(self):
        self.aberto = False
        self._saida.put(None)
        for funcao in (lambda: self.sock.shutdown(socket.SHUT_RDWR), self.sock.close):
            try:
                funcao()
            except OSError:
                pass


class _Pedido:
    def __init__(self, dados):
        self.dados = dados
        self.pronto = threading.Event()
        self.resposta = None


class PonteLocal:
    """aoEntrar(cliente): uma ilha se ligou.  aoReceber(acao, dados): a ilha pediu algo."""

    def __init__(self, arquivo=ARQUIVO, aoEntrar=None, aoReceber=None, aoMudarIlhas=None):
        self.arquivo = Path(arquivo)
        self.aoEntrar = aoEntrar
        self.aoReceber = aoReceber
        self.aoMudarIlhas = aoMudarIlhas
        self.porta = None
        self.chave, self._chaves = None, {}      # a do arquivo; {(papel, app): a da janela que ainda não entrou}
        self._escuta = None
        self._trava = threading.RLock()
        self._ilhas, self._paineis, self._apps, self._relogios = [], [], [], []
        self.aoEntrarPainel = self.aoReceberPainel = self.aoFecharPainel = None
        self.aoEntrarApp = self.aoReceberApp = None
        self.aoEntrarRelogio = lambda: None
        self.aoAvisar = lambda acao, dados: None        # tudo o que vai para as ilhas passa também por aqui (relogio.py). Não pode esperar
        self.aoChegarAviso = lambda dados: False             # quem conta o aviso à pessoa. False = ninguém: ele aparece como chegou
        self.aoAviso = self.aoPedidoDoGancho = lambda dados: None       # o que os ganchos do Claude trazem (assistente.py)
        self.aoEsperarAgente = lambda agente, esperando: None           # um agente do Escritório parou para pedir permissão, ou voltou
        self.log = lambda texto, nivel="erro": None
        self.escritorio = None         # escritorio.Escritorio: confere o segredo do MCP e atende as chamadas dele
        self._pedidos = {}

    # ---- abrir / fechar ----
    def iniciar(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):   # Windows: ninguém divide a porta com a ponte
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        s.bind(("127.0.0.1", 0))
        s.listen(16)
        self._escuta, self.porta = s, s.getsockname()[1]
        self.chave = secrets.token_urlsafe(32)
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        dados = json.dumps({"porta": self.porta, "chave": self.chave, "pid": os.getpid()})
        try:
            _insistir(lambda: self.arquivo.write_text(dados, encoding="utf-8"))        # o OneDrive pode estar com o arquivo
        except OSError:              # sem o arquivo ninguém acha a porta: quem abre janelas precisa saber que não há canal
            s.close()
            self._escuta = self.porta = None
            raise
        threading.Thread(target=self._aceitar, args=(s,), daemon=True).start()
        return self

    def parar(self):
        if self._escuta is None:
            return
        self._escuta.close()
        self._escuta = None
        try:    # só apaga se o arquivo ainda for desta ponte (pode haver outro agente aberto)
            if json.loads(self.arquivo.read_text(encoding="utf-8")).get("chave") == self.chave:
                self.arquivo.unlink()
        except (OSError, ValueError):
            pass
        with self._trava:
            self._chaves.clear()
            clientes, pedidos = self._ilhas + self._paineis + self._apps + self._relogios, list(self._pedidos)
        for p in pedidos:
            self._concluir(p, SEM_ILHA)
        for c in clientes:
            c.fechar()

    # ---- as chaves das janelas ----
    def ambiente(self, papel, app=""):
        """O ambiente do processo de uma janela, com a chave dela. A chave vale uma vez, e abrir a mesma janela de novo troca a que não foi usada."""
        if papel not in ("ilha", "painel", "relogio", "app") or (papel == "app") != (app in ACOES_POR_APP):
            raise ValueError(f"não há a janela {papel} {app}".strip())
        with self._trava:
            chave = self._chaves[papel, app] = secrets.token_urlsafe(32)
        return {**os.environ, CHAVE_DA_JANELA: chave}

    def _quemE(self, dados):
        """(papel, app) pela chave. (None, "") = não entra."""
        chave = str(dados.get("chave") or "").encode()
        with self._trava:
            dona = next((quem for quem, k in self._chaves.items() if hmac.compare_digest(chave, k.encode())), None)
            if dona:
                del self._chaves[dona]
                return dona
        papel = dados.get("papel")
        if papel in ("gancho", "escritorio") and hmac.compare_digest(chave, self.chave.encode()):
            return papel, ""
        return None, ""

    # ---- estado ----
    def temIlha(self):
        with self._trava:
            return bool(self._ilhas)

    def temPedido(self):
        with self._trava:
            return bool(self._pedidos)

    def avisar(self, acao, dados=None):
        """Manda para todas as ilhas abertas."""
        with self._trava:
            for c in self._ilhas:
                c.enviar(acao, dados)
        self.aoAvisar(acao, dados or {})

    def avisarPainel(self, acao, dados=None):
        with self._trava:
            for c in self._paineis:
                c.enviar(acao, dados)

    def avisarApps(self, acao, dados=None):
        with self._trava:
            for c in self._apps:
                c.enviar(acao, dados)

    def temRelogio(self):
        with self._trava:
            return bool(self._relogios)

    def avisarRelogio(self, acao, dados=None):
        with self._trava:
            for c in self._relogios:
                c.enviar(acao, dados)

    # ---- pedidos ----
    def pedir(self, dados, espera=60, id=None, cancelado=lambda: False, fila=True):
        """Mostra o pedido na ilha e espera. Devolve a resposta da ilha (dict) ou
        SEM_ILHA, EXPIROU ou CANCELADO. Nunca devolve "permitido" por omissão.
        cancelado(): a pessoa parou quem pediu, e o pedido se fecha sem permissão.
        fila: a ilha mostra um por vez, e a espera só conta de quando este aparece. Sem ela (os ganchos das outras sessões do
        Claude, que têm prazo próprio), conta desde já."""
        id = id or uuid.uuid4().hex
        p = _Pedido({**dados, "id": id, "espera": espera, "expiraEm": time.time() + espera})
        with self._trava:
            if not self._ilhas:
                return SEM_ILHA
            self._pedidos[id] = p
            self.avisar("PEDIDO", p.dados)
            naVez = not fila or next(iter(self._pedidos)) == id
        fim = time.monotonic() + espera
        while not p.pronto.wait(max(0, min(0.2, fim - time.monotonic()))):
            if not naVez:
                fim = time.monotonic() + espera
                with self._trava:
                    naVez = next(iter(self._pedidos), None) == id
                    if naVez:
                        p.dados["expiraEm"] = time.time() + espera
                        self.avisar("PEDIDO_VEZ", p.dados)
            if cancelado() or time.monotonic() >= fim:
                self._concluir(id, CANCELADO if cancelado() else EXPIROU)
        return p.resposta

    def cancelar(self, id):
        self._concluir(id, CANCELADO)

    def responder(self, id, resposta):
        """Responde a um pedido por outro caminho que não a ilha (ex.: por voz). False se ele já tinha sido respondido."""
        with self._trava:
            if id not in self._pedidos:
                return False
        self._concluir(id, resposta)
        return True

    def _concluir(self, id, resposta):
        with self._trava:
            p = self._pedidos.pop(id, None)
            if p is None:
                return
            p.resposta = resposta
            self.avisar("PEDIDO_FECHADO", {"id": id})
        p.pronto.set()

    # ---- rede ----
    def _aceitar(self, escuta):
        while True:
            try:
                sock, _ = escuta.accept()
            except OSError:              # no Windows, quem desiste antes de ser atendido também dá erro aqui: a porta continua aberta
                if self._escuta is not escuta:
                    return
                time.sleep(0.05)
                continue
            threading.Thread(target=self._atender, args=(sock,), daemon=True).start()

    def _atender(self, sock):
        c = Cliente(sock)
        pedidosDele, pid = set(), None
        try:
            sock.settimeout(5)                      # 5 s para se identificar
            leitor = sock.makefile("rb")
            entrada = self._ler(leitor)
            dados = (entrada or {}).get("data") or {}
            if not entrada or entrada.get("action") != "ENTRAR":
                return
            papel, app = self._quemE(dados)
            if papel is None or papel == "escritorio" and not (self.escritorio and self.escritorio.entrar(c, dados.get("segredo"))):
                return
            c.papel, c.app = papel, app
            sock.settimeout(None)
            if c.papel not in ("gancho", "escritorio") and isinstance(dados.get("pid"), int):
                pid = dados["pid"]
                contexto_agente.processos.add(pid)
            if c.papel == "ilha":
                self._ilhaEntrou(c)
            elif c.papel == "painel":
                self._entrar(c, self._paineis, self.aoEntrarPainel)
            elif c.papel == "app":
                self._entrar(c, self._apps, self.aoEntrarApp)
            elif c.papel == "relogio":
                with self._trava:
                    self._relogios.append(c)
                self.aoEntrarRelogio()
            elif c.papel == "escritorio":
                c.enviar("OK", {"ferramentas": self.escritorio.ferramentas()})
            else:
                c.enviar("OK", {"ilha": self.temIlha()})
            while True:
                env = self._ler(leitor)
                if env is None:
                    return
                try:
                    self._tratar(c, env.get("action"), env.get("data") or {}, pedidosDele)
                except Exception as erro:          # um erro numa ação não derruba a ligação: sem ela, a janela se fecha
                    self.log(f"Não consegui atender {str(env.get('action'))[:40]}: {type(erro).__name__}: {erro}", "erro")
        except (OSError, ValueError):
            pass
        finally:
            for id in list(pedidosDele):            # o Claude desistiu de esperar: some da ilha
                self.cancelar(id)
            if c.papel == "escritorio":
                self.escritorio.saiu(c)
            self._saiu(c)
            c.fechar()
            contexto_agente.processos.discard(pid)       # o Windows dá o mesmo número a outro programa depois

    @staticmethod
    def _ler(leitor):
        linha = leitor.readline(MAX_LINHA + 1)
        if not linha or len(linha) > MAX_LINHA:
            return None
        env = json.loads(linha.decode("utf-8"))
        if not isinstance(env, dict) or not isinstance(env.get("data") or {}, dict):
            raise ValueError("envelope inválido")
        return env

    def _entrar(self, c, lista, aoEntrar):
        """Põe a janela na lista e manda o estado de agora. aoEntrar corre fora da trava: ele lê as tarefas e a memória, que avisam as
        janelas com a trava delas na mão, e cada um ficaria esperando o outro para sempre."""
        c.segurar()
        with self._trava:
            lista.append(c)
            pedidos = [dict(p.dados) for p in self._pedidos.values()] if lista is self._ilhas else []
        try:
            c.enviar("OK")
            if aoEntrar:
                aoEntrar(c)
        except Exception as erro:
            self.log(f"A janela ({c.papel}) abriu sem parte do estado: {type(erro).__name__}: {erro}", "erro")
        finally:
            for p in pedidos:
                c.enviar("PEDIDO", p)
            c.soltar()

    def _ilhaEntrou(self, c):
        self._entrar(c, self._ilhas, self.aoEntrar)
        if self.aoMudarIlhas:
            self.aoMudarIlhas(True)

    def _saiu(self, c):
        with self._trava:
            if c in self._paineis:
                self._paineis.remove(c)
                if self.aoFecharPainel and not self._paineis and self._escuta:
                    self.aoFecharPainel()
                return
            for lista in (self._apps, self._relogios):
                if c in lista:
                    lista.remove(c)
            if c not in self._ilhas:
                return
            self._ilhas.remove(c)
            orfaos = [] if self._ilhas else list(self._pedidos)
        for id in orfaos:
            self._concluir(id, SEM_ILHA)
        if self.aoMudarIlhas:
            self.aoMudarIlhas(self.temIlha())

    def _tratar(self, c, acao, dados, pedidosDele):
        if c.papel == "gancho":
            if acao == "PEDIR":
                id = uuid.uuid4().hex
                pedidosDele.add(id)

                def esperar():
                    espera, pedido = min(max(float(dados.get("espera") or 60), 1), 600), _doGancho(dados.get("pedido") or {})
                    if self.temIlha():
                        self.aoPedidoDoGancho(pedido)
                    agente = str(pedido.get("agente") or "")
                    if agente:
                        self.aoEsperarAgente(agente, True)
                    r = self.pedir(pedido, espera, id, lambda: not c.aberto, fila=bool(dados.get("fila")))        # quem pediu pode ter saído antes de o pedido aparecer
                    if agente:
                        self.aoEsperarAgente(agente, False)
                    pedidosDele.discard(id)
                    c.enviar("RESPOSTA", r if isinstance(r, dict) else {"decisao": r})
                    if r == EXPIROU:
                        self.aoAviso(pedido)
                threading.Thread(target=esperar, daemon=True).start()
            elif acao == "AVISAR":
                dados = _doGancho(dados)
                if not self.aoChegarAviso(dados):
                    self.avisar("AVISO", dados)
                    self.aoAviso(dados)
            return
        if c.papel == "painel":
            if self.aoReceberPainel:
                self.aoReceberPainel(acao, dados)
            return
        if c.papel == "relogio":
            return
        if c.papel == "escritorio":
            if acao == "CHAMAR":               # "esperar" demora: cada chamada na sua thread
                threading.Thread(target=lambda: c.enviar("RESPOSTA", {"id": dados.get("id"), **self.escritorio.chamarPeloMcp(
                    c, str(dados.get("ferramenta") or ""), dados.get("argumentos"))}), daemon=True).start()
            return
        if c.papel == "app":
            if acao in ACOES_POR_APP[c.app] and self.aoReceberApp:
                self.aoReceberApp(acao, dados)
            elif acao in DE_TODO_APP and self.aoReceberApp:
                self.aoReceberApp(acao, {**dados, "app": c.app})
            return
        # só a ilha chega aqui: um gancho ou um app não consegue responder a pedidos
        if acao == "RESPONDER":
            self._concluir(dados.get("id"), {k: v for k, v in dados.items() if k != "id"})
        elif acao in ACOES_DA_ILHA and self.aoReceber:
            self.aoReceber(acao, dados)
