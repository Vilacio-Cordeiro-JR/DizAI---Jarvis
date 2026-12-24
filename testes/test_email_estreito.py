"""Testes do app E-mail na largura da ilha (474x540, e até 360x260): um painel por vez, sem perder o que foi digitado e sem nada cortado.
Tudo offscreen, com a ponte FALSA: nada sai deste PC. Com CAPTURAS=<pasta> no ambiente, guarda uma imagem de cada tela.
Rode na pasta do projeto:  python testes/test_email_estreito.py -v"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":          # sem janela, o Qt não acha as fontes do Windows, e os textos saem largos demais
    os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"))
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "ilha")]
import PySide6.QtQuick  # noqa: E402,F401
from PySide6.QtCore import QMetaObject, QPointF, QRectF, Qt, Q_ARG, qInstallMessageHandler  # noqa: E402
from PySide6.QtQuick import QQuickItem  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
import app_janela  # noqa: E402

ILHA, MINIMO, LARGA = (474, 540), (360, 260), (1040, 680)
TAMANHOS = (ILHA, (360, 540), MINIMO, (639, 540))
CONTAS = [{"id": "c1", "nome": "Pessoal", "endereco": "ana.pessoal@exemplo.com", "tipo": "imap", "jarvis": True, "nuvem": False},
          {"id": "c2", "nome": "", "endereco": "contato.comercial@empresa-de-exemplo.com.br", "tipo": "imap", "jarvis": False, "nuvem": False}]
PASTAS = [{"id": i, "papel": p, "nome": n, "naoLidos": q} for i, p, n, q in (("", "entrada", "Caixa de entrada", 3), ("E", "enviados", "Enviados", None),
          ("A", "arquivo", "Todos os e-mails", None), ("S", "spam", "Spam", 12), ("L", "lixeira", "Lixeira", None), ("K", "", "Clientes", 8))]
NOMES = ("Ana Souza", "Banco do Exemplo", "Loja de Móveis e Decoração do Bairro", "Bia")
ITENS = [{"n": n, "conta": "c1" if n % 2 else "c2", "de": f"pessoa{n}@exemplo.com.br", "deNome": NOMES[n % 4], "lido": n > 3, "anexos": False,
          "assunto": ("Valor da proposta", "Sua fatura de dezembro já está disponível para pagamento", "Reunião")[n % 3], "data": 1797800000000 - n * 9000000} for n in range(1, 13)]
LIDO = {**ITENS[0], "papel": "entrada", "para": "", "responderPara": "outro@exemplo.com", "texto": "Olá!\n\n" + "Segue o valor que combinamos ontem. " * 30,
        "anexos": [{"a": 0, "nome": "proposta comercial final revisada.pdf", "bytes": 2400000}, {"a": 1, "nome": "logo.png", "bytes": 3000}]}
REGRAS = [{"id": i, "nome": n, "tipo": i, "marcador": m, "dias": d, "remetentes": [], "palavras": [], "ligada": True}
          for i, n, m, d in (("propaganda", "Propaganda", "Ads", 30), ("verificacao", "Códigos e confirmações", "", 1), ("financas", "Finanças", "Finanças", 0))]


class TesteEstreito(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.problemas = []
        antigo = qInstallMessageHandler(lambda tipo, onde, texto: self.problemas.append(texto))
        self.addCleanup(qInstallMessageHandler, antigo)
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.motor, self.ponte, self.janela = app_janela.criar(Path(pasta.name) / "ponte.json", "email")
        self.motor.warnings.connect(lambda lista: self.problemas.extend(a.toString() for a in lista))
        self.enviados = []
        self.ponte.enviar = lambda acao, dados: self.enviados.append((acao, dados.toVariant() if hasattr(dados, "toVariant") else dados))
        self.janela.setProperty("encaixada", True)
        self.tamanho(*ILHA)
        self.janela.show()
        self.janela.requestActivate()
        self.passar()

    def tearDown(self):
        self.janela.hide()
        self.passar()
        self.assertEqual([p for p in self.problemas if "propagateSizeHints" not in p and "requestActivate" not in p], [])
        del self.motor

    # ---- ajuda ----
    def passar(self, ms=0):
        self.app.processEvents()
        if ms:
            QTest.qWait(ms)

    def tamanho(self, largura, altura):
        self.janela.resize(largura, altura)
        self.passar(30)                    # Row e Flow só se arrumam no quadro seguinte

    def chegou(self, acao, dados):
        self.ponte.recebido.emit(acao, dados)
        self.passar()

    def itens(self, onde=None, vistos=False):
        fila = [onde or self.janela.contentItem()]
        while fila:
            x = fila.pop()
            if not vistos or x.isVisible():
                yield x
                fila += x.childItems()

    def achar(self, nome):
        achado = next((x for x in self.itens() if x.objectName() == nome), None)
        self.assertIsNotNone(achado, nome)
        return achado

    def visto(self, nome):
        return any(x.objectName() == nome for x in self.itens(vistos=True))

    def clicar(self, nome):
        """Um clique de verdade, no meio do que está na tela."""
        x = self.achar(nome)
        self.assertTrue(x.isVisible(), f"{nome} não está à vista")
        meio = x.mapToScene(QPointF(x.width() / 2, x.height() / 2)).toPoint()
        QTest.mouseClick(self.janela, Qt.LeftButton, Qt.NoModifier, meio)
        self.passar()

    def ver(self, visao, pasta=""):
        self.janela.metaObject().invokeMethod(self.janela, "verVisao", Q_ARG("QVariant", visao), Q_ARG("QVariant", pasta))
        self.passar()

    def tecla(self, qual, modo=Qt.NoModifier):
        QTest.keyClick(self.janela, qual, modo)
        self.passar()

    def comEmails(self):
        self.chegou("EMAIL_CONTAS", {"lista": CONTAS})
        self.responder()

    def responder(self):
        pedido = next(d for a, d in reversed(self.enviados) if a == "EMAIL_LISTAR")
        for c in pedido["contas"]:
            self.chegou("EMAIL_LISTA", {"conta": c, "pedido": pedido["pedido"], "itens": [i for i in ITENS if i["conta"] == c], "mais": "x", "naoLidos": 2})

    def abrir(self):
        self.chegou("EMAIL_ABRIR", {"n": 1})
        self.chegou("EMAIL_LIDO", LIDO)

    def escrever(self):
        self.clicar("escreverNaBarra")
        for campo, texto in (("para", "ana@exemplo.com"), ("assunto", "Orçamento")):
            self.achar(campo).setProperty("texto", texto)
        self.achar("corpo").setProperty("text", "Primeira linha.")
        self.passar()

    def noLugar(self, tela):
        """Nada passa da borda nem fica por cima do vizinho, e nenhum botão tem o texto cortado."""
        janela = QRectF(0, 0, self.janela.width(), self.janela.height())
        botoes = []

        self.passar(30)

        def olhar(x, corte, rola):
            if not x.isVisible() or not x.width() or not x.height():
                return
            caixa = x.mapRectToScene(QRectF(0, 0, x.width(), x.height()))
            tipo = x.metaObject().className()
            onde = f"{tela} {self.janela.width()}x{self.janela.height()}: {tipo} {x.objectName()} {x.property('text') or x.property('texto') or ''} {caixa}"
            if tipo.startswith(("QQuickText", "Botao", "CampoLinha", "Chave", "Seletor")):
                self.assertTrue(caixa.left() >= corte.left() - 1 and caixa.right() <= corte.right() + 1, onde)
                if not rola:
                    self.assertTrue(caixa.top() >= corte.top() - 1 and caixa.bottom() <= corte.bottom() + 1, onde)
            if tipo.startswith("Botao"):
                botoes.append((x, caixa, onde))
                if x.objectName() not in ("menuContas", "continuarEmail") and not x.property("texto").startswith("Salvar "):
                    self.assertGreaterEqual(x.width() + 0.5, x.childItems()[0].implicitWidth() + 16, "cortado: " + onde)
            rolagem = x.inherits("QQuickFlickable")
            if x.clip():
                corte = QRectF(max(corte.left(), caixa.left()), corte.top(), min(corte.right(), caixa.right()) - max(corte.left(), caixa.left()), corte.height())
            for filho in x.childItems():
                olhar(filho, corte, rola or rolagem and x.property("contentHeight") > x.height() + 1)
        olhar(self.janela.contentItem(), janela, False)
        if self.janela.property("menuAberto"):
            return                              # o menu fica mesmo por cima da lista
        rolados = lambda x: any(p.inherits("QQuickFlickable") for p in self.pais(x))       # noqa: E731
        fixos = [b for b in botoes if not rolados(b[0])]
        for grupo in (fixos, [b for b in botoes if b not in fixos]):
            for i, (_, a, nomeA) in enumerate(grupo):
                for _, b, nomeB in grupo[i + 1:]:
                    self.assertFalse(a.adjusted(1, 1, -1, -1).intersects(b), f"{nomeA} sobre {nomeB}")

    def pais(self, x):
        while x := x.parentItem():
            yield x

    def conferir(self, nome):
        """A mesma tela em todos os tamanhos, e a captura no tamanho da ilha."""
        for t in TAMANHOS:
            self.tamanho(*t)
            self.noLugar(nome)
            if os.environ.get("CAPTURAS") and t in (ILHA, MINIMO, (360, 540)):
                self.passar(200)
                sufixo = "" if t == ILHA else f"_{t[0]}x{t[1]}"
                self.assertTrue(self.janela.grabWindow().save(str(Path(os.environ["CAPTURAS"]) / f"estreito_email_{nome}{sufixo}.png")))
        self.tamanho(*ILHA)

    # ---- os testes ----
    def test_tamanhos(self):
        self.assertTrue(self.janela.property("estreita"))
        self.assertEqual((self.janela.minimumWidth(), self.janela.minimumHeight()), MINIMO)
        self.janela.setProperty("encaixada", False)
        self.assertEqual((self.janela.minimumWidth(), self.janela.minimumHeight()), (820, 480))
        self.janela.setProperty("encaixada", True)
        self.tamanho(*LARGA)
        self.comEmails()
        self.assertFalse(self.janela.property("estreita"))
        for nome in ("colunaDasContas", "listaDeEmails", "novoEmail", "adicionarConta", "visao_limpeza"):
            self.assertTrue(self.visto(nome), nome)
        for nome in ("menuContas", "voltarParaLista", "escreverNaBarra", "continuarEmail"):
            self.assertFalse(self.visto(nome), nome)
        self.tamanho(700, 540)                                               # no meio do caminho: lista e e-mail, com o menu no alto
        self.abrir()
        self.assertTrue(self.visto("listaDeEmails") and self.visto("leitura") and self.visto("menuContas"))
        self.noLugar("meio")

    def test_abrir_e_voltar(self):
        self.comEmails()
        self.assertTrue(self.visto("listaDeEmails"))
        self.assertFalse(self.visto("leitura") or self.visto("colunaDasContas"))
        self.conferir("lista")
        lista = self.achar("listaDeEmails")
        meio = lista.mapToScene(QPointF(100, 30)).toPoint()
        QTest.mouseClick(self.janela, Qt.LeftButton, Qt.NoModifier, meio)
        self.passar()
        self.assertEqual(self.enviados[-1], ("EMAIL_LER", {"n": 1}))
        self.chegou("EMAIL_LIDO", LIDO)
        self.assertTrue(self.visto("leitura"))
        self.assertFalse(self.visto("listaDeEmails"))
        self.conferir("leitura")
        self.tamanho(*LARGA)
        self.assertTrue(self.visto("listaDeEmails") and self.visto("leitura"))
        self.tamanho(*ILHA)
        self.assertEqual(self.achar("textoDoEmail").property("text"), LIDO["texto"])
        self.clicar("voltarParaLista")
        self.assertTrue(self.visto("listaDeEmails"))
        self.assertFalse(self.visto("leitura") or self.visto("voltarParaLista"))
        self.assertEqual(lista.property("count"), 12)

    def test_mensagem_longa_na_janela_baixa(self):
        self.comEmails()
        self.abrir()
        self.tamanho(*MINIMO)
        rola = next(p for p in self.pais(self.achar("assuntoAberto")) if p.inherits("QQuickFlickable"))
        rola.setProperty("contentY", rola.property("contentHeight") - rola.height())
        self.passar()
        fim = self.achar("textoDoEmail")
        self.assertLessEqual(fim.mapToScene(QPointF(0, fim.height())).y(), 260)          # dá para chegar ao fim do texto
        self.tamanho(*LARGA)
        self.assertEqual(rola.property("contentY"), 0)

    def test_escrever_e_mudar_de_largura(self):
        self.comEmails()
        self.assertFalse(self.janela.property("ocupada"))
        self.clicar("escreverNaBarra")
        self.assertFalse(self.janela.property("ocupada"))                    # aberto, mas nada digitado
        self.clicar("voltarParaLista")
        self.assertFalse(self.visto("continuarEmail"))
        self.escrever()
        corpo = self.achar("corpo")
        self.assertTrue(self.janela.property("ocupada"))
        corpo.forceActiveFocus()
        for t in (*TAMANHOS, LARGA, (700, 500), ILHA):
            self.tamanho(*t)
            self.assertTrue(corpo.isVisible())
            self.assertTrue(corpo.hasActiveFocus())
            self.assertEqual((self.achar("para").property("texto"), corpo.property("text")), ("ana@exemplo.com", "Primeira linha."))
        self.conferir("escrever")
        # voltar à lista, ler outro e-mail e continuar
        self.clicar("voltarParaLista")
        self.assertTrue(self.visto("listaDeEmails") and self.visto("continuarEmail") and self.janela.property("ocupada"))
        self.conferir("lista_continuar")
        self.abrir()
        self.clicar("responder")                                             # não troca o que já foi digitado
        self.assertTrue(self.visto("escrita"))
        self.assertEqual((self.achar("para").property("texto"), corpo.property("text")), ("ana@exemplo.com", "Primeira linha."))
        self.assertIn("já começou", self.achar("textoAviso").property("text"))
        self.clicar("voltarParaLista")
        self.tamanho(*LARGA)
        self.assertTrue(self.visto("escrita"))                               # na larga não há a faixa: o e-mail volta a aparecer
        self.tamanho(*ILHA)
        self.assertTrue(self.visto("escrita"))

    def test_ocupada_ate_salvar_enviar_ou_descartar(self):
        self.comEmails()
        self.escrever()
        QMetaObject.invokeMethod(self.achar("enviar"), "acionado")
        self.assertEqual(self.enviados[-1][0], "EMAIL_ENVIAR")
        self.chegou("EMAIL_GUARDADO", {"id": 7})
        self.assertTrue(self.janela.property("ocupada"))                     # ainda enviando
        self.chegou("EMAIL_FALHOU", {"acao": "EMAIL_ENVIAR"})
        self.assertFalse(self.janela.property("ocupada"))                    # falhou, mas está nos rascunhos
        self.achar("corpo").setProperty("text", "Mudei.")
        self.assertTrue(self.janela.property("ocupada"))
        QMetaObject.invokeMethod(self.achar("enviar"), "acionado")
        self.assertEqual(self.enviados[-1][1]["id"], 7)
        self.clicar("voltarParaLista")
        self.chegou("EMAIL_GUARDADO", {"id": 7})
        self.chegou("EMAIL_ENVIADO", {"id": 7})
        self.assertFalse(self.janela.property("ocupada") or self.visto("continuarEmail"))
        self.clicar("escreverNaBarra")
        self.assertEqual(self.achar("corpo").property("text"), "")
        self.achar("corpo").setProperty("text", "x")
        descartar = next(x for x in self.itens(self.achar("escrita")) if x.property("texto") == "Descartar")
        QMetaObject.invokeMethod(descartar, "acionado")
        self.passar()
        self.assertFalse(self.janela.property("ocupada") or self.visto("escrita"))

    def test_o_menu_tem_tudo(self):
        self.comEmails()
        self.clicar("menuContas")
        self.assertTrue(self.visto("colunaDasContas"))
        self.clicar("visao_c1")
        self.assertFalse(self.visto("colunaDasContas"))
        self.chegou("EMAIL_PASTAS", {"conta": "c1", "lista": PASTAS})
        self.responder()
        self.assertTrue(self.visto("ajustesDaConta"))
        self.conferir("conta")
        self.clicar("menuContas")
        self.conferir("menu")
        self.clicar("pasta_enviados")
        self.assertEqual((self.enviados[-1][0], self.enviados[-1][1]["pasta"]), ("EMAIL_LISTAR", "E"))
        atualizar = next(x for x in self.itens(vistos=True) if x.property("texto") in ("Atualizar", "..."))
        self.assertTrue(atualizar.isVisible())
        self.clicar("ajustesDaConta")
        self.assertTrue(self.visto("ajustes"))
        self.conferir("ajustes")
        self.clicar("voltarParaLista")
        self.clicar("menuContas")
        self.clicar("adicionarConta")
        self.assertTrue(self.visto("novaConta"))
        self.assertFalse(self.visto("colunaDasContas"))
        self.conferir("nova_conta")
        self.assertFalse(self.janela.property("ocupada"))
        self.achar("novoEndereco").setProperty("texto", "eu@exemplo.com")
        self.assertTrue(self.janela.property("ocupada"))
        self.tamanho(*LARGA)
        self.tamanho(*ILHA)
        self.assertEqual(self.achar("novoEndereco").property("texto"), "eu@exemplo.com")
        for tipo in ("microsoft", "yahoo", "icloud", "outro", "jarvis"):
            self.achar("novaConta").setProperty("tipo", tipo)
            for t in TAMANHOS:
                self.tamanho(*t)
                self.noLugar("nova conta " + tipo)
        self.tamanho(*ILHA)
        self.chegou("EMAIL_ADICIONADA", {})
        self.assertFalse(self.janela.property("ocupada"))
        self.clicar("menuContas")
        self.clicar("visao_rascunhos")
        self.chegou("EMAIL_RASCUNHOS", {"lista": [{"id": 3, "conta": "c1", "para": ["bia@exemplo.com"], "cc": [], "assunto": "Convite", "texto": "Oi", "aviso": "", "estado": ""}]})
        self.conferir("rascunhos")
        self.clicar("menuContas")
        QTest.mouseClick(self.janela, Qt.LeftButton, Qt.NoModifier, self.janela.contentItem().mapToScene(QPointF(460, 500)).toPoint())
        self.passar()
        self.assertFalse(self.visto("colunaDasContas"))                      # clicar fora fecha

    def test_teclado(self):
        self.comEmails()
        self.achar("menuContas").forceActiveFocus()
        self.tecla(Qt.Key_Return)
        self.assertTrue(self.visto("colunaDasContas"))
        self.tecla(Qt.Key_Tab)                                               # Escrever
        self.tecla(Qt.Key_Tab)
        self.assertEqual(self.janela.activeFocusItem().objectName(), "visao_todas")
        self.tecla(Qt.Key_Escape)
        self.assertFalse(self.visto("colunaDasContas"))
        self.assertTrue(self.achar("menuContas").hasActiveFocus())
        linha = next(x for x in self.itens(self.achar("listaDeEmails")) if x.property("activeFocusOnTab") and x.height() == 58)
        linha.forceActiveFocus()
        self.tecla(Qt.Key_Return)
        self.assertTrue(self.visto("leitura") and self.achar("voltarParaLista").hasActiveFocus())
        self.tecla(Qt.Key_Escape)
        self.assertTrue(self.visto("listaDeEmails"))
        # com a lista das contas aberta, o primeiro Esc só fecha a lista
        self.escrever()
        seletor = next(x for x in self.itens(self.achar("escrita")) if x.metaObject().className().startswith("Seletor"))
        seletor.forceActiveFocus()
        for t in (ILHA, MINIMO):
            self.tamanho(*t)
            self.tecla(Qt.Key_Space)
            self.assertTrue(seletor.property("aberto"))
            self.passar(50)
            self.noLugar("lista das contas")
            self.tecla(Qt.Key_Escape)
            self.assertFalse(seletor.property("aberto"))
            self.assertTrue(self.visto("escrita"))
        # Tab traz para a vista o campo que estava fora dela
        for _ in range(4):
            self.tecla(Qt.Key_Tab)
            foco = self.janela.activeFocusItem()
            self.assertTrue(0 <= foco.mapToScene(QPointF(0, 0)).y() < 260, foco)
        self.assertEqual(foco.objectName(), "corpo")
        self.tecla(Qt.Key_Escape)
        self.assertTrue(self.visto("listaDeEmails") and self.visto("continuarEmail"))
        self.tamanho(*LARGA)
        self.tecla(Qt.Key_Escape)
        self.assertTrue(self.visto("escrita"))                               # na larga o Esc não tira nada da tela

    def test_limpeza(self):
        self.comEmails()
        self.clicar("menuContas")
        self.clicar("visao_limpeza")
        base = {"regras": REGRAS, "proteger": ["chefe@empresa.com"], "ultimas": {"c1": {"id": "u", "quando": 1, "quantos": 20}}, "planos": {},
                "aprendido": {"ligado": True, "lista": [{"id": "a", "texto": "E-mails de avisos@banco.com ficam na caixa de entrada", "vale": True}]}}
        self.chegou("EMAIL_LIMPEZA", base)
        self.assertTrue(self.visto("simularLimpeza"))
        self.assertFalse(self.visto("sugerirCategorias"))
        self.conferir("limpeza")
        self.clicar("abaRegras")
        self.assertTrue(self.visto("sugerirCategorias"))
        self.assertFalse(self.visto("simularLimpeza"))
        self.conferir("limpeza_regras")
        self.clicar("mudar_propaganda")
        self.achar("regraNome").setProperty("texto", "Anúncios")
        self.tamanho(*LARGA)
        self.assertTrue(self.visto("sugerirCategorias") and self.visto("simularLimpeza"))
        self.conferir("limpeza_regra_aberta")
        self.assertEqual(self.achar("regraNome").property("texto"), "Anúncios")
        self.achar("limpeza").setProperty("editando", "")
        self.clicar("sugerirCategorias")
        self.assertTrue(self.visto("pararLimpeza"))                          # o andamento e o Parar ficam na outra aba: ela se abre
        self.chegou("EMAIL_LIMPEZA_ANDA", {"texto": "Olhando 300 de 900 e-mails"})
        self.conferir("limpeza_andando")
        categorias = [{"id": i, "nome": n, "existe": False, "quantos": 3, "quem": ["loja.com.br", "mercado.com.br"], "sua": ""} for i, n in (("financas", "Finanças"), ("compras", "Compras"))]
        self.chegou("EMAIL_LIMPEZA", {**base, "proposta": {"id": "q", "vistos": 90, "comRegra": 10, "sobram": 20, "semModelo": 4, "recusadas": ["Jogos"], "categorias": categorias}})
        self.chegou("EMAIL_LIMPEZA_FIM", {})
        self.assertTrue(self.visto("criarCategorias"))
        self.conferir("limpeza_sugestoes")
        grupos = [{"g": g, "origem": o, "regra": "Finanças", "destino": "Finanças", "n": 14, "sua": bool(g)} for g, o in enumerate(("", "Clientes antigos", "Banco"))]
        plano = {"id": "t", "vistos": 500, "ficam": 2, "estrela": 0, "criar": ["Finanças"], "resumo": [], "completa": True, "grupos": grupos, "pastas": 2, "olhados": 900, "puladas": [], "cortado": 0,
                 "itens": [{"i": n, "g": 0, "de": "a@x.com", "deNome": NOMES[n % 4], "assunto": "Sua fatura chegou e vence amanhã", "data": 1797800000000, "destino": "Finanças", "origem": ""} for n in range(14)]}
        self.chegou("EMAIL_LIMPEZA", {**base, "proposta": None, "planos": {"c1": plano}})
        self.conferir("limpeza_plano")
        self.clicar("limpar")
        for t in TAMANHOS:                                                   # a confirmação nunca fica fora da vista
            self.tamanho(*t)
            limpar = self.achar("limpar")
            self.assertLessEqual(limpar.mapToScene(QPointF(0, limpar.height())).y(), t[1])
            self.assertEqual(limpar.property("texto"), "Sim, limpar 14")
        self.conferir("limpeza_confirmar")
        self.clicar("voltarParaLista")
        self.assertTrue(self.visto("listaDeEmails"))
        self.assertFalse(self.visto("simularLimpeza"))

    def test_sem_contas(self):
        self.chegou("EMAIL_CONTAS", {"lista": []})
        self.assertTrue(self.visto("novaConta"))
        self.assertFalse(self.visto("escreverNaBarra"))
        self.conferir("sem_contas")
        self.clicar("voltarParaLista")
        self.noLugar("lista vazia")
        self.clicar("menuContas")
        self.clicar("adicionarConta")
        self.assertTrue(self.visto("novaConta"))


if __name__ == "__main__":
    unittest.main()
