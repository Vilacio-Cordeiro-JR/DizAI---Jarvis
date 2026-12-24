"""Memória de curto prazo, a conversa que vira lembrança, e o que um modelo da nuvem pode ver da memória.
Tudo com modelos de mentira, em pastas temporárias. Rode na pasta do projeto:  python testes/test_memoria_curta.py -v"""
import json
import re
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(AGENTE), str(AGENTE / "testes"), str(AGENTE / "skills")]

import contexto_agente  # noqa: E402
from _comum import controle  # noqa: E402
from controller.controlador_ilha import ControladorIlha  # noqa: E402
from controller.nucleo import CHAT_LOCAL, Agente  # noqa: E402
from model.lembrancas import memoria, memoria_base  # noqa: E402
from model.ia.cerebro import Cerebro  # noqa: E402
from model.lembrancas.memoria_curta import MemoriaCurta, datado  # noqa: E402
from test_memoria import embutir  # noqa: E402

controle.ARQUIVO_LOG = Path(tempfile.mkdtemp()) / "controle_pc.log"      # nada no registro de verdade
NUVEM = f"{CHAT_LOCAL} (nuvem)"
CHATS = (CHAT_LOCAL, NUVEM)


def resposta(texto="ok", *chamadas):
    """chamadas: (ferramenta, argumentos)."""
    return NS(choices=[NS(message=NS(role="assistant", content=None if chamadas else texto, tool_calls=[
        NS(id=f"c{n}", function=NS(name=nome, arguments=json.dumps(a))) for n, (nome, a) in enumerate(chamadas)] or None))])


class Modelo:
    """Responde o roteiro e depois "ok". Guarda tudo o que recebeu."""
    def __init__(self, *roteiro):
        self.roteiro, self.recebido = list(roteiro), []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kw):
        self.recebido.append(json.dumps(kw, ensure_ascii=False, default=str))
        r = self.roteiro.pop(0) if self.roteiro else resposta()
        if isinstance(r, Exception):
            raise r
        return r(kw) if callable(r) else r

    def tudo(self):
        return "\n".join(self.recebido)


