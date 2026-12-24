"""DEPENDÊNCIAS — confere e instala o que está em requirements.txt, que é a única lista. Usado pelo ABRIR_AGENTE.bat.

O que tem "# opcional" na linha (a voz, a ilha, ler PDF) não impede o agente de abrir se não instalar. Sai com 1 só se faltar um essencial."""
import subprocess
import sys
from importlib import metadata
from pathlib import Path

from pip._vendor.packaging.requirements import Requirement

LISTA = Path(__file__).with_name("requirements.txt")


def lista():
    """[(pacote com versão, é opcional?)] do que serve para este sistema."""
    linhas = [linha.partition("#") for linha in LISTA.read_text(encoding="utf-8").splitlines()]
    todas = [(Requirement(p.strip()), c.strip().startswith("opcional")) for p, _, c in linhas if p.strip()]
    return [(r, o) for r, o in todas if not r.marker or r.marker.evaluate()]


def faltam():
    def tem(r):
        try:
            return r.specifier.contains(metadata.version(r.name), prereleases=True)
        except metadata.PackageNotFoundError:
            return False
    return [(r, o) for r, o in lista() if not tem(r)]


def instalar(pacotes):
    """--prefer-binary: num Python novo demais para um pacote, usa a última versão já pronta, em vez de tentar compilar a mais nova."""
    return subprocess.call([sys.executable, "-m", "pip", "install", "--retries", "1", "--prefer-binary", *(f"{r.name}{r.specifier}" for r in pacotes)]) == 0


def main():
    falta = [r for r, _ in faltam()]
    if falta:
        print("Instalando (so na primeira vez):", ", ".join(r.name for r in falta))
        if not instalar(falta) and len(falta) > 1:      # um que falha derruba todos: tenta um por um
            for r in falta:
                instalar([r])
        resta = faltam()
        for r, opcional in resta:
            print(f"AVISO: {r.name} nao instalou." + (" O agente abre sem ele." if opcional else " Sem ele o agente nao abre."))
        if resta:
            print("Confira a internet e abra de novo: o que falta e tentado outra vez.")
        return int(any(not opcional for _, opcional in resta))
    return 0


if __name__ == "__main__":
    sys.exit(main())
