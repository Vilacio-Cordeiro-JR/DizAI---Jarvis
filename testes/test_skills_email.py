"""Testes da skill email com contas FALSAS: nada é lido nem enviado de verdade.
Rode na pasta do projeto:  python testes/test_skills_email.py -v"""
import unittest

from test_skills_pc import SKILLS, Base, contexto_agente, f
from test_correio import ComCorreio, correio


class TestSkillEmail(Base, ComCorreio):
    def setUp(self):
        Base.setUp(self)
        ComCorreio.setUp(self)
        self.trocar(correio, "atual", self.c)
        self.id, self.ligacao = self.nova()
        self.c.permitir(self.id, jarvis=True)
        self.c.listar(self.id)
        ficha = contexto_agente.local.set(True)
        self.addCleanup(contexto_agente.local.reset, ficha)
        nuvem = contexto_agente.nuvem.set(False)
        self.addCleanup(contexto_agente.nuvem.reset, nuvem)

    def test_carrega(self):
        self.assertIsNone(SKILLS["email"].erro)
        self.assertTrue(SKILLS["email"].quando.search("ve meus emails do outlook"))
        self.assertIn("lerEmail", contexto_agente.DE_FORA)

    def test_pelo_servidor_fica_tudo_fechado(self):
        contexto_agente.local.set(False)
        self.confirmar(True)
        for nome, funcao in SKILLS["email"].funcoes.items():
            self.assertIn("só podem ser usados por quem está neste PC", funcao(), nome)      # nem chega a olhar os argumentos
        self.assertEqual(self.perguntas, [])

    def test_conta_nao_liberada_fica_fechada(self):
        r = self.c.redigir(conta=self.id, para="bia@x.com", assunto="Oi", texto="um")
        self.c.permitir(self.id, jarvis=False)
        self.confirmar(True)
        for texto in (f("listarEmails")(), f("listarPastas")(), f("lerEmail")(1), f("baixarAnexo")(1), f("organizarEmails")([1], "lixeira"), f("redigirEmail")("x", respondeA=1),
                      f("redigirEmail")("x", rascunho=r["id"]), f("verRascunhos")(), f("verRascunhos")(r["id"]), f("enviarEmail")(r["id"])):
            self.assertTrue(texto.startswith("Não fiz"), texto)
        self.assertEqual((self.perguntas, self.ligacao.feito), ([], []))

    def test_listar_e_ler(self):
        self.assertIn("#1 [novo]", f("listarEmails")("casa"))
        self.assertIn("eu@casa.com", f("listarEmails")("trabalho"))           # diz quais são as liberadas
        self.assertIn("Quanto é?", f("lerEmail")(1))
        self.assertEqual(self.ligacao.feito, [])                             # ler não marca

    def test_outras_pastas(self):
        self.assertIn("Clientes/Ação (4 não lidos)", f("listarPastas")())
        r = f("listarEmails")(pasta="spam")
        self.assertIn("eu@casa.com, Spam: ", r)
        self.assertIn("pode ser golpe", f("lerEmail")(2))
        self.assertIn("para bia@x.com: Valor", f("listarEmails")(pasta="enviados"))
        self.assertIn("As que existem são", f("listarEmails")(pasta="viagens"))
        self.confirmar(True)
        self.assertIn("só dá para arquivar", f("organizarEmails")([2], "arquivar"))
        self.assertEqual(self.ligacao.feito, [])

    def test_nuvem_nao_le_o_texto_sem_autorizacao(self):
        contexto_agente.nuvem.set(True)
        self.assertNotIn("Quanto", f("lerEmail")(1))
        self.c.permitir(self.id, nuvem=True)
        self.assertIn("Quanto", f("lerEmail")(1))

    def test_organizar_so_com_o_sim(self):
        self.assertTrue(f("organizarEmails")([1], "lixeira").startswith("Não fiz"))      # sem painel aberto
        self.confirmar(False)
        self.assertTrue(f("organizarEmails")([1], "lixeira").startswith("Não fiz"))
        self.assertEqual(self.ligacao.feito, [])
        self.confirmar(True)
        self.assertEqual(f("organizarEmails")([1], "lixeira"), "Na lixeira: #1.")
        self.assertIn("ana@x.com: Valor", self.perguntas[-1])
        self.assertEqual(self.ligacao.feito, [("mover", "a", "lixeira")])

    def test_enviar_so_com_o_sim_e_o_texto_mostrado(self):
        self.assertIn("Não foi enviado", f("redigirEmail")("Cem reais", respondeA=1))
        self.confirmar(False)
        self.assertTrue(f("enviarEmail")(1).startswith("Não fiz"))
        self.assertEqual(self.ligacao.feito, [])
        self.confirmar(True)
        self.assertEqual(f("enviarEmail")(1), "E-mail enviado para ana@x.com.")
        for parte in ("Para: ana@x.com", "De: eu@casa.com", "Assunto: Re: Valor", "Cem reais"):
            self.assertIn(parte, self.perguntas[-1])

    def test_rascunho_mudado_com_o_cartao_aberto_nao_sai(self):
        from _comum import controle
        f("redigirEmail")("Cem reais", respondeA=1)
        controle.definirConfirmador(lambda _: bool(self.c.redigir(1, texto="Mil reais")))
        self.assertIn("mudou depois da aprovação", f("enviarEmail")(1))
        self.assertEqual(self.ligacao.feito, [])

    def test_duas_contas_pergunta_de_qual(self):
        id, _ = self.nova("trabalho@casa.com")
        self.c.permitir(id, jarvis=True)
        self.assertIn("de qual conta", f("redigirEmail")("x", ["bia@x.com"], "Oi"))
        self.assertIn("De: trabalho@casa.com", f("redigirEmail")("x", ["bia@x.com"], "Oi", conta="trabalho"))


if __name__ == "__main__":
    unittest.main()
