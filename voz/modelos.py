# MODELOS DE VOZ — ficam em ~/.dizai/voz, fora do OneDrive. Só são baixados quando a pessoa pede.

import hashlib
import os
import shutil
import tarfile
import urllib.request
from pathlib import Path

PASTA = Path(os.environ.get("DIZAI_VOZ") or Path.home() / ".dizai" / "voz")
BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
OUVIDO = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"
VOZ = "vits-piper-pt_BR-faber-medium"

# (endereço, sha256, tamanho aproximado em MB, arquivo que prova que está pronto)
ARQUIVOS = [
    (BASE + "asr-models/silero_vad.onnx", "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6", 1,
     "silero_vad.onnx"),
    (BASE + f"tts-models/{VOZ}.tar.bz2", "7add3f923ad6bc25ca8a192805fd1a64d1b3893e4611c4a9719545a825039a83", 64,
     f"{VOZ}/pt_BR-faber-medium.onnx"),
    (BASE + f"asr-models/{OUVIDO}.tar.bz2", "a2bc508667e1016024d4a335627c1f3d866a0b9e70a2279fed299b18e756e3d1", 465,
     f"{OUVIDO}/encoder.int8.onnx"),
]
TAMANHO_MB = sum(a[2] for a in ARQUIVOS)

EXTRAS = {}       # motor -> arquivos a baixar à parte (hoje nenhum: o Edge é na nuvem e a Faber vem com a voz)


def pronto(motor, pasta=None):
    """Os arquivos deste motor de voz estão no PC? (piper vem junto com a voz básica)"""
    pasta = Path(pasta or PASTA)
    return all((pasta / prova).exists() for *_, prova in EXTRAS.get(motor, ()))


def prontos(pasta=None):
    pasta = Path(pasta or PASTA)
    return all((pasta / prova).exists() for *_, prova in ARQUIVOS)


def baixar(aoAvancar=lambda porcento: None, cancelado=lambda: False, pasta=None, arquivos=None):
    """Baixa o que falta, confere o sha256 e só então põe no lugar."""
    pasta = Path(pasta or PASTA)
    arquivos = ARQUIVOS if arquivos is None else arquivos
    pasta.mkdir(parents=True, exist_ok=True)
    faltam = [a for a in arquivos if not (pasta / a[3]).exists()]
    total, feito = sum(a[2] for a in faltam) or 1, 0
    for endereco, sha, mb, prova in faltam:
        nome = endereco.rsplit("/", 1)[1]
        parcial = pasta / (nome + ".parcial")
        try:
            conta, lidos = hashlib.sha256(), 0
            with urllib.request.urlopen(endereco, timeout=60) as r, open(parcial, "wb") as f:
                while bloco := r.read(1 << 18):
                    if cancelado():
                        raise InterruptedError("download cancelado")
                    f.write(bloco)
                    conta.update(bloco)
                    lidos += len(bloco)
                    aoAvancar(min(99, int(100 * (feito + min(mb, lidos / 2**20)) / total)))
            if conta.hexdigest() != sha:
                raise ValueError(f"{nome} chegou diferente do esperado e foi descartado")
            if nome.endswith(".tar.bz2"):
                _extrair(parcial, pasta, prova.split("/")[0])
            else:
                os.replace(parcial, pasta / prova)
        finally:
            parcial.unlink(missing_ok=True)
        feito += mb
    aoAvancar(100)


def _extrair(arquivo, pasta, raiz):
    temporaria = pasta / (raiz + ".extraindo")
    shutil.rmtree(temporaria, ignore_errors=True)
    try:
        with tarfile.open(arquivo) as t:
            t.extractall(temporaria, filter="data")
        shutil.rmtree(pasta / raiz, ignore_errors=True)
        os.replace(temporaria / raiz, pasta / raiz)
    finally:
        shutil.rmtree(temporaria, ignore_errors=True)
