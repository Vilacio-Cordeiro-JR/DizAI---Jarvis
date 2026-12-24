"""Os apps por cima do painel da ilha: o agente, a ponte, a ilha e a janela do app são os de verdade, tudo offscreen.
Com CAPTURAS=<pasta> no ambiente, guarda uma imagem de cada tela.
Rode na pasta do projeto:  python testes/test_apps_na_ilha.py -v"""
import os
import subprocess
import sys
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":          # sem janela, o Qt não acha as fontes do Windows, e os textos saem largos demais
    os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"))
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "testes"), str(RAIZ / "ilha"), str(RAIZ / "skills")]
import PySide6.QtQuick  # noqa: E402,F401
from PySide6.QtCore import QMetaObject, QObject, QRect, Qt, qInstallMessageHandler  # noqa: E402
from PySide6.QtGui import QImage, QPainter, QRegion  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
import app_janela  # noqa: E402
import ilha  # noqa: E402
import janela_whatsapp  # noqa: E402
import overlay_relogio  # noqa: E402
from controller import controlador_ilha  # noqa: E402
from controller import relogio as modRelogio  # noqa: E402
from controller.caixa_whatsapp import CaixaWhatsapp  # noqa: E402
from model.apps import agenda, navegador  # noqa: E402
from test_bandeja import Base  # noqa: E402
from test_ilha import IlhaFalsa, chaveDe  # noqa: E402

TELA = QRect(0, 0, 1360, 768)


