"""O que a pessoa está fazendo numa tela não se perde quando o agente manda os dados de novo: o que ela escreve, o foco do teclado, as
respostas já dadas e o lugar na lista. Telas de verdade, offscreen, sem agente nem rede.
Rode na pasta do projeto:  python testes/test_telas_vivas.py -v"""
import copy
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "ilha")]
import PySide6.QtQuick  # noqa: E402,F401
from PySide6.QtCore import QMetaObject, QObject, Q_ARG, qInstallMessageHandler  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
import ilha  # noqa: E402
import painel_janela  # noqa: E402
from controller import ponte_local  # noqa: E402
from controller.monitor import Monitor  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        self.pasta, self.problemas = Path(pasta.name), []
        antigo = qInstallMessageHandler(lambda tipo, onde, texto: self.problemas.append(texto))
        self.addCleanup(qInstallMessageHandler, antigo)

    def tearDown(self):
        self.assertEqual([p for p in self.problemas if not p.startswith("This plugin does not support")], [])

    def abrir(self, modulo):
        self.motor, self.ponte, self.j = modulo.criar(self.pasta / "ponte.json")
        self.enviados = []
        self.ponte.enviar = lambda acao, dados=None: self.enviados.append(acao)
        self.j.show()
        self.addCleanup(self.j.close)
        self.girar()

    def girar(self, segundos=0.1):
        fim = time.monotonic() + segundos
        while time.monotonic() < fim:
            self.app.processEvents()
            time.sleep(0.003)

    def mandar(self, acao, dados):
        self.ponte.recebido.emit(acao, copy.deepcopy(dados))
        self.girar()

    def achar(self, nome):
        pilha = [self.j.contentItem()]          # o que nasce num Repeater não aparece no findChild
        while pilha:
            i = pilha.pop()
            if i.objectName() == nome:
                return i
            pilha += i.childItems()

    def foco(self):
        i = self.j.activeFocusItem()
        return i.objectName() if i else ""


class TestePainel(Base):
    def setUp(self):
        super().setUp()
        self.abrir(painel_janela)

    MEMORIA = {"itens": [{"id": n, "texto": f"nota {n}", "tipo": "fato", "rag": "memoria", "criado": "hoje", "origem": "pessoa"} for n in (1, 2)],
               "ligacoes": [], "modelo": "", "erro": "", "erroDev": "", "aprender": True,
               "base": [{"id": "foco", "titulo": "Foco", "texto": "a", "limite": 100, "padrao": False},
                        {"id": "retrato", "titulo": "Retrato", "texto": "b", "limite": 100, "padrao": False}]}

    def test_o_que_se_escreve_na_memoria_fica(self):
        m = copy.deepcopy(self.MEMORIA)
        self.j.setProperty("aba", "memoria")
        self.mandar("MEMORIA", m)
        pagina = self.achar("paginaMemoria")
        pagina.setProperty("vista", "base")
        self.assertEqual(self.achar("base_foco").property("text"), "a")
        self.achar("base_foco").setProperty("text", "escrevendo")
        m["base"][1]["texto"] = "o agente mudou este"
        self.mandar("MEMORIA", m)
        self.assertEqual([self.achar(f"base_{b}").property("text") for b in ("foco", "retrato")], ["escrevendo", "o agente mudou este"])
        m["base"][0]["texto"] = "salvo"                      # o próprio bloco mudou: o campo acompanha
        self.mandar("MEMORIA", m)
        self.assertEqual(self.achar("base_foco").property("text"), "salvo")

        pagina.setProperty("vista", "grafo")
        pagina.setProperty("escolhida", 1)
        self.girar()
        editor = self.achar("editorLembranca")
        editor.insert(0, "minha ")
        m["itens"].append({**m["itens"][0], "id": 3})
        self.mandar("MEMORIA", m)
        self.assertEqual(editor.property("text"), "minha nota 1")
        pagina.setProperty("escolhida", 2)
        self.assertEqual(editor.property("text"), "nota 2")

    def test_o_grafo_so_se_mexe_a_vista(self):
        self.mandar("MEMORIA", self.MEMORIA)
        pagina = self.achar("paginaMemoria")                # guardada: sem ela, o PySide perde os filhos
        rodando = lambda: pagina.findChild(QObject, "simulacao").property("running")  # noqa: E731
        self.assertFalse(rodando())        # outra aba aberta
        self.j.setProperty("aba", "memoria")
        self.assertTrue(rodando())
        self.j.setProperty("aba", "geral")
        self.girar()
        self.assertFalse(rodando())

    def test_o_teclado_fica_onde_estava(self):
        monitor = Monitor({}, arquivo=self.pasta / "monitor.json").estado()
        self.j.setProperty("aba", "apps")
        apps = {"lista": [{"id": i, "nome": i, "descricao": "", "chave": True, "ligado": False} for i in ("monitor", "relogio")], "dentro": True}
        self.mandar("APPS", apps)
        self.achar("ligar_relogio").forceActiveFocus()
        apps["lista"][1]["ligado"] = True
        self.mandar("APPS", apps)
        self.assertEqual(self.foco(), "ligar_relogio")

        self.achar("paginaApps").setProperty("aberto", "monitor")
        self.mandar("MONITOR", monitor)
        self.achar("item_cpu_uso").forceActiveFocus()
        monitor["grupos"][0]["itens"][0]["valor"] = "42 %"   # os valores chegam a cada 2 s
        self.mandar("MONITOR", monitor)
        self.assertEqual(self.foco(), "item_cpu_uso")

        self.j.setProperty("aba", "skills")
        skills = {"lista": [{"nome": f"s{n}", "descricao": "", "erro": "", "ligada": True, "sempre": False, "ferramentas": []} for n in range(5)]}
        self.mandar("SKILLS", skills)
        self.achar("chave_s2").forceActiveFocus()
        skills["lista"][2]["ligada"] = False
        self.mandar("SKILLS", skills)
        self.assertEqual((self.foco(), self.achar("chave_s2").property("ligada")), ("chave_s2", False))
        self.mandar("SKILLS", {"lista": skills["lista"][:2]})          # a lista encolhe sem erro no console
        self.assertIsNone(self.achar("chave_s4"))

        self.j.setProperty("aba", "modelos")
        papel = {"id": "conversa", "nome": "Conversa", "descricao": "", "atual": "local",
                 "opcoes": [{"id": i, "nome": i, "detalhe": "", "resumo": "", "problema": ""} for i in ("local", "groq")]}
        modelos = {"papeis": [papel], "modo": "local", "local": {"url": "", "modelo": "", "modeloVisao": ""}, "nuvem": {"url": "", "modelo": "", "modeloVisao": ""},
                   "instalados": [], "erroLocal": "", "erroNuvem": "", "minutos": "10", "eco": False}
        self.mandar("MODELOS", modelos)
        self.achar("papel_conversa").forceActiveFocus()
        papel["atual"] = "groq"
        self.mandar("MODELOS", modelos)
        self.assertEqual(self.foco(), "papel_conversa")


