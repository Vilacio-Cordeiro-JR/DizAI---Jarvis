"""As telas das personalidades: a lista com Adicionar na Memória base, a de cada relógio na página do Relógio, e as ações no painel.
Rode na pasta do projeto:  python testes/test_personalidades_telas.py -v
Com CAPTURAS=<pasta>, guarda também as imagens das telas."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills"), str(RAIZ / "testes"), str(RAIZ / "ilha")]
from controller import relogio as modRelogio  # noqa: E402
from model.lembrancas import personalidades as P  # noqa: E402
from model.lembrancas import memoria_base, ultron  # noqa: E402
from test_bandeja import Base as BasePainel  # noqa: E402


class TesteAcoes(BasePainel):
    def setUp(self):
        super().setUp()
        for alvo, campo in ((ultron, "ligado"), (P, "ativa"), (P, "atual")):      # o painel troca, e o teste devolve
            t = mock.patch.object(alvo, campo, getattr(alvo, campo))
            t.start()
            self.addCleanup(t.stop)
        self.p = self.abrir()
        self.p.relogio.c.update(ativo=True, estilo="reator")
        self.enviados, self.voz = [], mock.Mock()
        self.p.ilha.ponte.avisarPainel = lambda acao, dados=None: self.enviados.append((acao, dados))
        self.p.ilha.voz.aoMudar = self.voz

    def fazer(self, acao, **dados):
        """Faz a ação e devolve só o que ela mandou: {ação: o último}."""
        self.enviados.clear()
        self.voz.reset_mock()
        self.p.ACOES[acao](self.p, dados)
        return dict(self.enviados)

    def da(self, id):
        return next((p for p in self.p._memoria()["personalidades"] if p["id"] == id), None)

    def test_adicionar_editar_e_voltar_ao_padrao(self):
        self.assertEqual([(p["id"], p["vale"]) for p in self.p._memoria()["personalidades"]], [("jarvis", True), ("ultron", False)])
        self.assertEqual((self.da("ultron")["relogios"], len(self.da("jarvis")["relogios"])), (["Ultron"], len(modRelogio.ESTILOS) - 1))
        r = self.fazer("PERSONALIDADE_ADICIONAR", nome=" Tia  Benta", texto="Fale como avó.", chamada="Benta")
        self.assertEqual(r["AVISO"]["nivel"], "ok")
        self.assertIn("Tia Benta criada", r["AVISO"]["texto"])
        self.assertIn(["tia_benta", "Tia Benta"], r["RELOGIO"]["personalidades"])
        self.assertEqual(r["MEMORIA"]["personalidades"][-1]["relogios"], [])
        self.voz.assert_called()
        r = self.fazer("PERSONALIDADE_EDITAR", id="tia_benta", texto="Fale como avó do sítio.", chamada="")
        self.assertEqual((r["AVISO"]["nivel"], self.da("tia_benta")["texto"], self.da("tia_benta")["chamada"]), ("ok", "Fale como avó do sítio.", ""))
        self.fazer("PERSONALIDADE_EDITAR", id="ultron", texto="Seja frio.")
        self.assertFalse(self.da("ultron")["padrao"])
        self.fazer("PERSONALIDADE_PADRAO", id="ultron")
        self.assertEqual((self.da("ultron")["texto"], self.da("ultron")["padrao"]), (ultron.JEITO, True))

    def test_o_que_da_errado_vira_aviso(self):
        for acao, dados, trecho in (("PERSONALIDADE_ADICIONAR", {"nome": "Ultron", "texto": "x"}, "já existe"), ("PERSONALIDADE_ADICIONAR", {}, "falta o nome"),
                                    ("PERSONALIDADE_EDITAR", {"id": "sumiu", "texto": "x"}, "não existe mais"), ("PERSONALIDADE_APAGAR", {"id": "sumiu"}, "não existe mais"),
                                    ("PERSONALIDADE_APAGAR", {"id": "ultron", "certo": True}, "não se apagam")):
            r = self.fazer(acao, **dados)
            self.assertEqual((r["AVISO"]["nivel"], list(r.keys() - {"LOG_LINHA"})), ("erro", ["AVISO"]), acao)
            self.assertIn(trecho, r["AVISO"]["texto"])
        with mock.patch.object(P.disco, "gravar", side_effect=PermissionError("OneDrive")):
            r = self.fazer("PERSONALIDADE_ADICIONAR", nome="Ana", texto="x")
        self.assertIn("OneDrive", r["AVISO"]["texto"])
        self.assertIsNone(self.da("ana"))

    def test_apagar_pergunta_e_os_relogios_voltam(self):
        self.fazer("PERSONALIDADE_ADICIONAR", nome="Ana", texto="x", chamada="Aninha")
        r = self.fazer("RELOGIO_MUDAR", personalidade="ana")
        self.assertEqual((r["RELOGIO"]["personalidade"], r["RELOGIO"]["chamada"], P.chamada()), ("ana", "Aninha", "Aninha"))
        self.assertEqual((self.da("ana")["relogios"], self.da("ana")["vale"]), (["Reator"], True))
        self.assertEqual(self.salvas[-1]["relogio"]["personalidades"], {"reator": "ana"})
        pergunta = self.fazer("PERSONALIDADE_APAGAR", id="ana")["PERGUNTA"]
        self.assertIn("O relógio Reator volta", pergunta["texto"])
        self.assertTrue(self.da("ana"))                                       # só perguntou
        r = self.fazer(pergunta["acao"], **pergunta["dados"])
        self.assertEqual((r["RELOGIO"]["personalidade"], r["AVISO"]["texto"], P.chamada()), ("jarvis", "Personalidade Ana apagada.", ""))
        self.voz.assert_called()
        self.fazer("PERSONALIDADE_ADICIONAR", nome="Ana", texto="outra")
        self.assertEqual(self.p.relogio.personalidade(), "jarvis")            # a nova Ana não herda o relógio da antiga

    def test_a_personalidade_do_relogio(self):
        r = self.fazer("RELOGIO_MUDAR", personalidade="ultron")               # o Reator com a Ultron
        self.assertTrue(ultron.ligado())
        self.assertEqual((r["RELOGIO"]["estilo"], r["RELOGIO"]["personalidade"], r["RELOGIO"]["chamada"]), ("reator", "ultron", "Ultron"))
        self.assertIn("MEMORIA", r)
        self.voz.assert_called()
        ultron.ordem()
        r = self.fazer("RELOGIO_MUDAR", tamanho="G")                          # um ajuste não recomeça o humor nem manda a memória
        self.assertEqual(ultron._ordens, 1)
        self.assertNotIn("MEMORIA", r)
        self.voz.assert_not_called()
        self.fazer("RELOGIO_MUDAR", personalidade="sumiu")
        self.assertEqual(self.p.relogio.personalidade(), "ultron")
        self.fazer("RELOGIO_MUDAR", personalidade="jarvis")
        self.assertEqual((ultron.ligado(), ultron._ordens), (False, 0))
        self.fazer("RELOGIO_MUDAR", estilo="ultron")                          # trocar de estilo também troca, e avisa a voz
        self.assertTrue(ultron.ligado())
        self.voz.assert_called()
        self.p.relogio._fechar = lambda: ""
        self.fazer("RELOGIO_LIGAR", ligar=False)
        self.assertFalse(ultron.ligado())
        self.voz.assert_called()


@unittest.skipIf(os.environ.get("SEM_QT"), "sem Qt")
class TesteTelas(unittest.TestCase):
    def setUp(self):
        import PySide6.QtQuick  # noqa: F401
        from PySide6.QtWidgets import QApplication
        import painel_janela
        self.app = QApplication.instance() or QApplication([])
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        pasta = Path(tmp.name)
        self.p = P.Personalidades(pasta / "personalidades.json")
        t = mock.patch.object(P, "atual", self.p)
        t.start()
        self.addCleanup(t.stop)
        self.r = modRelogio.Relogio({"relogio": {"ativo": True, "estilo": "reator"}}, NS())
        self.base = memoria_base.MemoriaBase(pasta / "base.json", nome=lambda: "Bia")
        self.motor, self.ponte, self.janela = painel_janela.criar(pasta / "ponte.json")
        self.addCleanup(self.janela.close)
        self.avisos, self.enviados = [], []
        self.motor.warnings.connect(lambda lista: self.avisos.extend(a.toString() for a in lista))
        self.ponte.enviar = lambda acao, dados: self.enviados.append((acao, dados.toVariant()))

    def mandar(self):
        from controller.painel import Painel
        falso = NS(relogio=self.r, ilha=NS(personalidades=self.p))
        with mock.patch.object(P, "ativa", self.r.personalidade), mock.patch.object(ultron, "ligado", self.r.ultron):
            pessoas = Painel._personalidades(falso)
        self.ponte.recebido.emit("MEMORIA", {"itens": [], "ligacoes": [], "modelo": "", "erro": "", "erroDev": "", "aprender": True, "base": self.base.blocos(),
                                             "personalidades": pessoas, "limites": {"nome": P.NOME, "texto": P.TEXTO, "chamada": P.CHAMADA, "quantas": P.QUANTAS}})
        self.ponte.recebido.emit("APPS", {"lista": [{"id": "relogio", "nome": "Relógio", "descricao": "x", "chave": True, "ligado": True}]})
        self.ponte.recebido.emit("RELOGIO", self.r.estado())
        self.app.processEvents()

    def achar(self, nome):
        pilha = [self.janela.contentItem()]          # o que nasce num Repeater não aparece no findChild
        while pilha:
            i = pilha.pop()
            if i.objectName() == nome:
                return i
            pilha += i.childItems()

    def clicar(self, nome):
        from PySide6.QtCore import QMetaObject
        botao = self.achar(nome)
        self.assertTrue(botao.property("ativo") and botao.isVisible(), nome)
        QMetaObject.invokeMethod(botao, "acionado")
        self.app.processEvents()

    def escrever(self, nome, valor):
        item = self.achar(nome)
        item.setProperty("texto" if item.property("rotulo") else "text", valor)
        self.app.processEvents()

    def foto(self, nome):
        if pasta := os.environ.get("CAPTURAS"):
            from PySide6.QtTest import QTest
            QTest.qWait(250)
            self.assertTrue(self.janela.grabWindow().save(str(Path(pasta) / f"n2_{nome}.png")))

    def nas(self, *larguras):
        for nome, w, h in larguras or (("normal", 1000, 660), ("estreita", 820, 480)):
            self.janela.setProperty("width", w)
            self.janela.setProperty("height", h)
            self.janela.show()
            self.app.processEvents()
            yield nome

    def test_memoria_base(self):
        self.p.adicionar("Tia Benta", "Você é uma avó do interior: carinhosa, calma e cheia de ditados. Responda em uma ou duas frases.", "Benta")
        self.p.adicionar("Professor", "Explique com calma, com um exemplo de cada vez, e confira se a pessoa entendeu.")
        self.r.c["personalidades"]["romano"] = "tia_benta"
        self.mandar()
        self.janela.setProperty("aba", "geral")
        self.ponte.recebido.emit("PERSONALIDADES_VER", {})                     # o botão da página do Relógio
        self.app.processEvents()
        self.assertEqual((self.janela.property("aba"), self.achar("vistaBase").isVisible()), ("memoria", True))
        for onde in self.nas():
            self.foto(f"memoria_{onde}")
        self.clicar("adicionarPersonalidade")
        self.assertFalse(self.achar("adicionarPersonalidade").property("ativo"))
        for onde in self.nas():
            self.foto(f"formulario_{onde}")
        criar = lambda: self.achar("criarPersonalidade").property("ativo")     # noqa: E731
        self.assertFalse(criar())
        self.escrever("nomeNova", "professor")
        self.escrever("textoNova", "x")
        self.assertFalse(criar())                                              # o nome já existe
        self.escrever("nomeNova", "  Ana  Lia ")
        self.escrever("chamadaNova", "oi")
        self.assertFalse(criar())
        self.escrever("chamadaNova", "Ação")
        self.escrever("textoNova", "x" * (P.TEXTO + 1))
        self.assertFalse(criar())
        self.escrever("textoNova", "Fale pouco.")
        self.clicar("criarPersonalidade")
        self.assertEqual(self.enviados.pop(), ("PERSONALIDADE_ADICIONAR", {"nome": "Ana Lia", "texto": "Fale pouco.", "chamada": "Ação"}))
        self.mandar()                                                          # não entrou (arquivo travado): o que foi escrito continua
        self.assertEqual((self.achar("formPersonalidade").isVisible(), self.achar("textoNova").property("text")), (True, "Fale pouco."))
        # o que está sendo escrito em outra continua, mesmo com uma nova na lista e outra apagada
        self.clicar("abrirPessoa_ultron")
        self.assertFalse(self.achar("salvarPessoa_ultron").property("ativo"))
        self.assertFalse(self.achar("padraoPessoa_ultron").isVisible())
        self.assertIsNone(self.achar("texto_jarvis") if self.achar("texto_jarvis").isVisible() else None)
        self.escrever("texto_ultron", "Seja frio.")
        self.escrever("base_foco", "Lançar o app")
        self.p.adicionar("Ana Lia", "Fale pouco.", "Ação")
        self.p.apagar("professor")
        self.mandar()
        self.assertFalse(self.achar("formPersonalidade").isVisible())
        self.assertTrue(self.achar("pessoa_ana_lia").isVisible())
        self.assertIsNone(self.achar("pessoa_professor"))
        self.assertEqual((self.achar("texto_ultron").property("text"), self.achar("base_foco").property("text")), ("Seja frio.", "Lançar o app"))
        self.clicar("salvarPessoa_ultron")
        self.assertEqual(self.enviados.pop(), ("PERSONALIDADE_EDITAR", {"id": "ultron", "texto": "Seja frio.", "chamada": "Ultron"}))
        self.p.editar("ultron", texto="Seja frio.")
        self.mandar()
        self.assertFalse(self.achar("salvarPessoa_ultron").property("ativo"))
        for onde in self.nas():
            self.foto(f"editar_ultron_{onde}")
        self.clicar("padraoPessoa_ultron")
        self.assertEqual(self.enviados.pop(), ("PERSONALIDADE_PADRAO", {"id": "ultron"}))
        self.p.restaurar()
        self.mandar()
        self.assertEqual(self.achar("texto_ultron").property("text"), ultron.JEITO)
        self.assertFalse(self.achar("salvarPessoa_ultron").property("ativo"))  # o espaço no fim do texto padrão não é uma mudança
        self.clicar("abrirPessoa_tia_benta")
        self.escrever("nome_tia_benta", "Vó Benta")
        for onde in self.nas():
            self.foto(f"editar_criada_{onde}")
        self.clicar("salvarPessoa_tia_benta")
        self.assertEqual(self.enviados.pop()[1]["nome"], "Vó Benta")
        self.clicar("descartarPessoa_tia_benta")
        self.assertEqual(self.achar("nome_tia_benta").property("texto"), "Tia Benta")
        self.clicar("apagarPessoa_tia_benta")
        self.assertEqual(self.enviados.pop(), ("PERSONALIDADE_APAGAR", {"id": "tia_benta"}))
        self.clicar("abrirPessoa_jarvis")                                      # leva ao bloco dela
        self.assertTrue(self.achar("base_jeito").property("activeFocus"))
        self.foto("ir_para_o_bloco")
        self.assertEqual(self.avisos, [])

    def test_pagina_do_relogio(self):
        self.p.adicionar("Tia Benta", "x", "Benta")
        self.p.adicionar("Professor", "x")
        self.mandar()
        self.janela.setProperty("aba", "apps")
        self.clicar("configurar_relogio")
        self.assertFalse(self.achar("avisoUltron").isVisible())
        self.assertEqual(self.achar("personalidade_jarvis").property("tipo"), "principal")
        self.clicar("personalidade_jarvis")                                    # já é ela: nada muda
        self.clicar("personalidade_ultron")
        self.assertEqual(self.enviados, [("RELOGIO_MUDAR", {"personalidade": "ultron"})])
        self.r.salvar = self.r.aoMudar = lambda: None
        self.r.mudar(self.enviados.pop()[1])
        self.mandar()
        self.assertIn('acorda por "Ultron"', self.achar("avisoUltron").property("text"))
        for onde in self.nas():
            for y, parte in ((0, "topo"), (330, "personalidade")):
                self.achar("paginaRelogio").setProperty("contentY", y)
                self.foto(f"relogio_{parte}_{onde}")
        self.r.mudar({"personalidade": "tia_benta"})
        self.mandar()
        self.assertEqual((self.achar("avisoUltron").isVisible(), self.achar("chamadaDoRelogio").isVisible()), (False, True))
        self.foto("relogio_benta_estreita")
        self.clicar("editarPersonalidades")
        self.assertEqual(self.enviados.pop(), ("PERSONALIDADES_VER", {}))
        self.assertEqual(self.avisos, [])


if __name__ == "__main__":
    unittest.main()
