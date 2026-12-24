# VOCÊ NO SERVIDOR — a conexão do dono do PC com o _NovoServidor, usada pela ilha.
# É separada da conexão do agente: as mensagens saem com o SEU nome, e o agente responde a elas
# como responde a qualquer pessoa. Reconecta sozinha se o servidor cair.

import threading
import time

from controller.conexao import ConexaoServidor


class UsuarioServidor:
    PAGINA = 500          # máximo por pedido no servidor
    GUARDAR = 100         # mensagens mostradas por chat
    INTERVALO_PING = 30

    def __init__(self, avisar):
        self.avisar = avisar              # função(acao, dados): manda para a ilha
        self.conexao = None
        self.querConectado = False
        self.estado = "desconectado"      # desconectado / conectando / conectado
        self.detalhe = ""
        self.nome = ""
        self.destino = None
        self.chats = {}
        self._historico = {}              # chatId -> mensagens já lidas (enquanto pagina)
        self._geracao = 0
        self._trava = threading.RLock()

    # ---- ligar / desligar ----
    def conectar(self, host, porta, nome, apiKey=None):
        with self._trava:
            self._encerrar()
            self.querConectado = True
            self._geracao += 1
            self.nome, self.destino = nome, (host, porta, apiKey)
            threading.Thread(target=self._manter, args=(self._geracao,), daemon=True).start()

    def desconectar(self):
        with self._trava:
            self.querConectado = False
            self._geracao += 1
            self._encerrar()
            self.chats = {}
        self._mudar("desconectado", "")

    def _encerrar(self):
        if self.conexao:
            self.conexao.desconectar()
        self.conexao = None

    def _manter(self, geracao):
        """Conecta e, se cair, tenta de novo com intervalos crescentes."""
        pausa = 2
        while self._vale(geracao):
            caiu = threading.Event()
            host, porta, apiKey = self.destino
            self._mudar("conectando", f"{host}:{porta}")
            try:
                con = ConexaoServidor(lambda env: self._aoReceber(env, geracao), lambda motivo: caiu.set())
                with self._trava:
                    if not self._vale(geracao):
                        return
                    self.conexao = con
                con.conectar(host, porta, self.nome, apiKey)
                while self._vale(geracao) and not caiu.wait(self.INTERVALO_PING):
                    con.enviar("PING")
                    pausa = 2
                if self._vale(geracao):
                    self._mudar("conectando", "a ligação caiu, tentando de novo")
            except OSError as erro:
                if not self._vale(geracao):
                    return
                self._mudar("conectando", f"servidor fora do ar ({type(erro).__name__}), tentando de novo")
            if not self._vale(geracao):
                return
            time.sleep(pausa)
            pausa = min(pausa * 2, 30)

    def _vale(self, geracao):
        return self.querConectado and geracao == self._geracao

    # ---- estado para a ilha ----
    def _mudar(self, estado, detalhe):
        self.estado, self.detalhe = estado, detalhe
        self.avisar("SERVIDOR", self.resumo())

    def resumo(self):
        chats = sorted(self.chats.values(), key=lambda c: c["id"])
        return {"estado": self.estado, "detalhe": self.detalhe, "nome": self.nome, "chats": [
            {"id": c["id"], "nome": c.get("name") or "", "membros": c.get("members", [])} for c in chats]}

    # ---- ações da ilha ----
    def _enviar(self, acao, dados=None, chatId=None):
        con = self.conexao
        if not (con and con.conectado and self.estado == "conectado"):
            self.avisar("SERVIDOR_ERRO", {"texto": "Você não está conectado ao servidor."})
            return
        try:
            con.enviar(acao, dados, chatId=chatId)
        except OSError as erro:
            self.avisar("SERVIDOR_ERRO", {"texto": f"Não consegui enviar: {erro}"})

    def abrirChat(self, chatId):
        self._historico[chatId] = []
        self._enviar("GET_MESSAGES", {"after": 0, "limit": self.PAGINA}, chatId)

    def enviarMensagem(self, chatId, texto):
        self._enviar("SEND_MESSAGE", {"content": texto, "contentType": "text"}, chatId)

    def criarChat(self, nome, membros):
        self._enviar("CREATE_CHAT", {"name": nome, "members": membros})

    # ---- o que chega do servidor ----
    def _aoReceber(self, env, geracao):
        try:
            self._tratar(env, geracao)
        except Exception as erro:          # um envelope torto não derruba a ligação
            self.avisar("SERVIDOR_ERRO", {"texto": f"Não entendi uma mensagem do servidor ({type(erro).__name__})."})

    def _tratar(self, env, geracao):
        if not self._vale(geracao):
            return
        acao, dados = env.get("action"), env.get("data") or {}
        if acao == "ACK_CONNECT":
            self.nome = (dados.get("user") or {}).get("name", self.nome)
            self.chats = {c["id"]: c for c in dados.get("chats", [])}
            self._mudar("conectado", "")
        elif acao in ("CHAT_UPDATED", "ACK_CREATE_CHAT"):
            if self.nome.lower() in [m.lower() for m in dados.get("members", [])]:
                self.chats[dados["id"]] = dados
            else:
                self.chats.pop(dados.get("id"), None)
            self._mudar(self.estado, self.detalhe)
            if acao == "ACK_CREATE_CHAT":
                self.avisar("SERVIDOR_CHAT_CRIADO", {"chatId": dados["id"]})
        elif acao == "ACK_GET_MESSAGES":
            self._pagina(env.get("chatId"), dados if isinstance(dados, list) else [])
        elif acao in ("MESSAGE_RECEIVED", "ACK_SEND_MESSAGE"):
            msg = dados.get("message", dados)        # SEND_FILE manda {message, file}
            self.avisar("SERVIDOR_MENSAGEM", self._mensagem(msg))
        elif acao == "ERROR":
            self.avisar("SERVIDOR_ERRO", {"texto": dados.get("message") or dados.get("code") or "erro"})
            if dados.get("code") in ("UNAUTHORIZED", "FORBIDDEN") and self.estado != "conectado":
                # nome ou chave recusados: insistir não adianta
                threading.Thread(target=self.desconectar, daemon=True).start()

    def _pagina(self, chatId, lista):
        acumulado = (self._historico.get(chatId, []) + lista)[-self.GUARDAR:]
        self._historico[chatId] = acumulado
        if len(lista) >= self.PAGINA:                # há mais: o servidor entrega da mais antiga para a mais nova
            self._enviar("GET_MESSAGES", {"after": lista[-1]["id"], "limit": self.PAGINA}, chatId)
            return
        self._historico.pop(chatId, None)
        self.avisar("SERVIDOR_HISTORICO", {"chatId": chatId, "mensagens": [self._mensagem(m) for m in acumulado]})

    def _mensagem(self, m):
        texto = m.get("content") or ""
        if m.get("contentType") == "file":
            texto = f"[arquivo] {texto}"
        autor = m.get("from") or "?"
        return {"id": m.get("id"), "chatId": m.get("chatId"), "autor": autor, "texto": texto,
                "meu": autor.lower() == self.nome.lower()}
