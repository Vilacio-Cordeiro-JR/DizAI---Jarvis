# MCP DO ESCRITÓRIO — as ferramentas do chefe da equipe, no Claude Code. Quem abre é só a sessão do chefe (controller/escritorio.py),
# com --mcp-config e --strict-mcp-config. Fala JSON-RPC pela entrada e saída padrão, uma mensagem por linha, e só repassa as chamadas
# pela ponte local: as ferramentas, os limites e as recusas são do Jarvis. Usa só a biblioteca padrão.

import json
import os
import queue
import socket
import sys
import threading
from pathlib import Path

VERSOES = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
_trava = threading.Lock()


def escrever(mensagem):
    with _trava:
        sys.stdout.buffer.write((json.dumps({"jsonrpc": "2.0", **mensagem}, ensure_ascii=False) + "\n").encode("utf-8"))
        sys.stdout.buffer.flush()


class Jarvis:
    def __init__(self):
        ponte = json.loads(Path(os.environ["ILHA_PONTE"]).read_text(encoding="utf-8"))
        self.s = socket.create_connection(("127.0.0.1", int(ponte["porta"])), timeout=5)
        self.leitor, self.esperas, self.n, self.trava = self.s.makefile("rb"), {}, 0, threading.Lock()
        self._mandar("ENTRAR", {"chave": ponte["chave"], "papel": "escritorio", "segredo": os.environ.get("ESCRITORIO_SEGREDO") or ""})
        ok = json.loads(self.leitor.readline() or b"{}")
        if ok.get("action") != "OK":
            raise OSError("o Jarvis não aceitou esta sessão")
        self.ferramentas = [{"name": f["name"], "description": f["description"], "inputSchema": f["parameters"]} for f in ok["data"]["ferramentas"]]
        self.s.settimeout(None)
        threading.Thread(target=self._ler, daemon=True).start()

    def _mandar(self, acao, dados):
        self.s.sendall((json.dumps({"action": acao, "data": dados}, ensure_ascii=False) + "\n").encode("utf-8"))

    def _ler(self):
        try:
            for linha in self.leitor:
                env = json.loads(linha)
                if env.get("action") == "RESPOSTA" and (fila := self.esperas.pop(env["data"].get("id"), None)):
                    fila.put(env["data"])
        except Exception:               # uma linha que não entendo também encerra: sem quem leia, o chefe esperaria para sempre
            pass
        os._exit(0)                     # o Jarvis fechou ou a equipe acabou

    def chamar(self, nome, argumentos):
        with self.trava:
            self.n += 1
            id, fila = self.n, queue.Queue()
            self.esperas[id] = fila
            self._mandar("CHAMAR", {"id": id, "ferramenta": nome, "argumentos": argumentos})
        return fila.get()


def tratar(m, jarvis):
    """Uma mensagem -> a resposta, ou None para uma notificação."""
    if not isinstance(m, dict) or not isinstance(m.get("method"), str):
        return {"id": None, "error": {"code": -32600, "message": "pedido inválido"}} if not (isinstance(m, dict) and ("result" in m or "error" in m)) else None
    metodo, params = m["method"], m.get("params") if isinstance(m.get("params"), dict) else {}
    if "id" not in m:
        return None
    if metodo == "initialize":
        pedida = params.get("protocolVersion")
        r = {"protocolVersion": pedida if pedida in VERSOES else VERSOES[0], "capabilities": {"tools": {}},
             "serverInfo": {"name": "escritorio", "version": "1"}}
    elif metodo == "ping":
        r = {}
    elif metodo == "tools/list":
        r = {"tools": jarvis.ferramentas}
    elif metodo == "tools/call":
        if not isinstance(params.get("name"), str):
            return {"id": m["id"], "error": {"code": -32602, "message": "falta o nome da ferramenta"}}
        try:
            d = jarvis.chamar(params["name"], params.get("arguments"))
        except OSError:
            d = {"ok": False, "texto": "O Jarvis fechou."}
        r = {"content": [{"type": "text", "text": d["texto"]}], "isError": not d["ok"]}
    else:
        return {"id": m["id"], "error": {"code": -32601, "message": f"não conheço {metodo}"}}
    return {"id": m["id"], "result": r}


def atender(m, jarvis):
    r = tratar(m, jarvis)
    if r:
        escrever(r)


def main():
    jarvis = Jarvis()
    for linha in sys.stdin.buffer:
        if not linha.strip():
            continue
        try:
            m = json.loads(linha.decode("utf-8"))
        except ValueError:
            escrever({"id": None, "error": {"code": -32700, "message": "não é JSON"}})
            continue
        if isinstance(m, dict) and m.get("method") == "tools/call":           # "esperar" demora, e as outras não podem ficar presas
            threading.Thread(target=atender, args=(m, jarvis), daemon=True).start()
        else:
            atender(m, jarvis)


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError) as erro:
        sys.exit(f"Escritório: {erro}")
