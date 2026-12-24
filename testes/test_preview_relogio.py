# As miniaturas dos estilos do relógio, em Painel > Apps > Relógio.  Rodar: python testes/test_preview_relogio.py
import subprocess
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
# num processo só do painel: o overlay_relogio importa o QtSvg e esconderia a falta dele
CODIGO = """
import sys
sys.path.insert(0, sys.argv[1])
import painel_janela
from PySide6.QtGui import QImage
for arquivo in sys.argv[2:]:
    assert not QImage(arquivo).isNull(), arquivo
"""


class TestePreview(unittest.TestCase):
    def test_o_painel_abre_os_mostradores(self):
        svgs = [str(a) for a in sorted((RAIZ / "ilha" / "relogios").glob("*.svg"))]
        self.assertEqual(len(svgs), 8)
        r = subprocess.run([sys.executable, "-c", CODIGO, str(RAIZ / "ilha"), *svgs], capture_output=True, text=True, errors="replace", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
