"""ARQUIVO — ler e gravar o que o agente guarda em JSON, sem perder nada.

O OneDrive e o antivírus travam arquivos por um instante, e uma queda de luz pode deixar um pela metade. Aqui:
  ler     tenta de novo quando o arquivo está travado. Se continua travado, levanta OSError: quem chama não pode tratar isso como
          vazio e gravar por cima. Só o arquivo que não existe é vazio. Um quebrado vai para o lado (.quebrado, .quebrado2...)
          e a cópia .bak volta para o lugar dele.
  gravar  troca o arquivo de uma vez só, e guarda a versão anterior em .bak.
"""
import json
import os
import shutil
import threading
import time
from pathlib import Path

ESPERAS = (0.05, 0.15, 0.3)          # segundos entre as tentativas num arquivo travado
RUIM = (ValueError, KeyError, TypeError, AttributeError, IndexError)        # JSON cortado ou com outro formato
_trava = threading.RLock()


def _insistir(fazer):
    for espera in (*ESPERAS, None):
        try:
            return fazer()
        except FileNotFoundError:
            raise
        except OSError:
            if espera is None:
                raise
            time.sleep(espera)


def _abrir(caminho, valido):
    dados = json.loads(_insistir(lambda: caminho.read_text(encoding="utf-8-sig")))       # o Bloco de Notas e o PowerShell põem um BOM
    if not valido(dados):
        raise ValueError("o arquivo não está no formato esperado")
    return dados


def ler(caminho, padrao, valido=lambda dados: isinstance(dados, dict), aoQuebrar=lambda erro, voltou: None):
    """valido(dados): confere o formato (devolver False ou dar erro é o mesmo). aoQuebrar(erro, voltou): o arquivo estava
    quebrado, e voltou diz se a cópia o salvou."""
    caminho = Path(caminho)
    try:
        return _abrir(caminho, valido)
    except FileNotFoundError:
        return padrao
    except RUIM:
        pass
    with _trava:
        try:                         # outra thread pode ter consertado enquanto esta esperava
            return _abrir(caminho, valido)
        except FileNotFoundError:
            return padrao
        except RUIM as erro:
            motivo = erro
        try:
            copia, voltou = _abrir(caminho.with_suffix(".bak"), valido), True
        except (FileNotFoundError, *RUIM):
            copia, voltou = padrao, False
        n, lado = 1, caminho.with_suffix(".quebrado")
        while lado.exists():
            n += 1
            lado = caminho.with_suffix(f".quebrado{n}")
        _insistir(lambda: shutil.copyfile(caminho, lado))
        if voltou:
            _por(caminho, json.dumps(copia, ensure_ascii=False))
        else:
            _insistir(caminho.unlink)
        aoQuebrar(motivo, voltou)
        return copia


def gravar(caminho, dados, indent=None, esquecer=False):
    """esquecer: a versão anterior tem algo que a pessoa mandou apagar, então a cópia .bak também fica com os dados novos."""
    caminho, texto = Path(caminho), json.dumps(dados, ensure_ascii=False, indent=indent)
    copia = caminho.with_suffix(".bak")
    with _trava:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        if esquecer:
            _por(copia, texto)
        else:
            try:
                _por(copia, caminho.read_text(encoding="utf-8"), firme=False)
            except (OSError, ValueError):         # primeira gravação, ou a cópia está travada: a anterior dela continua
                pass
        _por(caminho, texto)


def _por(caminho, texto, firme=True):
    """firme: espera chegar ao disco antes da troca, para uma queda de luz não deixar o arquivo vazio."""
    tmp = caminho.with_name(f"{caminho.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(texto)
            f.flush()
            if firme:
                os.fsync(f.fileno())
        _insistir(lambda: tmp.replace(caminho))
    finally:
        tmp.unlink(missing_ok=True)
