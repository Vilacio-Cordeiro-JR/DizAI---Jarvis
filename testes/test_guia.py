"""Primeiros passos: a lista de contas e programas, os links, o estado de cada um e a página no painel. Sem internet e sem abrir navegador.
Rode na pasta do projeto:  python testes/test_guia.py -v
Com CAPTURAS=<pasta>, guarda também as imagens da tela."""
import json
import os
import re
import sys
import tempfile
import time
import unittest
import urllib.parse
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills"), str(RAIZ / "testes"), str(RAIZ / "ilha")]
from controller import painel  # noqa: E402
from model import guia  # noqa: E402
from test_bandeja import Base as BasePainel  # noqa: E402

TOKENS = {"repos": "", "notificacoes": ""}


def simular(groq="falta a chave", gemini=False, claude=None, logado=None, contas=(), tokens=TOKENS, voz=None, presentmon=None, eco=True, principal="local"):
    """O PC de mentira: nada instalado e nada ligado, menos o que for dito."""
    ilha = NS(groq=NS(problema=lambda: groq), gemini=NS(resumo=lambda: {"temChave": gemini}, problema=lambda: None),
              claude=mock.Mock(comando=lambda: claude, logado=logado, _consultando=False),
              email=NS(correio=NS(contas=lambda: list(contas))), github=NS(github=NS(estado=lambda: {"contas": tokens})),
              whatsapp=NS(falta=lambda: None), memoria=NS(embutir=NS(modelo="embeddinggemma:300m")), midia=NS(_ffmpeg=lambda: ""),
              voz=NS(resumo=lambda: {"faltam": [], "baixando": None, "instalada": False, "ligada": False, **(voz or {})}))
    config = {"llm": {"local": {"url": "http://127.0.0.1:9/v1", "modelo": "qwen3.5-dizai"}, "nuvem": {"url": "https://api.groq.com/openai/v1"}}}
    return ilha, NS(c={"lhm": "http://127.0.0.1:9/data.json"}), config, NS(cerebro=NS(modoEco=eco), modeloPrincipal=principal)


NADA = {"ollama": None, "lhm": False, "claude": ""}


class TesteLinks(unittest.TestCase):
    def test_so_https_e_so_os_dominios_da_lista(self):
        urls = [url for s in guia.SERVICOS for _, url, _ in s["links"]]
        self.assertTrue(all(s["links"] for s in guia.SERVICOS))
        for url in urls:
            self.assertEqual(guia.validar(url), url)
            self.assertTrue(url.startswith("https://"), url)
        self.assertEqual({urllib.parse.urlsplit(u).netloc for u in urls} | {"support.google.com"}, set(guia.DOMINIOS))      # nenhum domínio sobra

    def test_link_de_fora_e_recusado(self):
        for url in ("http://ollama.com/download/windows", "https://ollama.com.mau.com/download/windows", "https://mau.com/", "https://ollama.com@mau.com/",
                    "https://github.com/mau/programa/releases", "https://ollama.com:444/download/windows", "file:///C:/x.exe", "javascript:alert(1)", "", None):
            with self.assertRaises(ValueError, msg=url):
                guia.validar(url)
        with mock.patch.dict(guia.POR_ID["ollama"], links=[("x", "https://mau.com/x.exe", "")]), self.assertRaises(ValueError):
            guia.abrir("ollama", 0, abridor=self.fail)

    def test_abrir_pelo_numero(self):
        abertos = []
        self.assertTrue(guia.abrir("groq", 1, abridor=lambda u: abertos.append(u) or True))
        self.assertEqual(abertos, ["https://console.groq.com/docs/rate-limits"])
        for id, n in (("groq", 9), ("groq", -1), ("groq", True), ("groq", None), ("groq", "0"), ("sumiu", 0), (None, 0), ([], 0), ("https://mau.com", 0)):
            with self.assertRaises(ValueError, msg=(id, n)):
                guia.abrir(id, n, abridor=self.fail)

    def test_o_bat_indica_o_mesmo_python_do_guia(self):
        python = next(s for s in guia.SERVICOS if s["id"] == "python")
        self.assertIn(f" {python['links'][0][1]}\r\n".encode(), (RAIZ / "ABRIR_AGENTE.bat").read_bytes())

    def test_os_links_das_outras_telas_sao_os_mesmos_sites(self):
        for nome in ("EmailNovaConta.qml", "GithubAjustes.qml"):
            for url in re.findall(r'pagina: "(https?://[^"]+)"', (RAIZ / "ilha" / "telas" / nome).read_text(encoding="utf-8")):
                self.assertIn(urllib.parse.urlsplit(url).netloc, guia.DOMINIOS, nome)
                if nome == "GithubAjustes.qml":
                    self.assertEqual(guia.validar(url), url)


