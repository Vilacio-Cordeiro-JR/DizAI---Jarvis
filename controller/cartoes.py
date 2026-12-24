"""CARTÕES — o que ficou pronto, mostrado dentro da conversa, logo abaixo da frase do agente (ilha/telas/CartaoResultado.qml).

Um cartão é um dict: {id, tipo, estado, titulo, linha, texto, imagem, botoes}. Os botões Abrir e Abrir pasta só levam o id: o caminho fica
aqui, então a janela da ilha não consegue pedir para abrir outra coisa.
"""
import os
import re
import subprocess
import threading
from collections import OrderedDict
from pathlib import Path

MAX_TEXTO, QUANTOS = 3000, 60
DOCUMENTO = re.compile(r"Documento salvo em (.+?\.(?:pdf|txt|md))(?= e aberto na tela\.|\. Não consegui abrir)")      # skills/documentos
_arquivos = OrderedDict()        # {id do cartão: o arquivo dele}
_trava = threading.Lock()


def novo(id, tipo, estado, titulo, linha="", texto="", imagem="", arquivo=None, botoes=()):
    """arquivo: o que o cartão entrega. Ganha Abrir e Abrir pasta."""
    botoes = list(botoes)
    if arquivo:
        with _trava:
            _arquivos[id] = Path(arquivo)
            _arquivos.move_to_end(id)
            while len(_arquivos) > QUANTOS:
                _arquivos.popitem(last=False)
        botoes = [{"texto": "Abrir", "acao": "CARTAO_ABRIR", "dados": {"id": id}}, {"texto": "Abrir pasta", "acao": "CARTAO_PASTA", "dados": {"id": id}}, *botoes]
    texto = str(texto).strip()
    return {"id": id, "tipo": tipo, "estado": estado, "titulo": str(titulo), "linha": linha, "imagem": imagem, "botoes": botoes,
            "texto": texto if len(texto) <= MAX_TEXTO else texto[:MAX_TEXTO].rstrip() + "…"}


def documento(resultado):
    """O arquivo que a skill de documentos disse que salvou, ou None."""
    m = DOCUMENTO.search(str(resultado))
    return Path(m[1]) if m else None


def doDocumento(resultado):
    """O cartão de um documento criado na conversa, ou None."""
    alvo = documento(resultado)
    return novo(f"documento-{alvo}", "documento", "pronto", alvo.stem, f"Documento {alvo.suffix[1:].upper()} · {alvo.parent.name}", arquivo=alvo) if alvo else None


def _abrirNoWindows(alvo):
    if not hasattr(os, "startfile"):
        raise OSError("só sei abrir no Windows")
    if alvo.suffix == ".md":             # o Windows não tem programa para .md
        subprocess.Popen(["notepad.exe", str(alvo)])
    else:
        os.startfile(str(alvo))


def abrir(id, pasta=False, abrirNoPc=_abrirNoWindows):
    """Abre o arquivo do cartão, ou a pasta dele. Devolve None ou o motivo de não ter aberto."""
    with _trava:
        arquivo = _arquivos.get(str(id))
    if arquivo is None:
        return "Este cartão é antigo, e não guardo mais onde está o arquivo."
    alvo = arquivo.parent if pasta else arquivo
    if not alvo.exists():
        return f"{alvo.name} não está mais lá."
    try:
        abrirNoPc(alvo)
    except OSError as erro:
        return f"Não consegui abrir {alvo.name}: {erro}."
