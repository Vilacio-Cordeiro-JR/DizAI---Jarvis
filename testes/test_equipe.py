"""Equipe de subagentes: o gerente planeja, cada papel só tem as suas ferramentas, e o gerente junta."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills")]
from model.ia import equipe  # noqa: E402
from controller.router import Router  # noqa: E402
from model.tarefas import Cancelada  # noqa: E402

TODAS = ["pesquisar", "abrirApp", "digitarTexto", "calcular", "transformarTexto", "criarTarefa"]


class CerebroFalso:
    def ferramentas(self, ligadas=None):
        return [{"function": {"name": n}} for n in TODAS]


def tarefa(**kw):
    return {"id": "t1", "titulo": "Viagem", "descricao": "planejar a viagem a Curitiba", "autor": "Bianca",
            "complexidade": "decisao", "pedidoPara": "", **kw}


class TesteEquipe(unittest.TestCase):
    def rodar(self, plano, cancelar_em=None):
        chamadas, andou = [], []

        def conversar(chat, texto, extra, sem, rodadas, aoUsar, pensar=False):
            chamadas.append((chat, texto, extra, set(sem)))
            if chat.endswith("gerente"):
                return plano
            if chat.endswith("final"):
                return "resposta final"
            return f"feito {chat[-1]}"
        e = equipe.Equipe(CerebroFalso(), conversar)
        n = [0]

        def cancelado():
            n[0] += 1
            return cancelar_em is not None and n[0] >= cancelar_em
        return e.executar(tarefa(), cancelado, andou.append), chamadas, andou

    def test_plano_com_papeis_e_ferramentas(self):
        plano = ('<think>hmm</think>{"passos": [{"papel": "pesquisa", "objetivo": "ver o clima em Curitiba", "entrega": "a previsão"},'
                 '{"papel": "decisão", "objetivo": "escolher a data"}, {"papel": "chefe", "objetivo": "x"}]}')
        r, chamadas, andou = self.rodar(plano)
        self.assertEqual(r, "resposta final")
        self.assertEqual([c[0] for c in chamadas], ["tarefa-t1-gerente", "tarefa-t1-1", "tarefa-t1-2", "tarefa-t1-final"])
        pesquisa, decisao = chamadas[1], chamadas[2]
        self.assertNotIn("pesquisar", pesquisa[3])
        self.assertIn("abrirApp", pesquisa[3])             # pesquisa não mexe no PC
        self.assertIn("criarTarefa", pesquisa[3])
        self.assertIn("Entregue: a previsão", pesquisa[1])
        self.assertIn("feito 1", decisao[1])                # o segundo passo vê o que o primeiro entregou
        self.assertIn("pesquisar", decisao[3])
        self.assertIn("feito 2", chamadas[3][1])
        self.assertIn("Plano: Pesquisa → Decisão", andou)

    def test_um_passo_dispensa_o_gerente_no_fim(self):
        r, chamadas, _ = self.rodar('{"passos": [{"papel": "operacao", "objetivo": "abrir o Spotify"}]}')
        self.assertEqual(r, "feito 1")
        self.assertEqual(len(chamadas), 2)
        self.assertEqual(chamadas[1][3], equipe.FORA)        # operação usa tudo, menos criar tarefas

    def test_plano_ruim_vira_uma_tarefa_comum(self):
        r, chamadas, _ = self.rodar("não sei planejar")
        self.assertEqual(r, "feito 1")
        self.assertEqual(chamadas[1][1].split("\n")[0], "planejar a viagem a Curitiba")

    def test_cancelar_entre_passos(self):
        with self.assertRaises(Cancelada):
            self.rodar('{"passos": [{"papel": "pesquisa", "objetivo": "a"}, {"papel": "redacao", "objetivo": "b"}]}', 2)

    def test_quando_o_router_usa_a_equipe(self):
        r = SimpleNamespace(config={"equipe": "auto"})
        usar = lambda t, d: Router.usarEquipe(r, t, d)  # noqa: E731
        self.assertTrue(usar(tarefa(), "agente"))
        self.assertTrue(usar(tarefa(), "forte"))
        self.assertFalse(usar(tarefa(complexidade="simples"), "agente"))
        self.assertFalse(usar(tarefa(), "claude"))
        self.assertFalse(usar(tarefa(), "servidor:casa"))
        r.config["equipe"] = "nunca"
        self.assertFalse(usar(tarefa(), "agente"))


if __name__ == "__main__":
    unittest.main()