class TesteLista(unittest.TestCase):
    def test_cada_servico_diz_tudo(self):
        self.assertEqual(set(guia.CONFERIR), set(guia.POR_ID))
        self.assertEqual(len(guia.POR_ID), len(guia.SERVICOS))
        for s in guia.SERVICOS:
            for campo in ("nome", "para", "sem", "custo", "passos", "onde", "segredo", "sai"):
                self.assertTrue(s[campo], (s["id"], campo))
            self.assertIn(s["grupo"], [g for g, *_ in guia.GRUPOS])
            d = s["destino"]
            self.assertTrue(d is None or {"aba", "app", "ilha"} & set(d), s["id"])
            self.assertTrue(d is None or "app" not in d or "abrir" in painel.APPS[d["app"]], s["id"])

    def test_o_manual_tem_todos(self):
        texto = guia.markdown()
        for s in guia.SERVICOS:
            self.assertIn(f"### {s['nome']}\n", texto)
            for _, url, _ in s["links"]:
                self.assertIn(f"]({url}) (conferido em {guia.CONFERIDO}", texto)


class TesteEstados(unittest.TestCase):
    def setUp(self):
        for alvo, nome, valor in ((guia.fps, "acharPresentMon", lambda: None), (guia.os.path, "lexists", lambda p: False)):
            t = mock.patch.object(alvo, nome, valor)
            t.start()
            self.addCleanup(t.stop)

    def ver(self, visto=NADA, **pc):
        return guia.paraTela(*simular(**pc), visto)

    def estado(self, id, visto=NADA, **pc):
        return self.ver(visto, **pc)["estados"][id]["estado"]

    def test_pc_vazio(self):
        t = self.ver()
        self.assertEqual({id for id, e in t["estados"].items() if e["estado"] == "falta"}, {"ollama", "groq", "gemini"})
        self.assertEqual({id for id, e in t["estados"].items() if e["estado"] == "pronto"}, {"python"})
        self.assertEqual((t["novo"], t["cerebro"], t["prontos"], t["total"]), (True, False, 1, len(guia.SERVICOS)))
        self.assertIn("Falta um cérebro", t["resumo"])

    def test_antes_de_olhar_nao_diz_que_falta(self):
        t = self.ver(None)
        self.assertEqual((t["estados"]["ollama"]["estado"], t["estados"]["lhm"]["estado"], t["novo"]), ("conferindo", "conferindo", False))
        self.assertIn("Conferindo", t["resumo"])

    def test_um_cerebro_basta(self):
        for pc, visto in (({"groq": None}, NADA), ({"gemini": True}, NADA), ({"claude": ["claude"], "logado": True}, NADA),
                          ({}, {**NADA, "ollama": ["qwen3.5:9b"]})):
            t = self.ver(visto, eco=False, **pc)
            self.assertNotIn("falta", [e["estado"] for e in t["estados"].values()], pc)
            self.assertEqual((t["cerebro"], t["novo"]), (True, False))
            self.assertIn("essencial está pronto", t["resumo"])
        self.assertIn("ainda não usa nenhum", self.ver({**NADA, "ollama": ["qwen3.5:9b"]})["resumo"])       # pronto, mas em modo eco
        self.assertIn("essencial está pronto", self.ver(gemini=True, principal="gemini")["resumo"])

    def test_ollama_sem_o_modelo(self):
        e = self.ver({**NADA, "ollama": ["llama3.2"]})["estados"]
        self.assertEqual(e["ollama"]["estado"], "falta")
        self.assertIn("ollama pull qwen3.5:9b", e["ollama"]["detalhe"])
        self.assertIn("ollama pull embeddinggemma:300m", e["memoria"]["detalhe"])
        self.assertEqual(self.estado("memoria", {**NADA, "ollama": ["embeddinggemma:300m"]}), "pronto")

    def test_claude(self):
        self.assertEqual(self.estado("claude", claude=["claude"], logado=False), "opcional")
        self.assertEqual(self.estado("claude", {**NADA, "claude": "conferindo"}, claude=["claude"]), "conferindo")
        self.assertFalse(self.ver({**NADA, "claude": "conferindo"}, claude=["claude"])["novo"])      # ainda pode ser que haja conta
        self.assertIn("não consegui conferir", self.ver(claude=["claude"])["estados"]["claude"]["detalhe"])

    def test_contas(self):
        contas = [{"tipo": "imap", "servico": "gmail", "endereco": "ana@exemplo.com"}, {"tipo": "imap", "servico": "outro"}, {"tipo": "microsoft"}]
        t = self.ver(contas=contas, tokens={"repos": "ana", "notificacoes": ""})
        self.assertEqual([t["estados"][i]["estado"] for i in ("gmail", "outlook", "outros_emails", "cloudflare", "github")],
                         ["pronto", "pronto", "pronto", "opcional", "pronto"])
        self.assertNotIn("ana", json.dumps(t["estados"]))

    def test_um_erro_nao_esconde_os_outros(self):
        ilha, *resto = simular(groq=None)
        ilha.email.correio.contas = mock.Mock(side_effect=PermissionError("OneDrive"))
        t = guia.paraTela(ilha, *resto, NADA)
        self.assertEqual((t["estados"]["gmail"]["estado"], t["estados"]["groq"]["estado"]), ("opcional", "pronto"))
        self.assertIn("Não consegui conferir", t["estados"]["gmail"]["detalhe"])

    def test_olhar_nao_abre_login_e_so_confere_o_claude_sem_conta(self):
        for logado, vezes in ((None, 1), (False, 1), (True, 0)):
            ilha, monitor, config, _ = simular(claude=["claude"], logado=logado)
            vistos = []
            with mock.patch.object(guia.modelos, "locais", return_value=["qwen3.5:9b"]):
                guia.olhar(ilha, monitor, config, vistos.append)
            self.assertEqual(ilha.claude.atualizar.call_count, vezes)
            ilha.claude.entrar.assert_not_called()
            self.assertEqual((vistos[-1]["ollama"], vistos[-1]["lhm"], vistos[-1]["claude"]), (["qwen3.5:9b"], False, ""))
        with mock.patch.object(guia.modelos, "locais", side_effect=OSError):
            self.assertIsNone(guia.olhar(*simular()[:3])["ollama"])


