"""Testes da escolha de modelo por papel (modelos.py). Não usa internet nem modelo de verdade.
Rode na pasta do projeto:  python testes/test_modelos.py -v"""
import copy
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for var in ("API_KEY", "API_URL", "MODELO"):
    os.environ[var] = ""

from model import configuracao  # noqa: E402
from model.ia import modelos  # noqa: E402
from model.ia.cerebro import Cerebro  # noqa: E402
from controller.conversa import modeloPedido  # noqa: E402
from model.ia.pesquisa import Groq  # noqa: E402
from controller.router import Router  # noqa: E402


class LLM:
    """Responde com os textos da lista; uma tupla (ferramenta, argumentos) vira uma chamada."""

    def __init__(self, *respostas):
        self.respostas, self.pedidos = list(respostas), []
        self.chat = NS(completions=NS(create=self.criar))

    def criar(self, **kw):
        self.pedidos.append(copy.deepcopy(kw))
        r = self.respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        chamadas = [NS(id="1", function=NS(name=r[0], arguments=json.dumps(r[1])))] if isinstance(r, tuple) else None
        return NS(choices=[NS(message=NS(content=None if chamadas else r, tool_calls=chamadas))])


class TesteSkills(unittest.TestCase):
    """Um modelo chama as skills e outro conversa."""

    def test_um_decide_e_o_outro_responde(self):
        fala, decide = LLM("São dez horas."), LLM(("horaAtual", {}), "pronto")
        c = Cerebro(cliente=fala)
        c.decisor = lambda: (decide, "esperto")
        usadas = []
        self.assertEqual(c.conversar(1, "ana", "que horas são?", aoUsarFerramenta=lambda n, r: usadas.append(n)), "São dez horas.")
        self.assertEqual(usadas, ["horaAtual"])
        self.assertEqual({p["model"] for p in decide.pedidos}, {"esperto"})
        self.assertNotIn("tools", fala.pedidos[0])
        self.assertIn("tool", [m["role"] for m in fala.pedidos[0]["messages"]])       # quem conversa vê o resultado
        # o modelo das skills é da nuvem: não recebe a tela, e a conversa dele fica separada da local
        nomes = {f["function"]["name"] for p in decide.pedidos for f in p.get("tools", [])}
        self.assertFalse(nomes & {"verTela", "clicarEm"})
        self.assertNotIn(1, c.historicos)

    def test_se_o_das_skills_falhar_quem_conversa_assume(self):
        fala, decide = LLM("oi!"), LLM(ValueError("caiu"))
        c = Cerebro(cliente=fala)
        c.decisor = lambda: (decide, "esperto")
        self.assertEqual(c.conversar(1, "ana", "oi"), "oi!")
        self.assertIn("tools", fala.pedidos[0])

    def test_o_mesmo_da_conversa(self):
        fala = LLM("oi!")
        c = Cerebro(cliente=fala)
        self.assertEqual(c.conversar(1, "ana", "oi"), "oi!")
        self.assertEqual(len(fala.pedidos), 1)
        self.assertIn(1, c.historicos)

    def test_conversa_na_nuvem_com_skills_locais(self):
        local, nuvem = LLM("nada a fazer"), LLM("oi da nuvem")
        c = Cerebro(cliente=local)
        c.decisor, c.reserva = (lambda: "local"), (lambda: (nuvem, "grande"))
        self.assertEqual(c.conversar(1, "ana", "oi", naNuvem=True), "oi da nuvem")
        self.assertIn("tools", local.pedidos[0])
        self.assertNotIn("tools", nuvem.pedidos[0])


class TesteConsultas(unittest.TestCase):
    def groq(self, escolha, *respostas):
        config = copy.deepcopy(configuracao.PADRAO)
        config["llm"]["nuvem"].update(chave="k", url="https://api.groq.com/openai/v1", modelo="openai/gpt-oss-20b")
        config["modelos"]["consultas"] = escolha
        self.llm = LLM(*respostas)
        return Groq(config, lambda: self.llm)

    def test_outro_modelo_da_nuvem(self):
        self.assertEqual(self.groq("nuvem:openai/gpt-oss-120b", "azul").perguntar("cor?"), "azul")
        self.assertEqual(self.llm.pedidos[0]["model"], "openai/gpt-oss-120b")

    def test_claude_no_lugar_da_nuvem(self):
        g = self.groq("claude")
        g.outros = {"claude": lambda t: f"claude: {t}"}
        self.assertEqual(g.perguntar("cor?"), "claude: cor?")
        self.assertEqual(self.llm.pedidos, [])


