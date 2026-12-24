# CONEXÃO COM O SERVIDOR (MessageRouter) — TCP / NDJSON
# Um envelope JSON por linha, terminado em "\n". Mesmo formato do README do _NovoServidor.

import json
import socket
import threading
import uuid
from datetime import datetime, timezone


def novoId():
    return uuid.uuid4().hex


def agoraUtc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class ConexaoServidor:
    """Cliente TCP do servidor. Lê numa thread própria e entrega cada envelope
    recebido para a função aoReceber(envelope). Avisa quedas com aoCair(motivo)."""

    def __init__(self, aoReceber, aoCair):
        self.aoReceber = aoReceber
        self.aoCair = aoCair
        self.socket = None
        self.arquivo = None
        self.travaEscrita = threading.Lock()
        self.conectado = False
        self.nome = None

    # ---- abrir / fechar ----
    def conectar(self, host, porta, nome, apiKey=None, tempoLimite=5):
        self.socket = socket.create_connection((host, int(porta)), timeout=tempoLimite)
        self.socket.settimeout(None)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        self.arquivo = self.socket.makefile("r", encoding="utf-8", errors="replace", newline="\n")
        self.conectado = True
        self.nome = nome
        threading.Thread(target=self._ler, daemon=True).start()
        dados = {"apiKey": apiKey} if apiKey else {}
        return self.enviar("CONNECT", dados, remetente=nome)

    def desconectar(self):
        if not self.conectado:
            return
        try:
            self.enviar("DISCONNECT")
        except OSError:
            pass
        self._fechar()

    def _fechar(self):
        self.conectado = False
        try:
            self.socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.socket.close()
        except OSError:
            pass

    # ---- envio ----
    def enviar(self, acao, dados=None, chatId=None, meta=None, remetente=None, id=None):
        envelope = {
            "id": id or novoId(),
            "action": acao,
            "from": remetente or self.nome,
            "timestamp": agoraUtc(),
        }
        if chatId is not None:
            envelope["chatId"] = chatId
        if dados is not None:
            envelope["data"] = dados
        if meta:
            envelope["meta"] = meta
        linha = json.dumps(envelope, ensure_ascii=False) + "\n"
        with self.travaEscrita:
            self.socket.sendall(linha.encode("utf-8"))
        return envelope["id"]

    # ---- leitura ----
    def _ler(self):
        motivo = "conexão encerrada pelo servidor"
        try:
            for linha in self.arquivo:
                linha = linha.strip()
                if not linha:
                    continue
                try:
                    envelope = json.loads(linha)
                except (ValueError, RecursionError):       # não é JSON, ou tem listas demais umas dentro das outras
                    continue
                if isinstance(envelope, dict):
                    self.aoReceber(envelope)
        except OSError as erro:
            motivo = str(erro)
        except Exception as erro:          # sem isto a leitura morria calada, e o agente seguia "conectado"
            motivo = f"{type(erro).__name__}: {erro}"
        if self.conectado:
            self._fechar()
            self.aoCair(motivo)
