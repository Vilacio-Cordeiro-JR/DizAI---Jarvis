"""Memória base: blocos que vão em toda conversa, e a parte particular que só vai para o modelo local."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills")]

import contexto_agente
from model.lembrancas import memoria_base
from model.ia.cerebro import Cerebro


def resposta(texto):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=texto, tool_calls=None, role="assistant"))])


class TestBlocos(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp())
        self.b = memoria_base.MemoriaBase(self.pasta / "base.json", nome=lambda: "Bianca")

    def test_semente_e_nome(self):
        self.assertIn("JARVIS", self.b.ler("jeito"))
        self.assertIn("Bianca é quem usa este PC", self.b.texto(particular=True))
        self.assertIn("## Quem é Bianca", self.b.texto(particular=True))
        self.assertNotIn("Em foco agora", self.b.texto(particular=True))      # bloco vazio não aparece

    def test_particular_so_quando_pedido(self):
        self.b.escrever("foco", "Bianca está lançando o DizAI esta semana.")
        publico, tudo = self.b.texto(), self.b.texto(particular=True)
        self.assertIn("Como você trabalha", publico)
        self.assertNotIn("DizAI", publico)
        self.assertNotIn("Quem é Bianca", publico)
        self.assertIn("lançando o DizAI", tudo)

    def test_mudar_e_guardar(self):
        self.b.acrescentar("foco", "Bianca está lançando o DizAI.")
        self.b.acrescentar("foco", "Viaja para Floripa no sábado.")
        self.b.acrescentar("foco", "Bianca terminou de lançar o DizAI.")         # o mesmo assunto: fica no lugar
        self.b.trocar("foco", "Viaja para Floripa no sábado.", "")
        aberta = memoria_base.MemoriaBase(self.pasta / "base.json", nome=lambda: "Bianca")
        self.assertEqual(aberta.ler("foco"), "Bianca terminou de lançar o DizAI.")
        self.assertFalse([x for x in aberta.blocos() if x["id"] == "foco"][0]["padrao"])
        aberta.restaurar("foco")
        self.assertEqual(aberta.ler("foco"), "")

    def test_fixar_sem_repetir(self):
        self.assertTrue(self.b.fixar("Bianca quer ser chamado de chefe."))
        self.assertFalse(self.b.fixar("Bianca prefere ser chamada de chefe."))
        self.assertTrue(self.b.fixar("Bianca tem alergia a camarão."))
        self.assertTrue(self.b.fixar("Bianca tem alergia a amendoim."))         # outra alergia não é repetição
        self.assertEqual(self.b.ler("pessoa").count("chefe"), 1)
        self.assertEqual(self.b.ler("pessoa").count("alergia"), 2)
        self.assertTrue(memoria_base.SEMPRE.search("A mãe de Bianca se chama Maria"))
        self.assertFalse(memoria_base.SEMPRE.search("Bianca gosta de rock"))

    def test_trocar_trecho_parecido(self):
        self.b.escrever("foco", "Bianca está focado em lançar o DizAI até sexta.\nViaja no sábado.")
        self.b.trocar("foco", "Bianca focado em lançar o DizAI", "")
        self.assertEqual(self.b.ler("foco"), "Viaja no sábado.")

    def test_aviso_pode_ler_de_novo(self):
        lidos = []
        self.b.aoMudar = lambda: lidos.append(self.b.blocos())                   # o painel faz isso
        self.b.escrever("foco", "x")
        self.assertEqual(lidos[0][3]["texto"], "x")

    def test_limites(self):
        with self.assertRaisesRegex(ValueError, "cabe 600"):
            self.b.escrever("foco", "x" * 601)
        with self.assertRaisesRegex(ValueError, "não existe o bloco"):
            self.b.escrever("diario", "oi")
        with self.assertRaisesRegex(ValueError, "não achei"):
            self.b.trocar("jeito", "algo que não está lá", "novo")


class TestNoCerebro(unittest.TestCase):
    def setUp(self):
        self.pedidos = []

        def create(**kw):
            self.pedidos.append([dict(x) for x in kw["messages"]])
            return resposta("ok")
        self.cliente = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        self.c = Cerebro(cliente=self.cliente)
        self.c.base = memoria_base.MemoriaBase(Path(tempfile.mkdtemp()) / "base.json", nome=lambda: "Bianca")
        self.c.base.escrever("foco", "Bianca está lançando o DizAI.")

    def test_sem_base_vale_a_semente(self):
        self.assertIn("JARVIS", Cerebro().instrucoes())

    def test_local_recebe_tudo(self):
        self.c.conversar("ilha", "Bianca", "oi", particular=True, lembrancas=lambda nuvem: "" if nuvem else "\n- Bianca tem um cachorro chamado Thor.")
        sistema, fala = self.pedidos[-1][0]["content"], self.pedidos[-1][-1]["content"]
        self.assertIn("lançando o DizAI", sistema)
        self.assertIn("Thor", fala)
        self.assertNotIn("Thor", self.c.historicos["ilha"][-2]["content"])   # as lembranças não ficam no histórico

    def test_chat_do_servidor_nao_recebe_o_particular(self):
        self.c.conversar("chat-123", "Ana", "oi")
        self.assertIn("JARVIS", self.pedidos[-1][0]["content"])
        self.assertNotIn("DizAI", self.pedidos[-1][0]["content"])

    def test_nuvem_nao_recebe_o_particular(self):
        self.c.reserva = lambda: (self.cliente, "gpt-oss")
        self.c.conversar("ilha", "Bianca", "oi", naNuvem=True, particular=True, lembrancas=lambda nuvem: "" if nuvem else "\n- Thor")
        tudo = str(self.pedidos[-1])
        self.assertNotIn("DizAI", tudo)
        self.assertNotIn("Thor", tudo)


class TestSkill(unittest.TestCase):
    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("skill_memoria_base_t", RAIZ / "skills" / "memoria" / "skill.py")
        self.skill = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.skill)
        memoria_base.atual = memoria_base.MemoriaBase(Path(tempfile.mkdtemp()) / "base.json", nome=lambda: "Bianca")
        self.addCleanup(setattr, memoria_base, "atual", None)

    def test_so_na_conversa_local(self):
        contexto_agente.local.set(False)
        self.assertIn("Não fiz", self.skill.mudarMemoriaBase("foco", "x"))
        contexto_agente.local.set(True)
        ficha = contexto_agente.nuvem.set(False)
        self.addCleanup(contexto_agente.nuvem.reset, ficha)
        self.assertIn("lançar o DizAI", self.skill.mudarMemoriaBase("foco", "Bianca quer lançar o DizAI até sexta."))
        self.assertIn("Não fiz", self.skill.mudarMemoriaBase("foco", "y", trocar="nada disso"))
        self.skill.mudarMemoriaBase("foco", "", trocar="Bianca quer lançar o DizAI até sexta.")
        self.assertEqual(memoria_base.atual.ler("foco"), "")


if __name__ == "__main__":
    unittest.main()
