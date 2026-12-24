"""Memória curta no pedido, falas curtas que dependem da anterior ("e amanhã?", "repete", "mais alto") e filtros da escuta."""
import json
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills")]
from controller import instantaneo  # noqa: E402
from controller.nucleo import CHAT_LOCAL, Agente  # noqa: E402
from model.ia.cerebro import Cerebro, eliptica  # noqa: E402
from voz.controlador import HESITACAO  # noqa: E402
from voz.nome import chamou  # noqa: E402


class Modelo:
    def __init__(self, *respostas):
        self.respostas, self.pedidos = list(respostas), []
        self.chat = NS(completions=self)

    def create(self, **k):
        self.pedidos.append(json.loads(json.dumps(k["messages"])))
        return NS(choices=[NS(message=NS(content=self.respostas.pop(0), tool_calls=None))])


def textos(pedido):
    return " | ".join(m["content"] or "" for m in pedido)


def ate(condicao, segundos=5):
    fim = time.monotonic() + segundos
    while not condicao() and time.monotonic() < fim:
        time.sleep(0.02)
    return condicao()


class TesteHistoricoNoPedido(unittest.TestCase):
    def test_a_conversa_anterior_vai_no_pedido(self):
        m = Modelo("Amanhã faz 25 graus em Santos.", "Na terça, 22.")
        c = Cerebro(cliente=m)
        c.conversar("a", "ana", "como vai estar o tempo amanhã em Santos?", rodadas=0)
        c.conversar("a", "ana", "e na terça?", rodadas=0)
        segundo = textos(m.pedidos[1])
        self.assertIn("tempo amanhã em Santos", segundo)
        self.assertIn("Amanhã faz 25 graus", segundo)
        self.assertIn("# Continuação", segundo)              # a fala curta vai marcada como continuação

    def test_na_nuvem_tambem(self):
        local, nuvem = Modelo(), Modelo("Oi!", "De nada.")
        c = Cerebro(cliente=local)
        c.reserva = lambda: (nuvem, "groq")
        c.conversar("a", "ana", "oi", naNuvem=True, rodadas=0)
        c.conversar("a", "ana", "valeu", naNuvem=True, rodadas=0)
        self.assertIn("Oi!", textos(nuvem.pedidos[1]))
        self.assertEqual(local.pedidos, [])

    def test_turno_sem_modelo_entra_no_historico_e_e_aparado(self):
        m = Modelo("Desci mais.")
        c = Cerebro(cliente=m)
        c.anotarTurno("a", "ana", "rola pra baixo", "Pronto.")
        c.conversar("a", "ana", "e agora?", rodadas=0)
        self.assertIn("rola pra baixo", textos(m.pedidos[0]))
        for n in range(40):
            c.anotarTurno("a", "ana", f"pedido {n}", "Pronto.")
        h = c.historicos["a"]
        self.assertLessEqual(len(h), c.LIMITE_HISTORICO)
        self.assertEqual((h[0]["role"], h[1]["role"], h[-1]["content"]), ("system", "user", "Pronto."))

    def test_eliptica(self):
        for frase in ("e amanhã?", "(voz) e lá?", "o mesmo pra Ana", "faz de novo", "quanto custa isso?"):
            self.assertTrue(eliptica(frase), frase)
        for frase in ("e aí, tudo bem?", "abre o bloco de notas", "que horas são",
                      "me explica como funciona a fotossíntese nas plantas verdes"):
            self.assertFalse(eliptica(frase), frase)

    def test_fala_completa_nao_ganha_continuacao(self):
        m = Modelo("a", "b")
        c = Cerebro(cliente=m)
        c.conversar("a", "ana", "oi", rodadas=0)
        c.conversar("a", "ana", "me conta uma curiosidade sobre o espaço", rodadas=0)
        self.assertNotIn("# Continuação", textos(m.pedidos[1]))


class TesteAgente(unittest.TestCase):
    def setUp(self):
        instantaneo.esquecer()
        self.m = Modelo("Desci mais um pouco, a página acabou.", "Era isso.")
        self.c = Cerebro(cliente=self.m)
        self.feitos = []
        self.c.funcoesDasSkills["rolar"] = lambda quantidade: self.feitos.append(quantidade) or "Rolei para baixo (3)."
        self.agente = Agente(cerebro=self.c)
        self.falas = []
        self.agente.ouvintes.append(lambda ev: ev[0] == "fala" and ev[1] == "agente" and self.falas.append(ev[4]))
        self.addCleanup(instantaneo.esquecer)

    def falar(self, texto, total):
        self.agente.conversarLocal(texto)
        self.assertTrue(ate(lambda: len(self.falas) >= total), self.falas)

    def test_comando_instantaneo_fica_no_historico(self):
        self.falar("rola pra baixo", 1)
        self.falar("e agora, acabou a página?", 2)
        self.assertEqual(self.feitos, [-3])
        self.assertIn("rola pra baixo", textos(self.m.pedidos[0]))

    def test_repete_sem_chamar_o_modelo(self):
        self.falar("e agora, acabou a página?", 1)
        self.falar("repete, por favor", 2)
        self.assertEqual(self.falas[1], self.falas[0])
        self.assertEqual(len(self.m.pedidos), 1)

    def test_de_novo_depois_do_modelo_vai_para_o_modelo(self):
        self.falar("rola pra baixo", 1)
        self.falar("e agora, acabou a página?", 2)
        self.falar("de novo", 3)                  # já não é sobre a rolagem: a conversa passou pelo modelo
        self.assertEqual((self.feitos, len(self.m.pedidos)), ([-3], 2))
        self.assertEqual(self.c.historicos[CHAT_LOCAL][-1]["content"], "Era isso.")


class TesteVolume(unittest.TestCase):
    def setUp(self):
        instantaneo.esquecer()
        self.addCleanup(instantaneo.esquecer)
        self.teclas = []
        self.funcoes = {"pressionarTecla": lambda tecla, vezes=1: self.teclas.append(tecla) or f"Apertei {tecla}."}

    def test_mais_alto_e_mais_baixo_depois_do_volume(self):
        self.assertIsNone(instantaneo.interpretar("mais alto"))           # sem contexto: vai para o modelo
        instantaneo.executar("aumenta o volume", self.funcoes)
        for frase in ("mais alto", "de novo", "mais baixo"):
            instantaneo.executar(frase, self.funcoes)
        self.assertEqual(self.teclas, ["volumeup", "volumeup", "volumeup", "volumedown"])
        instantaneo.esquecer()
        self.assertIsNone(instantaneo.interpretar("mais alto"))

    def test_continua_so_logo_depois_da_musica(self):
        instantaneo.executar("pausa", self.funcoes)
        self.assertEqual(instantaneo.interpretar("continua"), ("pressionarTecla", {"tecla": "playpause", "vezes": 1}))
        instantaneo.esquecer()
        self.assertIsNone(instantaneo.interpretar("continua"))


class TesteEscuta(unittest.TestCase):
    def test_nome_partido_em_duas_palavras(self):
        self.assertEqual(chamou("Já viis, abre o bloco de notas.", "Jarvis"), "abre o bloco de notas")
        self.assertIsNone(chamou("Já vi isso ontem.", "Jarvis"))

    def test_hesitacao_nao_e_pedido(self):
        for t in ("hum", "hmm, hum", "ahn", "eh"):
            self.assertTrue(HESITACAO.fullmatch(t), t)
        for t in ("uhum", "um", "e", "sim", "humano"):
            self.assertFalse(HESITACAO.fullmatch(t), t)


if __name__ == "__main__":
    unittest.main()
