"""Faz o papel do programa `claude` numa criação de mídia: mesma saída (stream-json com os pedaços), sem internet nem conta.

  python claude_midia_falso.py <roteiro.json> <as opções do claude>
O roteiro é uma lista de rodadas, e cada chamada gasta uma: {escreve: {arquivo: texto}, entrada, criada, lida, saida, dorme, diz, erro, conta,
semSessao, letras}. Os formatos foram copiados do programa 2.1.357. O que foi recebido fica em <roteiro>.log, uma linha por chamada."""
import json
import sys
import time
from pathlib import Path

for canal in (sys.stdin, sys.stdout):
    canal.reconfigure(encoding="utf-8")
roteiro, args = Path(sys.argv[1]), sys.argv[2:]


def sai(**ev):
    print(json.dumps({"session_id": sessao, **ev}, ensure_ascii=False), flush=True)


sessao = next((args[args.index(o) + 1] for o in ("--session-id", "--resume") if o in args), "?")
if "--help" in args:
    print("--tools --system-prompt --strict-mcp-config --setting-sources --plugin-dir --include-partial-messages --restricted --effort")
    sys.exit()
texto = sys.stdin.read()
rodadas = json.loads(roteiro.read_text(encoding="utf-8"))
r = rodadas.pop(0) if rodadas else {}
roteiro.write_text(json.dumps(rodadas, ensure_ascii=False), encoding="utf-8")
with open(f"{roteiro}.log", "a", encoding="utf-8") as f:
    f.write(json.dumps({"args": args, "texto": texto, "pasta": str(Path.cwd())}, ensure_ascii=False) + "\n")
if r.get("semSessao"):
    print(f"No conversation found with session ID: {sessao}", file=sys.stderr)
    sai(type="result", subtype="error_during_execution", is_error=True, usage={"input_tokens": 0, "output_tokens": 0})
    sys.exit(1)
sai(type="system", subtype="init", tools=["Edit", "Write"], mcp_servers=[])
if r.get("conta"):
    sai(type="assistant", error="authentication_failed", parent_tool_use_id=None,
        message={"id": "x", "role": "assistant", "content": [{"type": "text", "text": "Not logged in · Please run /login"}], "usage": {"input_tokens": 0, "output_tokens": 0}})
    sai(type="result", subtype="success", is_error=True, result="Not logged in · Please run /login", usage={"input_tokens": 0, "output_tokens": 0})
    sys.exit(1)
if r.get("erro"):
    sai(type="result", subtype="success", is_error=True, result=r["erro"], usage={"input_tokens": 0, "output_tokens": 0})
    sys.exit(1)

uso = {"input_tokens": r.get("entrada", 100), "cache_creation_input_tokens": r.get("criada", 2000), "cache_read_input_tokens": r.get("lida", 50), "output_tokens": 1}
saida, soma = r.get("saida", 500), {k: 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")}
passos = [("tool_use", nome, conteudo) for nome, conteudo in (r.get("escreve") or {}).items()] + [("text", "", r.get("diz", "arte.svg\npronto"))]
for n, (tipo, nome, conteudo) in enumerate(passos):
    id = f"msg_{sessao[:4]}_{len(texto)}_{n}"
    sai(type="stream_event", event={"type": "message_start", "message": {"id": id, "usage": uso}})
    bloco = {"type": "tool_use", "id": f"t{n}", "name": "Write", "input": {"file_path": str(Path.cwd() / nome), "content": conteudo}} if tipo == "tool_use" \
        else {"type": "text", "text": conteudo}
    for i in range(0, r.get("letras", len(conteudo)), 400):
        sai(type="stream_event", event={"type": "content_block_delta", "delta": {"type": "input_json_delta", "partial_json": "x" * 400}})
        time.sleep(0.002)
    # o mesmo id em mais de um evento, como o verdadeiro faz: um por bloco
    for parte in ({"type": "thinking", "thinking": ""}, bloco):
        sai(type="assistant", message={"id": id, "role": "assistant", "content": [parte], "usage": uso}, parent_tool_use_id=None)
    if tipo == "tool_use":
        alvo = Path.cwd() / nome
        if Path.cwd() in alvo.resolve().parents:           # o verdadeiro também recusa o que é fora da pasta
            alvo.write_text(conteudo, encoding="utf-8")
        else:
            time.sleep(2)
    sai(type="stream_event", event={"type": "message_delta", "usage": {"output_tokens": saida}})
    for k in soma:
        soma[k] += saida if k == "output_tokens" else uso[k]
    time.sleep(r.get("dorme", 0))
sai(type="result", subtype="success", is_error=False, result=passos[-1][2], usage=soma)
