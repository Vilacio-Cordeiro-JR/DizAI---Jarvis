"""Organização das pastas: todo módulo importa, o que é da pessoa continua na raiz do projeto e toda tela citada existe.
Rode na pasta do projeto:  python testes/test_organizacao.py -v"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
TELAS = RAIZ / "ilha" / "telas"
sys.path.insert(0, str(RAIZ))

# em outro processo: importar tudo de uma vez mexe no que os outros testes trocam. Cada um pelo nome com que o programa o chama
IMPORTAR = """
import importlib, json, sys, traceback
raiz, *nomes = sys.argv[1:]
sys.path[:0] = [raiz, *(f"{raiz}/{p}" for p in ("ilha", "skills", "ferramentas"))]
erros = {}
for nome in nomes:
    try:
        importlib.import_module(nome)
    except BaseException:
        erros[nome] = traceback.format_exc()[-600:]
from model import configuracao
from model.apps import agenda, github
from model.criacao import midia, midia_externa
from model.email import correio
from model.ia import claude_local, gemini, skills
from model.lembrancas import memoria, memoria_base, personalidades
from model.pc import fps
from controller import controlador_ilha, painel, ponte_local
from _comum import cidades, controle
print("\\n" + json.dumps({"erros": erros, "caminhos": {
    "config_agente.json": configuracao.CAMINHO, "dados": correio.DADOS, "dados/": github.DADOS, "dados//": cidades.PASTA_DADOS,
    "dados/agenda.json": agenda.ARQUIVO, "dados/anotacoes.json": agenda.ANOTACOES, "dados/midia_chaves.json": midia_externa.CHAVES,
    "dados/gemini_cota.json": gemini.ARQUIVO, "dados/memoria.json": memoria.ARQUIVO, "dados/memoria_base.json": memoria_base.ARQUIVO,
    "dados/personalidades.json": personalidades.ARQUIVO, "dados/ponte_local.json": ponte_local.ARQUIVO, "dados/controle_pc.log": controle.ARQUIVO_LOG,
    "skills": skills.PASTA_SKILLS, "ferramentas": fps.PASTA, "": claude_local.PASTA, ".": midia.RAIZ, "./": controlador_ilha.PASTA, ".//": painel.PASTA}}, default=str))
"""


def modulos():
    for p in ("model", "controller", "view", "voz", "skills/_comum"):
        for a in (RAIZ / p).rglob("*.py"):
            yield ".".join(a.relative_to(RAIZ / "skills" if p.startswith("skills") else RAIZ).with_suffix("").parts).removesuffix(".__init__")
    for p in ("", "ilha", "ferramentas"):
        yield from (a.stem for a in (RAIZ / p).glob("*.py"))


class TesteOrganizacao(unittest.TestCase):
    def test_todo_modulo_importa_e_os_dados_ficam_na_raiz(self):
        with tempfile.TemporaryDirectory() as fora:                 # de outra pasta: nenhum caminho pode depender de onde se abre
            r = subprocess.run([sys.executable, "-c", IMPORTAR, str(RAIZ), *sorted(modulos())], cwd=fora, capture_output=True, text=True, encoding="utf-8",
                               env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONUTF8": "1"}, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr[-800:])
            self.assertEqual(list(Path(fora).iterdir()), [])
        saida = json.loads(r.stdout.splitlines()[-1])
        self.assertEqual(saida["erros"], {})
        for esperado, caminho in saida["caminhos"].items():
            self.assertEqual(Path(caminho), RAIZ / esperado)

    def test_toda_tela_citada_existe(self):
        self.assertEqual(list((RAIZ / "ilha").glob("*.qml")), [])          # todas em ilha/telas
        citadas = set()
        for p in ("ilha", "controller", "model", "skills/_comum", "view", "docs"):
            for a in (RAIZ / p).rglob("*"):
                if a.suffix not in (".py", ".qml", ".md"):
                    continue
                for pasta, nome in re.findall(r"((?:[\w.]+/)*)\b([A-Z]\w*\.qml)\b", a.read_text(encoding="utf-8")):
                    citadas.add(nome)
                    with self.subTest(arquivo=a.relative_to(RAIZ).as_posix(), tela=pasta + nome):
                        self.assertTrue((TELAS / nome).is_file())
                        self.assertIn(pasta, ("", "telas/", "ilha/telas/"))
        self.assertGreater(len(citadas), 15)
        from controller.painel import APPS
        for app in set(APPS) - {"monitor", "relogio"}:                     # estes dois não são janelas de app
            self.assertTrue((TELAS / f"App{app.capitalize()}.qml").is_file(), app)

    def test_figura_citada_numa_tela_existe(self):
        for a in TELAS.glob("*.qml"):
            for pasta in re.findall(r'"((?:\.\./)*[\w/]+/)" \+', a.read_text(encoding="utf-8")):
                self.assertTrue((TELAS / pasta).is_dir(), (a.name, pasta))
        self.assertIn('"../relogios/"', (TELAS / "PaginaRelogio.qml").read_text(encoding="utf-8"))

    def test_todo_arquivo_citado_existe(self):
        """Os caminhos nos comentários, no manual e nos .bat, depois de uma mudança de pasta."""
        padrao = re.compile(r"\b(?:model|controller|view|voz|ilha|ferramentas|recursos)[/\\][\w./\\-]+\.(?:py|svg|ps1|ico)\b")
        for a in [*RAIZ.glob("*.*"), *(b for p in ("model", "controller", "view", "voz", "ilha", "skills/_comum", "ferramentas", "docs") for b in (RAIZ / p).rglob("*"))]:
            if a.suffix in (".py", ".qml", ".md", ".bat", ".ps1", ".txt"):
                for caminho in padrao.findall(a.read_text(encoding="utf-8-sig")):
                    with self.subTest(arquivo=a.relative_to(RAIZ).as_posix(), caminho=caminho):
                        self.assertTrue((RAIZ / caminho.replace("\\", "/")).is_file())


if __name__ == "__main__":
    unittest.main()
