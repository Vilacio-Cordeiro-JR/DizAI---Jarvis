"""A ordem do desenho no Reator, no Triângulo e no Ultron: o fundo, os ponteiros e, por cima deles, o núcleo.
Rode na pasta do projeto:  python testes/test_nucleo_relogio.py"""
import os
import re
import sys
import unittest
from datetime import datetime
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ilha"))
from PySide6.QtGui import QColor, QImage, QPainter, QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
import overlay_relogio as o  # noqa: E402

COM_LUZ = [e for e, v in o.ESTILOS.items() if "luz" in v]
LADO = 432                                       # 4 pixels para cada unidade do mostrador
DEZ_E_OITO = datetime(2026, 1, 1, 10, 8, 35)


class TesteNucleo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def camada(self, estilo, nome, angulo=0):
        imagem = QImage(LADO, LADO, QImage.Format_ARGB32_Premultiplied)
        imagem.fill(0)
        p = QPainter(imagem)
        p.setTransform(QTransform().translate(LADO / 2, LADO / 2).scale(4, 4).rotate(angulo))
        o.camadas(estilo)[nome].render(p, o.QUADRADO)
        p.end()
        return imagem

    def relogio(self, estilo, anim="espera", **mais):
        w = o.Relogio()
        self.addCleanup(w.close)
        w.config.update(estilo=estilo, tamanho="G")
        w.peso = {k: float(k == anim) for k in w.peso}
        w.fase = 0.28                            # no pede, a luz no máximo
        for nome, valor in mais.items():
            setattr(w, nome, valor)
        return w

    def desenho(self, w, agora=DEZ_E_OITO):
        imagem = QImage(LADO, LADO, QImage.Format_ARGB32_Premultiplied)
        imagem.fill(QColor("#15181e"))
        p = QPainter(imagem)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(LADO / 2, LADO / 2)
        p.scale(4, 4)
        w.desenharRelogio(p, agora)
        p.end()
        return imagem

    def test_a_ordem_no_arquivo(self):
        """A miniatura do painel é o arquivo inteiro: quem vem depois fica por cima."""
        for estilo in COM_LUZ:
            nomes = re.findall(r'^<g id="(\w+)"', (RAIZ / "ilha" / "relogios" / f"{estilo}.svg").read_text(encoding="utf-8"), re.M)
            por_cima = o.ESTILOS[estilo]["luz"][2]
            self.assertIn("n", por_cima, estilo)
            for ponteiro in "hms":
                self.assertLess(nomes.index("fundo"), nomes.index(ponteiro), estilo)
                self.assertLess(nomes.index(ponteiro), nomes.index("pino"), estilo)
            for luz in [n for n in nomes if n not in ("fundo", "h", "m", "s", "pino")]:
                self.assertEqual(nomes.index(luz) > nomes.index("pino"), luz in por_cima, (estilo, luz))
            self.assertEqual(sum(n[0] == "a" for n in nomes), o.ESTILOS[estilo]["luz"][1], estilo)

    def test_os_ponteiros_nao_aparecem_no_nucleo(self):
        """O centro sai igual em qualquer hora."""
        def centro(w, agora):
            i = self.desenho(w, agora)
            return [i.pixel(LADO // 2 + x, LADO // 2 + y) for x in range(-24, 25, 4) for y in range(-24, 25, 4)]
        for estilo in COM_LUZ:
            for anim in ("espera", "pede"):
                w = self.relogio(estilo, anim)
                self.assertEqual(centro(w, DEZ_E_OITO), centro(w, datetime(2026, 1, 1, 6, 30, 12)), (estilo, anim))

    def test_a_ponta_dos_ponteiros_sai_do_nucleo(self):
        """Em qualquer hora sobra ponteiro para fora do núcleo, o minuto passa da hora, e a hora é a mais larga."""
        for estilo in ("reator", "triangulo"):
            pino = self.camada(estilo, "pino")
            sai = {}
            for nome in "hms":
                imagem = self.camada(estilo, nome)
                sai[nome] = min(y for y in range(LADO) if QColor.fromRgba(imagem.pixel(LADO // 2, y)).alpha() > 200)
                for angulo in range(0, 360, 5):
                    girado = self.camada(estilo, nome, angulo)
                    visivel = sum(girado.pixelColor(x, y).alpha() > 200 and pino.pixelColor(x, y).alpha() < 50
                                  for x in range(0, LADO, 4) for y in range(0, LADO, 4))      # em unidades quadradas do mostrador
                    self.assertGreater(visivel, {"h": 50, "m": 45, "s": 18}[nome], (estilo, nome, angulo))
            self.assertLess(sai["m"], sai["h"] - 24, estilo)                                  # 6 unidades, 5 pixels no tamanho P
            largura = {n: sum(self.camada(estilo, n).pixelColor(x, LADO // 2 - 100).alpha() > 200 for x in range(LADO)) for n in "hms"}
            self.assertGreater(largura["h"], 1.6 * largura["m"], estilo)
            self.assertGreater(largura["m"], 1.6 * largura["s"], estilo)

    def test_o_nucleo_acende(self):
        for estilo in COM_LUZ:
            w = self.relogio(estilo)
            for forca, camada in ((0.2, "apagado"), (1.0, "aceso")):
                w._luzes = lambda f=forca: {**{f"a{k}": 0.5 for k in range(9)}, "e": f, "n": f, "r": 0.5, "aura": 0.1}
                imagem = self.desenho(w)
                claro = sum(imagem.pixelColor(x, y).lightness() for x in range(176, 257, 2) for y in range(176, 257, 2))
                if camada == "aceso":
                    self.assertGreater(claro, antes * 1.05, estilo)
                antes = claro

    def test_a_marca_do_compromisso_por_cima_da_luz(self):
        for estilo in COM_LUZ:
            r = o.ESTILOS[estilo]["marca"]
            for anim in ("espera", "pede"):
                w = self.relogio(estilo, anim, proximo={"hora": "15:00", "hoje": True})
                onde = LADO // 2 + round((r + 3) * 4), LADO // 2
                self.assertEqual(self.desenho(w).pixelColor(*onde).name(), "#ff8a3d", (estilo, anim))
                w.config["marcar"] = False
                self.assertNotEqual(self.desenho(w).pixelColor(*onde).name(), "#ff8a3d", (estilo, anim))

    def test_o_cronometro_por_cima_do_nucleo(self):
        """O quadro dos números é o mesmo com o núcleo quase apagado ou aceso."""
        for estilo in COM_LUZ:
            w, quadros = self.relogio(estilo, crono={"estado": "pausado", "antes": 754.0, "desde": 0}), []
            for forca in (0.2, 1.0):
                w._luzes = lambda f=forca: {**{f"a{k}": 0.5 for k in range(9)}, "e": f, "n": f, "r": 0.5, "aura": 0.1}
                quadros.append(self.desenho(w))
            pior = max(abs(quadros[0].pixelColor(x, y).lightness() - quadros[1].pixelColor(x, y).lightness())
                       for x in range(LADO // 2 - 68, LADO // 2 + 69, 3) for y in range(LADO // 2 + 52, LADO // 2 + 105, 3))
            self.assertLess(pior, 25, estilo)                                                 # o quadro é quase opaco
            self.assertGreater(max(quadros[1].pixelColor(x, LADO // 2 + 78).lightness() for x in range(LADO // 2 - 68, LADO // 2 + 69)), 240)


if __name__ == "__main__":
    unittest.main()
