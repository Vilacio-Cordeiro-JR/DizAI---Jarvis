"""Testes do cartão do que ficou pronto, dentro da conversa da ilha (ilha/telas/CartaoResultado.qml e ilha/telas/Conversa.qml).
A ilha é a de verdade, sem janela na tela, e nenhum aviso do QML é aceito. Com JARVIS_CAPTURAS=pasta, guarda as telas lá.
Rode na pasta do projeto:  python testes/test_cartao.py -v"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(AGENTE), str(AGENTE / "ilha")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":          # sem janela, o Qt não acha as fontes do Windows
    os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"))
import PySide6.QtQuick  # noqa: E402,F401  (antes do QML: o Python da Microsoft Store só acha o Qt6Quick.dll assim)
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QKeyEvent, QLinearGradient, QPainter  # noqa: E402
from PySide6.QtQml import QQmlExpression, qmlContext  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
import ilha  # noqa: E402

CAPTURAS = os.environ.get("JARVIS_CAPTURAS")
LONGO = "\n".join(["Vendas de novembro: R$ 48.230, 12% acima de outubro.", "", "O que mais vendeu:"]
                  + [f"{i}. Produto número {i}, com {90 - i * 4} unidades e entrega dentro do prazo combinado com o cliente" for i in range(1, 16)]
                  + ["", "O arquivo está em Documentos/Relatórios."])
TAREFA = {"id": "tarefa-7", "tipo": "tarefa", "estado": "pronto", "titulo": "Relatório de vendas", "linha": "Claude · 3 min", "texto": LONGO, "imagem": "",
          "botoes": [{"texto": "Abrir", "acao": "MIDIA_ABRIR", "dados": {"id": "x", "partes": [1, 2]}}, {"texto": "Ver nas tarefas", "acao": "TAREFAS_VER"}]}


class TesteCartao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.abrir()

    def abrir(self, largura=1360, altura=1040, aberta=True):
        tela = mock.Mock(primaryScreen=lambda: NS(availableGeometry=lambda: QRect(0, 0, largura, altura)), platformName=lambda: "offscreen")
        p = mock.patch.object(ilha, "QGuiApplication", tela)
        p.start()
        self.addCleanup(p.stop)
        self.motor, self.ponte, self.janela = ilha.criar(self.tmp / "ponte.json")
        self.motores = [*getattr(self, "motores", []), self.motor]      # sem isto o Python apaga a janela anterior
        self.avisos, self.enviados = [], []
        motor, avisos = self.motor, self.avisos
        motor.warnings.connect(lambda lista: avisos.extend(a.toString() for a in lista))
        self.addCleanup(lambda: self.assertEqual(avisos, []))
        self.addCleanup(self.janela.close)
        self.ponte.enviar = lambda acao, dados=None: self.enviados.append((acao, dados.toVariant() if hasattr(dados, "toVariant") else dados))
        if aberta:
            self.janela.abrir("agente")
            self.janela.setProperty("fixada", True)
        self.girar()

    # ---- ajuda ----
    def girar(self, segundos=0.4):
        fim = time.time() + segundos
        while time.time() < fim:
            self.app.processEvents()
            time.sleep(0.005)

    def ate(self, condicao, segundos=5):
        fim = time.time() + segundos
        while not condicao():
            if time.time() > fim:
                self.fail("não aconteceu a tempo")
            self.girar(0.02)

    def todos(self, nome, raiz=None):
        """Os itens à vista com este nome, de cima para baixo."""
        fila, achados = [raiz or self.janela.contentItem()], []
        while fila:
            i = fila.pop()
            if i.objectName() == nome and i.isVisible():
                achados.append(i)
            fila += i.childItems()
        return sorted(achados, key=lambda i: i.mapToScene(QPointF(0, 0)).y())

    def um(self, nome):
        achados = self.todos(nome)
        self.assertEqual(len(achados), 1, nome)
        return achados[0]

    def fala(self, texto="Ficou pronto.", cartao=None, **mais):
        f = {"local": True, "quem": "agente", "autor": "Jarvis", "texto": texto, **mais}
        if cartao is not None:
            f["cartao"] = cartao
        return f

    def chega(self, *a, **k):
        self.ponte.recebido.emit("FALA", self.fala(*a, **k))
        self.girar(0.3)

    def textos(self):
        fila, achados = [self.lista().property("contentItem")], []
        while fila:
            i = fila.pop()
            if i.isVisible() and isinstance(i.property("text"), str) and i.property("text"):
                achados.append(i.property("text"))
            fila += i.childItems()
        return achados

    def lista(self):
        return self.um("conversaAgente")

    def figura(self, nome, largura, altura):
        i = QImage(largura, altura, QImage.Format.Format_RGB32)
        g = QLinearGradient(0, 0, largura, altura)
        g.setColorAt(0, QColor("#1d2b4a"))
        g.setColorAt(1, QColor("#e0956a"))
        p = QPainter(i)
        p.fillRect(i.rect(), g)
        p.setBrush(QColor("#ffe9a8"))
        p.drawEllipse(QPoint(largura // 2, altura // 2), altura // 4, altura // 4)
        p.end()
        i.save(str(self.tmp / nome))
        return (self.tmp / nome).as_uri()

    def foto(self, nome):
        self.girar()
        i = self.janela.grabWindow()
        self.assertFalse(i.isNull())
        if CAPTURAS:
            p, e = self.janela.property("painel").toRect(), i.devicePixelRatio()
            x = p.x() - self.janela.property("conjunto").toRect().x()
            i.copy(int(x * e), int(p.y() * e), int(p.width() * e), int(p.height() * e)).save(str(Path(CAPTURAS) / f"cartao_{nome}.png"))

    def clicar(self, item):
        QTest.mouseClick(self.janela, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())
        self.girar(0.15)

    def tecla(self, tecla):
        for tipo in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            self.app.sendEvent(self.janela, QKeyEvent(tipo, tecla, Qt.KeyboardModifier.NoModifier))
        self.girar(0.05)

    def nadaEstoura(self):
        c = self.todos("cartaoResultado")[-1]
        for nome in ("cartaoTitulo", "cartaoLinha", "cartaoPalco", "cartaoResumo", "cartaoTexto", "cartaoVerTudo", "cartaoBotao0", "cartaoBotao1", "cartaoBotao2"):
            for i in self.todos(nome, c):
                p = i.mapToItem(c, QPointF(0, 0))
                self.assertTrue(p.x() >= -2 and p.x() + i.width() <= c.width() and p.y() + i.height() <= c.height(), nome)

    # ---- testes ----
    def test_sem_cartao_igual_a_antes(self):
        self.chega("Oi, tudo certo.")
        self.chega("e aí", quem="usuario")
        self.chega("no servidor", local=False)
        self.ponte.recebido.emit("FERRAMENTA", {"nome": "hora", "resultado": "10:00"})
        self.ponte.recebido.emit("AVISO", {"origem": "claude", "titulo": "Claude", "texto": "acabou"})
        self.chega("vazio", cartao={})
        self.assertEqual(self.lista().property("count"), 6)
        self.assertEqual(self.todos("cartaoResultado"), [])
        for t in ("Jarvis", "Oi, tudo certo.", "Você", "e aí", "hora: 10:00", "acabou"):
            self.assertIn(t, self.textos())

    def test_frase_e_cartao_numa_chegada_so(self):
        self.chega("Terminei o relatório de vendas, chefe.", TAREFA)
        self.assertEqual(self.lista().property("count"), 1)
        for t in ("Jarvis", "Terminei o relatório de vendas, chefe.", "Relatório de vendas", "Claude · 3 min"):
            self.assertIn(t, self.textos())
        self.nadaEstoura()
        self.foto("tarefa")

    def test_so_o_cartao_e_campos_que_faltam(self):
        self.chega("", {"titulo": "Pronto o backup"})
        self.assertNotIn("Jarvis", self.textos())
        self.assertEqual(self.um("cartaoTitulo").property("text"), "Pronto o backup")
        self.assertEqual(self.todos("cartaoBotao0") + self.todos("cartaoPalco") + self.todos("cartaoTexto") + self.todos("cartaoLinha"), [])
        self.chega("Oi", {"estado": "falhou", "botoes": [None, {"texto": "sem ação"}, {"acao": "X"}], "texto": None})
        self.assertEqual(self.todos("cartaoTitulo")[1].property("text"), "Não deu certo")
        self.assertEqual(self.todos("cartaoBotao0"), [])

    def test_historico(self):
        for _ in range(2):                                       # a segunda vez é a ilha ligando de novo
            self.ponte.recebido.emit("HISTORICO", {"falas": [self.fala("Antiga"), self.fala("Pronto", TAREFA), self.fala("Outra")]})
            self.girar(0.2)
            self.assertEqual(self.lista().property("count"), 3)
            self.assertEqual(self.um("cartaoTitulo").property("text"), "Relatório de vendas")
        self.assertIsNone(self.janela.property("aviso"))

    def test_botao_com_mouse_e_teclado(self):
        self.chega("Pronto", TAREFA)
        esperado = ("MIDIA_ABRIR", {"id": "x", "partes": [1, 2]})
        self.enviados.clear()
        self.clicar(self.um("cartaoBotao0"))
        self.assertEqual(self.enviados, [esperado])
        for t in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.um("cartaoBotao0").forceActiveFocus()
            self.tecla(t)
        self.assertEqual(self.enviados, [esperado] * 4)
        self.assertEqual(self.um("cartaoBotao0").property("activeFocus"), True)
        self.tecla(Qt.Key.Key_Tab)
        self.assertTrue(self.um("cartaoBotao1").property("activeFocus"))
        self.tecla(Qt.Key.Key_Space)
        self.assertEqual(self.enviados[-1], ("TAREFAS_VER", {}))

    def test_o_teclado_leva_a_lista_ate_o_botao(self):
        self.abrir(altura=768)
        for n in range(3):
            self.chega("Pronto", {**TAREFA, "titulo": f"Tarefa {n}"})
        alvo = self.todos("cartaoVerTudo")[0]
        alvo.forceActiveFocus()
        self.girar(0.1)
        l = self.lista()
        y = alvo.mapToItem(l, QPointF(0, 0)).y()
        self.assertTrue(0 <= y and y + alvo.height() <= l.height(), y)

    def test_texto_curto_e_longo(self):
        self.chega("Pronto", {**TAREFA, "texto": "Só uma linha."})
        self.assertEqual(self.todos("cartaoVerTudo"), [])
        self.assertEqual(self.um("cartaoTexto").property("text"), "Só uma linha.")
        self.chega("Pronto", {**TAREFA, "texto": "a\nb\nc\nd\ne"})
        self.assertEqual(self.todos("cartaoVerTudo"), [])        # cinco linhas ainda cabem
        self.chega("Pronto", TAREFA)
        self.assertEqual(self.um("cartaoResumo").property("lineCount"), 5)
        botao = self.um("cartaoVerTudo")
        self.assertEqual(botao.property("texto"), "Ver tudo")
        antes = self.lista().property("contentY")
        self.clicar(botao)
        self.assertEqual(self.lista().property("contentY"), antes)           # estava no fim, e não pulou
        self.assertEqual(self.um("cartaoVerTudo").property("texto"), "Ver menos")
        aberto = self.todos("cartaoTexto")[-1]
        self.assertEqual(aberto.property("text"), LONGO)
        self.assertTrue(aberto.property("selectByMouse"))
        self.nadaEstoura()
        self.foto("tarefa_aberta")
        self.um("cartaoVerTudo").acionado.emit()
        self.girar(0.1)
        self.assertEqual((self.um("cartaoVerTudo").property("texto"), self.lista().property("noFim"), self.lista().property("atYEnd")), ("Ver tudo", True, True))

    def test_o_aberto_nao_passa_para_outro(self):
        for n in range(25):
            self.ponte.recebido.emit("FALA", self.fala("Pronto", {**TAREFA, "titulo": f"Tarefa {n}"}))
        self.girar()
        l = self.lista()
        self.todos("cartaoVerTudo")[-1].acionado.emit()
        self.girar(0.1)

        def abertos():
            return [c.property("titulo") for c in self.todos("cartaoResultado") if c.property("aberto")]
        dono = abertos()
        self.assertEqual(len(dono), 1)
        l.setProperty("noFim", False)                            # o que o fim de uma rolagem faz
        l.setProperty("contentY", l.property("originY"))
        self.girar(0.2)
        self.assertEqual(abertos(), [])
        l.positionViewAtEnd()
        self.girar(0.2)
        self.assertEqual(abertos(), dono)

    def test_imagem(self):
        self.abrir(altura=768)
        for n in range(4):
            self.chega(f"Frase {n}")
        self.chega("A imagem do café ficou pronta.", {"id": "m1", "tipo": "midia", "estado": "pronto", "titulo": "Café do Gato", "linha": "Imagem · 1600x900",
                   "imagem": self.figura("arte com espaço.png", 1600, 900), "botoes": [{"texto": "Abrir", "acao": "MIDIA_ABRIR", "dados": {"id": "m1"}}, {"texto": "Abrir pasta", "acao": "MIDIA_PASTA", "dados": {"id": "m1"}}]})
        self.ate(lambda: self.um("cartaoImagem").property("paintedHeight") > 50)
        self.assertLessEqual(self.um("cartaoPalco").height(), 170)
        self.assertTrue(self.lista().property("atYEnd"))
        self.nadaEstoura()
        self.foto("midia_baixa")

    def test_imagem_na_tela_alta(self):
        self.chega("A imagem do café ficou pronta.", {"id": "m1", "tipo": "midia", "estado": "pronto", "titulo": "Café do Gato", "linha": "Imagem · 1600x900",
                   "imagem": self.figura("a.png", 1600, 900), "botoes": [{"texto": "Abrir", "acao": "MIDIA_ABRIR"}, {"texto": "Abrir pasta", "acao": "MIDIA_PASTA"}]})
        self.ate(lambda: self.um("cartaoImagem").property("paintedHeight") > 50)
        self.foto("midia")

    def test_imagem_que_nao_existe_some_e_a_lista_fica_no_fim(self):
        self.abrir(altura=768)
        for n in range(4):
            self.chega(f"Frase {n}")
        self.chega("Pronto", {**TAREFA, "imagem": (self.tmp / "nao-existe.png").as_uri()})
        self.ate(lambda: not self.todos("cartaoPalco"))
        self.assertTrue(all("Cannot open" in a for a in self.avisos), self.avisos)      # o Qt anota o arquivo que falta, e só
        self.avisos.clear()
        self.girar(0.1)
        self.assertTrue(self.lista().property("atYEnd"))

    def test_so_imagem_deste_pc(self):
        for i in ("http://x.com/a.png", "file://servidor/a.png", "file:////servidor/a.png", "file:///%5C%5Cservidor/a.png", "C:/a.png", "image://x/y", 7):
            self.chega("Pronto", {"titulo": "x", "imagem": i})
            self.assertEqual(self.todos("cartaoPalco"), [], i)

    def test_html_vira_texto(self):
        t = "<b>negrito</b> <img src='http://x/a.png'>"
        self.chega(t, {"titulo": t, "linha": t, "texto": t, "estado": "pronto", "botoes": [{"texto": "<i>Abrir</i>", "acao": "X"}]})
        for nome in ("cartaoTitulo", "cartaoLinha", "cartaoTexto"):
            i = self.um(nome)
            self.assertEqual(i.property("text"), t)
            self.assertTrue(QQmlExpression(qmlContext(i), i, "textFormat === Text.PlainText").evaluate()[0], nome)
        self.assertIn("<i>Abrir</i>", self.textos())

    def test_falha_e_aviso(self):
        self.chega("Não consegui mandar o e-mail.", {"id": "t8", "tipo": "tarefa", "estado": "falhou", "titulo": "Mandar o orçamento para a Ana", "linha": "Claude · 40 s",
                   "texto": "A conta pediu a senha de novo. Entre na conta e tente outra vez.", "botoes": [{"texto": "Tentar de novo", "acao": "TAREFA_MUDAR"}]})
        self.foto("falha")
        self.chega("Você tem uma reunião daqui a pouco.", {"id": "a1", "tipo": "aviso", "estado": "esperando", "titulo": "Reunião com o time", "linha": "Hoje, 15:00",
                   "botoes": [{"texto": "Ver no calendário", "acao": "APP_ABRIR"}, {"texto": "Lembrar depois", "acao": "Y"}]})
        self.chega("", {"id": "a2", "tipo": "aviso", "titulo": "O modelo novo já está neste PC"})
        self.foto("aviso")
        cores = [i.property("color").name(QColor.NameFormat.HexArgb) for i in self.todos("cartaoSinal")]
        self.assertEqual(len(set(cores)), 3, cores)

    def test_estreito_e_baixo(self):
        for altura in (640, 1040):
            with self.subTest(altura):
                self.estreito(altura)

    def estreito(self, altura):
        self.abrir(largura=400, altura=altura)
        self.assertLess(self.janela.property("painel").toRect().width(), 385)
        self.chega("Ficou pronto.", {**TAREFA, "titulo": "Relatório_de_vendas_com_um_nome_de_arquivo_muito_comprido_e_sem_espaço_nenhum_para_quebrar_a_linha_direito.xlsx",
                   "linha": "Claude · 3 min · " + "muito longo " * 9, "texto": "x" * 900, "imagem": "" if altura > 700 else self.figura("b.png", 300, 1200),
                   "botoes": [*TAREFA["botoes"], {"texto": "Um botão com um nome comprido demais para caber numa linha só", "acao": "X"}]})
        self.nadaEstoura()
        ys = {round(self.um(f"cartaoBotao{i}").mapToScene(QPointF(0, 0)).y()) for i in range(3)}
        self.assertGreater(len(ys), 1)                           # quebrou a linha
        self.foto(f"estreito_{altura}")

    def test_aviso_do_alto(self):
        self.abrir(aberta=False)
        self.chega("Terminei o relatório.", TAREFA)
        a = self.janela.property("aviso").toVariant()
        self.assertEqual((a["titulo"], a["texto"]), ("Jarvis", "Terminei o relatório."))
        self.assertEqual(self.janela.property("novas").toVariant()["agente"], 1)
        self.chega("", {**TAREFA, "titulo": "Relatório de vendas " * 8, "linha": ""})
        self.assertEqual(self.um("tituloDoAviso").property("text"), "Relatório de vendas " * 8)
        self.assertLess(self.um("tituloDoAviso").width(), 360)
        self.assertEqual(self.todos("textoDoAviso"), [])
        self.clicar(self.um("forma"))
        self.assertEqual((self.janela.property("aberta"), self.janela.property("aba")), (True, "agente"))
        self.girar()
        self.assertEqual(self.lista().property("count"), 2)
        self.assertTrue(self.lista().property("atYEnd"))


if __name__ == "__main__":
    unittest.main()
