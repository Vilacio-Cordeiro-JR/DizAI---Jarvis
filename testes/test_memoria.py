"""Memória do agente (RAG local) com um modelo de embeddings de mentira. Rode na pasta do projeto:  python testes/test_memoria.py -v"""
import hashlib
import json
import math
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(AGENTE), str(AGENTE / "testes"), str(AGENTE / "skills")]

import contexto_agente  # noqa: E402
from model.lembrancas import memoria  # noqa: E402
from model.ia.cerebro import Cerebro  # noqa: E402
from controller.nucleo import CHAT_LOCAL, Agente  # noqa: E402
from model.texto import semAcento  # noqa: E402

SINONIMOS = {"comida": "comer", "como": "comer", "camaroes": "camarao", "alergico": "alergia", "moro": "mora", "trabalho": "trabalha"}


def embutir(textos, pergunta=False):
    """Palavras viram dimensões: frases com as mesmas palavras ficam parecidas."""
    vetores = []
    for t in textos:
        v = [0.0] * 64
        for p in re.findall(r"\w{3,}", t.lower().translate(str.maketrans("áàãâéêíóôõúç", "aaaaeeiooouc"))):
            p = SINONIMOS.get(p, p)
            v[int(hashlib.md5(p.encode()).hexdigest(), 16) % 64] += 1
        n = math.sqrt(sum(x * x for x in v)) or 1
        vetores.append([x / n for x in v])
    embutir.chamadas += 1
    return vetores


embutir.chamadas = 0
embutir.modelo = "falso"


