# LIGA (ou desliga) O CLAUDE CODE À ILHA — acrescenta os ganchos em ~/.claude/settings.json.
#   python instalar_claude.py            liga (mostra o que vai mudar e pergunta)
#   python instalar_claude.py --remover  desliga
#   --sim não pergunta.  --arquivo CAMINHO usa outro settings.json (testes).
# Só mexe nos ganchos que apontam para gancho_claude.py. Guarda uma cópia antes de gravar.

import argparse
import copy
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

GANCHO = Path(__file__).resolve().parent / "gancho_claude.py"
ARQUIVO = Path.home() / ".claude" / "settings.json"


def _python():
    """O pythonw.exe (sem console) não serve para um gancho, que responde pela saída padrão."""
    exe = Path(sys.executable)
    irmao = exe.with_name(exe.name.lower().replace("pythonw", "python"))
    return str(irmao if irmao.exists() else exe)


def _gancho(**extra):
    return {"type": "command", "command": _python(), "args": [str(GANCHO)], **extra}


def novos():
    return {
        "PermissionRequest": {"matcher": "*", "hooks": [_gancho(timeout=120, statusMessage="Esperando você na ilha")]},
        "PreToolUse": {"matcher": "AskUserQuestion", "hooks": [_gancho(timeout=120, statusMessage="Esperando você na ilha")]},
        "Notification": {"hooks": [_gancho(timeout=10)]},
        "Stop": {"hooks": [_gancho(timeout=10)]},
    }


def daSessao(timeout=120):
    """Os ganchos de uma sessão aberta pelo Jarvis, no formato do --settings: uma LISTA de grupos por evento. Fora dele, o Claude Code
    recusa o arquivo inteiro, com as regras de permissão junto, e só avisa no registro."""
    return {evento: [{**novos()[evento], "hooks": [_gancho(timeout=timeout, statusMessage="Esperando você na ilha")]}]
            for evento in ("PermissionRequest", "PreToolUse")}


def _nosso(gancho):
    return any(str(a).replace("\\", "/").endswith("ilha/gancho_claude.py") for a in gancho.get("args") or [])


def remover(config):
    config = copy.deepcopy(config)
    ganchos = config.get("hooks") or {}
    for evento in list(ganchos):
        grupos = []
        for grupo in ganchos[evento]:
            restantes = [g for g in grupo.get("hooks", []) if not _nosso(g)]
            if restantes or not grupo.get("hooks"):
                grupos.append({**grupo, "hooks": restantes})
        if grupos:
            ganchos[evento] = grupos
        else:
            del ganchos[evento]
    if not ganchos:
        config.pop("hooks", None)
    return config


def instalar(config):
    config = remover(config)
    for evento, grupo in novos().items():
        config.setdefault("hooks", {}).setdefault(evento, []).append(grupo)
    return config


def ler(arquivo=ARQUIVO):
    """Levanta ValueError se o arquivo existir e não for um JSON válido."""
    return json.loads(arquivo.read_text(encoding="utf-8-sig") or "{}") if arquivo.exists() else {}


def ligado(arquivo=ARQUIVO):
    try:
        config = ler(arquivo)
        return remover(config) != config
    except (OSError, ValueError, AttributeError, TypeError):
        return False


def aplicar(remover_=False, arquivo=ARQUIVO):
    """Grava a mudança. Devolve (mudou, cópia do arquivo anterior ou None)."""
    atual = ler(arquivo)
    novo = remover(atual) if remover_ else instalar(atual)
    if novo == atual:
        return False, None
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    copia = None
    if arquivo.exists():
        copia = arquivo.with_name(f"settings.antes-da-ilha-{datetime.now():%Y%m%d-%H%M%S}.json")
        shutil.copy2(arquivo, copia)
    arquivo.write_text(json.dumps(novo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True, copia


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--remover", action="store_true")
    p.add_argument("--sim", action="store_true")
    p.add_argument("--arquivo", type=Path, default=ARQUIVO)
    a = p.parse_args()

    try:
        atual = ler(a.arquivo)
    except ValueError as erro:
        print(f"O arquivo {a.arquivo} não é um JSON válido ({erro}). Não mudei nada.")
        return 1
    novo = remover(atual) if a.remover else instalar(atual)
    if novo == atual:
        print("Nada a mudar.")
        return 0
    if a.remover:
        print(f"Vou tirar a ilha das configurações do Claude Code:\n  {a.arquivo}")
    else:
        print(f"Vou ligar o Claude Code à ilha em:\n  {a.arquivo}\n\n"
              "Vale para todas as sessões do Claude Code deste usuário:\n"
              "  - pedidos de permissão e perguntas aparecem na ilha por até 110 s;\n"
              "  - avisos e o fim de cada resposta aparecem na ilha.\n"
              "Com o agente fechado, o Claude Code pergunta como sempre.")
    if not a.sim and input("\nContinuar? (s/n) ").strip().lower() not in ("s", "sim"):
        print("Nada foi mudado.")
        return 0
    _, copia = aplicar(a.remover, a.arquivo)
    if copia:
        print(f"Cópia do arquivo anterior: {copia}")
    print("Pronto. Abra uma sessão nova do Claude Code para valer.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
