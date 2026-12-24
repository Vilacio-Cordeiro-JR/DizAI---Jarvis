"""Documentação: todo link interno, imagem e âncora de docs/ e do README.md existe. Sem internet.
Rode na pasta do projeto:  python testes/test_docs.py -v"""
import re
import unittest
from pathlib import Path
from urllib.parse import unquote

RAIZ = Path(__file__).resolve().parents[1]
LINK = re.compile(r"""\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)|\b(?:src|href|srcset)=["']([^"']+)["']""")
FORA = re.compile(r"[a-z][a-z0-9+.-]+:", re.I)          # http:, https:, mailto:


def semCodigo(texto):
    """Sem os blocos e trechos de código: o que está neles não é link."""
    return re.sub(r"`[^`\n]*`", "", re.sub(r"^ *(```|~~~).*?^ *\1", "", texto, flags=re.M | re.S))


def ancoras(arquivo):
    """As âncoras que o GitHub cria para os títulos: minúsculas, sem pontuação, espaço vira hífen; título repetido ganha -1, -2."""
    texto = re.sub(r"^ *(```|~~~).*?^ *\1", "", arquivo.read_text(encoding="utf-8"), flags=re.M | re.S)
    vistas, saida = {}, set()
    for titulo in re.findall(r"^#{1,6} +(.+?)[ #]*$", texto, flags=re.M):
        a = re.sub(r"[^\w\- ]", "", re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", titulo).lower()).replace(" ", "-")
        n = vistas.get(a, 0)
        vistas[a] = n + 1
        saida.add(f"{a}-{n}" if n else a)
    return saida


class TesteDocs(unittest.TestCase):
    def test_links_e_imagens_existem(self):
        arquivos = [RAIZ / "README.md", *sorted((RAIZ / "docs").rglob("*.md"))]
        self.assertGreater(len(arquivos), 1)
        for arquivo in arquivos:
            for m in LINK.finditer(semCodigo(arquivo.read_text(encoding="utf-8"))):
                alvo = (m[1] or m[2]).split()[0]
                if FORA.match(alvo):
                    continue
                with self.subTest(arquivo=arquivo.relative_to(RAIZ).as_posix(), link=alvo):
                    caminho, _, ancora = alvo.partition("#")
                    destino = (arquivo.parent / unquote(caminho)).resolve() if caminho else arquivo
                    self.assertTrue(destino.is_relative_to(RAIZ), "aponta para fora do projeto")
                    self.assertTrue(destino.exists(), "não existe")
                    if ancora and destino.suffix == ".md":
                        self.assertIn(unquote(ancora), ancoras(destino))

    def test_imagens_leves_e_usadas(self):
        textos = "".join(a.read_text(encoding="utf-8") for a in (RAIZ / "docs").rglob("*.md")) + (RAIZ / "README.md").read_text(encoding="utf-8")
        for imagem in (RAIZ / "docs" / "imagens").glob("*"):
            with self.subTest(imagem=imagem.name):
                self.assertLessEqual(imagem.stat().st_size, 300 * 1024)
                self.assertIn(imagem.name, textos)


if __name__ == "__main__":
    unittest.main()