class Base(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.arquivo = self.pasta / "memoria_curta.json"
        self.m = memoria.Memoria(self.pasta / "memoria.json", embutir)
        self.base = memoria_base.MemoriaBase(self.pasta / "memoria_base.json", nome=lambda: "Bianca")
        memoria.atual, memoria_base.atual = self.m, self.base
        self.addCleanup(setattr, memoria, "atual", None)
        self.addCleanup(setattr, memoria_base, "atual", None)
        self.agora, self.logs, self.aprende, self.livre = [datetime(2026, 12, 18, 14, 0).timestamp()], [], [True], [True]
        self.perguntas, self.respostas = [], []

    def cerebro(self, *roteiro):
        self.local = Modelo(*roteiro)
        c = Cerebro(cliente=self.local)
        c.base = self.base
        return c

    def perguntar(self, texto):
        self.perguntas.append(texto)
        r = self.respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def curta(self, cerebro, **k):
        c = MemoriaCurta(self.arquivo, cerebro, CHATS, self.m, self.perguntar, podeUsar=lambda: self.livre[0], nome=lambda: "Bianca",
                         aprender=lambda: self.aprende[0], base=lambda: self.base, log=lambda t, n="": self.logs.append((n, t)),
                         relogio=lambda: self.agora[0], **k)
        cerebro.curta = c
        self.addCleanup(c.fechar)
        return c

    def passar(self, minutos):
        self.agora[0] += 60 * minutos


class TesteConversaEmAndamento(Base):
    def test_corta_em_bloco_e_o_comeco_fica_igual(self):
        c = self.cerebro()
        curta = self.curta(c)
        tamanhos, antes = [], []
        for n in range(40):
            c.conversar(CHAT_LOCAL, "ana", f"assunto {n}")
            tamanhos.append(len(c.historicos[CHAT_LOCAL]))
            antes.append(curta.texto(CHAT_LOCAL))
        self.assertLessEqual(max(tamanhos), c.LIMITE_HISTORICO + 1)
        self.assertEqual(sum(a != b for a, b in zip(antes, antes[1:])), sum(b < a for a, b in zip(tamanhos, tamanhos[1:])))
        self.assertLess(len(set(antes)), 8)                       # muda poucas vezes em 40 turnos
        self.assertEqual(c.historicos[CHAT_LOCAL][1]["role"], "user")
        primeira = int(re.search(r"assunto (\d+)", c.historicos[CHAT_LOCAL][1]["content"]).group(1))
        self.assertIn(f"assunto {primeira - 1}\n", antes[-1])        # o que saiu aparece, e o que ficou não se repete
        self.assertNotIn(f"assunto {primeira}\n", antes[-1])
        self.assertLessEqual(len(antes[-1]), curta.ANTES + 40)
        self.assertIn("# Antes, nesta conversa", json.loads(self.local.recebido[-1])["messages"][0]["content"])
        self.assertIn("assunto 0", str(curta._conversas[CHAT_LOCAL]["falas"]))      # a transcrição continua inteira

    def test_turno_com_muitas_ferramentas_nao_perde_o_pedido(self):
        c = self.cerebro(*[resposta(None, *[("obterHoraAtual", {})] * 5) for _ in range(6)], resposta("pronto"))
        c.conversar(CHAT_LOCAL, "ana", "faz tudo", rodadas=6)
        self.assertIn("faz tudo", c.historicos[CHAT_LOCAL][1]["content"])

    def test_reinicio_restaura_texto_e_o_que_ja_saiu(self):
        c = self.cerebro(resposta(None, ("obterHoraAtual", {})))
        curta = self.curta(c)
        for n in range(20):
            c.conversar(CHAT_LOCAL, "ana", f"assunto {n}", rodadas=2)
        c.lembrar(CHAT_LOCAL, "Terminei a tarefa.")
        curta.gravar()
        self.passar(5)
        outro = self.cerebro()
        volta = self.curta(outro)
        volta.iniciar()
        texto = lambda h: [(m["role"], m["content"]) for m in h[1:] if m["role"] != "tool" and not m.get("tool_calls")]      # noqa: E731
        self.assertEqual(texto(outro.historicos[CHAT_LOCAL]), texto(c.historicos[CHAT_LOCAL]))
        self.assertEqual(volta.texto(CHAT_LOCAL), curta.texto(CHAT_LOCAL))

    def test_local_e_nuvem_separados_e_o_resto_de_fora(self):
        c = self.cerebro()
        curta = self.curta(c)
        nuvem = Modelo()
        c.reserva = lambda: (nuvem, "gemini")
        for n in range(20):
            c.conversar(CHAT_LOCAL, "ana", f"segredo local {n}")
            c.conversar(CHAT_LOCAL, "ana", f"dito na nuvem {n}", naNuvem=True)
        c.conversar("chat-servidor", "bia", "oi")
        c.conversar("tarefa-1", "ana", "faz", cliente=nuvem, modelo="m")
        self.assertEqual(set(curta._conversas), set(CHATS))
        self.assertIn("dito na nuvem", curta.texto(NUVEM))
        self.assertNotIn("segredo local", nuvem.tudo())
        self.assertNotIn("dito na nuvem", self.local.tudo())

    def test_painel_no_modo_nuvem_nao_recebe_a_conversa_local(self):
        c = self.cerebro()
        self.curta(c)
        c.conversar(CHAT_LOCAL, "ana", "segredo local")
        c.modo, c.clienteDaAPI = "nuvem", Modelo()
        c.conversar(CHAT_LOCAL, "ana", "oi")
        self.assertNotIn("segredo local", c.clienteDaAPI.tudo())

    def test_arquivo_quebrado_nao_derruba_e_fica_guardado(self):
        self.arquivo.write_text('{"conversas": {"local": {"falas": 3', encoding="utf-8")
        self.assertEqual(self.curta(self.cerebro())._conversas, {})
        self.assertTrue(self.arquivo.with_suffix(".quebrado").exists())
        self.assertEqual(self.logs[0][0], "erro")


class TesteFim(Base):
    def test_acaba_parada_por_tempo_ou_na_proxima_mensagem(self):
        c = self.cerebro()
        curta = self.curta(c)
        c.conversar(CHAT_LOCAL, "ana", "moro em Curitiba")
        self.passar(29)
        curta.conferir()
        self.assertIn(CHAT_LOCAL, c.historicos)
        self.passar(2)
        c.conversar(CHAT_LOCAL, "ana", "oi de novo")             # o PC dormiu: ninguém vigiou, e a mensagem chega depois
        self.assertNotIn("Curitiba", self.local.recebido[-1])
        self.assertIn("Curitiba", str(curta._fila))
        self.assertEqual(len(curta._conversas[CHAT_LOCAL]["falas"]), 2)

    def test_tempo_configuravel_e_abrir_depois_do_prazo(self):
        c = self.cerebro()
        curta = self.curta(c, fim=lambda: 5)
        c.conversar(CHAT_LOCAL, "ana", "moro em Curitiba")
        curta.gravar()
        self.passar(6)
        outro = self.cerebro()
        volta = self.curta(outro, fim=lambda: 5)
        volta.iniciar()
        self.assertNotIn(CHAT_LOCAL, outro.historicos)
        self.assertEqual(len(volta._fila), 1)
        self.assertEqual(len(json.loads(self.arquivo.read_text(encoding="utf-8"))["fila"]), 1)       # já está no disco

    def test_nao_encerra_no_meio_de_uma_resposta(self):
        c = self.cerebro()
        curta = self.curta(c)

        def demorada(kw):
            self.passar(60)                                       # passou do prazo, e clicaram em Conversa nova
            curta.conferir()
            c.esquecer(CHAT_LOCAL)
            self.assertEqual(curta._fila, [])
            return resposta("Curitiba é fria.")
        self.local.roteiro = [demorada]
        c.conversar(CHAT_LOCAL, "ana", "moro em Curitiba")
        self.assertEqual([f["texto"] for f in curta._fila[0]["falas"]], ["ana: moro em Curitiba", "Curitiba é fria."])
        self.assertNotIn(CHAT_LOCAL, curta._conversas)
        self.assertNotIn(CHAT_LOCAL, c.historicos)

    def test_sem_aprender_ha_contexto_mas_nada_fica_na_fila(self):
        c = self.cerebro()
        curta = self.curta(c)
        c.conversar(CHAT_LOCAL, "ana", "um")
        c.esquecer(CHAT_LOCAL)
        self.assertEqual(len(curta._fila), 1)
        self.aprende[0] = False
        curta.conferir()
        self.assertNotIn("ana: um", self.arquivo.read_text(encoding="utf-8"))
        c.conversar(CHAT_LOCAL, "ana", "dois")
        self.assertIn(CHAT_LOCAL, curta._conversas)
        c.esquecer(CHAT_LOCAL)
        self.assertEqual(curta._fila, [])


def saida(*topicos, titulo="Projeto novo", resumo="Bianca decidiu abrir uma loja."):
    return json.dumps({"titulo": titulo if topicos else "", "resumo": resumo if topicos else "", "topicos": list(topicos)}, ensure_ascii=False)


LOJA = {"texto": "Bianca vai abrir uma loja de violões", "tipo": "projeto", "data": "2027-01-15"}
SOCIO = {"texto": "Carla cuida do estoque", "tipo": "pessoa"}


class TesteVirarLembranca(Base):
    def conversa(self, *falas):
        c = self.cerebro()
        curta = self.curta(c)
        for f in falas or ("vou abrir uma loja de violões em janeiro",):
            c.conversar(CHAT_LOCAL, "Bianca", f)
        c.esquecer(CHAT_LOCAL)
        self.passar(2)
        return curta

    def test_conversa_vira_resumo_e_topicos_ligados(self):
        self.respostas = ["Claro:\n" + saida(LOJA, SOCIO, {"texto": "Bianca tem alergia a amendoim", "tipo": "pessoa", "sempre": True})]
        curta = self.conversa()
        curta.resumir()
        itens = self.m.itens()
        self.assertEqual([i["tipo"] for i in itens], ["projeto", "pessoa", "pessoa", "conversa"])
        self.assertEqual((itens[0]["data"], itens[3]["data"]), ("2027-01-15", "2026-12-18"))
        self.assertIn("Conversa de 18/12/2026: Projeto novo. Bianca decidiu", itens[3]["texto"])
        self.assertEqual([i["particular"] for i in itens], [False, False, True, True])      # a conversa herda o tópico particular
        self.assertEqual({tuple(l[:2]) for l in self.m.grafo()["ligacoes"]}, {(a, b) for a in range(1, 5) for b in range(a + 1, 5)})
        self.assertIn("amendoim", self.base.ler("pessoa"))
        self.assertEqual(curta._fila, [])
        self.assertIn("sexta-feira, 18/12/2026", self.perguntas[0])
        self.assertIn("violões em janeiro", self.perguntas[0])

    def test_nada_importante_nao_grava_nada(self):
        self.respostas = [saida()]
        curta = self.conversa("conta uma piada")
        curta.resumir()
        self.assertEqual((self.m.itens(), curta._fila), ([], []))

    def test_data_relativa_ganha_a_data(self):
        self.respostas = [saida({"texto": "Bianca tem reunião na sexta", "data": "2026-12-25"}, {"texto": "x", "data": "amanhã"})]
        self.conversa().resumir()
        self.assertEqual(self.m.itens()[0]["texto"], "Bianca tem reunião na sexta (25/12/2026)")
        self.assertNotIn("data", self.m.itens()[1])
        self.respostas = [saida({"texto": "A mãe de Bianca viaja em 20/01/2027"})]
        self.conversa("outra").resumir()
        self.assertEqual(self.m.itens()[-2]["data"], "2027-01-20")
        self.assertNotIn("viaja", self.base.ler("pessoa"))            # um acontecimento não vai para o que vale sempre

    def test_datas_ditas_ganham_a_data_certa(self):
        quarta = datetime(2026, 12, 16).date()
        for dita, certa in (("opera na segunda", "opera na segunda (21/12/2026)"), ("até sexta-feira que vem", "até sexta-feira que vem (18/12/2026)"),
                            ("na quarta eu vou", "na quarta (23/12/2026) eu vou"), ("caiu ontem", "caiu ontem (15/12/2026)"),
                            ("depois de amanhã", "depois de amanhã (18/12/2026)"), ("sai 15 de janeiro", "sai 15 de janeiro (15/01/2027)"),
                            ("dia 10 do mês que vem", "dia 10 do mês que vem (10/01/2027)"), ("semana passada", "semana passada (semana de 07/12/2026)"),
                            ("em 3 de março de 2025", "em 3 de março de 2025 (03/03/2025)"), ("francês toda terça", "francês toda terça"),
                            ("na segunda opção", "na segunda opção"), ("nasci em 20 de março", "nasci em 20 de março"),
                            ("foi na sexta", "foi na sexta"), ("na sexta passada", "na sexta passada"), ("31 de fevereiro", "31 de fevereiro"),
                            ("amanhã (17/12/2026)", "amanhã (17/12/2026)")):
            self.assertEqual(datado(dita, quarta), certa)

    def test_falha_espera_mais_avisa_e_nao_trava_a_fila(self):
        curta = self.conversa("primeira conversa")
        curta.cerebro.conversar(CHAT_LOCAL, "Bianca", "segunda conversa")
        curta.cerebro.esquecer(CHAT_LOCAL)
        self.respostas = ["isto não é json", saida(LOJA)]
        curta.resumir()
        curta.resumir()                                            # a outra passa na frente
        self.assertEqual(len(self.m.itens()), 2)
        self.assertEqual([c["falas"][0]["texto"] for c in curta._fila], ["Bianca: primeira conversa"])
        curta.resumir()                                            # ainda não é hora de tentar de novo
        self.assertEqual(len(self.perguntas), 2)
        esperas = []
        for _ in range(12):
            self.agora[0] = curta._fila[0]["depois"]
            self.respostas = ["{}"]
            curta.resumir()
            esperas.append(curta._fila[0]["depois"] - self.agora[0])
        self.assertEqual(esperas, sorted(esperas))
        self.assertEqual(esperas[-1], 86400)
        self.assertTrue(any(n == "erro" and "ainda não virou lembrança" in t for n, t in self.logs))
        volta = self.curta(self.cerebro())                         # e continua lá depois de reabrir
        self.assertEqual(volta._fila[0]["tentativas"], 13)

    def test_queda_no_meio_nao_duplica(self):
        self.respostas = [saida(LOJA, SOCIO)]
        curta = self.conversa()
        with mock.patch.object(self.base, "fixar", side_effect=OSError("disco")), mock.patch.object(memoria_base, "SEMPRE", re.compile("")), \
                mock.patch.object(memoria_base.MemoriaBase, "SEMPRE", re.compile("")):
            curta.resumir()                                        # gravou no RAG e caiu antes de sair da fila
        self.assertEqual((len(self.m.itens()), len(curta._fila)), (3, 1))
        volta = self.curta(self.cerebro())
        self.passar(60)
        volta.resumir()
        self.assertEqual((len(self.m.itens()), volta._fila), (3, []))
        self.assertEqual(len(self.perguntas), 1)                   # o resumo pronto também não é refeito

    def test_so_usa_o_modelo_livre_e_com_ninguem_conversando(self):
        curta = self.conversa()
        self.livre[0] = False
        curta.resumir()
        self.livre[0] = True
        curta.cerebro.conversar(CHAT_LOCAL, "Bianca", "voltei")
        curta.resumir()
        self.assertEqual((self.perguntas, curta._fila[0]["tentativas"]), ([], 0))

    def test_conversa_longa_passa_inteira_em_trechos(self):
        falas = [f"fato número {n} " + "x" * 700 for n in range(60)]
        curta = self.conversa(*falas)
        n = len(curta._trechos(curta._fila[0]["falas"]))
        self.assertGreater(n, 2)
        self.respostas = [saida({"texto": f"Bianca contou a parte {p} zeta{p} beta{p}"}, resumo=f"Parte {p}.") for p in range(n)] \
            + [json.dumps({"titulo": "Muitos fatos", "resumo": "Tudo junto."})]
        curta.resumir()
        juntas = "\n".join(self.perguntas)
        self.assertTrue(all(f"fato número {x} " in juntas for x in range(60)))
        self.assertTrue(all(len(p) < 17_000 for p in self.perguntas))
        self.assertEqual(len(self.m.itens()), n + 1)
        self.assertIn("Muitos fatos. Tudo junto.", self.m.itens()[-1]["texto"])

    def test_topico_que_atualiza_mantem_o_que_a_pessoa_marcou(self):
        self.m.adicionar("Bianca vai abrir uma loja de violões!", marcada=True)
        self.respostas = [saida(LOJA)]
        self.conversa().resumir()
        item = self.m.itens()[0]
        self.assertEqual((item["texto"], item["particular"], len(self.m.itens())), (LOJA["texto"], True, 2))


class TesteCorrelacao(Base):
    def setUp(self):
        super().setUp()
        T = lambda t, **k: {"texto": t, "tipo": "fato", **k}      # noqa: E731
        self.m.guardarConversa("a", datetime(2026, 12, 1), "Loja", "abc", [T("Loja abre em janeiro"), T("Carla cuida do estoque"), T("Filha ajuda aos sábados")])
        self.m.adicionar("Gosta de rock pesado")

    def test_ligada_entra_e_ruido_nao(self):
        texto = self.m.contexto("quando a loja abre?", nuvem=False)
        self.assertIn("Loja abre em janeiro", texto)
        self.assertNotIn("rock", texto)
        self.assertLessEqual(texto.count("\n- "), 5)
        ids = [i["id"] for i, _ in self.m.buscar("loja abre janeiro", k=1, nuvem=False)]
        ligadas = [i["id"] for i, _ in self.m.ligadas([({"id": ids[0]}, 0.9)], k=9, nuvem=False)]
        self.assertEqual(sorted(ids + ligadas), [1, 2, 3, 4])
        self.assertEqual(self.m.ligadas([({"id": ids[0]}, 0.2)], nuvem=False), [])      # nota x força abaixo do piso
        self.assertEqual(self.m.contexto("zzz", nuvem=False), "")                       # sem nenhuma direta, nada vai

    def test_na_nuvem_a_particular_nao_entra_nem_serve_de_ponte(self):
        tudo = self.m.ligadas([({"id": 1}, 0.9)], k=9)
        self.assertNotIn("Filha", str(tudo))
        self.assertNotIn("Conversa de", str(tudo))                  # a conversa tem um tópico particular
        self.assertEqual([i["id"] for i, _ in tudo], [2])
        self.assertEqual(self.m.ligadas([({"id": 3}, 0.9)], k=9), [])

    def test_indice_segue_as_gravacoes_e_apagar_limpa(self):
        self.assertIs(self.m._indice(), self.m._indice())
        for id in (1, 2, 4):
            self.m.apagar(id)
        self.assertEqual(self.m.grafo()["ligacoes"], [])
        self.assertNotIn('"a"', self.m.arquivo.read_text(encoding="utf-8"))
        self.assertNotIn("vetor", str(self.m.grafo()))


SEGREDOS = ("camarão", "Maria", "Thor", "Recife")


class TesteNuvem(Base):
    """Olha TUDO o que o modelo da nuvem recebeu: instruções, mensagens, resultados e erros das ferramentas."""
    def setUp(self):
        super().setUp()
        self.m.adicionar("Bianca tem alergia a camarão", "pessoa")
        self.m.adicionar("A mãe de Bianca se chama Maria", "pessoa")
        self.m.adicionar("Bianca morou escondido em Recife", "fato", particular=True)
        self.m.adicionar("Bianca gosta de rock", "preferencia")
        self.base.escrever("pessoa", "Bianca tem um cachorro, o Thor.")
        self.base.escrever("foco", "Bianca cuida da Maria nesta semana.")
        self.pedidos, self.aceita = [], True
        controle.definirConfirmador(lambda p, *a: self.pedidos.append(p) or self.aceita)
        self.addCleanup(controle.definirConfirmador, None)
        ficha = contexto_agente.local.set(True)
        self.addCleanup(contexto_agente.local.reset, ficha)

    FERRAMENTAS = (("buscarNaMemoria", {"consulta": "alergia camarão mãe Maria Recife rock Bianca"}),
                   ("buscarNaMemoria", {"consulta": "alergia a camarão"}),
                   ("esquecer", {"consulta": "Bianca tem alergia a camarão"}),
                   ("guardarNaMemoria", {"texto": "Bianca tem alergia a camarao"}),
                   ("mudarMemoriaBase", {"bloco": "foco", "texto": "Bianca cuida da horta nesta semana"}),
                   ("mudarMemoriaBase", {"bloco": "pessoa", "texto": "Gosta de azul."}),
                   ("mudarMemoriaBase", {"bloco": "pessoa", "texto": "", "trocar": "cachorro"}),
                   ("mudarMemoriaBase", {"bloco": "pessoa", "texto": "x" * 2000}),
                   ("mudarMemoriaBase", {"bloco": "retrato", "texto": "", "trocar": "nada disso aqui"}))

    def conversar(self, via, aceita=True):
        self.aceita = aceita
        nuvem = Modelo(*[resposta(None, f) for f in self.FERRAMENTAS])
        c = self.cerebro()
        k = {"rodadas": 20, "particular": True, "lembrancas": lambda n: self.m.contexto("alergia camarão mãe Maria Recife rock Bianca", n)}
        if via == "conversa":
            c.reserva = lambda: (nuvem, "gemini")
            c.conversar(CHAT_LOCAL, "Bianca", "oi", naNuvem=True, **k)
        elif via == "tarefa":
            c.conversar("tarefa-1", "Bianca", "oi", cliente=nuvem, modelo="m", **k)
        elif via == "decisor":
            c.decisor = lambda: (nuvem, "m")
            c.conversar(CHAT_LOCAL, "Bianca", "oi", **k)
        else:
            c.modo, c.clienteDaAPI = "nuvem", nuvem
            c.conversar(CHAT_LOCAL, "Bianca", "oi", **k)
        self.assertEqual(len(nuvem.recebido), len(self.FERRAMENTAS) + 1, via)
        # o que ela mesma escreveu nos argumentos não conta: só o que saiu deste PC
        visto = []
        for m in json.loads(nuvem.recebido[-1])["messages"]:
            visto.append(str(m.get("content")))
        return "\n".join(visto), c

    def test_nada_particular_sai(self):
        for via in ("conversa", "tarefa", "decisor", "painel"):
            for aceita in (True, False):
                with self.subTest(via=via, aceita=aceita):
                    visto, c = self.conversar(via, aceita)
                    for s in SEGREDOS:
                        self.assertNotIn(s, visto)
                    self.assertIn("gosta de rock", visto)            # o que não é particular vai, agora na nuvem também
                    if via == "decisor":
                        self.assertNotIn("camarão", self.local.tudo())      # quem dá a resposta recebe o mesmo pedido
        self.assertTrue(contexto_agente.nuvem.get())

    def test_o_modelo_local_continua_vendo_tudo(self):
        c = self.cerebro(resposta(None, ("buscarNaMemoria", {"consulta": "alergia camarão"})))
        c.conversar(CHAT_LOCAL, "Bianca", "oi", rodadas=2, particular=True, lembrancas=lambda n: self.m.contexto("mãe Maria", n))
        for s in ("camarão", "Maria", "Thor"):
            self.assertIn(s, self.local.tudo())
        self.assertEqual(self.pedidos, [])

    def usar(self, nome, **argumentos):
        """A ferramenta, como um modelo da nuvem a chama."""
        ficha = contexto_agente.nuvem.set(True)
        try:
            return self.cerebro().funcoesDasSkills[nome](**argumentos)
        finally:
            contexto_agente.nuvem.reset(ficha)

    def test_confirmacao_mostra_o_texto_a_pessoa_e_so_age_com_sim(self):
        self.aceita = False
        self.assertIn("Não fiz", self.usar("esquecer", consulta="Bianca gosta de rock"))
        self.assertIn("Esquecer: Bianca gosta de rock", self.pedidos[-1].descricao)
        self.assertIn("Não fiz", self.usar("guardarNaMemoria", texto="Bianca tem alergia a camarao!"))
        self.assertIn("Tirar: Bianca tem alergia a camarão", self.pedidos[-1].descricao)
        self.assertEqual(self.pedidos[-1].titulo, "O agente quer mudar a sua memória")
        controle.definirConfirmador(None)                             # ninguém para confirmar
        self.assertIn("Não fiz", self.usar("esquecer", consulta="Bianca gosta de rock"))
        self.assertIn("Não fiz", self.usar("mudarMemoriaBase", bloco="foco", texto="", trocar="Bianca cuida da Maria nesta semana."))
        self.assertEqual(len(self.m.itens()), 4)
        self.assertIn("Maria", self.base.ler("foco"))
        controle.definirConfirmador(lambda *a: True)
        self.assertIn("Esqueci", self.usar("esquecer", consulta="Bianca gosta de rock"))
        self.assertEqual(self.usar("guardarNaMemoria", texto="Bianca tem alergia a camarao!"), "Guardei na memória.")
        self.assertEqual(self.usar("mudarMemoriaBase", bloco="foco", texto="Bianca cuida da horta nesta semana"), 'Pronto, mudei o bloco "foco".')
        self.assertNotIn("Maria", self.base.ler("foco"))
        self.assertIn("camarao!", self.m.itens()[0]["texto"])
        self.assertTrue(self.m.itens()[0]["particular"])
        self.assertNotIn("camarão", controle.ARQUIVO_LOG.read_text(encoding="utf-8"))

    def test_guardar_novo_e_livre(self):
        self.assertEqual(self.usar("guardarNaMemoria", texto="O pai de Bianca opera trem"), "Guardei na memória.")
        self.assertEqual((self.pedidos, self.m.itens()[-1]["particular"]), ([], True))

    def test_mudou_enquanto_a_pessoa_confirmava(self):
        def outro(*a):                                                # a trava está livre durante a espera
            self.m.editar(4, "Bianca gosta de jazz")
            return True
        controle.definirConfirmador(outro)
        self.assertIn("mudou nesse meio tempo", self.usar("esquecer", consulta="Bianca gosta de rock"))
        self.assertEqual(len(self.m.itens()), 4)

    def test_marcada_vence_e_expressao_classifica_a_antiga(self):
        for texto, sim in (("Bianca toma remédio para pressão alta", True), ("Bianca começou a tomar losartana", True), ("Bianca toma omeprazol cedo", True),
                           ("Bianca lança o produto em MG", False), ("A operadora de Bianca é a Vivo", False), ("Bianca gosta de tomar café", False), ("A avó de Bianca mora em Natal", True), ("Meu irmão é médico", True),
                           ("Bianca está grávida", True), ("Bianca quer conhecer outro país", False), ("Bianca gosta de tirar fotos", False),
                           ("Bianca prefere Python a Java", False),
                           ("A senha do wifi é 1234", True), ("O CPF de Bianca é 123.456.789-00", True), ("O salário de Bianca subiu", True),
                           ("O endereço de Bianca é Rua A, 10", True), ("Bianca lança o DizAI em 10/01/2027", False)):
            self.assertEqual(memoria.Memoria.particular({"texto": texto}), sim, texto)
        self.m.editar(1, marcada=False)
        self.assertIn("camarão", self.m.contexto("alergia a camarão"))
        self.m.editar(4, marcada=True)
        self.assertNotIn("rock", self.m.contexto("gosta de rock"))


class TesteLocalPassaParaNuvem(Base):
    """O modelo local vê tudo. O que ele escreve para uma tarefa ou uma pesquisa não pode levar o particular para a nuvem."""
    def usar(self, nome, pedido, nuvem=False, **argumentos):
        self.criadas, self.pesquisas = [], []
        router = NS(reconhecer=lambda d: d, problema=lambda d: "", nome=str, ordem=lambda c: ["gemini"], destinos=lambda t: [t["pedidoPara"] or "gemini"],
                    resumo=lambda: [])
        pilha = NS(criar=lambda titulo, descricao, prioridade, complexidade, destino, autor, pedido:
                   self.criadas.append(destino) or {"id": 1, "pedidoPara": destino})
        groq = NS(perguntar=lambda p: self.pesquisas.append(p) or "achei")
        funcao = self.cerebro().funcoesDasSkills[nome]
        fichas = [(v, v.set(x)) for v, x in ((contexto_agente.local, True), (contexto_agente.nuvem, nuvem),
                                             (contexto_agente.turno, {"pedido": pedido, "usadas": set()}))]
        try:
            with mock.patch.multiple(contexto_agente, pilha=pilha, router=router, groq=groq):
                return funcao(**argumentos)
        finally:
            for v, f in fichas:
                v.reset(f)

    def test_tarefa_com_particular_fica_neste_pc(self):
        for descricao, pedido, destino, vai in (
                ("Montar um cardápio. Bianca tem alergia a camarão", "monta um cardapio", "", "agente"),
                ("Montar um cardápio. Bianca tem alergia a camarão", "monta um cardapio", "claude", "agente"),
                ("Montar um cardápio sem camarão, por alergia", "monta um cardapio, tenho alergia a camarao", "", ""),
                ("Montar um cardápio", "monta um cardapio", "", "")):
            with self.subTest(descricao=descricao, pedido=pedido, destino=destino):
                self.usar("criarTarefa", pedido, titulo="Cardápio", descricao=descricao, complexidade="conteudo", destino=destino)
                self.assertEqual(self.criadas, [vai])

    def test_pesquisa_com_particular_nao_sai(self):
        self.assertIn("Não fiz", self.usar("pesquisar", "o que posso comer hoje?", pergunta="O que come quem tem diabetes?"))
        self.assertEqual(self.pesquisas, [])
        self.usar("pesquisar", "o que come quem tem diabetes?", pergunta="O que come quem tem diabetes?")
        self.assertEqual(len(self.pesquisas), 1)


class TesteLigadoNaIlha(Base):
    """O caminho inteiro, com o controlador e o núcleo de verdade."""
    def novo(self, *roteiro, aprender=True):
        ag = Agente(cerebro=self.cerebro(*roteiro))
        config = {"servidor": {"nome": "agente", "host": "127.0.0.1", "porta": 1}, "ilha": {"ativa": False, "usuario": "Bianca"},
                  "memoria": {"aprender": aprender}, "jogos": {"pausar": False}}
        with mock.patch.object(memoria, "Embutidor", lambda *a, **k: embutir):
            c = ControladorIlha(ag, config, arquivo=self.pasta / "ponte.json")
        c.iniciar()
        self.addCleanup(c.parar)
        return ag, c

    def dizer(self, ag, texto):
        feitas = ag.estatisticas["respondidas"]
        ag.conversarLocal(texto, "Bianca")
        fim = time.time() + 10
        while (ag.estatisticas["respondidas"] == feitas or ag.ocupado()) and time.time() < fim:
            time.sleep(0.01)

    def test_grava_depois_da_resposta_e_conversa_nova_encerra(self):
        ag, c = self.novo()
        self.dizer(ag, "me fala de violões")
        self.assertEqual(c.curta.arquivo, self.arquivo)
        self.assertIn("me fala de violões", self.arquivo.read_text(encoding="utf-8"))
        c._aoReceber("CONVERSA_NOVA", {})
        dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
        self.assertEqual((dados["conversas"], len(dados["fila"])), ({}, 1))
        self.assertNotIn(CHAT_LOCAL, ag.cerebro.historicos)

    def test_fechar_e_abrir_no_meio_da_conversa(self):
        ag, c = self.novo()
        self.dizer(ag, "me fala de violões")
        c.parar()
        outro, _ = self.novo()
        self.dizer(outro, "e de guitarras?")
        self.assertIn("me fala de violões", self.local.recebido[-1])

    def test_o_resumo_nunca_vai_para_a_nuvem(self):
        ag, c = self.novo()
        ag.cerebro.modo = "nuvem"
        self.assertFalse(c._podeResumir())
        with self.assertRaises(OSError):
            c._perguntarAoLocal("a conversa inteira")
        self.assertEqual(self.local.recebido, [])


if __name__ == "__main__":
    unittest.main()