class TestePainel(BasePainel):
    def fazer(self, acao, **dados):
        enviados = []
        with mock.patch.object(self.p.ilha.ponte, "avisarPainel", lambda a, d=None: enviados.append((a, d))):
            self.p.ACOES[acao](self.p, dados)
        return dict(enviados)

    def test_as_acoes_e_nenhum_segredo(self):
        self.config["gemini"]["chave"] = "outra-secreta"
        p = self.abrir()
        texto = json.dumps(p.ESTADOS["GUIA"](p))
        self.assertNotIn("secreta", texto)
        self.assertNotIn("https://", texto)                    # a tela não recebe endereços
        self.assertEqual(p._guia()["estados"]["groq"]["estado"], "pronto")
        with mock.patch.object(guia.webbrowser, "open") as navegador:
            self.fazer("GUIA_ABRIR", id="ollama", link=0)
            navegador.assert_called_once_with("https://ollama.com/download/windows")
            for ruim in ({"id": "https://mau.com", "link": 0}, {"id": "ollama", "link": "https://mau.com"}, {}):
                self.assertEqual(self.fazer("GUIA_ABRIR", **ruim)["AVISO"]["nivel"], "erro", ruim)
            navegador.assert_called_once()
            navegador.return_value = False
            self.assertIn("navegador", self.fazer("GUIA_ABRIR", id="ollama", link=0)["AVISO"]["texto"])

    def test_configurar_leva_ao_app_ou_a_ilha(self):
        p = self.abrir()
        with mock.patch.object(p.ilha.email, "abrir") as email, mock.patch.object(p, "_mostrarIlha") as ilha:
            self.fazer("GUIA_CONFIGURAR", id="gmail")
            email.assert_called_once()
            ilha.assert_not_called()
            self.assertIn("aba Voz", self.fazer("GUIA_CONFIGURAR", id="voz")["AVISO"]["texto"])
            ilha.assert_called_once_with(True)
            self.assertEqual(p.ilha._abaPedida, "voz")              # a janela ainda não se ligou: a aba espera por ela
            with mock.patch.object(p.ilha.ponte, "temIlha", lambda: True), mock.patch.object(p.ilha.ponte, "avisar") as avisar:
                self.fazer("GUIA_CONFIGURAR", id="claude")
            avisar.assert_called_once_with("ABRIR", {"aba": "agente"})
            ilha.reset_mock()
            for id in ("ollama", "ffmpeg", "sumiu", None):
                self.assertEqual(self.fazer("GUIA_CONFIGURAR", id=id), {}, id)

    def test_conferir_manda_a_novidade(self):
        p = self.abrir()
        with mock.patch.object(guia, "olhar", lambda ilha, monitor, config, avisar: avisar({**NADA, "ollama": ["embeddinggemma:300m"]})):
            enviados = []
            with mock.patch.object(p.ilha.ponte, "avisarPainel", lambda a, d=None: enviados.append((a, d))):
                p.ACOES["GUIA_VER"](p, {})
                fim = time.time() + 5
                while not enviados and time.time() < fim:
                    time.sleep(0.02)
        self.assertEqual((enviados[0][0], enviados[0][1]["estados"]["memoria"]["estado"]), ("GUIA", "pronto"))


