"""DEV RAG: a memória de código, ao lado da memória da pessoa. Rode na pasta do projeto:  python testes/test_dev_rag.py -v"""
import importlib.util
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(AGENTE), str(AGENTE / "testes"), str(AGENTE / "skills"), str(AGENTE / "ilha")]

import contexto_agente  # noqa: E402
import test_bandeja  # noqa: E402
from _comum import controle  # noqa: E402
from controller import controlador_ilha  # noqa: E402
from controller.nucleo import Agente  # noqa: E402
from controller.router import Router  # noqa: E402
from model.lembrancas import memoria  # noqa: E402
from model.ia.cerebro import Cerebro  # noqa: E402
from test_ilha import IlhaFalsa  # noqa: E402
from test_memoria import embutir  # noqa: E402

CHAVE = "gsk_" + "a1B2c3D4e5F6g7H8"


def caiu(*a):
    raise OSError("recusou")


class Base(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.m = memoria.Memoria(self.pasta / "memoria.json", embutir)
        self.dev = memoria.MemoriaDev(self.pasta / "memoria_dev.json", embutir)
        for nome, valor in (("atual", self.m), ("dev", self.dev)):
            p = mock.patch.object(memoria, nome, valor)
            p.start()
            self.addCleanup(p.stop)

    def contexto(self, **valores):
        for nome, valor in valores.items():
            var = getattr(contexto_agente, nome)
            self.addCleanup(var.reset, var.set(valor))


class TesteMotor(Base):
    def test_arquivos_e_tipos_separados(self):
        self.m.adicionar("Bianca gosta de rock", "preferencia")
        self.dev.adicionar("Nomes de funções em português", "estilo")
        self.assertEqual(self.dev.adicionar("Usa Python", "preferencia")[0]["tipo"], "feito")          # tipo que é da outra
        self.assertEqual([i["texto"] for i in self.m.itens()], ["Bianca gosta de rock"])
        self.assertEqual(len(json.loads((self.pasta / "memoria_dev.json").read_text(encoding="utf-8"))["itens"]), 2)
        self.assertEqual(memoria.MemoriaDev.ARQUIVO.name, "memoria_dev.json")

    def test_segredo_nunca_entra(self):
        nota = self.dev.adicionar("A API key vem da variável de ambiente GROQ_API_KEY", "padrao")[0]
        for texto in (f"A Groq usa {CHAVE}", "banco em postgres://ana:segredo9@host/db", "token: abc123def456ghi", "senha:\ncavalo"):
            with self.assertRaisesRegex(ValueError, "não guarda segredos"):
                self.dev.adicionar(texto, "feito")
            with self.assertRaises(ValueError):
                self.dev.editar(nota["id"], texto)
        self.assertNotIn(CHAVE, "".join(p.read_text(encoding="utf-8") for p in self.pasta.iterdir()))
        self.assertEqual([i["texto"] for i in self.dev.itens()], [nota["texto"]])

    def test_particular_so_com_dado_pessoal_de_verdade(self):
        for texto, sim in (("Guarde senhas com bcrypt", False), ("O endereço do servidor vem da configuração", False), ("A classe filha chama a mãe", False),
                           ("Tratamento de erros com except específico", False), ("Valide o CPF antes de salvar", False), ("git@github.com é o remoto", False),
                           ("O teste usa o CPF 123.456.789-00", True), ("O aviso vai para ana@exemplo.com", True), ("O app guarda a minha senha", True),
                           ("Bianca tem TDAH e prefere funções curtas", True)):
            self.assertEqual(memoria.MemoriaDev.particular({"texto": texto}), sim, texto)


class TesteTarefa(Base):
    def setUp(self):
        super().setUp()
        self.dev.adicionar("No script Python, nomes de funções em português", "estilo")
        self.dev.adicionar("No script Python, não deixe print solto", "evitar")
        self.dev.adicionar("O script Python manda aviso para ana@exemplo.com", "feito")
        self.ditos = []
        agente = NS(nome="agente", agentesVistos=[], pedirAoAgente=lambda nome, texto, c: self.ditos.append(texto) or "ok",
                    cerebro=NS(ferramentas=lambda: [], conversar=lambda chat, autor, texto, extra, **k: self.ditos.append(texto + extra) or "ok", esquecer=lambda c: None))
        claude = NS(perguntar=lambda texto, c, a, codigo=None: self.ditos.append(texto) or "ok")
        self.router = Router(agente, {"router": {"claude": "sempre"}}, None, claude, None)
        self.router._clienteForte = lambda: (object(), "forte")
        self.router.gemini = NS(cliente=lambda p: (object(), "gemini"))
        self.router.groq = NS(reserva=lambda m: (object(), "nuvem"))
        self.contexto(local=True)

    def mandar(self, destino, descricao="criar um script Python com funções", **extra):
        tarefa = {"id": 1, "titulo": "Tarefa", "descricao": descricao, "pedido": "", "autor": "ana", "complexidade": "simples", **extra}
        antes = dict(tarefa)
        self.router.executar(tarefa, destino, lambda: False, lambda t: None)
        self.assertEqual(tarefa, antes)
        return self.ditos[-1]

    def test_codigo_leva_notas_para_todos_menos_o_servidor(self):
        for destino in ("claude", "forte", "gemini", "nuvem:x", "agente"):
            texto = self.mandar(destino)
            self.assertIn("Siga:\n- No script Python, nomes de funções em português", texto, destino)
            self.assertIn("Evite:\n- No script Python, não deixe print solto", texto, destino)
            self.assertNotIn("ana@exemplo.com", texto, destino)               # particular
        self.assertEqual(self.mandar("servidor:bia"), "criar um script Python com funções")

    def test_a_equipe_recebe_em_cada_passo(self):
        self.mandar("agente", complexidade="complexa")
        self.assertGreaterEqual(len(self.ditos), 2)
        self.assertTrue(all("Siga:" in d for d in self.ditos))

    def test_tarefa_comum_nao_leva(self):
        self.assertEqual(self.mandar("claude", "nomes em português para o cachorro"), "nomes em português para o cachorro")

    def test_sem_ollama_vazio_ou_desligado_a_tarefa_segue(self):
        pedido = "criar um script Python com funções"
        for dev in (memoria.MemoriaDev(self.pasta / "memoria_dev.json", caiu), memoria.MemoriaDev(self.pasta / "vazio.json", embutir), None):
            with mock.patch.object(memoria, "dev", dev):
                self.assertEqual(self.mandar("claude"), pedido)


class TesteSkill(Base):
    def setUp(self):
        super().setUp()
        spec = importlib.util.spec_from_file_location("skill_dev_rag_t", AGENTE / "skills" / "dev_rag" / "skill.py")
        self.skill = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.skill)

    def test_conversa_local(self):
        self.assertIn("Não fiz", self.skill.guardarNoDev("Nomes em português", "estilo"))         # quem não está neste PC
        self.contexto(local=True, nuvem=False)
        self.m.adicionar("Nomes em português no teclado", "fato")
        self.assertIn("Guardei no DEV RAG", self.skill.guardarNoDev("Nomes em português", "estilo"))
        r = self.skill.guardarNoDev(f"A chave é {CHAVE}", "feito")
        self.assertIn("não guarda segredos", r)
        self.assertNotIn(CHAVE, r)
        self.assertIn("Nomes em português", self.skill.buscarNoDev("nomes em português"))
        self.assertIn("Esqueci", self.skill.esquecerDoDev("nomes em português"))
        self.assertEqual((len(self.m.itens()), self.dev.itens()), (1, []))

    def test_na_nuvem_apagar_e_trocar_pedem_confirmacao(self):
        self.dev.adicionar("Nomes em português", "estilo")
        self.contexto(local=True, nuvem=True)
        pedidos = []
        controle.definirConfirmador(lambda p, *a: pedidos.append(p) and False)
        self.addCleanup(controle.definirConfirmador, None)
        self.assertIn("Não fiz", self.skill.esquecerDoDev("nomes em português"))
        self.assertIn("Não fiz", self.skill.guardarNoDev("Nomes em português!", "padrao"))
        self.assertEqual((len(pedidos), self.dev.itens()[0]["texto"]), (2, "Nomes em português"))

    def test_guardado_no_dev_nao_vai_para_a_memoria(self):
        """Nem na hora (Aprendiz), nem como novidade no resumo da conversa."""
        def create(messages, **kw):
            if messages[-1]["role"] == "tool":
                return NS(choices=[NS(message=NS(content="Guardei.", tool_calls=None))])
            f = NS(name="guardarNoDev", arguments=json.dumps({"texto": "Prefere funções curtas", "tipo": "estilo"}))
            return NS(choices=[NS(message=NS(content=None, tool_calls=[NS(id="c1", function=f)]))])
        ag = Agente(cerebro=Cerebro(cliente=NS(chat=NS(completions=NS(create=create)))))
        ag.memoria, ag.aprendiz, pronto = self.m, mock.Mock(), []
        ag._pensar = lambda chat, sim: None if sim else pronto.append(1)
        ag.conversarLocal("lembra que no código eu prefiro funções curtas", "ana")
        self.assertTrue(self.ate(lambda: pronto))
        self.assertEqual([i["texto"] for i in self.dev.itens()], ["Prefere funções curtas"])
        ag.aprendiz.agora.assert_not_called()
        perguntas = []
        memoria.Aprendiz(self.m, lambda: [{"role": "user", "content": "prefere funções curtas"}], lambda t: perguntas.append(t) or "[]").aprender()
        self.assertIn("- Prefere funções curtas", perguntas[0])

    @staticmethod
    def ate(pronto, espera=10):
        fim = time.time() + espera
        while not pronto() and time.time() < fim:
            time.sleep(0.02)
        return bool(pronto())


