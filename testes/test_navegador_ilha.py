"""Testes do navegador da ilha (ilha/janela_navegador.py): a janela e o Chromium de verdade, com um site de mentira neste PC.
Com CAPTURAS=<pasta> no ambiente, guarda uma imagem de cada tela.
Rode na pasta do projeto:  python testes/test_navegador_ilha.py -v"""
import http.server
import os
import sys
import threading
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "testes"), str(RAIZ / "ilha")]
from test_whatsapp import ComJanela, janela_whatsapp  # noqa: E402  (prepara o WebEngine antes do QApplication)

if janela_whatsapp is not None:
    import janela_navegador
TEM = janela_whatsapp is not None and janela_whatsapp.temWebEngine()
CAPTURAS = os.environ.get("CAPTURAS")


class Site(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        class Pedidos(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                nome = self.path.strip("/") or "inicio"
                corpo = (f"<!doctype html><title>Página {nome}</title><meta name=viewport content='width=device-width'><body style='font:16px sans-serif;margin:24px'>"
                         f"<h1>{nome}</h1><p>Um texto qualquer.</p><a id=a href='/outra' target=_blank style='position:absolute;left:0;top:200px;width:300px;height:60px'>abrir em outra aba</a>"
                         + ("<script>window.open('/sozinha')</script>" if nome == "popup" else "")).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def log_message(self, *a):
                pass
        super().__init__(("127.0.0.1", 0), Pedidos)
        threading.Thread(target=self.serve_forever, daemon=True).start()


@unittest.skipIf(janela_whatsapp is None, "sem PySide6")
class ComNavegador(ComJanela):
    def montar(self, web):
        self.enviados, self.problemas = [], []
        self.motor, self.p, self.j = janela_navegador.criar(self.pasta / "x.json", web, pasta=self.pasta / "perfil")
        self.motor.warnings.connect(lambda l: self.problemas.extend(a.toString() for a in l))
        self.p.enviar = lambda acao, dados=None: self.enviados.append((acao, dados.toVariant() if hasattr(dados, "toVariant") else dados))
        self.fechou = []
        self.p.encerrar = lambda: self.fechou.append(1)
        self.j.setProperty("encaixada", True)
        self.j.resize(474, 552)
        self.j.show()
        self.girar(0.2)

    def foto(self, nome):
        if CAPTURAS:
            self.girar(0.6)
            self.j.grabWindow().save(str(Path(CAPTURAS) / f"navegador_{nome}.png"))

    def pagina(self):
        return self.j.property("pagina")

    def espera(self, titulo):
        self.assertTrue(self.girar(15, lambda: self.pagina().property("titulo") == titulo and not self.pagina().property("carregando")), self.pagina().property("titulo"))


class TesteSemWebEngine(ComNavegador):
    def test_manda_para_o_edge(self):
        self.montar(False)
        self.p.recebido.emit("NAVEGADOR_ABRIR", {"url": "https://github.com/"})
        self.assertEqual(self.enviados, [("NAVEGADOR_EDGE", {"url": "https://github.com/"})])
        self.foto("sem_webengine")
        self.desmontar()

    def test_a_barra_de_endereco(self):
        self.montar(False)
        for texto, url in (("github.com", "https://github.com"), ("https://a.com/x?y=1", "https://a.com/x?y=1"), ("127.0.0.1:80/x", "http://127.0.0.1:80/x"),
                           ("123milhas.com.br", "https://123milhas.com.br"), ("localhost:8000", "http://localhost:8000"), ("previsão do tempo", "https://www.google.com/search?q=previs%C3%A3o+do+tempo"), ("file:///C:/Windows", None), ("javascript:alert(1)", None),
                           ("chrome://settings", None), ("eu@casa.com", None), ("3.14", None)):
            achado = self.p.paraEndereco(texto).toString(self.p.paraEndereco(texto).ComponentFormattingOption.FullyEncoded)
            self.assertTrue(achado == url if url else achado.startswith("https://www.google.com/search?q="), (texto, achado))
        self.desmontar()


@unittest.skipUnless(TEM, "sem o PySide6-WebEngine")
class TesteNavegador(ComNavegador):
    def setUp(self):
        super().setUp()
        self.site = Site()
        self.addCleanup(self.site.server_close)
        self.addCleanup(self.site.shutdown)
        self.url = f"http://127.0.0.1:{self.site.server_address[1]}/"

    def test_navegar_abas_e_voltar(self):
        self.montar(True)
        self.assertFalse(self.pagina().property("podeVoltar"))
        self.foto("vazio")
        self.j.ir(self.url + "um")
        self.espera("Página um")
        self.assertEqual(self.achar("endereco").property("text"), self.url + "um") if not self.achar("endereco").property("activeFocus") else None
        self.foto("pagina")
        self.j.ir(self.url + "dois")
        self.espera("Página dois")
        self.clicar("paginaVoltar")
        self.espera("Página um")
        self.clicar("paginaAvancar")
        self.espera("Página dois")
        self.p.recebido.emit("NAVEGADOR_ABRIR", {"url": self.url + "tres"})            # o que o agente abre não apaga a página em uso
        self.espera("Página tres")
        self.assertEqual(self.j.property("atual"), 1)
        self.foto("abas")
        self.clicar("abrirNoEdge")
        self.assertEqual(self.enviados[-1], ("NAVEGADOR_EDGE", {"url": self.url + "tres"}))
        self.j.fecharAba(0)
        self.girar(0.2)
        self.assertEqual((self.j.property("atual"), self.pagina().property("titulo")), (0, "Página tres"))
        self.assertEqual(self.fechou, [])
        self.j.fecharAba(0)
        self.assertEqual(self.fechou, [1])
        self.desmontar()

    def test_janela_nova_vira_aba_so_com_o_clique(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        self.montar(True)
        self.j.ir(self.url + "popup")
        self.espera("Página popup")
        self.girar(0.5)
        self.assertEqual(self.j.property("atual"), 0)                                 # window.open sem clique: bloqueado
        topo = int(self.achar("inicioDoNavegador").parentItem().y())
        QTest.mouseClick(self.j, Qt.LeftButton, Qt.NoModifier, QPoint(60, topo + 230))
        self.assertTrue(self.girar(10, lambda: self.j.property("atual") == 1))
        self.espera("Página outra")
        self.desmontar()

    def test_so_paginas_da_internet(self):
        self.montar(True)
        self.j.ir(self.url)
        self.espera("Página inicio")
        for ruim in ("file:///etc/passwd", "chrome://version"):
            self.p.recebido.emit("NAVEGADOR_ABRIR", {"url": ruim})
            self.girar(0.8)
            self.assertEqual(self.pagina().property("titulo"), "")
            self.assertEqual(self.pagina().property("endereco"), "")
        self.desmontar()


if __name__ == "__main__":
    unittest.main()
