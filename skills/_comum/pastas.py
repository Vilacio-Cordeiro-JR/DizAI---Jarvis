# A PASTA DO PROJETO, para as skills que passam trabalho ao Claude Code (codar e escritorio).

import os
from pathlib import Path

import contexto_agente
from _comum import controle
from model.ia import claude_local
from model.texto import semAcento


def proibida(pasta):
    casa = Path.home().resolve()
    if pasta == Path(pasta.anchor) or pasta == casa or pasta in casa.parents:
        return True
    sistema = [os.environ.get(v) for v in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "APPDATA", "LOCALAPPDATA")]
    fechadas = [Path(s).resolve() for s in sistema if s] + [casa / ".claude", casa / ".ssh"]
    return any(pasta == f or f in pasta.parents for f in fechadas)


def pastasConhecidas():
    """As pastas em que a pessoa já usou o Claude Code, a do Jarvis e os projetos dentro dela."""
    achadas = [Path(c["pasta"]) for c in claude_local.recentes(50)]
    if contexto_agente.claude:
        base = Path(contexto_agente.claude.pasta)
        achadas += [base, *(p for p in sorted(base.iterdir()) if p.is_dir() and not p.name.startswith("."))]
    return [p for p in dict.fromkeys(achadas) if p.is_dir() and not proibida(p.resolve())]


def acharPasta(texto, criar=True):
    """Path, ou levanta ValueError com o que dizer ao modelo. criar: se ela não existe, pergunta à pessoa e cria."""
    texto = str(texto or "").strip().strip('"')
    conhecidas = pastasConhecidas()
    opcoes = ", ".join(dict.fromkeys(p.name for p in conhecidas[:8])) or "nenhum conhecido"
    if not texto:
        raise ValueError(f"falta a pasta do projeto. Pergunte à pessoa. Projetos conhecidos: {opcoes}")
    direto = Path(texto).expanduser()
    if direto.is_absolute():
        direto = direto.resolve()
        if proibida(direto):
            raise ValueError("essa pasta é do sistema ou ampla demais. Peça a pasta do projeto")
        if direto.is_file():
            raise ValueError("isso é um arquivo. Passe a pasta e diga o arquivo no pedido")
        if not direto.exists():
            if not criar or not direto.parent.is_dir():
                raise ValueError(f"não existe {direto}")
            controle.confirmarMudanca(f"criar a pasta {direto.name}", "a pasta do projeto ainda não existe", str(direto))
            direto.mkdir()
        return direto
    nome = semAcento(texto)
    iguais = [p for p in conhecidas if semAcento(p.name) == nome] or [p for p in conhecidas if nome in semAcento(p.name)]
    if len(iguais) == 1:
        return iguais[0].resolve()
    if iguais:
        raise ValueError("há mais de uma pasta com esse nome. Pergunte qual: " + "; ".join(map(str, iguais[:6])))
    raise ValueError(f"não achei o projeto '{texto}'. Peça o caminho da pasta. Projetos conhecidos: {opcoes}")
