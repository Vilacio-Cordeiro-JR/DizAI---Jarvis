"""Faz o papel do programa `claude` nos testes: mesma entrada e saída, sem internet nem conta.
Pede permissão pelo gancho que recebeu em --settings, como o verdadeiro faz."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime, timedelta, timezone

sys.stdin.reconfigure(encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")


def sai(**ev):
    print(json.dumps({"session_id": "sessao-1", **ev}, ensure_ascii=False), flush=True)


def roteiro(texto):
    """O chefe do Escritório: abre o MCP de --mcp-config e faz as chamadas da linha "ROTEIRO: [[ferramenta, argumentos], ...]"."""
    servidor = json.load(open(args[args.index("--mcp-config") + 1], encoding="utf-8"))["mcpServers"]["escritorio"]
    p = subprocess.Popen([servidor["command"], *servidor["args"]], env={**os.environ, **servidor["env"]}, stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def pedir(id, metodo, params):
        p.stdin.write((json.dumps({"jsonrpc": "2.0", "id": id, "method": metodo, "params": params}) + "\n").encode())
        p.stdin.flush()
        return json.loads(p.stdout.readline())["result"]
    pedir(0, "initialize", {"protocolVersion": "2025-06-18"})
    saida = []
    for n, (ferramenta, dados) in enumerate(json.loads(next(x for x in texto.splitlines() if x.startswith("ROTEIRO: "))[9:]), 1):
        saida.append(pedir(n, "tools/call", {"name": ferramenta, "arguments": dados})["content"][0]["text"])
    p.stdin.close()
    return "\n---\n".join(saida)


def diz(*partes, **extra):
    sai(type="assistant", message={"role": "assistant", "content": list(partes)}, parent_tool_use_id=None, **extra)


args = sys.argv[1:]
if args[:2] == ["auth", "status"]:
    print(json.dumps({"loggedIn": True}))
elif "/usage" in args:
    volta = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    semana = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    sai(type="system", subtype="init")
    diz({"type": "text", "text": "uso"}, usage_report={"session": {}, "rate_limits": {"limits": [
        {"kind": "session", "group": "session", "percent": 42, "resets_at": volta, "severity": "normal", "is_active": True},
        {"kind": "weekly_all", "group": "weekly", "percent": 81, "resets_at": semana, "severity": "warning", "is_active": False},
        {"kind": "weekly_scoped", "group": "weekly", "percent": 12, "resets_at": None, "severity": "normal",
         "is_active": False, "scope": {"model": {"display_name": "Opus"}}}]}})
    sai(type="result", subtype="success", is_error=False, result="uso")
else:
    ganchos = json.load(open(args[args.index("--settings") + 1], encoding="utf-8")).get("hooks") or {}
    # o verdadeiro recusa o arquivo inteiro se um evento não for uma lista de grupos, cada um com a sua lista de ganchos
    if not all(isinstance(grupos, list) and all(isinstance(g, dict) and isinstance(g.get("hooks"), list) for g in grupos) for grupos in ganchos.values()):
        sys.exit("These settings did not load: hooks")
    for linha in sys.stdin:
        texto = json.loads(linha)["message"]["content"]
        sai(type="system", subtype="init")
        if "caia agora" in texto:
            sai(type="result", subtype="error", is_error=True, result="limite de uso atingido")
            continue
        delega = "ROTEIRO: " in texto              # o texto dos agentes também está no do chefe
        if "com filho" in texto and not delega:
            filho = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], stdout=subprocess.DEVNULL)
            Path("filho.pid").write_text(str(filho.pid), encoding="utf-8")
        if "gaste muito" in texto and not delega:
            sai(type="assistant", message={"id": "m1", "role": "assistant", "content": [{"type": "text", "text": "hum"}],
                                           "usage": {"input_tokens": 10, "cache_creation_input_tokens": 900_000, "output_tokens": 1}}, parent_tool_use_id=None)
            time.sleep(60)
        if "demore" in texto and not delega:
            time.sleep(60)
        if delega:
            resposta = roteiro(texto)
        elif "arquivo" in texto:
            diz({"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "dir"}})
            g = ganchos["PermissionRequest"][0]["hooks"][0] if ganchos else None
            r = b"" if g is None else subprocess.run([g["command"], *g["args"]], capture_output=True, input=json.dumps(
                {"hook_event_name": "PermissionRequest", "tool_name": "Bash", "tool_input": {"command": "dir"},
                 "cwd": "C:/projeto"}).encode()).stdout
            decisao = json.loads(r)["hookSpecificOutput"]["decision"]["behavior"] if r else "deny"
            resposta = "Tem 3 arquivos." if decisao == "allow" else "Você negou, então não olhei."
        else:
            resposta = f"Você disse: {texto}" + (" (continuando)" if "--resume" in args else "") \
                + (f" (cópia de {args[args.index('--resume') + 1]} em {Path.cwd().name})" if "--fork-session" in args else "")
        diz({"type": "text", "text": resposta})
        sai(type="result", subtype="success", is_error=False, result=resposta)
