"""Testes do navegador do Jarvis (model/apps/navegador.py) com um lançador FALSO: nada abre de verdade.
Rode na pasta do projeto:  python testes/test_navegador.py -v"""
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

from test_github import ComGithub
from test_skills_pc import contexto_agente, controle, f
from test_correio import PonteFalsa
from _comum import janelas
from controller.caixa_github import CaixaGithub
from controller.painel import Painel
from controller.ponte_local import ACOES_DOS_APPS
from model.apps import navegador
from model.email.correio_base import Falhou

EDGE = r"C:\Edge\msedge.exe"
RUINS = ("-x", "--app=https://a.com", "file:///C:/x", "javascript:alert(1)", "edge://settings", "ftp://a.com", "github.com", "https://", "https://banana",
         "https://eu:senha@github.com/", "https://github.com@mau.com/", "https://github.com\\@mau.com/", "https://-a.com", "https://a.com/x y",
         "https://a.com/\n--x", "https://a.com/\x00", "https://a.com/\u202e", " https://a.com", "https://a.com:x/", "https://a.com/" + "x" * 2000)


class ComNavegador(ComGithub):
    def setUp(self):
        super().setUp()
        self.abertos, self.doPadrao, self.edge = [], [], EDGE
        self.trocar(navegador, "_edge", lambda: self.edge)
        self.trocar(navegador, "subprocess", types.SimpleNamespace(DEVNULL=-3, Popen=self.lancar))
        self.trocar(navegador, "webbrowser", types.SimpleNamespace(open=lambda url, new=0: self.doPadrao.append(url) or True))
        self.trocar(navegador, "processos", lambda: {4242})
        self.trocar(janelas, "_visiveis", lambda: [])
        self.trocar(janelas.time, "sleep", lambda s: None)

    def lancar(self, comando, **k):
        self.assertIsInstance(comando, list)
        self.assertNotIn("shell", k)
        self.abertos.append(comando)


class TestNavegador(ComNavegador):
    def test_so_o_perfil_do_jarvis(self):
        self.assertEqual((navegador.abrir("https://github.com/eu/casa"), navegador.abrir()), ("", ""))
        pagina, normal = self.abertos
        self.assertEqual(pagina[-1], "--app=https://github.com/eu/casa")
        self.assertEqual(normal[-2:], ["--new-window", "https://github.com/"])
        for comando in self.abertos:
            self.assertEqual(comando[:2], [EDGE, f"--user-data-dir={Path.home() / '.dizai' / 'navegador'}"])
            self.assertIn("--disable-features=msImplicitSignin", comando)          # sem a conta do Windows
            self.assertIn("--disable-sync", comando)
            self.assertFalse([a for a in comando if "remote-debugging" in a or "no-sandbox" in a or "disable-web-security" in a])
        self.assertEqual(self.doPadrao, [])

    def test_endereco_perigoso(self):
        for url in RUINS:
            with self.assertRaises(Falhou, msg=url):
                navegador.abrir(url)
        self.assertEqual((self.abertos, self.doPadrao), ([], []))
        for url in ("https://github.com", "http://a.com:8080/x?y=1#z", "https://github.com/eu/casa/blob/main/a%20b.md"):
            self.assertEqual(navegador.validar(url), url)

    def test_sem_o_edge(self):
        self.edge = None
        self.assertIn("no seu navegador", navegador.abrir("https://github.com/eu"))
        self.edge = EDGE
        navegador.subprocess.Popen = mock.Mock(side_effect=OSError)
        self.assertIn("no seu navegador", navegador.abrir())
        self.assertEqual(self.doPadrao, ["https://github.com/eu", "https://github.com/"])
        navegador.webbrowser.open = lambda *a, **k: False
        self.assertIn("nenhum navegador", navegador.abrir())

    def test_no_painel(self):
        avisos = []
        painel = types.SimpleNamespace(ilha=None, _aviso=lambda texto, nivel="ok": avisos.append(texto))
        Painel._abrirApp(painel, {"app": "navegador"})
        self.assertEqual((self.abertos[0][-1], avisos), ("https://github.com/", []))
        self.edge = None
        Painel._abrirApp(painel, {"app": "navegador"})
        self.assertIn("no seu navegador", avisos[0])