class TesteNaIlha(Base):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        super().setUp()
        self.problemas = []
        antigo = qInstallMessageHandler(lambda tipo, onde, texto: self.problemas.append(texto))
        self.addCleanup(qInstallMessageHandler, antigo)
        for nome in ("ARQUIVO", "ANOTACOES"):
            self.trocar(agenda, nome, self.pasta / f"{nome}.json")
        self.tela = QRect(TELA)
        tela = mock.Mock(primaryScreen=lambda: NS(availableGeometry=lambda: self.tela), platformName=lambda: "offscreen")
        self.trocar(ilha, "QGuiApplication", tela)
        self.trocar(overlay_relogio, "QGuiApplication", tela)
        self.saidas = []
        self.trocar(app_janela, "QGuiApplication", mock.Mock(primaryScreen=lambda: NS(availableGeometry=lambda: self.tela), quit=lambda: self.saidas.append(1)))
        self.config["relogio"]["ativo"] = True
        self.trocar(modRelogio.Relogio, "_abrir", lambda r: "")
        self.abrir()
        self.comandos, self.vivos, self.janelas = [], {}, {}
        self.p.ilha._abrirProcesso = self.processo
        self.frente = True                                   # a janela em uso no Windows é a da ilha ou a do app?

    def tearDown(self):
        self.assertEqual([p for p in self.problemas if not p.startswith("This plugin does not support") and "device not open" not in p], [])        # a segunda: o teste corta a ligação

    # ---- ajuda ----
    def processo(self, quem, janela, app, *argumentos, aoSair=lambda p: None):
        self.comandos.append((app, *argumentos))
        p = mock.Mock(poll=lambda: None if self.vivos.get(app) is p else 0, wait=lambda *a: 0)
        self.vivos[app], p.aoSair = p, aoSair
        return p

    def cair(self, app):
        p = self.vivos.pop(app)
        p.aoSair(p)

    def ligarIlha(self):
        self.motor, self.ponte, self.i = ilha.criar(self.pasta / "ponte.json")
        self.ponte.naFrente = lambda pid: self.frente
        self.ponte.chave = chaveDe(self.pasta / "ponte.json")
        self.ponte.ligar()
        self.addCleanup(self.i.close)
        self.addCleanup(self.ponte.socket.abort)
        self.ate(lambda: self.ler("layout").get("apps"))

    def ligarApp(self, app, dentro=True):
        motor, ponte, janela = janela_whatsapp.criar(self.pasta / "ponte.json", pasta=self.pasta / "w", webEngine=False, dentro=dentro) \
            if app == "whatsapp" else app_janela.criar(self.pasta / "ponte.json", app, dentro=dentro)
        ponte.chave = chaveDe(self.pasta / "ponte.json", "app", app)
        ponte.ligar()
        self.addCleanup(ponte.socket.abort)
        self.addCleanup(setattr, ponte, "janela", None)
        self.janelas[app] = janela
        janela._guarda = (motor, ponte)
        return janela

    def ate(self, cond, segundos=10):
        fim = time.time() + segundos
        while time.time() < fim:
            self.passar(0.02)
            if cond():
                return True
        self.fail("não aconteceu a tempo")

    def passar(self, segundos=0.3):
        fim = time.time() + segundos
        while time.time() < fim:
            self.p.passo(0.005)
            self.app.processEvents()

    def achar(self, nome, janela=None):
        def descer(item):
            for f in item.childItems():
                if f.objectName() == nome:
                    return f
                if (achado := descer(f)):
                    return achado
        return descer((janela or self.i).contentItem())

    def usar(self, nome, metodo="usar"):
        self.assertTrue(QMetaObject.invokeMethod(self.achar(nome), metodo), nome)

    def ler(self, nome):
        """O objeto de uma propriedade da ilha: chega como dict se veio do agente, ou como objeto do QML se foi feito lá."""
        d = self.i.property(nome)
        return d.toVariant() if hasattr(d, "toVariant") else d

    def dentro(self):
        return self.ler("app")["app"]

    def abrirDentro(self, app):
        """Clica no ícone, e a janela do app entra no lugar."""
        self.i.abrir("agente")
        self.passar(0.4)
        self.usar("app_" + app)
        self.ate(lambda: self.dentro() == app and app in self.vivos)
        j = self.ligarApp(app)
        self.ate(lambda: j.isVisible() and self.i.property("appPronto"))
        self.passar(0.1)
        return j

    def moldura(self):
        return self.i.property("moldura").toRect()

    def capturar(self, nome, *janelas):
        if not (pasta := os.environ.get("CAPTURAS")):
            return
        self.passar(0.4)
        imagem = QImage(self.tela.size(), QImage.Format_ARGB32)
        imagem.fill(0xff3a5a78)
        q = QPainter(imagem)
        r = self.relogioNaTela()
        for j in (self.i, *janelas):
            q.drawImage(j.position(), j.grabWindow())
        r.render(q, r.pos())
        q.end()
        imagem.save(str(Path(pasta) / f"{nome}.png"))

    def relogioNaTela(self):
        r = overlay_relogio.Relogio()
        self.addCleanup(r.close)
        r.receber("RELOGIO", self.p.relogio.c)
        r.receber("FAIXA", {"sim": bool(self.p.relogio._app)})
        r.receber("CALENDARIO", {**modRelogio.cartao(modRelogio.date.today()), "segundos": 1e9})
        r.abertura = 1.0
        r._relogio.stop(), r._porCima.stop()         # só o desenho: o Windows tem poucos temporizadores precisos, e o teste cria dezenas destes
        return r

    # ---- os testes ----
    def test_abre_volta_e_reabre(self):
        self.ligarIlha()
        j = self.abrirDentro("github")
        self.assertEqual(self.comandos, [("github", "dentro")])
        self.assertEqual(j.geometry(), self.moldura())                     # a janela está exatamente na moldura
        self.assertTrue(j.flags() & Qt.FramelessWindowHint and j.flags() & Qt.WindowStaysOnTopHint and j.flags() & Qt.Tool == Qt.Tool)
        self.assertTrue(self.p.relogio._app)
        self.capturar("github_dentro", j)
        # os cliques no miolo passam para o app; em volta são da ilha
        mascara = self.i.mask().translated(self.i.position())
        self.assertFalse(mascara.contains(self.moldura().center()))
        fora = QRegion(self.i.property("painel").toRect()) - QRegion(self.moldura().adjusted(1, 1, -1, -1))
        self.assertTrue((fora - mascara).isEmpty())
        self.i.voltar()
        self.ate(lambda: not j.isVisible())
        self.assertEqual((self.dentro(), self.i.property("aberta")), ("", True))
        self.ate(lambda: not self.p.relogio._app)
        self.usar("app_github")                                            # a mesma janela, sem outro processo
        self.ate(j.isVisible)
        self.assertEqual(len(self.comandos), 1)
        self.i.fechar()                                                    # fechar a ilha leva o app junto, e ela reabre nele
        self.ate(lambda: not j.isVisible())
        self.i.abrir("")
        self.ate(j.isVisible)
        self.assertEqual(j.geometry(), self.moldura())

    def test_um_troca_pelo_outro(self):
        self.ligarIlha()
        g = self.abrirDentro("github")
        self.usar("app_email")
        self.ate(lambda: "email" in self.vivos)
        e = self.ligarApp("email")
        self.ate(e.isVisible)
        self.assertFalse(g.isVisible())
        self.capturar("email_dentro", e)
        self.usar("app_github")
        self.ate(lambda: g.isVisible() and not e.isVisible())
        w = None
        self.usar("app_whatsapp")
        self.ate(lambda: "whatsapp" in self.vivos)
        w = self.ligarApp("whatsapp")
        self.ate(lambda: w.isVisible() and not g.isVisible())
        self.assertEqual(w.geometry(), self.moldura())
        self.capturar("whatsapp_dentro", w)
        w.close()                                                          # Alt+F4 no app: a ilha volta ao painel
        self.ate(lambda: self.dentro() == "")

    def test_clicar_fora_fecha_e_ir_para_o_app_nao(self):
        self.ligarIlha()
        j = self.abrirDentro("github")
        self.passar(0.7)
        self.assertTrue(self.i.property("aberta"))
        self.frente = False
        self.ate(lambda: not self.i.property("aberta") and not j.isVisible())
        self.frente = True
        self.i.abrir("")
        self.ate(j.isVisible)
        self.i.setProperty("fixada", True)
        self.passar(0.4)
        self.frente = False
        self.passar(0.9)
        self.assertTrue(self.i.property("aberta") and j.isVisible())

    def test_aberto_por_voz_sem_o_foco(self):
        """O Windows pode não dar o foco à ilha: ela não se fecha sozinha por isso."""
        self.frente = False
        self.ligarIlha()
        self.p.ilha.github.mostrar()
        self.ate(lambda: self.i.property("aberta") and self.dentro() == "github")
        j = self.ligarApp("github")
        self.ate(j.isVisible)
        self.passar(0.9)
        self.assertTrue(j.isVisible())

    def test_pedido_de_permissao_passa_na_frente(self):
        self.ligarIlha()
        j = self.abrirDentro("github")
        self.p.ilha.ponte.avisar("PEDIDO", {"id": "1", "tipo": "permissao", "origem": "agente", "titulo": "x", "autor": "", "motivo": "", "descricao": "y",
                                            "expiraEm": time.time() + 60, "espera": 60})
        self.ate(lambda: not j.isVisible())
        self.assertEqual(self.i.property("modo"), "pedido")
        self.p.ilha.ponte.avisar("PEDIDO_FECHADO", {"id": "1"})
        self.ate(j.isVisible)

    def test_abrir_em_janela_e_voltar_para_dentro(self):
        self.ligarIlha()
        j = self.abrirDentro("github")
        self.usar("soltarApp", "acionado")
        self.ate(lambda: not self.i.property("aberta") and j.isVisible() and not j.flags() & Qt.FramelessWindowHint)
        self.assertGreaterEqual(j.width(), 700)
        self.assertEqual(j.minimumWidth(), 700)
        self.passar()
        self.assertTrue(j.isVisible())
        lugar = j.position()
        self.i.abrir("agente")
        self.passar(0.4)
        self.assertTrue(j.isVisible())                                     # a janela solta não depende da ilha
        self.usar("app_github")
        self.ate(lambda: j.geometry() == self.moldura())
        self.usar("soltarApp", "acionado")
        self.ate(lambda: j.isVisible() and not j.flags() & Qt.FramelessWindowHint)
        self.assertEqual(j.position(), lugar)

    def test_desligado_abre_em_janela(self):
        self.ligarIlha()
        painel = IlhaFalsa(self.pasta / "ponte.json", papel="painel")
        self.addCleanup(painel.fechar)
        painel.enviar("APPS_DENTRO", {"ligar": False})
        self.assertFalse(painel.esperar_girando(self, "APPS", lambda d: not d["dentro"])["dentro"]) if hasattr(painel, "esperar_girando") else self.passar()
        self.assertFalse(self.salvas[-1]["ilha"]["appsDentro"])
        self.i.abrir("agente")
        self.passar()
        self.usar("app_github")
        self.ate(lambda: "github" in self.vivos)
        self.assertEqual((self.comandos, self.dentro()), ([("github",)], ""))

    def test_escritorio_continua_em_janela(self):
        self.ligarIlha()
        self.i.abrir("agente")
        self.passar()
        self.usar("app_escritorio")
        self.ate(lambda: "escritorio" in self.vivos)
        self.assertEqual((self.comandos, self.dentro()), ([("escritorio",)], ""))

    def test_calendario_marca_muda_e_apaga(self):
        self.ligarIlha()
        self.mudancas = []
        self.trocar(self.p.relogio, "agendaMudou", lambda: self.mudancas.append(1))
        j = self.abrirDentro("calendario")
        self.assertEqual(j.geometry(), self.moldura())
        aba = j.findChild(QObject, "abaCalendario")
        self.ate(lambda: aba.property("visible"))
        self.capturar("calendario_dentro", j)
        ver = lambda nome: self.achar(nome, j)
        dia = date.today() + timedelta(days=1)
        ver("novoCompromisso").acionado.emit()
        ver("cTitulo").setProperty("texto", "Dentista")
        ver("cDia").setProperty("texto", f"{dia:%d/%m/%Y}")
        ver("cHora").setProperty("texto", "25h")
        ver("gravarCompromisso").acionado.emit()
        self.ate(lambda: ver("erroDoCompromisso").property("text").startswith("Não gravei"))
        self.capturar("calendario_erro", j)
        self.assertEqual((ver("cTitulo").property("texto"), agenda.entre(dia, dia)), ("Dentista", []))       # o erro não apaga o que foi escrito
        ver("cHora").setProperty("texto", "3 da tarde")
        ver("cLocal").setProperty("texto", "Clínica")
        self.capturar("calendario_marcando", j)
        ver("gravarCompromisso").acionado.emit()
        self.ate(lambda: not ver("formulario").isVisible())
        e, = agenda.entre(dia, dia)
        self.assertEqual([e[k] for k in ("titulo", "hora", "duracao", "local", "aviso")], ["Dentista", "15:00", 60, "Clínica", 15])
        self.ate(lambda: aba.property("selecionado") == dia.isoformat())      # o mês chega logo depois da confirmação
        self.ate(lambda: ver(f"compromisso_{e['id']}"))
        self.capturar("calendario_marcado", j)
        self.assertTrue(QMetaObject.invokeMethod(ver(f"compromisso_{e['id']}"), "mudar"))
        self.assertEqual(ver("cHora").property("texto"), "15:00")
        ver("cHora").setProperty("texto", "")                              # passa a ser o dia todo
        ver("gravarCompromisso").acionado.emit()
        self.ate(lambda: not ver("formulario").isVisible())
        e, = agenda.entre(dia, dia)
        self.assertEqual((e["titulo"], e["hora"]), ("Dentista", ""))
        self.ate(lambda: ver(f"compromisso_{e['id']}"))
        QMetaObject.invokeMethod(ver(f"compromisso_{e['id']}"), "mudar")
        ver("apagarCompromisso").acionado.emit()
        self.passar(0.1)
        self.assertEqual(len(agenda.entre(dia, dia)), 1)                   # só com o segundo clique
        ver("apagarCompromisso").acionado.emit()
        self.ate(lambda: not agenda.entre(dia, dia))
        self.ate(lambda: len(self.mudancas) == 3)

    def test_navegador(self):
        self.trocar(CaixaWhatsapp, "falta", staticmethod(lambda: None))
        noEdge = []
        self.trocar(navegador, "noEdge", lambda url="": noEdge.append(url) or "")
        self.assertEqual(navegador.abrir("https://github.com/eu"), "")     # sem a ilha: o Edge, como antes
        self.assertEqual((noEdge.pop(), self.comandos), ("https://github.com/eu", []))
        self.ligarIlha()
        self.assertEqual(navegador.abrir("https://github.com/eu/casa"), "")
        self.ate(lambda: self.dentro() == "navegador")
        self.assertEqual(self.comandos, [("navegador", "dentro")])
        falso = IlhaFalsa(self.pasta / "ponte.json", papel="app", app="navegador")          # a página espera a janela dizer que está pronta
        self.addCleanup(falso.fechar)
        falso.enviar("NAVEGADOR_PRONTO", {})
        self.assertEqual(falso.esperar("NAVEGADOR_ABRIR")["url"], "https://github.com/eu/casa")
        navegador.abrir("https://github.com/b")                            # com ela ligada, vai na hora
        self.assertEqual(falso.esperar("NAVEGADOR_ABRIR")["url"], "https://github.com/b")
        falso.enviar("NAVEGADOR_EDGE", {"url": "https://a.com/x"})
        self.ate(lambda: noEdge)
        self.assertEqual(noEdge, ["https://a.com/x"])
        self.cair("navegador")
        self.config["ilha"]["appsDentro"] = False
        navegador.abrir()
        self.assertEqual((noEdge[-1], len(self.comandos)), ("", 1))

    def test_navegador_sem_o_webengine(self):
        self.trocar(CaixaWhatsapp, "falta", staticmethod(lambda: "falta"))
        noEdge = []
        self.trocar(navegador, "noEdge", lambda url="": noEdge.append(url) or "")
        self.ligarIlha()
        self.i.abrir("agente")
        self.passar()
        self.usar("app_navegador")
        self.ate(lambda: noEdge == [""])
        self.assertEqual((self.comandos, self.dentro()), ([], ""))

    def test_sem_ilha_abre_em_janela(self):
        self.p.ilha.github.mostrar()
        self.assertEqual(self.comandos, [("github",)])

    def test_a_ilha_cai_com_o_app_aberto(self):
        self.ligarIlha()
        j = self.abrirDentro("github")
        self.ponte.socket.abort()
        self.ate(lambda: j.isVisible() and not j.flags() & Qt.FramelessWindowHint)
        self.ate(lambda: not self.p.relogio._app)

    def test_o_app_nao_abre(self):
        self.ligarIlha()
        self.i.abrir("agente")
        self.passar(0.4)
        self.usar("app_email")
        self.ate(lambda: self.dentro() == "email")
        self.assertEqual(self.achar("esperaDoApp").property("text"), "Abrindo E-mail…")
        self.capturar("abrindo")
        self.cair("email")
        self.ate(lambda: self.i.property("appErro"))
        self.assertIn("não abriu", self.achar("esperaDoApp").property("text"))
        self.assertTrue(self.i.property("aberta"))
        self.usar("app_email")                                             # tentar de novo abre outro processo
        self.ate(lambda: len(self.comandos) == 2)
        j = self.ligarApp("email")
        self.ate(j.isVisible)
        self.assertEqual(self.i.property("appErro"), "")
        j.hide()
        self.cair("email")                                                 # cair depois de aberto volta ao painel
        self.ate(lambda: self.dentro() == "")

    def test_a_ilha_nao_responde(self):
        self.trocar(app_janela, "SEM_ILHA", 200)
        j = self.ligarApp("github")
        self.passar(0.1)
        self.assertFalse(j.isVisible())
        self.ate(j.isVisible)
        self.assertFalse(j.flags() & Qt.FramelessWindowHint)

    def test_escondido_se_encerra_menos_com_algo_pela_metade(self):
        self.trocar(app_janela, "ESQUECIDA", 150)
        self.ligarIlha()
        j = self.abrirDentro("email")
        ponte = j._guarda[1]
        livre = mock.Mock(wraps=j)
        livre.property = lambda nome: True
        ponte.janela, certa = livre, j
        self.i.voltar()
        self.ate(lambda: not certa.isVisible())
        self.passar(0.5)
        self.assertEqual(self.saidas, [])
        ponte.janela = certa
        self.ate(lambda: self.saidas)

    def test_alargar(self):
        self.ligarIlha()
        j = self.abrirDentro("whatsapp")
        antes = j.width()
        self.usar("alargarApp", "acionado")
        self.ate(lambda: j.width() > antes and j.geometry() == self.moldura())
        self.assertEqual(self.salvas[-1]["ilha"]["appsLargos"], ["whatsapp"])
        self.assertTrue(TELA.contains(self.i.property("abaVoltar").toRect()))
        self.capturar("whatsapp_largo", j)
        self.i.voltar()
        self.usar("app_whatsapp")                                          # lembra
        self.ate(lambda: j.isVisible() and j.width() > antes)

    def test_nada_se_cobre(self):
        """Nos três lados, nos três tamanhos de relógio e em telas menores: o app, o voltar, a caixa de apps e a faixa do relógio."""
        self.ligarIlha()
        self.i.setProperty("fixada", True)
        j = self.abrirDentro("github")
        for tela in (TELA, QRect(0, 0, 1280, 680), QRect(0, 0, 1920, 1040)):
            self.tela = tela
            self.i.posicionar()
            for posicao in modRelogio.POSICOES:
                for tamanho in modRelogio.TAMANHOS:
                    self.p.relogio.mudar({"posicao": posicao, "tamanho": tamanho})
                    self.ate(lambda: self.ler("layout")["posicao"] == posicao and self.ler("layout")["faixa"] == modRelogio.TAMANHOS[tamanho][1] + 28
                             and j.isVisible() and j.geometry() == self.moldura())
                    r = self.relogioNaTela()
                    faixa = QRect(r.x() + int(r._aoLado(overlay_relogio.FORA, r.larguraCartao)), r.y() + r.height() - overlay_relogio.FORA - r.alturaCartao(),
                                  r.larguraCartao, r.alturaCartao())
                    painel, coluna, voltar = (self.i.property(n).toRect() for n in ("painel", "coluna", "abaVoltar"))
                    partes = [painel, coluna, voltar, faixa]
                    for n, a in enumerate(partes):
                        self.assertTrue(tela.contains(a), (tela, posicao, tamanho, n, a))
                        for b in partes[n + 1:]:
                            self.assertFalse(a.intersects(b), (tela, posicao, tamanho, a, b))
                    self.assertTrue(painel.contains(self.moldura()))
                    grade = self.achar("gradeApps")
                    self.passar(0.03)
                    for q in grade.childItems():
                        if q.width():
                            self.assertTrue(q.x() + q.width() <= grade.width() + 1 and q.y() + q.height() <= grade.height() + 1, (tamanho, q.x(), q.y(), q.width()))
                    if tamanho == "M" and tela is not TELA or posicao != "esquerda" and tamanho == "M":
                        self.capturar(f"github_{posicao}_{tela.width()}", j)

    def test_num_processo_de_verdade(self):
        """O app num processo dele, aberto pelo agente: entra no lugar, sai com o Alt+F4 e devolve a ilha ao painel."""
        self.ligarIlha()
        del self.p.ilha._abrirProcesso
        real = subprocess.Popen
        filhos = []

        def popen(*a, **k):
            filhos.append(real(*a, **k))
            return filhos[-1]
        self.trocar(controlador_ilha, "subprocess", NS(**{**vars(subprocess), "Popen": popen}))
        self.i.abrir("agente")
        self.passar(0.4)
        self.usar("app_github")
        self.ate(lambda: self.i.property("appPronto"), 20)
        self.assertGreater(self.i.property("appPid"), 0)
        self.passar(1)
        self.assertIsNone(filhos[0].poll())
        filhos[0].kill()
        self.ate(lambda: self.dentro() == "", 5)
        self.usar("app_github")
        self.ate(lambda: len(filhos) == 2 and self.i.property("appPronto"), 20)


if __name__ == "__main__":
    unittest.main()