class TesteIlha(Base):
    def setUp(self):
        super().setUp()
        self.abrir(ilha)

    def pedido(self, id):
        return {"id": id, "tipo": "pergunta", "origem": "claude", "titulo": id, "espera": 60, "expiraEm": time.time() + 60,
                "perguntas": [{"question": q, "options": [{"label": "Sim"}]} for q in ("uma", "duas")]}

    def test_outro_pedido_na_fila_nao_apaga_as_respostas(self):
        self.mandar("PEDIDO", self.pedido("a"))
        cartao = self.achar("cartao")
        QMetaObject.invokeMethod(cartao, "escolher", Q_ARG("QVariant", "Sim"))
        self.girar(0.8)
        self.assertEqual((cartao.property("indice"), cartao.property("armado")), (1, True))
        self.mandar("PEDIDO", self.pedido("b"))
        self.assertEqual((cartao.property("indice"), cartao.property("armado"), cartao.property("total")), (1, True, 2))
        self.mandar("PEDIDO_FECHADO", {"id": "a"})           # agora é outro: do começo, e sem aceitar um clique que já vinha
        self.assertEqual((cartao.property("indice"), cartao.property("armado")), (0, False))

    def test_a_lista_de_tarefas_nao_volta_ao_comeco(self):
        tarefas = {"tarefas": [{"id": n, "titulo": f"t{n}", "prioridade": "normal", "estado": "trabalhando", "andamento": "", "resultado": "", "descricao": "", "com": ""}
                               for n in range(1, 31)], "trabalhando": 1, "destinos": []}
        self.mandar("TAREFAS", tarefas)
        self.j.setProperty("aba", "tarefas")
        self.mandar("ABRIR", {})
        self.girar(0.4)

        def listas(i):
            for f in i.childItems():
                yield f
                yield from listas(f)
        lista = next(i for i in listas(self.j.contentItem()) if i.property("count") == 30)
        lista.setProperty("contentY", 200.0)
        tarefas["tarefas"][0]["andamento"] = "lendo"
        self.mandar("TAREFAS", tarefas)
        self.assertEqual(lista.property("contentY"), 200.0)
        self.mandar("TAREFAS", {**tarefas, "tarefas": tarefas["tarefas"][:1]})
        self.assertEqual(lista.property("count"), 1)

    def test_abrir_na_aba_pedida(self):
        self.mandar("ABRIR", {"aba": "voz"})
        self.assertEqual((self.j.property("aba"), self.j.property("aberta")), ("voz", True))
        for sem in ({}, {"aba": "inventada"}):               # fica na que estava
            self.mandar("ABRIR", sem)
            self.assertEqual(self.j.property("aba"), "voz")
        self.mandar("ABRIR", {"aba": "agente"})
        self.assertEqual(self.j.property("aba"), "agente")


class TesteLimite(Base):
    def test_texto_grande_demais_nao_derruba_a_janela(self):
        """Acima do limite, a ponte do agente corta a ligação, e a janela sem agente se fecha."""
        self.assertEqual(ilha.MAX_LINHA, ponte_local.MAX_LINHA)
        p, chegou = ilha.Ponte(self.pasta / "ponte.json"), []
        p.recebido.connect(lambda acao, dados: chegou.append(acao))
        p.socket = mock.Mock()
        p.enviar("MENSAGEM", {"texto": "á" * ilha.MAX_LINHA})
        p.socket.write.assert_not_called()
        self.assertEqual(chegou, ["FERRAMENTA", "AVISO"])
        p.enviar("MENSAGEM", {"texto": "oi"})
        p.socket.write.assert_called_once()


if __name__ == "__main__":
    unittest.main()