@unittest.skipIf(os.environ.get("SEM_QT"), "sem Qt")
class TesteTela(unittest.TestCase):
    def setUp(self):
        import PySide6.QtQuick  # noqa: F401
        from PySide6.QtWidgets import QApplication
        import painel_janela
        self.app = QApplication.instance() or QApplication([])
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.motor, self.ponte, self.janela = painel_janela.criar(Path(tmp.name) / "ponte.json")
        self.addCleanup(self.janela.close)
        self.avisos, self.enviados = [], []
        self.motor.warnings.connect(lambda lista: self.avisos.extend(a.toString() for a in lista))
        self.ponte.enviar = lambda acao, dados: self.enviados.append((acao, dados.toVariant()))
        for alvo, nome, valor in ((guia.fps, "acharPresentMon", lambda: None), (guia.os.path, "lexists", lambda p: False)):
            t = mock.patch.object(alvo, nome, valor)
            t.start()
            self.addCleanup(t.stop)

    def mandar(self, visto=NADA, **pc):
        self.ponte.recebido.emit("GUIA", json.loads(json.dumps(guia.paraTela(*simular(**pc), visto))))
        self.app.processEvents()

    def itens(self):
        pilha = [self.janela.contentItem()]          # o que nasce num Repeater não aparece no findChild
        while pilha:
            i = pilha.pop()
            yield i
            pilha += i.childItems()

    def achar(self, nome):
        return next((i for i in self.itens() if i.objectName() == nome), None)

    def clicar(self, nome):
        from PySide6.QtCore import QMetaObject
        botao = self.achar(nome)
        self.assertTrue(botao.property("ativo") and botao.isVisible(), nome)
        QMetaObject.invokeMethod(botao, "acionado")
        self.app.processEvents()

    def tamanho(self, w, h):
        self.janela.setProperty("width", w)
        self.janela.setProperty("height", h)
        self.janela.show()
        self.app.processEvents()

    def foto(self, nome):
        if pasta := os.environ.get("CAPTURAS"):
            from PySide6.QtTest import QTest
            QTest.qWait(250)
            self.assertTrue(self.janela.grabWindow().save(str(Path(pasta) / f"guia_{nome}.png")))

    def test_abre_sozinha_so_para_quem_nao_tem_nada(self):
        self.mandar(None)
        self.assertEqual(self.janela.property("aba"), "geral")
        self.mandar()
        self.assertEqual(self.janela.property("aba"), "guia")
        self.janela.setProperty("aba", "apps")
        self.mandar()
        self.assertEqual(self.janela.property("aba"), "apps")       # a pessoa já escolheu
        self.assertEqual(self.avisos, [])

    def test_com_cerebro_fica_na_geral(self):
        self.mandar(groq=None)
        self.assertEqual(self.janela.property("aba"), "geral")

    def test_os_botoes(self):
        self.tamanho(1000, 660)
        self.mandar()
        self.enviados.clear()
        self.clicar("site_ollama")
        self.assertEqual(self.enviados, [("GUIA_ABRIR", {"id": "ollama", "link": 0})])
        self.assertFalse(self.achar("link_groq_1").isVisible())
        self.clicar("passos_groq")
        self.clicar("link_groq_1")
        self.assertEqual(self.enviados[-1], ("GUIA_ABRIR", {"id": "groq", "link": 1}))
        self.mandar(groq=None)                                       # um estado novo não fecha o cartão aberto
        self.assertTrue(self.achar("link_groq_1").isVisible())
        self.assertEqual(self.achar("estado_groq").property("text"), "Pronto")
        self.assertIsNotNone(self.achar("configurar_ffmpeg"))
        self.assertFalse(self.achar("configurar_ffmpeg").isVisible())
        for id in ("gmail", "voz"):
            self.clicar("configurar_" + id)
            self.assertEqual((self.enviados[-1], self.janela.property("aba")), (("GUIA_CONFIGURAR", {"id": id}), "guia"))
        for id, aba in (("ollama", "modelos"), ("gemini", "modelos"), ("lhm", "apps"), ("spotify", "permissoes"), ("memoria", "memoria")):
            self.janela.setProperty("aba", "guia")
            self.app.processEvents()
            self.clicar("configurar_" + id)
            self.assertEqual(self.janela.property("aba"), aba)
        self.assertEqual(self.achar("paginaApps").property("aberto"), "monitor")
        self.assertEqual(self.avisos, [])

    def test_teclado(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        self.tamanho(820, 480)
        self.mandar()
        self.enviados.clear()
        self.achar("aba_registro").forceActiveFocus()
        pagina, vistos = self.achar("paginaGuia"), []
        for _ in range(12):
            QTest.keyClick(self.janela, Qt.Key_Tab)
            foco = self.janela.activeFocusItem()
            vistos.append(foco.objectName())
            y = foco.mapToItem(pagina, 0, 0).y()
            self.assertTrue(-1 <= y and y + foco.height() <= pagina.height() + 1, vistos)      # a página rola até o foco
        self.assertEqual(vistos[:4], ["site_ollama", "configurar_ollama", "passos_ollama", "site_groq"])
        self.achar("site_groq").forceActiveFocus()
        QTest.keyClick(self.janela, Qt.Key_Return)
        self.assertEqual(self.enviados[-1], ("GUIA_ABRIR", {"id": "groq", "link": 0}))

    def test_cabe_na_janela_minima(self):
        for nome, w, h in (("normal", 1000, 660), ("minima", 820, 480)):
            self.tamanho(w, h)
            self.mandar()
            self.janela.setProperty("aba", "guia")
            pagina = self.achar("paginaGuia")
            pagina.setProperty("contentY", 0)
            pagina.setProperty("abertos", {})
            self.app.processEvents()
            self.foto(nome)
            pagina.setProperty("abertos", {s["id"]: True for s in guia.SERVICOS})
            self.app.processEvents()
            for i in self.itens():
                if i.isVisible() and i.width() and self.dentro(i, pagina):
                    x = i.mapToItem(pagina, 0, 0).x()
                    self.assertTrue(x >= -1 and x + i.width() <= pagina.width() + 1, (nome, i.objectName(), i.property("text")))
                    if i.property("truncated"):
                        self.fail((nome, i.property("text")))
            self.foto(nome + "_aberto")
            for alvo in ("gmail", "whatsapp", "lhm"):
                pagina.setProperty("contentY", self.achar("guia_" + alvo).mapToItem(pagina.property("contentItem"), 0, 0).y() - 8)
                self.foto(f"{nome}_{alvo}")
        self.mandar(groq=None, gemini=True, eco=False, claude=["claude"], logado=True, contas=[{"tipo": "imap", "servico": "gmail"}],
                    tokens={"repos": "ana", "notificacoes": "ana"}, visto={"ollama": ["qwen3.5:9b", "embeddinggemma:300m"], "lhm": True, "claude": ""})
        pagina.setProperty("abertos", {})
        pagina.setProperty("contentY", 0)
        self.tamanho(1000, 660)
        self.foto("quase_pronto")
        self.assertEqual(self.avisos, [])

    @staticmethod
    def dentro(item, pai):
        while item and item != pai:
            item = item.parentItem()
        return bool(item)


if __name__ == "__main__":
    unittest.main()