@unittest.skipUnless(sys.platform == "win32", "só no Windows")
class TestePainel(test_bandeja.Base):
    def test_ids_iguais_nunca_trocam_de_memoria(self):
        self.trocar(controlador_ilha.modMemoria, "Embutidor", lambda *a, **k: embutir)
        self.abrir()
        pessoa, dev = self.p.ilha.memoria, self.p.ilha.dev
        self.assertEqual((dev.arquivo, memoria.dev), (self.pasta / "memoria_dev.json", dev))
        j = IlhaFalsa(self.pasta / "ponte.json", papel="painel")
        self.addCleanup(j.fechar)
        j.enviar("MEMORIA_ADICIONAR", {"texto": "Ana gosta de rock", "tipo": "preferencia", "rag": "memoria"})
        j.esperar_girando(self, "MEMORIA", lambda d: len(d["itens"]) == 1)
        j.enviar("MEMORIA_ADICIONAR", {"texto": "Funções curtas", "tipo": "estilo", "rag": "dev"})
        itens = j.esperar_girando(self, "MEMORIA", lambda d: len(d["itens"]) == 2)["itens"]
        self.assertEqual([(i["id"], i["rag"]) for i in itens], [(1, "memoria"), ("dev:1", "dev")])
        j.enviar("MEMORIA_BUSCAR", {"texto": "funções curtas"})
        self.assertEqual(j.esperar_girando(self, "MEMORIA_ACHADOS")["ids"][0][0], "dev:1")
        j.enviar("MEMORIA_EDITAR", {"id": "dev:1", "texto": "Funções bem curtas"})
        j.esperar_girando(self, "MEMORIA", lambda d: "bem curtas" in json.dumps(d))
        self.assertEqual(pessoa.itens()[0]["texto"], "Ana gosta de rock")
        j.enviar("MEMORIA_ADICIONAR", {"texto": f"A chave é {CHAVE}", "tipo": "feito", "rag": "dev"})
        self.assertIn("não guarda segredos", j.esperar_girando(self, "AVISO", lambda d: d["nivel"] == "erro")["texto"])
        j.enviar("MEMORIA_APAGAR", {"id": "dev:1"})
        j.esperar_girando(self, "MEMORIA", lambda d: len(d["itens"]) == 1)
        self.assertEqual((len(pessoa.itens()), dev.itens()), (1, []))
        self.p.fechar()
        self.assertIsNone(memoria.dev)


