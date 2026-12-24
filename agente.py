# AGENTE DE IA — cliente do servidor _NovoServidor (MessageRouter)
# Abre o painel, o ícone e a ilha. Fluxo: Usuário -> Servidor -> Agente -> Servidor -> Usuário
#
# O pythonw não tem console: um erro ao abrir vai para dados/erro_ao_abrir.log, e uma janela do Windows diz onde ele está.

import os
import re
import sys
import tempfile
import traceback
from datetime import datetime
from pathlib import Path

REGISTRO = "erro_ao_abrir.log"
NOME_DE_CHAVE = re.compile(r"KEY|CHAVE|TOKEN|SENHA|SECRET|PASS", re.I)


def abrir():
    # aqui dentro, para um pacote que falta também chegar ao registro
    from view.bandeja import InstanciaUnica
    instancia = InstanciaUnica()
    if not instancia.primeira:          # o agente já aberto mostra o painel dele
        return
    try:
        from controller.nucleo import Agente
        from controller.painel import Painel
        Painel(Agente(), instancia).rodar()
    except BaseException:
        instancia.fechar()              # com a janela do erro na tela, abrir de novo já tenta de verdade
        raise


def descrever(erro):
    """O erro inteiro, sem chaves nem senhas. Se nem dá para limpar, só o tipo dele e as linhas do código."""
    try:
        from model.segredos import TROCA, limpar
        texto = "".join(traceback.format_exception(erro))
        for nome, valor in os.environ.items():          # as do .env estão aqui
            if NOME_DE_CHAVE.search(nome) and len(valor) > 5:
                texto = texto.replace(valor, TROCA)
        return limpar(texto)
    except Exception:
        return "".join(traceback.format_tb(erro.__traceback__)) + type(erro).__name__ + "\n"


def registrar(erro, pastas=None):
    """Guarda só o último erro. Devolve o caminho, ou None se nenhuma pasta aceitou."""
    texto = f"{datetime.now():%Y-%m-%d %H:%M:%S}  Python {sys.version.split()[0]}\n\n{descrever(erro)}"
    for pasta in pastas or (Path(__file__).resolve().parent / "dados", Path(tempfile.gettempdir())):
        try:
            Path(pasta).mkdir(parents=True, exist_ok=True)
            caminho = Path(pasta) / REGISTRO
            caminho.write_text(texto, encoding="utf-8")
            return caminho
        except OSError:
            continue
    return None


def avisar(caminho, erro):
    onde = f"O motivo está neste arquivo:\n{caminho}" if caminho else f"Nem consegui guardar o motivo ({type(erro).__name__})."
    texto = f"O Jarvis parou por causa de um erro.\n\n{onde}\n\nAbra de novo pelo ABRIR_AGENTE.bat, que confere os programas que ele usa."
    if sys.stderr:
        print(texto, file=sys.stderr)
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, texto, "DizAI - Jarvis", 0x10 | 0x10000 | 0x40000)      # erro, na frente das outras


def main():
    try:
        abrir()
    except Exception as erro:
        avisar(registrar(erro), erro)
        os._exit(1)                     # o ícone e outras threads manteriam aberto um agente pela metade


if __name__ == "__main__":
    main()
