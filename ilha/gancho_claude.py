# GANCHO DO CLAUDE CODE — o Claude Code roda este arquivo quando vai pedir permissão, fazer uma
# pergunta ou quando termina (ver instalar_claude.py). Ele leva o pedido até a ilha e devolve a resposta.
#
# Regra de segurança: sem ilha, sem resposta a tempo ou com qualquer erro, sai em silêncio (código 0,
# sem texto). Aí o Claude Code pergunta do jeito normal. Só um clique em "Permitir" permite.
# Usa só a biblioteca padrão e não atrasa o Claude quando o agente está fechado.

import json
import os
import socket
import sys
from pathlib import Path

ARQUIVO = Path(os.environ.get("ILHA_PONTE") or Path(__file__).resolve().parents[1] / "dados" / "ponte_local.json")
ESPERA = 110            # segundos; o instalador dá 120 ao gancho
# Só nas sessões do Escritório (controller/escritorio.py): "id:nome" do agente. Com vários pedindo juntos, o pedido espera a vez dele na
# ilha, e os 110 s só contam de quando aparece. NA_FILA é o máximo dessa espera; o Escritório dá mais do que isso ao gancho.
AGENTE = os.environ.get("ILHA_AGENTE") or ""
NA_FILA = 3600


def falar(acao, dados, responder=False):
    """Entra na ponte e manda o envelope. Com responder=True, espera a RESPOSTA e devolve o data dela."""
    ponte = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    with socket.create_connection(("127.0.0.1", int(ponte["porta"])), timeout=1) as s:
        def mandar(a, d):
            s.sendall((json.dumps({"action": a, "data": d}, ensure_ascii=False) + "\n").encode("utf-8"))
        s.settimeout(3)
        leitor = s.makefile("rb")
        mandar("ENTRAR", {"chave": ponte["chave"], "papel": "gancho"})
        ok = json.loads(leitor.readline() or b"{}")
        if ok.get("action") != "OK" or responder and not ok["data"].get("ilha"):
            return None                        # sem a janela da ilha ninguém responde, mas um aviso ainda serve ao agente
        mandar(acao, dados)
        if not responder:
            return None
        s.settimeout((NA_FILA if AGENTE else 0) + ESPERA + 5)
        r = json.loads(leitor.readline() or b"{}")
        return r.get("data") if r.get("action") == "RESPOSTA" else None


def descrever(ferramenta, entrada):
    """O que o Claude quer fazer, inteiro, em texto."""
    if ferramenta == "Edit":
        todas = "\n(em todas as vezes que aparece no arquivo)" if entrada.get("replace_all") else ""
        return f"{entrada.get('file_path')}{todas}\n\n- tirar:\n{entrada.get('old_string')}\n\n+ pôr:\n{entrada.get('new_string')}"
    if ferramenta == "Write":
        return f"{entrada.get('file_path')}\n\n{entrada.get('content')}"
    if ferramenta == "ExitPlanMode" and entrada.get("plan"):
        return entrada["plan"]
    if ferramenta in ("Bash", "PowerShell") and entrada.get("command"):
        outros = {k: v for k, v in entrada.items() if k not in ("command", "description", "timeout")}
        return entrada["command"] + "".join(f"\n\n{k}: {v}" for k, v in outros.items())
    return "\n".join(f"{k}: {v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}"
                     for k, v in entrada.items()) or "(sem detalhes)"


def deOnde(ev):
    """A conversa do Claude e a pasta dela, para o agente juntar os avisos e saber a quem responder."""
    return {"origem": "claude", "conversa": str(ev.get("session_id") or ""), "pasta": Path(ev.get("cwd") or "").name}


def pedir(ev, pedido):
    doAgente = {"agente": AGENTE.partition(":")[0]} if AGENTE else {}
    return falar("PEDIR", {"espera": ESPERA, "fila": bool(AGENTE), "pedido": {**deOnde(ev), **pedido, **doAgente}}, responder=True) or {}


def permissao(ev):
    ferramenta, entrada = ev.get("tool_name") or "?", ev.get("tool_input") or {}
    if ferramenta == "AskUserQuestion":       # respondida em pergunta(), no PreToolUse
        return None
    plano, quem = ferramenta == "ExitPlanMode", AGENTE.partition(":")[2] or "O Claude"
    pasta = Path(ev.get("cwd") or "").name
    partes = ["" if plano else entrada.get("description"), f"pasta {pasta}" if pasta else ""]
    r = pedir(ev, {"tipo": "permissao", "autor": "",
                   "titulo": "O Claude terminou o plano" if plano else f"{quem} quer usar {ferramenta}",
                   "motivo": " · ".join(p for p in partes if isinstance(p, str) and p),
                   "descricao": descrever(ferramenta, entrada)})
    if r.get("decisao") == "permitir":
        decisao = {"behavior": "allow"}
        if plano:                              # esta ferramenta exige a entrada de volta
            decisao["updatedInput"] = entrada
    elif r.get("decisao") == "negar":
        decisao = {"behavior": "deny", "message": "O usuário negou pela ilha."}
    else:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": decisao}}


def pergunta(ev):
    entrada = ev.get("tool_input") or {}
    perguntas = entrada.get("questions") or []
    if ev.get("tool_name") != "AskUserQuestion" or not perguntas:
        return None
    r = pedir(ev, {"tipo": "pergunta", "titulo": "O Claude perguntou", "perguntas": perguntas})
    respostas = r.get("respostas") or {}
    if r.get("decisao") != "respondido" or any(p.get("question") not in respostas for p in perguntas):
        return None
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                   "updatedInput": {**entrada, "answers": respostas}}}


def aviso(ev):
    if os.environ.get("ILHA_CONVERSA"):       # conversa aberta pela própria ilha: ela já mostra tudo
        return None
    if ev.get("hook_event_name") == "Stop":
        titulo, texto = "O Claude terminou", ev.get("last_assistant_message") or "Terminei."
    elif ev.get("notification_type") == "permission_prompt":   # o pedido em si já apareceu
        return None
    else:
        titulo, texto = ev.get("title") or "Claude", ev.get("message") or ""
    pasta = Path(ev.get("cwd") or "").name
    _registrar(f'{ev.get("hook_event_name")} · {pasta}')
    falar("AVISAR", {**deOnde(ev), "tipo": str(ev.get("notification_type") or ev.get("hook_event_name") or ""), "titulo": f"{titulo} · {pasta}" if pasta else titulo,
                     "texto": texto[:4000]})
    return None


def _registrar(linha):
    """Guarda os últimos avisos em dados/avisos_claude.log, para conferir se chegaram (fica só neste PC)."""
    try:
        from datetime import datetime
        log = ARQUIVO.with_name("avisos_claude.log")
        linhas = log.read_text(encoding="utf-8").splitlines()[-49:] if log.exists() else []
        log.write_text("\n".join(linhas + [f"{datetime.now():%d/%m %H:%M:%S} {linha}"]) + "\n", encoding="utf-8")
    except OSError:
        pass


TRATAR = {"PermissionRequest": permissao, "PreToolUse": pergunta, "Notification": aviso, "Stop": aviso}


def main():
    try:
        if not ARQUIVO.exists():
            return
        ev = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        saida = TRATAR.get(ev.get("hook_event_name"), lambda e: None)(ev)
        if saida:
            sys.stdout.buffer.write(json.dumps(saida, ensure_ascii=False).encode("utf-8"))
            sys.stdout.buffer.flush()
    except Exception:       # nunca atrapalhar o Claude Code
        pass


if __name__ == "__main__":
    main()
