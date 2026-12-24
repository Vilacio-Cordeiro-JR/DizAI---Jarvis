"""O app GitHub numa área estreita, como dentro da ilha (AppGithub.qml e GithubAjustes.qml): nada cortado, nada por cima de nada e nada perdido.
Não fala com o GitHub: os dados são de mentira.
Rode na pasta do projeto:  python testes/test_github_estreito.py -v      (com CAPTURAS=<pasta>, guarda as imagens das telas)"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":          # sem janela, o Qt não acha as fontes do Windows, e os textos saem largos demais
    os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"))
sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent.parent / "ilha")]

import PySide6.QtQuick  # noqa: E402, F401
from PySide6.QtCore import QMetaObject, QPointF, QRectF, Qt, qInstallMessageHandler  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import app_janela  # noqa: E402

app = QApplication.instance() or QApplication([])
VAZIO = {"contas": {"repos": "", "notificacoes": ""}, "acessos": {}, "notificacoes": False, "nuvem": False}
CHEIO = {**VAZIO, "contas": {"repos": "ana", "notificacoes": "ana"}, "acessos": {"ana/jarvis": "mexer", "ana/site": "ver"}, "notificacoes": True}
TITULOS = ("Corrige a voz que cortava no fim da frase", "Bug", "O instalador para no meio quando o OneDrive está sincronizando a pasta de dados do agente e ninguém é avisado")
AVISOS = [{"id": str(i), "nova": i % 3 != 1, "titulo": TITULOS[i % 3], "data": "2025-12-20T10:00:00Z", "repo": ("ana/jarvis", "uma-organizacao-de-nome-comprido/projeto-tambem-comprido")[i % 2],
           "tipo": "Pull request", "motivo": "pediram a sua revisão", "pagina": "" if i == 4 else "https://github.com/x"} for i in range(12)]
REPOS = [{"nome": n, "privado": i % 2 == 0, "descricao": d, "data": "2025-12-20T10:00:00Z", "pagina": "https://github.com/x"} for i, (n, d) in enumerate((
    ("ana/jarvis", "Agente pessoal para o Windows"), ("ana/site", ""),
    ("uma-organizacao-de-nome-comprido/projeto-tambem-comprido", "Uma descrição longa, que conta tudo o que o projeto faz e que não cabe em uma linha só da tela estreita"),
    *((f"ana/r{n}", "") for n in range(6))))]
TELAS = [(w, h) for w in (474, 360, 639) for h in (540, 260)]


class TestEstreito(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        problemas = []
        self.addCleanup(lambda: self.assertEqual([p for p in problemas if ".qml" in p], []))
        self.addCleanup(qInstallMessageHandler, qInstallMessageHandler(lambda tipo, onde, texto: problemas.append(texto)))
        self.motor, self.ponte, self.janela = app_janela.criar(Path(self.tmp.name) / "ponte.json", "github")
        self.addCleanup(self.fechar)
        self.enviados = []
        self.ponte.enviar = lambda acao, dados: self.enviados.append((acao, dados.toVariant()))
        self.janela.setProperty("encaixada", True)
        self.janela.show()
        self.tamanho(474, 540)

    def fechar(self):
        self.janela.close()
        app.processEvents()
        del self.motor

    def tamanho(self, w, h):
        self.janela.resize(w, h)
        QTest.qWait(40)
        self.assertEqual((self.janela.width(), self.janela.height()), (w, h))

    def estado(self, d):
        self.ponte.recebido.emit("GITHUB_ESTADO", d)

    def encher(self):
        self.estado(CHEIO)
        self.ponte.recebido.emit("GITHUB_NOTIFICACOES", {"itens": AVISOS, "mais": True, "numero": 1, "pedido": self.janela.property("pedido")})
        self.ponte.recebido.emit("GITHUB_REPOS", {"lista": REPOS, "cortado": True})
        QTest.qWait(40)

    def achar(self, nome, onde=None):
        onde = onde or self.janela.contentItem()
        if onde.objectName() == nome:
            return onde
        return next((x for x in (self.achar(nome, i) for i in onde.childItems()) if x), None)

    def clicar(self, nome):
        """Com o mouse, no meio do item: só funciona se ele estiver à vista."""
        item = self.achar(nome)
        QTest.mouseClick(self.janela, Qt.LeftButton, Qt.NoModifier, item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())
        QTest.qWait(40)

    def rolagem(self):
        return self.achar({"notificacoes": "listaDeAvisos", "repos": "listaDeRepos"}[self.janela.property("aba")])

    def vistos(self):
        """Os textos, botões e chaves à vista: (nome, pais, retângulo inteiro, parte que aparece)."""
        lista = []

        def andar(item, pais, corte):
            if not item.isVisible() or item.opacity() == 0:
                return
            r = item.mapRectToScene(QRectF(0, 0, item.width(), item.height()))
            if item.clip():
                corte = corte.intersected(r)
            texto = item.property("truncated") is not None
            botao = item.property("tipo") is not None and item.property("ativo") is not None      # sem metaObject(): o PySide o confunde com itens novos
            if (texto and item.property("text")) or botao or item.property("rotulo") and item.property("ligada") is not None:
                nome = item.property("text") if texto else item.objectName() or item.property("texto")
                aparece = r.intersected(corte)
                if aparece.width() > 0 and aparece.height() > 0:
                    lista.append((nome, pais, item, r, aparece))
            for f in item.childItems():
                andar(f, pais + [item], corte)
        andar(self.janela.contentItem(), [], QRectF(0, 0, self.janela.width(), self.janela.height()))
        return lista

    def conferir(self, onde):
        lista = self.vistos()
        self.assertGreater(len(lista), 3, onde)
        for nome, _, item, r, aparece in lista:
            self.assertAlmostEqual(r.width(), aparece.width(), delta=0.5, msg=f"{onde}: passa da borda: {nome}")
            if item.property("truncated") is not None:
                self.assertFalse(item.property("truncated"), f"{onde}: cortado: {nome}")
                self.assertLessEqual(item.property("contentWidth"), item.width() + 0.5, f"{onde}: maior que o lugar: {nome}")
        for i, (nome, pais, item, _, a) in enumerate(lista):
            for nome2, pais2, item2, _, b in lista[i + 1:]:
                junto = a.intersected(b)
                if item not in pais2 and item2 not in pais and junto.width() > 0.5 and junto.height() > 0.5:
                    self.fail(f"{onde}: {nome!r} por cima de {nome2!r}")

    def capturar(self, nome):
        if os.environ.get("CAPTURAS"):
            QTest.qWait(300)
            self.assertTrue(self.janela.grabWindow().save(str(Path(os.environ["CAPTURAS"]) / f"estreito_github_{nome}.png")))

    def test_nada_cortado_nem_por_cima(self):
        for w, h in TELAS:
            for dados in ("vazio", "sem itens", "cheio"):
                self.estado(VAZIO)
                if dados == "sem itens":
                    self.estado(CHEIO)                          # também com "Carregando..."
                elif dados == "cheio":
                    self.encher()
                self.tamanho(w, h)
                for aba in ("notificacoes", "repos", "ajustes"):
                    self.janela.setProperty("aba", aba)
                    QTest.qWait(20)
                    onde = f"{w}x{h} {dados} {aba}"
                    self.conferir(onde)
                    rolagem = self.achar("ajustes").childItems()[0] if aba == "ajustes" else self.rolagem()
                    while rolagem.isVisible() and not rolagem.property("atYEnd"):          # até o fim, uma tela de cada vez
                        rolagem.setProperty("contentY", min(rolagem.property("contentY") + rolagem.height(), rolagem.property("originY") + rolagem.property("contentHeight") - rolagem.height()))
                        QTest.qWait(10)
                        self.conferir(onde + " rolado")

    def test_ajustes_com_todos_os_botoes(self):
        self.encher()
        self.janela.setProperty("aba", "ajustes")
        for w in (474, 360):
            self.tamanho(w, 540)
            QMetaObject.invokeMethod(self.achar("remover_repos"), "acionado")
            QTest.qWait(40)
            self.assertEqual(self.achar("remover_repos").property("texto"), "Sim, remover deste PC")
            self.conferir(f"{w} certeza")
            self.capturar(f"ajustes_certeza_{w}")
            self.estado(VAZIO)
            self.achar("ajustes").setProperty("ocupado", "repos")
            QTest.qWait(40)
            self.conferir(f"{w} conferindo")
            self.achar("ajustes").setProperty("ocupado", "")
            self.encher()
            self.achar("ajustes").setProperty("trocando", "repos")
            QTest.qWait(40)
            self.conferir(f"{w} trocando")
            self.achar("ajustes").setProperty("trocando", "")

    def test_mudar_de_largura_nao_perde_nada(self):
        self.estado(VAZIO)
        campo = self.achar("token_repos")
        campo.setProperty("texto", "github_pat_meio")
        self.tamanho(960, 660)
        self.assertFalse(self.janela.property("estreita"))
        self.tamanho(360, 260)
        self.assertTrue(self.janela.property("estreita"))
        self.assertIs(self.achar("token_repos"), campo)
        self.assertEqual((campo.property("texto"), self.janela.property("aba")), ("github_pat_meio", "ajustes"))
        self.tamanho(474, 540)
        self.encher()
        self.clicar("aba_notificacoes")
        self.clicar("soNovas")
        self.assertEqual(self.enviados[-1][1]["soNovas"], True)
        self.enviados.clear()
        for aba in ("notificacoes", "repos"):
            self.clicar("aba_" + aba)
            lista = self.rolagem()
            QMetaObject.invokeMethod(lista, "positionViewAtEnd")
            for tamanho in ((960, 660), (360, 260), (700, 460), (474, 540)):
                self.tamanho(*tamanho)
                self.assertEqual((self.janela.property("aba"), self.janela.property("soNovas")), (aba, True))
                y, topo = lista.property("contentY"), lista.property("originY")
                self.assertTrue(topo - 1 <= y <= max(topo, topo + lista.property("contentHeight") - lista.height()) + 1, f"{aba} {tamanho}: a lista ficou fora do lugar")
                self.assertGreater(len([1 for _, pais, *_ in self.vistos() if lista in pais]), 1, f"{aba} {tamanho}: a lista sumiu")
        self.assertEqual(self.enviados, [])                     # e não pede tudo de novo

    def test_a_explicacao_dos_repositorios_comeca_a_vista(self):
        self.encher()
        self.janela.setProperty("aba", "repos")
        lista = self.rolagem()
        for tamanho in ((474, 540), (360, 260), (960, 660), (360, 540)):
            self.tamanho(*tamanho)
            self.assertAlmostEqual(lista.property("contentY"), lista.property("originY"), delta=1, msg=str(tamanho))
        explica = next(r for nome, pais, _, r, a in self.vistos() if lista in pais and nome.startswith("Todos começam fechados") and r == a)
        self.assertGreater(explica.height(), 20)

    def test_abas_no_alto_e_cliques(self):
        self.encher()
        for w in (474, 360):
            self.tamanho(w, 540)
            abas = [self.achar("aba_" + n) for n in ("notificacoes", "repos", "ajustes")]
            self.assertEqual(len({a.mapToScene(QPointF(0, 0)).y() for a in abas}), 1)
            for nome in ("repos", "ajustes", "notificacoes"):
                self.clicar("aba_" + nome)
                self.assertEqual(self.janela.property("aba"), nome)
            self.clicar("lida_0")
            self.assertEqual(self.enviados[-1], ("GITHUB_LIDA", {"id": "0"}))
            self.clicar("abrir_0")
            self.assertEqual(self.enviados[-1][0], "GITHUB_ABRIR")
            self.clicar("aba_repos")
            self.clicar("ver_ana/jarvis")
            self.assertEqual(self.enviados[-1], ("GITHUB_ACESSO", {"repo": "ana/jarvis", "acesso": "ver"}))
            self.clicar("abrir_ana/jarvis")
            self.assertEqual(self.enviados[-1][0], "GITHUB_ABRIR")
            self.clicar("atualizar")
            self.assertEqual(self.enviados[-1][0], "GITHUB_REPOS")
            self.encher()

    def test_so_com_o_teclado(self):
        """O Tab passa por tudo, e o que recebe o teclado aparece inteiro."""
        self.encher()
        self.janela.requestActivate()
        for aba, ultimo in (("notificacoes", "abrir_11"), ("repos", "abrir_ana/r5"), ("ajustes", "chave_nuvem")):
            self.tamanho(360, 260)
            self.achar("aba_" + aba).forceActiveFocus()
            QTest.keyClick(self.janela, Qt.Key_Return)
            self.assertEqual(self.janela.property("aba"), aba)
            QTest.qWait(150)                                    # as linhas de fora da vista são criadas aos poucos
            passou = []
            for _ in range(90):
                QTest.keyClick(self.janela, Qt.Key_Tab)
                QTest.qWait(5)
                foco = self.janela.activeFocusItem()
                passou.append(foco.objectName())
                r = foco.mapRectToScene(QRectF(0, 0, foco.width(), foco.height()))
                self.assertTrue(QRectF(0, 0, 360, 260).contains(r), f"{aba}: {foco.objectName() or foco.property('texto')} fora da vista: {r}")
                if foco.objectName().startswith("aba_") and len(passou) > 3:
                    break
            self.assertIn(ultimo, passou)
            if aba != "ajustes":                                # na ordem da tela, sem pular linha
                ids = [n.split("_", 1)[1] for n in passou if n.startswith("abrir_")]
                self.assertEqual(ids, [a["id"] for a in AVISOS if a["pagina"]] if aba == "notificacoes" else [r["nome"] for r in REPOS])
            if aba == "notificacoes":                           # chegando ao fim, "Mais antigas" também recebe o Tab
                self.rolagem().setProperty("contentY", self.rolagem().property("originY") + self.rolagem().property("contentHeight") - self.rolagem().height())
                self.achar("atualizar").forceActiveFocus()
                QTest.keyClick(self.janela, Qt.Key_Tab)
                self.assertEqual(self.janela.activeFocusItem().objectName(), "maisAntigas")

    def test_minimo_so_encaixada(self):
        self.assertEqual((self.janela.minimumWidth(), self.janela.minimumHeight()), (360, 260))
        self.janela.setProperty("encaixada", False)
        self.assertEqual((self.janela.minimumWidth(), self.janela.minimumHeight()), (700, 460))

    def test_ocupada(self):
        ocupada = lambda: self.janela.property("ocupada")       # noqa: E731
        self.estado(VAZIO)
        self.assertFalse(ocupada())
        repos, avisos = self.achar("token_repos"), self.achar("token_notificacoes")
        repos.setProperty("texto", "  ")
        self.assertFalse(ocupada())
        repos.setProperty("texto", "github_pat_x")
        avisos.setProperty("texto", "ghp_x")
        self.janela.setProperty("aba", "repos")                 # noutra aba, continua digitado
        self.assertTrue(ocupada())
        QMetaObject.invokeMethod(self.achar("ligar_repos"), "acionado")
        self.assertTrue(ocupada())                              # falta o outro
        avisos.setProperty("texto", "")
        self.assertFalse(ocupada())
        self.encher()
        self.achar("ajustes").setProperty("trocando", "repos")
        repos.setProperty("texto", "github_pat_y")
        self.assertTrue(ocupada())
        self.ponte.recebido.emit("GITHUB_LIGADO", {"tipo": "repos"})
        self.assertFalse(ocupada())

    def test_capturas(self):
        self.estado(VAZIO)
        self.capturar("ajustes_sem_token")
        self.janela.setProperty("aba", "repos")
        self.capturar("repos_sem_token")
        self.encher()
        for aba in ("notificacoes", "repos", "ajustes"):
            self.janela.setProperty("aba", aba)
            self.capturar(aba)
        self.tamanho(360, 260)
        for aba in ("notificacoes", "repos"):
            self.janela.setProperty("aba", aba)
            self.capturar(f"{aba}_360x260")
        self.tamanho(474, 540)
        self.ponte.recebido.emit("GITHUB_AVISO", {"texto": "Token ligado na conta ana.", "nivel": "ok"})
        self.capturar("aviso")
        self.assertEqual(self.janela.property("aba"), "repos")


if __name__ == "__main__":
    unittest.main()