class TesteJanela(unittest.TestCase):
    ITEM = {"texto": "x", "origem": "você", "criado": "hoje", "atualizado": "hoje", "particular": False}

    def abrir(self):
        import PySide6.QtQuick  # noqa: F401
        from PySide6.QtWidgets import QApplication
        import painel_janela
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            return (app, *painel_janela.criar(Path(tmp) / "ponte.json"))

    def test_filtro_e_nova_nota(self):
        from PySide6.QtCore import QMetaObject, QObject
        app, motor, ponte, janela = self.abrir()
        enviados = []
        ponte.enviar = lambda acao, dados: enviados.append((acao, dados.toVariant()))
        item = self.ITEM
        ponte.recebido.emit("MEMORIA", {"itens": [{**item, "id": 1, "tipo": "fato", "rag": "memoria"}, {**item, "id": "dev:1", "tipo": "estilo", "rag": "dev"}],
                                        "ligacoes": [], "modelo": "", "erro": "", "erroDev": "travado", "aprender": True, "base": []})
        app.processEvents()
        pagina = janela.findChild(QObject, "paginaMemoria")
        self.assertEqual((pagina.property("vistos"), pagina.property("erros")), (2, "DEV RAG: travado"))
        pagina.setProperty("filtro", "dev")
        self.assertEqual(pagina.property("vistos"), 1)
        pagina.setProperty("escolhida", "dev:1")
        QMetaObject.invokeMethod(janela.findChild(QObject, "esquecerLembranca"), "acionado")
        janela.findChild(QObject, "novaLembranca").setProperty("texto", "Funções curtas")
        QMetaObject.invokeMethod(janela.findChild(QObject, "guardarLembranca"), "acionado")
        self.assertEqual(enviados, [("MEMORIA_APAGAR", {"id": "dev:1"}), ("MEMORIA_ADICIONAR", {"texto": "Funções curtas", "tipo": "estilo", "rag": "dev"})])
        del motor

    def test_cerebro_3d(self):
        from PySide6.QtCore import QMetaObject, QObject
        from PySide6.QtQml import QQmlExpression, qmlContext
        app, motor, ponte, janela = self.abrir()
        avisos = []
        motor.warnings.connect(lambda lista: avisos.extend(a.toString() for a in lista))
        pagina, tela, botao = (janela.findChild(QObject, n) for n in ("paginaMemoria", "grafoMemoria", "alternar3d"))

        def js(codigo):
            conta = QQmlExpression(qmlContext(tela), pagina, f"JSON.stringify({codigo})")
            texto = conta.evaluate()
            self.assertFalse(conta.hasError(), conta.error().toString())
            return json.loads(texto[0] if isinstance(texto, tuple) else texto)

        def receber(itens, ligacoes):
            ponte.recebido.emit("MEMORIA", {"itens": itens, "ligacoes": ligacoes, "modelo": "", "erro": "", "erroDev": "", "aprender": True, "base": []})
            app.processEvents()
        receber([{**self.ITEM, "id": n, "tipo": t, "rag": "memoria"} for n, t in enumerate(("fato", "rotina", "pessoa", "conversa"), 1)]
                + [{**self.ITEM, "id": f"dev:{n}", "tipo": t, "rag": "dev"} for n, t in enumerate(("estilo", "erro", "feito"), 1)], [[1, 2, 0.8]])
        em2d = "[nos.map(n => [n.id, n.x, n.y]), zoom, dx, dy]"
        antes = js(em2d)
        self.assertEqual((pagina.property("em3d"), botao.property("texto")), (False, "3D"))
        QMetaObject.invokeMethod(botao, "acionado")
        self.assertEqual((pagina.property("em3d"), botao.property("texto"), js("relogio.running")), (True, "2D", False))
        nos, meio = js("nosEm3d()"), js("tela.width / 2")
        self.assertEqual(len(nos), 7)
        for no in nos:
            self.assertEqual(no["x"] > meio, no["rag"] == "dev", no["id"])                 # cada memória no seu hemisfério
            self.assertEqual(js(f"noEm({no['x']}, {no['y']}).id"), no["id"])
        QMetaObject.invokeMethod(botao, "acionado")
        self.assertEqual((js(em2d), js("relogio.running")), (antes, True))                 # o 2D ficou como estava, e a simulação continua
        QMetaObject.invokeMethod(botao, "acionado")
        js("(nos[1].lugar = nos[0].lugar, sobre = null)")                                  # um em cima do outro: ganha o da frente
        self.assertEqual(js("(p => noEm(p.x, p.y).id === nosEm3d().filter(n => n.id === 1 || n.id === 2).pop().id)(nosEm3d().find(n => n.id === 1))"), True)
        pagina.setProperty("filtro", "dev")
        self.assertEqual({n["rag"] for n in js("nosEm3d()")}, {"dev"})
        self.assertGreater(js("montarCasca().filter(p => p.rag && p.linhas.length > 100).length"), 1)
        pagina.setProperty("filtro", "tudo")
        receber([], [])
        self.assertEqual((js("nosEm3d()"), js("noEm(100, 100)")), ([], None))
        self.assertEqual(avisos, [])


if __name__ == "__main__":
    unittest.main()
