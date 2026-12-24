"""Um turno da conversa: ferramenta repetida, "disse que fez" sem fazer, e erro no meio."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills")]
from model import configuracao  # noqa: E402
from model.ia.cerebro import CONSULTAS, NAO_FEZ, Cerebro, dizQueFez  # noqa: E402
from model.lembrancas.memoria_curta import MemoriaCurta  # noqa: E402
from voz import identidade  # noqa: E402


def chama(nome, dados="{}"):
    return NS(content=None, tool_calls=[NS(id="1", function=NS(name=nome, arguments=dados))])


class Modelo:
    def __init__(self, *respostas):
        self.respostas, self.pedidos = list(respostas), []
        self.chat = NS(completions=self)

    def create(self, **k):
        self.pedidos.append(json.loads(json.dumps(k["messages"])))
        r = self.respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return NS(choices=[NS(message=NS(content=r, tool_calls=None) if isinstance(r, str) else r)])


class TesteRepeticao(unittest.TestCase):
    def rodar(self, *chamadas, fim="pronto"):
        feitas = []
        self.m = Modelo(*chamadas, fim)
        c = Cerebro(cliente=self.m)
        for nome in ("criarTarefa", "verJanela", "clicarEm"):
            c.funcoesDasSkills[nome] = lambda _n=nome, **k: feitas.append(_n) or "ok"
        self.assertEqual(c.conversar("a", "ana", "faz aí", rodadas=20), fim)
        return feitas

    def test_a_terceira_igual_nao_roda(self):
        dados = ('{"titulo": "x", "descricao": "y"}', '{"descricao":"y","titulo":"x"}')
        feitas = self.rodar(*(chama("criarTarefa", dados[n % 2]) for n in range(5)))
        self.assertEqual(len(feitas), 2)
        self.assertIn("responda à pessoa com o que já tem", self.m.pedidos[-1][-1]["content"])
        self.assertEqual(len(self.rodar(*(chama("criarTarefa", f'{{"titulo": "{n}"}}') for n in range(5)))), 5)

    def test_olhar_a_tela_de_novo_depois_de_agir_vale(self):
        passos = [chama("verJanela"), chama("clicarEm", '{"nome": "Avançar"}')] * 4
        self.assertEqual(len(self.rodar(*passos)), 8)
        self.assertEqual(len(self.rodar(*[chama("verJanela")] * 5)), 2)


class TesteDisseQueFez(unittest.TestCase):
    def test_reconhece(self):
        for r in ("Pronto, abri a Calculadora.", "Criei o evento para amanhã.", "Já salvei.", "Certo! Eu te enviei a mensagem.", "Ok, acabei de criar a nota.",
                  "Claro.\nMarquei para as 15h."):
            self.assertTrue(dizQueFez(r, "faz isso"), r)
        for r in ("Não abri nada.", "Ainda não criei a nota.", "Abri ontem a planilha.", "Isso eu já criei ontem.", "O app que criei é esse.", "Quer que eu abra?",
                  "Se eu criei errado, me avisa.", "Vou abrir a Calculadora.", "Posso dizer \"enviei o relatório\".", "Você abriu a porta.", "Abri mesmo?",
                  "Agora há pouco salvei a nota."):
            self.assertFalse(dizQueFez(r, "faz isso"), r)
        for p in ("você criou a tarefa?", "escreve um e-mail para o chefe", "o que você fez hoje?", "traduz: I sent it"):
            self.assertFalse(dizQueFez("Enviei o relatório.", p), p)

    def conversar(self, *respostas, **k):
        m = Modelo(*respostas)
        self.c = Cerebro(cliente=m)
        self.c.funcoesDasSkills["abrirApp"] = lambda nome: f"Abri {nome}."
        return self.c.conversar("a", "ana", "abre a calculadora", **{"rodadas": 3, **k}), m.pedidos

    def test_cobra_uma_vez(self):
        r, pedidos = self.conversar("Pronto, abri.", chama("abrirApp", '{"nome": "calc"}'), "Abri a Calculadora.")
        self.assertEqual((r, len(pedidos)), ("Abri a Calculadora.", 3))       # cobrado, fez de verdade
        self.assertIn("não usou nenhuma ferramenta", str(pedidos[1]))
        self.assertNotIn("não usou nenhuma ferramenta", str(pedidos[2]) + str(self.c.historicos))
        r, pedidos = self.conversar("Pronto, abri.", "Não consigo abrir isso.")
        self.assertEqual((r, len(pedidos)), ("Não consigo abrir isso.", 2))
        r, pedidos = self.conversar("Pronto, abri.", "Já abri, sim.")
        self.assertEqual((r, len(pedidos)), (NAO_FEZ, 2))
        self.assertNotIn("abri, sim", str(self.c.historicos))

    def test_nao_cobra_sem_ferramentas_nem_depois_de_agir(self):
        self.assertEqual(len(self.conversar("Pronto, abri.", rodadas=0)[1]), 1)
        todas = {f["function"]["name"] for f in Cerebro(cliente=Modelo()).ferramentas()} | {"abrirSkill"}
        self.assertEqual(len(self.conversar("Pronto, abri.", semFerramentas=todas)[1]), 1)
        self.assertEqual(len(self.conversar(chama("abrirApp", '{"nome": "calc"}'), "Abri.")[1]), 2)

    def test_consultar_nao_e_agir(self):
        self.assertEqual(self.conversar(chama("obterHoraAtual"), "Abri.", "Abri.")[0], NAO_FEZ)
        nomes = {f["function"]["name"] for f in self.c.ferramentas()}
        acoes = {n for n in nomes if not CONSULTAS.match(n)}
        self.assertLessEqual({"abrirApp", "criarTarefa", "marcarEvento", "salvarNota", "digitarTexto", "escreverNoClaude", "bloquearTela"}, acoes)
        self.assertFalse({"verAgenda", "listarAnotacoes", "pesquisar", "verJanela", "hoje", "calcular", "obterHoraAtual", "lerArquivo"} & acoes)


class TesteErroNoMeio(unittest.TestCase):
    def test_o_turno_fecha(self):
        m = Modelo(chama("obterHoraAtual"), ValueError("caiu"), "oi")
        c = Cerebro(cliente=m)
        with self.assertRaises(ValueError):
            c.conversar("a", "ana", "que horas são em casa", rodadas=3)
        self.assertEqual([x["role"] for x in c.historicos["a"]], ["system", "user", "assistant"])
        self.assertIn("obterHoraAtual", c.historicos["a"][-1]["content"])
        c.conversar("a", "ana", "oi", rodadas=3)
        self.assertFalse(any(x.get("tool_calls") for x in m.pedidos[-1]))      # chamada sem resultado faria a API recusar


class TesteConfiguracao(unittest.TestCase):
    def test_padroes_iguais_aos_do_codigo(self):
        p = configuracao.PADRAO
        self.assertEqual((p["memoria"], p["voz"]["limiteDaVoz"]), ({"aprender": True, "fimMinutos": MemoriaCurta.FIM}, identidade.PARECIDA))

    def test_o_que_a_pessoa_mudou_volta(self):
        salvo = {"memoria": {"aprender": False, "fimMinutos": 10}, "voz": {"limiteDaVoz": 0.4}}
        c = configuracao._mesclar(json.loads(json.dumps(configuracao.PADRAO)), salvo)
        self.assertEqual((c["memoria"], c["voz"]["limiteDaVoz"]), (salvo["memoria"], 0.4))


if __name__ == "__main__":
    unittest.main()