class Base(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        self.arquivo = Path(pasta.name) / "memoria.json"
        self.m = memoria.Memoria(self.arquivo, embutir)


class TesteMemoria(Base):
    def test_guarda_busca_e_sobrevive_a_reabrir(self):
        self.m.adicionar("Bianca é alérgico a camarão", "pessoa")
        self.m.adicionar("Bianca trabalha com marketing digital", "projeto")
        self.m.adicionar("Bianca gosta de rock dos anos 80", "preferencia")
        achadas = memoria.Memoria(self.arquivo, embutir).buscar("posso comer camarão no jantar?", minimo=0.2, nuvem=False)
        self.assertEqual(achadas[0][0]["texto"], "Bianca é alérgico a camarão")
        self.assertNotIn("vetor", achadas[0][0])

    def test_quase_igual_substitui(self):
        a, como = self.m.adicionar("Bianca mora em Curitiba, no Paraná")
        b, como2 = self.m.adicionar("Bianca mora em Curitiba no Paraná!")
        self.assertEqual((como, como2, a["id"], len(self.m.itens())), ("nova", "atualizada", b["id"], 1))
        self.assertEqual(self.m.itens()[0]["texto"], "Bianca mora em Curitiba no Paraná!")

    def test_editar_apagar_e_grafo(self):
        ids = [self.m.adicionar(t)[0]["id"] for t in ("Bianca gosta de pizza de calabresa", "Bianca gosta de pizza de abacaxi",
                                                        "O cachorro do Bianca se chama Thor")]
        g = self.m.grafo()
        self.assertEqual([l[:2] for l in g["ligacoes"]], [[ids[0], ids[1]]])
        self.m.editar(ids[2], "O gato do Bianca se chama Thor", "pessoa")
        self.assertEqual(self.m.itens()[2]["tipo"], "pessoa")
        self.m.apagar(ids[0])
        self.assertEqual([i["id"] for i in self.m.itens()], ids[1:])
        with self.assertRaises(KeyError):
            self.m.apagar(ids[0])

    def test_contexto_vazio_sem_nada_parecido_ou_sem_modelo(self):
        self.assertEqual(self.m.contexto("oi"), "")
        self.m.adicionar("Bianca é alérgico a camarão")
        self.assertIn("alérgico a camarão", self.m.contexto("ser alérgico a camarão faz mal?", nuvem=False))
        self.assertEqual(self.m.contexto("kkkk boa"), "")

        def caiu(*a):
            raise OSError("recusou")
        quebrada = memoria.Memoria(self.arquivo, caiu)
        self.assertEqual(quebrada.contexto("camarão"), "")
        self.assertIn("ollama pull", quebrada.erro)

    def test_trocar_o_modelo_refaz_os_vetores(self):
        self.m.adicionar("Bianca gosta de café")
        outro = mock.Mock(side_effect=lambda t, p=False: [[1.0] + [0.0] * 3 for _ in t], modelo="outro")
        m2 = memoria.Memoria(self.arquivo, outro)
        m2.buscar("café")
        self.assertEqual(json.loads(self.arquivo.read_text(encoding="utf-8"))["modelo"], "outro")
        self.assertEqual(len(json.loads(self.arquivo.read_text(encoding="utf-8"))["itens"][0]["vetor"]), 4)


class TesteAprendiz(Base):
    def test_tira_os_fatos_do_fim_da_conversa(self):
        historico = [{"role": "system", "content": ""}, {"role": "user", "content": "você: eu moro em Curitiba"},
                     {"role": "assistant", "content": "Legal!"}]
        perguntas = []

        def perguntar(texto):
            perguntas.append(texto)
            return 'Claro: [{"texto": "Bianca mora em Curitiba", "tipo": "pessoa"}]' if len(perguntas) == 1 else "[]"
        a = memoria.Aprendiz(self.m, lambda: historico, perguntar, nome=lambda: "Bianca")
        self.assertEqual([g["texto"] for g in a.aprender()], ["Bianca mora em Curitiba"])
        historico += [{"role": "user", "content": "ok"}, {"role": "assistant", "content": "Diga."}] * 4
        historico += [{"role": "user", "content": "você: Bianca em Curitiba tem um gato, o Thor"}, {"role": "assistant", "content": "Oi, Thor!"}]
        a.aprender()
        self.assertNotIn("moro em Curitiba", perguntas[1])
        self.assertIn("\n- Bianca mora em Curitiba\n", perguntas[1])    # o que já sabe vai junto, para não repetir
        self.assertEqual(self.m.itens()[0]["origem"], "conversa")

    def test_comportamento_vira_retrato_na_memoria_base(self):
        from model.lembrancas import memoria_base
        base = memoria_base.MemoriaBase(self.arquivo.parent / "base.json", nome=lambda: "Bianca")
        historico = [{"role": "user", "content": "você: para de enrolar, responde curto e me pergunta antes de mandar mensagem"},
                     {"role": "assistant", "content": "Beleza."}]
        perguntas = []

        def perguntar(texto):
            perguntas.append(texto)
            if len(perguntas) == 1:
                return ('[{"texto": "Bianca prefere respostas curtas e diretas", "tipo": "comportamento"},'
                        ' {"texto": "Bianca quer confirmar antes de qualquer envio de mensagem", "tipo": "preferencia"}]')
            return "<think>ok</think>Bianca fala de um jeito direto, prefere respostas curtas e quer confirmar antes de envios."
        a = memoria.Aprendiz(self.m, lambda: historico, perguntar, nome=lambda: "Bianca", base=lambda: base)
        a.aprender()
        self.assertIn("comportamento", perguntas[0])
        self.assertIn("Bianca prefere respostas curtas", perguntas[1])
        self.assertEqual(base.ler("retrato"), "Bianca fala de um jeito direto, prefere respostas curtas e quer confirmar antes de envios.")
        self.assertIn("Como Bianca é e conversa", base.texto(particular=True))
        self.assertNotIn("respostas curtas", base.texto(particular=False))      # é particular: não vai para a nuvem
        self.assertEqual(self.m.itens()[0]["tipo"], "comportamento")

    def test_retrato_grande_demais_nao_entra(self):
        from model.lembrancas import memoria_base
        base = memoria_base.MemoriaBase(self.arquivo.parent / "base.json")
        self.m.adicionar("Bianca fala informal", "comportamento")
        a = memoria.Aprendiz(self.m, lambda: [], lambda t: "x" * 2000, base=lambda: base)
        self.assertIsNone(a.retratar())
        self.assertEqual(base.ler("retrato"), "")

    def test_resposta_estranha_nao_quebra(self):
        a = memoria.Aprendiz(self.m, lambda: [{"role": "user", "content": "oi"}], lambda t: "não sei [ { quebrado")
        self.assertEqual(a.aprender(), [])


class TesteSkillEConversa(Base):
    def setUp(self):
        super().setUp()
        spec = __import__("importlib.util").util.spec_from_file_location("skill_memoria_t", AGENTE / "skills" / "memoria" / "skill.py")
        self.skill = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(self.skill)
        self.addCleanup(setattr, memoria, "atual", None)
        memoria.atual = self.m

    def test_skill_so_na_conversa_local(self):
        ficha = contexto_agente.local.set(False)
        self.assertIn("Não fiz", self.skill.guardarNaMemoria("Bianca é alérgico a camarão"))
        contexto_agente.local.reset(ficha)
        ficha, fichaNuvem = contexto_agente.local.set(True), contexto_agente.nuvem.set(False)
        self.addCleanup(contexto_agente.local.reset, ficha)
        self.addCleanup(contexto_agente.nuvem.reset, fichaNuvem)
        self.assertIn("Guardei", self.skill.guardarNaMemoria("Bianca é alérgico a camarão", "pessoa"))
        self.assertIn("camarão", self.skill.buscarNaMemoria("camarão"))
        self.assertIn("Esqueci", self.skill.esquecer("alergia a camarão"))
        self.assertEqual(self.m.itens(), [])

    def test_lembrancas_vao_junto_so_com_o_modelo_local(self):
        self.m.adicionar("Bianca é alérgico a camarão")
        pedidos = []

        def create(**kw):
            pedidos.append(kw["messages"][-1]["content"])
            return NS(choices=[NS(message=NS(content="ok", tool_calls=None))])
        ag = Agente(cerebro=Cerebro(cliente=NS(chat=NS(completions=NS(create=create)))))
        ag.memoria = self.m
        ag.aprendiz = mock.Mock()
        ag.conversarLocal("posso comer camarão?", "Bianca")
        fim = time.time() + 5
        while len(pedidos) < 1 and time.time() < fim:
            time.sleep(0.05)
        time.sleep(0.2)
        self.assertIn("alérgico a camarão", pedidos[0])
        self.assertNotIn("Bianca é alérgico", str(ag.cerebro.historicos[CHAT_LOCAL]))      # não fica no histórico
        ag.aprendiz.agora.assert_not_called()
        ag.conversarLocal("ah, e lembra que meu cachorro se chama Thor", "Bianca")     # o modelo respondeu sem guardar
        fim = time.time() + 5
        while not ag.aprendiz.agora.called and time.time() < fim:
            time.sleep(0.05)
        ag.aprendiz.agora.assert_called_once()

    def test_pedido_de_lembrar(self):
        for frase, sim in (("lembra que eu sou alérgico a camarão", True), ("Guarda que meu cachorro é o Thor", True),
                           ("não esquece que a minha mãe se chama Maria", True), ("lembra de beber água às 15h", False),
                           ("você lembra o nome do meu cachorro?", False), ("me lembre de que tenho dentista", True)):
            self.assertEqual(bool(memoria.PEDIU_PARA_LEMBRAR.search(semAcento(frase))), sim, frase)


if __name__ == "__main__":
    unittest.main()