class TestSkill(ComNavegador):
    def setUp(self):
        super().setUp()
        self.abrir = f("abrirNoNavegador")

    def test_paginas_do_github(self):
        self.assertIn("Abri https://github.com/ ", self.abrir())
        self.abrir(endereco="github.com/eu/casa/issues/3")
        self.abrir("eu/casa")
        self.assertEqual([c[-1] for c in self.abertos], ["--app=https://github.com/" + r for r in ("", "eu/casa/issues/3", "eu/casa")])
        for args in ({"endereco": "https://mau.com"}, {"endereco": "https://github.com.mau.com/"}, {"endereco": "https://github.com@mau.com"},
                     {"endereco": "file:///C:/x"}, {"repositorio": "eu/.."}, {"repositorio": "a/b/c"}, {"repositorio": "-x"}):
            self.assertTrue(self.abrir(**args).startswith("Não fiz"), args)
        self.assertEqual(len(self.abertos), 3)

    def test_so_o_nome_do_repositorio(self):
        self.assertIn("dono/nome", self.abrir("casa"))
        self.assertEqual(self.abertos, [])
        self.ligar("ver")
        self.abrir("Casa")
        self.abrir("fechado")                                  # não está liberado: abre a página da conta, sem consultar nem dizer nada dele
        self.assertEqual([c[-1] for c in self.abertos], ["--app=https://github.com/eu/Casa", "--app=https://github.com/eu/fechado"])
        self.assertEqual(self.api.pedidos, [])

    def test_so_quem_esta_neste_pc(self):
        contexto_agente.local.set(False)                       # o autor de fora está na lista dos permitidos, e mesmo assim não
        self.assertIn("neste PC", self.abrir("eu/casa"))
        contexto_agente.local.set(True)
        controle.salvarConfig({"ativo": False})
        self.assertIn("desligado", self.abrir("eu/casa"))
        self.assertEqual(self.abertos, [])

    def test_vai_para_a_frente(self):
        focadas = []
        self.trocar(janelas, "_visiveis", lambda: [1, 2, 3])
        self.trocar(janelas, "_titulo", lambda h: "" if h == 2 else "x")
        self.trocar(janelas, "_processo", lambda h: (4242 if h > 1 else 7, "msedge"))
        self.trocar(janelas, "focar", lambda j: focadas.append(j.hwnd))
        self.abrir()
        self.assertEqual(focadas, [3])

    @unittest.skipUnless(sys.platform == "win32", "só no Windows")
    def test_as_skills_nao_veem_a_janela_dele(self):
        self.trocar(janelas, "_visiveis", lambda: [1, 2])
        self.trocar(janelas, "_titulo", lambda h: f"janela {h}")
        self.trocar(janelas, "_classe", lambda h: "x")
        self.trocar(janelas, "_processo", lambda h: (4242 if h == 1 else 7, "msedge"))
        self.assertEqual([j.titulo for j in janelas.janelas()], ["janela 2"])
        u = mock.Mock()
        u.GetWindowThreadProcessId.side_effect = lambda janela, pid: setattr(pid._obj, "value", 4242)
        with mock.patch.object(controle.ctypes, "WinDLL", lambda nome: u):
            for ponto in ((5, 5), None):
                with self.assertRaises(controle.Bloqueado):
                    controle.naoMexerEmMim(ponto)


class TestBotoesDoGithub(ComNavegador):
    def test_na_caixa(self):
        ponte = PonteFalsa()
        caixa = CaixaGithub(ponte, lambda: None, self.g)
        self.assertIn("GITHUB_ABRIR", ACOES_DOS_APPS)
        for ruim in ("https://mau.com/", "https://github.com.mau.com/", "http://github.com/x", "https://github.com/\n--x", None):
            caixa._rodar(caixa.PEDIDOS["GITHUB_ABRIR"], "GITHUB_ABRIR", {"pagina": ruim} if ruim else {})
            self.assertEqual(ponte.esperar("GITHUB_FALHOU"), {"acao": "GITHUB_ABRIR"})
        self.assertEqual(self.abertos, [])
        ponte.mandados.clear()
        caixa._rodar(caixa.PEDIDOS["GITHUB_ABRIR"], "GITHUB_ABRIR", {"pagina": "https://github.com/eu/casa"})
        self.assertEqual((self.abertos[0][-1], ponte.mandados), ("--app=https://github.com/eu/casa", []))

    def test_na_janela(self):
        import PySide6.QtQuick  # noqa: F401
        from PySide6.QtCore import QMetaObject
        from PySide6.QtWidgets import QApplication
        import app_janela
        app = QApplication.instance() or QApplication([])
        self.motor, ponte, janela = app_janela.criar(self.pasta / "ponte.json", "github")
        self.addCleanup(delattr, self, "motor")
        enviados = []
        ponte.enviar = lambda acao, dados: enviados.append((acao, dados.toVariant()))
        janela.show()

        def achar(nome, onde=None):
            onde = onde or janela.contentItem()
            return onde if onde.objectName() == nome else next((x for x in (achar(nome, i) for i in onde.childItems()) if x), None)

        def abriu(nome):
            app.processEvents()
            QMetaObject.invokeMethod(achar(nome), "acionado")
            self.assertEqual(enviados[-1][0], "GITHUB_ABRIR")
            return enviados[-1][1]["pagina"]
        ponte.recebido.emit("GITHUB_ESTADO", {"contas": {"repos": "", "notificacoes": ""}, "acessos": {}, "notificacoes": False, "nuvem": False})
        paginas = [abriu("pagina_repos"), abriu("pagina_notificacoes")]
        ponte.recebido.emit("GITHUB_ESTADO", {"contas": {"repos": "eu", "notificacoes": "eu"}, "acessos": {}, "notificacoes": False, "nuvem": False})
        aviso = {"id": "7", "nova": True, "titulo": "t", "repo": "eu/casa", "tipo": "Issue", "motivo": "m", "data": "2026-12-20T10:00:00Z", "pagina": "https://github.com/eu/casa/issues/7"}
        ponte.recebido.emit("GITHUB_NOTIFICACOES", {"itens": [aviso], "mais": False, "numero": 1, "pedido": janela.property("pedido")})
        ponte.recebido.emit("GITHUB_REPOS", {"lista": [{"nome": "eu/casa", "privado": True, "descricao": "", "data": "2026-12-20T10:00:00Z", "pagina": "https://github.com/eu/casa"}], "cortado": False})
        janela.setProperty("aba", "notificacoes")
        self.assertEqual(abriu("abrir_7"), aviso["pagina"])
        janela.setProperty("aba", "repos")
        self.assertEqual(abriu("abrir_eu/casa"), "https://github.com/eu/casa")
        for pagina in paginas:
            self.assertTrue(navegador.validar(pagina).startswith("https://github.com/settings/"))
        janela.close()


if __name__ == "__main__":
    unittest.main()