class TesteTarefas(unittest.TestCase):
    def router(self, problemas=(), **escolhas):
        config = copy.deepcopy(configuracao.PADRAO)
        config["modelos"].update(escolhas)
        r = Router(NS(nome="agente", agentesVistos=[], cerebro=NS(modoEco=False, modelo="q")), config, None, None, mock.Mock(return_value=True))
        r.problema = lambda d: "fora" if d in problemas else None
        return r

    def ordem(self, r, complexidade):
        return r.destinos({"pedidoPara": "", "complexidade": complexidade})

    def test_automatico_segue_as_regras(self):
        r = self.router()
        self.assertEqual(self.ordem(r, "simples"), ["agente"])
        self.assertEqual(self.ordem(r, "media"), ["gemini", "nuvem", "agente"])
        self.assertEqual(self.ordem(r, "complexa"), ["gemini", "nuvem", "agente"])
        self.assertEqual(self.ordem(r, "decisao")[0], "gemini")
        self.assertEqual(self.ordem(self.router(decisoes="claude"), "decisao"), ["claude", "gemini", "nuvem", "agente"])

    def test_escolhas_do_painel(self):
        r = self.router(tarefas="nuvem:grande", decisoes="local")
        self.assertEqual(self.ordem(r, "complexa"), ["nuvem:grande", "agente"])
        self.assertEqual(self.ordem(r, "conteudo"), ["agente"])
        self.assertEqual(self.ordem(r, "simples"), ["agente"])
        self.assertEqual(self.ordem(self.router(("nuvem:grande",), tarefas="nuvem:grande"), "media"), ["agente"])

    def test_escolher_o_claude_dispensa_a_pergunta(self):
        tarefa = {"titulo": "t", "descricao": "d", "pedido": "programa isso", "complexidade": "complexa"}
        for escolha, pergunta in (("claude", False), ("auto", True)):
            r = self.router(tarefas=escolha)
            r.claude = NS(limites=[])
            r._permitirClaude(tarefa, lambda: False, lambda t: None)
            self.assertEqual(r.pedirPermissao.called, pergunta, escolha)

    def test_citar_o_claude_so_dispensa_a_pergunta_quando_e_para_usar(self):
        for pedido, pergunta in (("pede pro Claude programar isso", False), ("não consegui, usa o Claude", False),
                                 ("faz isso sem usar o Claude", True), ("não passa para o Claude", True)):
            r = self.router()
            r.claude = NS(limites=[])
            tarefa = {"titulo": "t", "descricao": "d", "pedido": pedido, "complexidade": "complexa"}
            r._permitirClaude(tarefa, lambda: False, lambda t: None)
            self.assertEqual(r.pedirPermissao.called, pergunta, pedido)


class TesteOpcoes(unittest.TestCase):
    def test_listas(self):
        config = copy.deepcopy(configuracao.PADRAO)
        config["llm"]["modo"] = "local"
        config["llm"]["nuvem"].update(modelo="a/grande", modeloVisao="a/olho")
        papeis = {p["id"]: p for p in modelos.resumo(config, ["a/grande", "a/outro"], {"claude": "sem conta"})}
        ids = lambda papel: [o["id"] for o in papeis[papel]["opcoes"]]  # noqa: E731
        self.assertEqual(ids("conversa"), ["local", "nuvem", "nuvem:a/outro", "gemini", "claude"])
        self.assertEqual(ids("visao"), ["local", "nuvem"])
        self.assertEqual(papeis["decisoes"]["opcoes"][1]["problema"], "sem conta")
        for p in papeis.values():
            self.assertIn(p["atual"], [o["id"] for o in p["opcoes"]])

    def test_escolha_que_nao_vale_vira_a_padrao(self):
        self.assertEqual(modelos.escolha({"modelos": {"visao": "claude"}}, "visao"), "local")
        self.assertEqual(modelos.escolha({}, "decisoes"), "auto")


class TesteTrocaFalando(unittest.TestCase):
    def test_frases(self):
        for frase, quem in {"Ele está no GROC ainda, muda para o Cloud, por gentileza.": "claude", "muda para o Claude": "claude",
                            "Jarvis, usa a Groq, por favor": "groq", "volta pro local": "local"}.items():
            self.assertEqual(modeloPedido(frase), quem, frase)
        for frase in ("Minha mãe chegou, fala com o Claude que ela precisa de um texto", "O que é o Groq?",
                      "Resume o texto, depois eu vejo, muda para o Claude"):
            self.assertIsNone(modeloPedido(frase), frase)


if __name__ == "__main__":
    unittest.main()
