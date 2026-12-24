"""Escritório: o cartão, os limites da equipe, o MCP do chefe, a cota de Gemini e Groq, a fila de permissões e a sala.
Tudo com falsos: sem internet, sem conta e sem gastar cota. Rode na pasta do projeto:  python testes/test_escritorio.py -v"""
import copy
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(AGENTE), str(AGENTE / "ilha"), str(AGENTE / "skills"), str(AGENTE / "testes")]
for var in ("API_KEY", "API_URL", "MODELO", "GEMINI_API_KEY"):
    os.environ[var] = ""

import contexto_agente  # noqa: E402
from controller import escritorio as mod  # noqa: E402
from controller.escritorio import Escritorio, Falhou, Membro  # noqa: E402
from controller.ponte_local import ACOES_DOS_APPS, PonteLocal  # noqa: E402
from controller.router import Router  # noqa: E402
from model.ia import claude_local, gemini, pesquisa, skills  # noqa: E402
from model.ia.cerebro import Cerebro  # noqa: E402
from model.configuracao import PADRAO  # noqa: E402
from model.tarefas import Cancelada, Pilha  # noqa: E402
from test_gemini import ClienteFalso, Erro429, resposta  # noqa: E402
from test_ilha import IlhaFalsa, emThread  # noqa: E402

FALSO = [sys.executable, str(AGENTE / "testes" / "claude_falso.py")]
_spec = skills.importlib.util.spec_from_file_location("escritorio_teste", AGENTE / "skills" / "escritorio" / "skill.py")
skill = skills.importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(skill)


def ate(condicao, espera=15):
    fim = time.monotonic() + espera
    while not condicao():
        if time.monotonic() > fim:
            raise AssertionError("não aconteceu a tempo")
        time.sleep(0.02)


def vivo(pid):
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x100000, False, pid)
    if not h:
        return False
    try:
        return k.WaitForSingleObject(ctypes.c_void_p(h), 0) == 0x102
    finally:
        k.CloseHandle(ctypes.c_void_p(h))


def agente(nome="Pesquisa", provedor="claude", modo="ler", subtarefa="olhe", **k):
    return {"nome": nome, "funcao": "faz a parte", "provedor": provedor, "modo": modo, "subtarefa": subtarefa, "objetivo": "pronto", "testes": "conferir", **k}


def chamada(nome, /, **argumentos):
    return NS(choices=[NS(message=NS(content=None, role="assistant", tool_calls=[NS(id="c1", function=NS(name=nome, arguments=json.dumps(argumentos)))]),
                          finish_reason="tool_calls")], usage=NS(total_tokens=50))


class Groq429(Exception):
    status_code = 429

    def __init__(self, texto, espera=None):
        super().__init__(texto)
        self.response = NS(headers={"retry-after": espera} if espera else {})


class GroqFalsa:
    """O cliente da Groq: with_raw_response devolve os cabeçalhos com o que sobra."""

    def __init__(self, *roteiro, sobra=90, minuto=8000):
        self.roteiro, self.pedidos, self.sobra, self.minuto = list(roteiro), [], sobra, minuto
        self.chat = NS(completions=NS(with_raw_response=NS(create=self.create), create=lambda **k: self.create(**k).parse()))

    def create(self, **k):
        self.pedidos.append(k)
        r = self.roteiro.pop(0)
        if isinstance(r, Exception):
            raise r
        return NS(parse=lambda: r, headers={"x-ratelimit-remaining-requests": str(self.sobra), "x-ratelimit-reset-requests": "2h30m",
                                            "x-ratelimit-remaining-tokens": str(self.minuto), "x-ratelimit-reset-tokens": "7.66s"})


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.projeto = self.tmp / "loja"
        self.projeto.mkdir()
        self.ponte = PonteLocal(self.tmp / "ponte.json").iniciar()
        self.addCleanup(self.ponte.parar)
        self.config = {**copy.deepcopy(PADRAO), "gemini": {"chave": "k", "complexo": "gemini-3.8-flash"}}
        self.config["llm"]["nuvem"] = {"url": "https://api.groq.com/openai/v1", "chave": "k", "modelo": "openai/gpt-oss-20b"}
        self.claude = NS(comando=lambda: FALSO, logado=True, limites=[], pasta=self.tmp)
        self.agora = [1000.0]
        self.cota = gemini.Cota(self.tmp / "cota.json", relogio=lambda: self.agora[0], hoje=lambda: "2026-12-22")
        self.doGemini, self.daGroq = ClienteFalso([]), GroqFalsa()
        self.gemini = gemini.Gemini(self.config, criarCliente=lambda: self.doGemini, cota=self.cota)
        self.groq = pesquisa.Groq(self.config, criarCliente=lambda: self.daGroq)
        self.gemini.groq = self.groq.reserva
        self.cerebro = Cerebro(cliente=ClienteFalso([]))
        self.router = Router(NS(nome="jarvis", agentesVistos=[], cerebro=self.cerebro), self.config, self.claude, None, None)
        self.router.gemini, self.router.groq = self.gemini, self.groq
        self.cartoes, self.sim, self.abertas, self.dormidas = [], True, [], []
        self.e = self.router.escritorio = Escritorio(
            self.config, self.ponte, self.router, self.claude, self.gemini, self.groq, self.cerebro,
            lambda pedido: self.cartoes.append(pedido) or self.sim, lambda semFoco: self.abertas.append(semFoco) or True)
        self.terminadas = []
        self.pilha = self.e.pilha = Pilha(self.router.destinos, self.router.executar, aoTerminar=self.terminadas.append)
        self.addCleanup(self.pilha.fechar)
        self.addCleanup(self.e.fechar)

    def equipe(self, provedores=("claude", "gemini", "groq")):
        """Uma equipe no ar sem o processo do chefe, para testar o que ele pode pedir."""
        chefe = Membro(0, "Chefe", "", "claude", "ler", mod.TOKENS_CHEFE, 0)
        chefe.fim, chefe.estado = self.e.relogio() + 999, "trabalhando"
        self.e.equipe = mod.Equipe({"id": 1, "titulo": "Loja"}, {"pasta": str(self.projeto), "provedores": list(provedores)}, chefe)
        return self.e.equipe

    def relogioFalso(self):
        """A espera da cota passa na hora, e fica anotada."""
        def dormir(m, s):
            self.dormidas.append(s)
            self.agora[0] += s
        self.e.relogio, self.e.dormir = (lambda: self.agora[0]), dormir

    def rodar(self, e, id=1):
        ate(lambda: not next(a for a in e.agentes if a.id == id).vivo)
        return next(a for a in e.agentes if a.id == id)

    def contar(self, roteiro, pasta=None, **k):
        r = self.e.propor("Loja", "ROTEIRO: " + json.dumps(roteiro), str(pasta or self.projeto), True, **k)
        self.assertIn("Aprovado", r)
        ate(lambda: self.terminadas)
        return self.terminadas[-1]


class TesteCartao(Base):
    def test_nao_ou_sem_resposta_nada_acontece(self):
        self.sim = False
        self.assertIn("não autorizou", self.e.propor("Loja", "arrume", str(self.projeto), True))
        self.assertEqual((self.pilha.lista(), self.abertas, self.e.equipe), ([], [], None))
        cartao = self.cartoes[0]
        self.assertEqual(cartao["titulo"], "Abrir o escritório para a tarefa?")
        for parte in ("arrume", str(self.projeto), "Chefe: Claude", "até 3 ao mesmo tempo, com Claude, Gemini, Groq", "350 mil", "Gemini ou à Groq sai deste PC", "grátis"):
            self.assertIn(parte, cartao["descricao"])

    def test_sem_ilha_e_nao(self):
        from controller.controlador_ilha import ControladorIlha
        falso = NS(_perguntar=lambda pedido, espera: None)                 # o que _perguntar devolve sem ilha
        self.assertIs(ControladorIlha._permitir(falso, {}), False)

    def test_desligado_nada_abre(self):
        self.config["escritorio"] = {"ativo": False}
        self.assertIn("desligado", self.e.propor("x", "y", "", False))
        self.assertIn("desligado", self.e.abrir())
        self.assertEqual((self.cartoes, self.abertas), ([], []))

    def test_quem_chefia(self):
        self.sim = False
        self.e.propor("x", "um roteiro", "", False)
        self.assertIn("Chefe: Claude\n", self.cartoes[-1]["descricao"])
        self.claude.limites = [{"rotulo": "5 horas", "porcento": 100, "volta": "2026-12-22T23:30:00+00:00", "nivel": "x"}]
        self.assertIn("O chefe será o Gemini, e sem o Claude ninguém lê nem mexe nos seus arquivos", self.propoe())
        self.assertIn("volta", self.cartoes[-1]["descricao"])
        for _ in range(20 - mod.FOLGA["gemini"] - mod.RODADAS_CHEFE):         # ainda há cota, mas não a que coordenar pede
            self.cota.registrar("gemini-3.8-flash", 10)
        self.assertIn("O chefe será o Gemini", self.propoe())                  # o Flash-Lite ainda dá conta
        self.cota.esgotar("gemini-3.5-flash-lite")
        self.cerebro.modo = "local"
        self.assertIn("O chefe será o modelo local", self.propoe())
        self.assertNotIn("Groq é o chefe", self.cartoes[-1]["descricao"])
        n = len(self.cartoes)                                                # com pasta ou código, a reserva não é oferecida
        r = self.e.propor("x", "arrume", str(self.projeto), True)
        self.assertIn("precisa do Claude", r)
        self.assertIn("volta", r)
        self.cerebro.modo = "nuvem"
        self.assertIn("ninguém pode chefiar", self.e.propor("x", "um roteiro", "", False))
        self.assertEqual(len(self.cartoes), n)

    def propoe(self):
        self.e.propor("x", "um roteiro", "", False)
        return self.cartoes[-1]["descricao"]

    def test_retomar_pergunta_de_novo(self):
        t = self.pilha.criar("Loja", "x", destino="claude", escritorio={"chefe": "claude", "pasta": "", "provedores": ["claude"], "sim": "inventado"})
        self.sim = False
        ate(lambda: self.terminadas)
        self.assertEqual((self.terminadas[0]["id"], self.terminadas[0]["estado"], len(self.cartoes), self.abertas), (t["id"], "falhou", 1, []))


class TesteSkill(Base):
    def setUp(self):
        super().setUp()
        for nome, valor in (("pilha", self.pilha), ("escritorio", self.e), ("claude", NS(pasta=self.tmp))):
            p = mock.patch.object(contexto_agente, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        for p in (mock.patch.object(claude_local, "recentes", lambda n=8: []), mock.patch.dict(os.environ, {"LOCALAPPDATA": "", "APPDATA": ""}),
                  mock.patch.object(self.e, "propor", side_effect=lambda *a: a)):
            p.start()
            self.addCleanup(p.stop)
        ficha = contexto_agente.local.set(True)
        self.addCleanup(contexto_agente.local.reset, ficha)

    def test_montar(self):
        self.assertEqual(skill.montarEquipe("Loja", "arrume", "loja")[2:4], (str(self.projeto), True))
        self.assertEqual(skill.montarEquipe("Vídeo", "escreva um roteiro sobre gatos")[2:4], ("", False))
        self.assertTrue(skill.montarEquipe("Bug", "corrija o bug do login")[3])      # é código, mesmo sem a pasta
        self.assertIn("não existe", skill.montarEquipe("x", "y", str(self.tmp / "nova")))
        self.assertFalse((self.tmp / "nova").exists())                       # nem pergunta nem cria antes do cartão
        self.assertIn("sistema", skill.montarEquipe("x", "y", "C:/"))
        self.assertIn("falta", skill.montarEquipe("x", " "))
        contexto_agente.local.set(False)
        self.assertIn("só quem está neste PC", skill.montarEquipe("x", "y"))

    def test_abrir_e_quando(self):
        self.assertEqual((skill.abrirEscritorio(), self.abertas), ("Abri a sala do Escritório.", [False]))
        s = next(s for s in skills.carregarSkills(AGENTE / "skills") if s.nome == "escritorio")
        for frase, liga in (("abre o office para essa tarefa", True), ("abrir o escritorio para o site", True), ("monta uma equipe para isso", True),
                            ("usa varios agentes", True), ("que horas sao", False)):
            self.assertEqual(bool(s.quando.search(frase)), liga, frase)
        from controller.router import FORA_DAS_TAREFAS
        self.assertTrue(set(s.funcoes) <= FORA_DAS_TAREFAS)                  # uma tarefa não abre outra equipe


class TesteLimites(Base):
    def test_quarto_agente_trocas_e_validacao(self):
        e = self.equipe()
        with mock.patch.object(self.e, "_trabalhar"):
            for n in ("Um", "Dois", "Três"):
                self.assertIn("criado", self.e.chamar("criarAgente", agente(n, maxTokens=1000)))
            self.assertIn("já tem 3 agentes", self.e.chamar("criarAgente", agente("Quatro")))
            self.e._terminar(e.agentes[1], "erro", "cota")                  # quem falhou libera a mesa, e o nome
            self.assertIn("criado", self.e.chamar("criarAgente", agente("Dois", maxTokens=1000)))
            self.assertEqual([a.mesa for a in e.agentes], [1, -1, 3, 2])
            self.e._terminar(e.agentes[0], "erro", "cota")
            self.e.chamar("criarAgente", agente("Cinco", maxTokens=1000))
            self.e._terminar(e.agentes[2], "erro", "cota")
            self.assertIn("é o máximo", self.e.chamar("criarAgente", agente("Seis")))
        e.agentes.clear()
        for errado, motivo in (({"provedor": "openai"}, "provedor"), ({"modo": "tudo"}, "modo"), ({"modo": "nuvem"}, "modo"), ({"subtarefa": " "}, "falta subtarefa"),
                               ({"maxTokens": "9"}, "inteiro"), ({"maxTokens": True}, "inteiro"), ({"maxTokens": 5}, "1000"), ({"nome": "x" * 15}, "nome"),
                               ({"nome": "chefe"}, "já existe"), ({"pasta": "C:/"}, "argumentos"), ({"provedor": "gemini", "modo": "mexer"}, "não mexe"),
                               ({"provedor": "groq", "modo": "mexer"}, "não mexe")):
            self.assertIn(motivo, self.e.chamar("criarAgente", {**agente(), **errado}), errado)
        self.assertIn("falta testes", self.e.chamar("criarAgente", {k: v for k, v in agente().items() if k != "testes"}))
        self.assertIn("não existe a ferramenta", self.e.chamar("apagarTudo", {}))
        self.assertEqual(e.agentes, [])
        e.provedores = ["claude"]
        self.assertIn("aprovados", self.e.chamar("criarAgente", agente(provedor="gemini")))

    def test_tokens_somados(self):
        e = self.equipe()
        with mock.patch.object(self.e, "_trabalhar"):
            self.e.chamar("criarAgente", agente("Um", maxTokens=9_999_999))          # o teto, e não o que pediu
            self.assertEqual(e.agentes[0].maxTokens, mod.TOKENS["claude"][1])
            self.assertIn("sobram 150000", self.e.chamar("criarAgente", agente("Dois", maxTokens=200_000)))

    def test_provedor_sem_chave_ou_sem_cota(self):
        e = self.equipe()
        self.config["gemini"]["chave"] = ""
        self.assertIn("falta a chave do Gemini", self.e.chamar("criarAgente", agente(provedor="gemini")))
        self.config["llm"]["nuvem"]["chave"] = ""
        self.assertIn("falta a chave da Groq", self.e.chamar("criarAgente", agente(provedor="groq")))
        self.config["llm"]["nuvem"].update(chave="k", url="https://outro.servico/v1")
        self.assertIn("não é a Groq", self.e.chamar("criarAgente", agente(provedor="groq")))
        self.assertEqual((e.agentes, self.doGemini.pedidos, self.daGroq.pedidos), ([], [], []))

    def test_um_mexe_por_vez(self):
        e = self.equipe()
        soltar, juntos, maximo = threading.Event(), [0], [0]

        def turno(_, texto, cancelado):
            juntos[0] += 1
            maximo[0] = max(maximo[0], juntos[0])
            soltar.wait(10)
            juntos[0] -= 1
            return "feito"
        with mock.patch.object(mod.ClaudeDaEquipe, "turno", turno):
            self.e.chamar("criarAgente", agente("Um", modo="mexer"))
            ate(lambda: juntos[0] == 1)
            self.e.chamar("criarAgente", agente("Dois", modo="mexer"))
            ate(lambda: "vez" in e.agentes[1].acao)
            self.assertEqual(e.agentes[1].estado, "chegando")
            soltar.set()
            self.rodar(e, 1), self.rodar(e, 2)
        self.assertEqual(maximo, [1])

    def test_sessoes_sem_subagentes_nem_mcp(self):
        e = self.equipe()
        p = mock.patch.object(claude_local.instalar_claude, "ligado", lambda *a: True)          # mesmo com os da pessoa, que estas sessões não carregam
        p.start()
        self.addCleanup(p.stop)
        e.chefe.claude = c = mod.ClaudeDaEquipe(e.chefe, e.pasta, self.ponte.arquivo, FALSO, "x", print, print, mcp={"command": "x"})
        chefe = c._argumentos()
        with mock.patch.object(self.e, "_trabalhar"):
            self.e.chamar("criarAgente", agente("Lê"))
            self.e.chamar("criarAgente", agente("Mexe", modo="mexer"))
        ler, mexer = (a.claude._argumentos() for a in e.agentes)

        def de(args, opcao):
            return args[args.index(opcao) + 1].split(",")
        for args in (chefe, ler, mexer):
            self.assertIn("--strict-mcp-config", args)
            self.assertEqual(de(args, "--setting-sources"), ["project", "local"])      # sem os ganchos e as permissões globais da pessoa
            ganchos = json.loads(Path(args[args.index("--settings") + 1]).read_text(encoding="utf-8"))["hooks"]
            self.assertEqual([[len(g["hooks"]) for g in grupos] for grupos in ganchos.values()], [[1], [1]])
            self.assertNotIn("Agent", de(args, "--tools"))
            self.assertIn("Agent", de(args, "--disallowedTools"))
            self.assertIn("Agent", json.loads(Path(args[args.index("--settings") + 1]).read_text(encoding="utf-8"))["permissions"]["deny"])
        self.assertEqual([("--mcp-config" in a) for a in (chefe, ler, mexer)], [True, False, False])
        for args in (chefe, ler):
            self.assertFalse(set(de(args, "--tools")) & set(mod.MEXEM))
            self.assertTrue(set(mod.MEXEM) <= set(de(args, "--disallowedTools")))
        config = json.loads(Path(mexer[mexer.index("--settings") + 1]).read_text(encoding="utf-8"))
        self.assertEqual(config["permissions"]["ask"], claude_local.SEMPRE_PERGUNTAR)
        self.assertLessEqual({*claude_local.negadas(), "Agent"}, set(config["permissions"]["deny"]))
        self.assertGreater(config["hooks"]["PermissionRequest"][0]["hooks"][0]["timeout"], 3600)
        self.assertEqual(e.agentes[1].claude._ambiente()["ILHA_AGENTE"], "2:Mexe")
        e.chefe.claude.parar()

    def test_tokens_e_tempo_do_claude(self):
        e = self.equipe()
        self.e.chamar("criarAgente", agente(subtarefa="gaste muito"))
        a = self.rodar(e)
        self.assertEqual(a.estado, "parado")
        self.assertIn("limite de 80 mil tokens", a.motivo)
        self.assertGreater(a.gastos, 900_000)
        self.assertIn("sobram -", self.e.chamar("criarAgente", agente("Outro")))      # o que passou também conta na soma da equipe
        e = self.equipe()
        with mock.patch.object(mod, "TEMPO_AGENTE", 0):
            self.e.chamar("criarAgente", agente("Lento", subtarefa="demore"))
            self.assertIn("tempo máximo", self.rodar(e).motivo)

    def test_recado_continua_a_mesma_conversa(self):
        e = self.equipe()
        self.e.chamar("criarAgente", agente())
        self.assertIn("Você disse", self.rodar(e).resultado)
        self.assertIn("olhe", self.e.chamar("esperar", {}))
        self.assertIn("já entregue", self.e.chamar("verEquipe", {}))
        self.assertIn("olhe", self.e.chamar("verEquipe", {"id": 1}))
        self.assertIn("voltou", self.e.chamar("mandarRecado", {"id": 1, "texto": "mais isto"}))
        self.assertIn("mais isto (continuando)", self.rodar(e).resultado)
        self.assertIn("não existe o agente 9", self.e.chamar("pararAgente", {"id": 9}))


class TesteNuvem(Base):
    def setUp(self):
        super().setUp()
        self.relogioFalso()
        p = mock.patch.object(mod.random, "uniform", lambda a, b: a)
        p.start()
        self.addCleanup(p.stop)

    def test_gemini_espera_o_minuto_e_consegue(self):
        e = self.equipe()
        vistos = []
        verdadeiro = self.e._mudar
        self.e._mudar = lambda m, **v: (vistos.append(v.get("estado")), verdadeiro(m, **v))
        self.doGemini.roteiro = [Erro429("PerMinute retryDelay: '20s'"), Erro429("PerMinute"), resposta("o roteiro", 900)]
        self.e.chamar("criarAgente", agente(provedor="gemini"))
        a = self.rodar(e)
        self.assertEqual((a.estado, a.resultado, a.gastos), ("pronto", "o roteiro", 900))
        self.assertAlmostEqual(sum(self.dormidas), 20.2 + 10.2, places=3)
        self.assertIn("cota", vistos)
        self.assertEqual(self.daGroq.pedidos, [])                             # não caiu para a reserva
        self.assertLessEqual(self.doGemini.pedidos[0]["max_tokens"], mod.SAIDA["gemini"])
        nomes = {f["function"]["name"] for f in self.doGemini.pedidos[0]["tools"]}
        self.assertTrue(nomes and nomes <= mod.FERRAMENTAS_NUVEM)
        self.assertFalse(nomes & (contexto_agente.DE_VISAO | contexto_agente.SO_LOCAL))

    def test_dia_acabado_nao_insiste(self):
        e = self.equipe()
        self.doGemini.roteiro = [Erro429("PerDay"), Erro429("PerDay")]
        self.e.chamar("criarAgente", agente(provedor="gemini"))
        a = self.rodar(e)
        self.assertEqual((a.estado, self.dormidas, [p["model"] for p in self.doGemini.pedidos]), ("erro", [], ["gemini-3.8-flash", "gemini-3.5-flash-lite"]))
        self.assertIn("cota de hoje", a.motivo)
        self.assertIn("volta às 4h", a.motivo)
        self.daGroq.roteiro = [Groq429("Rate limit reached on requests per day (RPD)", "3600")]
        self.e.chamar("criarAgente", agente("Rápida", provedor="groq"))
        a = self.rodar(e, 2)
        self.assertEqual((a.estado, self.dormidas, len(self.daGroq.pedidos)), ("erro", [], 1))
        self.assertIn("volta em 60 min", a.motivo)

    def test_gemini_caiu_segue_no_flash_lite(self):
        e = self.equipe()
        caiu = type("APITimeoutError", (Exception,), {})("demorou")
        usa = chamada("calcular", expressao="1+1")
        self.doGemini.roteiro = [caiu, usa, resposta("o roteiro")]
        self.e.chamar("criarAgente", agente(provedor="gemini"))
        a = self.rodar(e)
        lite = "gemini-3.5-flash-lite"
        self.assertEqual((a.estado, a.resultado, self.dormidas), ("pronto", "o roteiro", []))       # na hora, sem o castigo do outro
        self.assertEqual([p["model"] for p in self.doGemini.pedidos], ["gemini-3.8-flash", lite, lite])
        self.assertEqual({p["timeout"] for p in self.doGemini.pedidos}, {gemini.ESPERAS["complexo"]})
        self.assertIn(f"usou o {lite} porque o gemini-3.8-flash não respondeu", self.e.chamar("verEquipe", {}))
        self.assertIn("não respondeu", self.e.estado()["equipe"][1]["aviso"])
        self.assertEqual((self.daGroq.pedidos, self.gemini.castigo(lite)), ([], 0))
        # o principal sem cota no dia: nem chega a tentar
        self.cota.esgotar("gemini-3.8-flash")
        self.doGemini.roteiro, self.doGemini.pedidos = [resposta("ok")], []
        self.e.chamar("criarAgente", agente("Outra", provedor="gemini"))
        self.assertIn("ficou sem cota hoje", self.rodar(e, 2).aviso)
        self.assertEqual([p["model"] for p in self.doGemini.pedidos], [lite])

    def test_gemini_fora_do_ar_nos_dois(self):
        e = self.equipe()
        caiu, estados, verdadeiro = type("APITimeoutError", (Exception,), {})("demorou"), [], self.e._mudar
        self.e._mudar = lambda m, **v: (estados.append(v.get("estado")), verdadeiro(m, **v))
        self.doGemini.roteiro = [caiu] * 9
        self.e.chamar("criarAgente", agente(provedor="gemini"))
        self.assertEqual((self.rodar(e).estado, len(self.doGemini.pedidos)), ("erro", 1 + mod.TENTATIVAS_QUEDA + 1))
        self.assertIn("fora", estados)
        self.assertNotIn("cota", estados)
        # os dois papéis com o mesmo modelo: não há para onde ir
        self.config["gemini"]["router"] = "gemini-3.8-flash"
        self.agora[0] += 9999
        self.doGemini.roteiro, self.doGemini.pedidos = [caiu] * 9, []
        self.e.chamar("criarAgente", agente("Outra", provedor="gemini"))
        self.assertEqual((self.rodar(e, 2).aviso, {p["model"] for p in self.doGemini.pedidos}), ("", {"gemini-3.8-flash"}))

    def test_maximo_de_tentativas_e_queda(self):
        e = self.equipe()
        self.daGroq.roteiro = [Groq429("tokens per minute (TPM)", "3")] * 20
        self.e.chamar("criarAgente", agente(provedor="groq"))
        a = self.rodar(e)
        self.assertEqual((a.estado, len(self.daGroq.pedidos)), ("erro", mod.TENTATIVAS_COTA + 1))
        caiu = type("InternalServerError", (Exception,), {"status_code": 503})("fora do ar")
        self.daGroq.roteiro, self.daGroq.pedidos = [caiu] * 9, []
        self.e.chamar("criarAgente", agente("Outra", provedor="groq"))
        self.assertEqual((self.rodar(e, 2).estado, len(self.daGroq.pedidos)), ("erro", mod.TENTATIVAS_QUEDA + 1))

    def test_nao_cabe_na_groq(self):
        e = self.equipe()
        r = self.e.chamar("criarAgente", agente(provedor="groq", subtarefa="palavra " * 4900))
        self.assertIn("não cabe no limite por minuto da Groq", r)
        self.assertIn("use o claude", r)
        self.daGroq.roteiro = [resposta("ok")]
        self.e.chamar("criarAgente", agente(provedor="groq", subtarefa="palavra " * 1500))
        self.rodar(e)
        pedido = self.daGroq.pedidos[0]
        self.assertLessEqual(gemini.tokens(pedido) + pedido["max_tokens"], pesquisa.LIMITES["tpm"])

    def test_limite_de_tokens(self):
        e = self.equipe()
        self.doGemini.roteiro = [chamada("calcular", expressao="1+1"), chamada("calcular", expressao="1+2")]
        self.doGemini.roteiro[0].usage.total_tokens = 1990
        self.e.chamar("criarAgente", agente(provedor="gemini", maxTokens=2000))
        a = self.rodar(e)
        self.assertEqual((a.estado, len(self.doGemini.pedidos)), ("parado", 1))
        self.assertIn("limite de 2,0 mil tokens", a.motivo)

    def test_rodadas(self):
        e = self.equipe()
        self.doGemini.roteiro = [chamada("calcular", expressao=f"1+{i}") for i in range(mod.RODADAS_AGENTE)] + [resposta("fim")]
        self.cota.reservar = lambda *a: 0
        self.e.chamar("criarAgente", agente(provedor="gemini"))
        self.assertEqual(self.rodar(e).resultado, "fim")
        self.assertNotIn("tools", self.doGemini.pedidos[-1])

    def test_parar_durante_a_espera(self):
        e = self.equipe()
        self.e.relogio, self.e.dormir = time.monotonic, lambda m, s: m.parar.wait(s)
        self.doGemini.roteiro = [Erro429("PerMinute retryDelay: '300s'")]
        self.e.chamar("criarAgente", agente(provedor="gemini"))
        ate(lambda: e.agentes[0].estado == "cota")
        self.assertGreater(e.agentes[0].ateCota, time.time() + 200)
        inicio = time.monotonic()                                            # a conversa não espera: vai para a reserva na hora
        self.doGemini.roteiro, self.daGroq.roteiro = [Erro429("PerMinute")], [resposta("da groq")]
        self.assertEqual(self.gemini.pedir("orquestrador", {"messages": []}).choices[0].message.content, "da groq")
        self.e.chamar("pararAgente", {"id": 1})
        ate(lambda: not any(t.name == "x" for t in threading.enumerate()))
        self.assertLess(time.monotonic() - inicio, 2)
        self.assertEqual((e.agentes[0].estado, e.agentes[0].motivo), ("parado", "parado pelo chefe"))

    def test_folga_do_dia(self):
        self.equipe()
        for _ in range(20 - mod.FOLGA["gemini"]):
            self.cota.registrar("gemini-3.8-flash", 1)
        self.assertIsNone(self.e.problema("gemini"))                          # o Flash-Lite tem cota própria, e a folga vale nele também
        for _ in range(500 - mod.FOLGA["gemini"]):
            self.cota._modelo("gemini-3.5-flash-lite")["pedidos"] += 1
        self.assertIn("guardo 5 para a conversa", self.e.chamar("criarAgente", agente(provedor="gemini")))
        with self.assertRaisesRegex(gemini.SemCota, "guardo 5"):
            self.gemini.pedir("complexo", {"messages": []}, reserva=False, folga=mod.FOLGA["gemini"])
        self.assertFalse(self.cota.esgotado("gemini-3.8-flash"))              # a conversa ainda tem os dela
        self.daGroq.roteiro, self.daGroq.sobra = [resposta("ok")], 10
        self.groq.direto({"messages": []}, folga=mod.FOLGA["groq"])
        self.assertIn("guardo 10 para a conversa", self.e.chamar("criarAgente", agente(provedor="groq")))

    def test_o_jarvis_sabe_os_limites(self):
        texto = self.router.descrever(self.pilha)
        rpm, tpm, rpd = gemini.limites("gemini-3.8-flash")
        for parte in (f"{rpm} pedidos por minuto", f"{rpd} pedidos por dia", "aproximado", f"{pesquisa.LIMITES['rpd']} por dia", "o chefe é o Claude"):
            self.assertIn(parte, texto)


class TesteReserva(Base):
    def test_gemini_chefia_com_as_mesmas_ferramentas(self):
        self.claude.logado = False
        self.cota.reservar = lambda *a: 0

        def responder(**k):
            self.pedidos.append(k)
            if "chefe de uma equipe" not in k["messages"][0]["content"]:
                return resposta("texto do agente")
            usos = [m for m in k["messages"] if m["role"] == "tool"]
            return [chamada("criarAgente", **agente(provedor="gemini")), chamada("esperar"), resposta("ficou assim: " + (usos[-1]["content"] if usos else ""))][len(usos)]
        self.pedidos = []
        self.doGemini.chat.completions.create = responder
        self.assertIn("Gemini de chefe", self.e.propor("Vídeo", "um roteiro", "", False))
        ate(lambda: self.terminadas)
        t = self.terminadas[0]
        self.assertEqual((t["estado"], t["destino"]), ("pronta", "gemini"), t["resultado"])
        self.assertIn("texto do agente", t["resultado"])
        doChefe = next(k for k in self.pedidos if "chefe de uma equipe" in k["messages"][0]["content"])
        self.assertEqual({f["function"]["name"] for f in doChefe["tools"]}, {f["name"] for f in mod.FERRAMENTAS})
        self.assertEqual(self.e.estado()["equipe"][0]["provedor"], "gemini")
        self.assertEqual(self.e.equipe.provedores, ["gemini", "groq"])        # sem o Claude

    def test_o_modelo_local_chefia(self):
        self.claude.logado, self.config["gemini"]["chave"] = False, ""
        self.cerebro.modo = "local"
        self.cerebro.repouso.usando = nullcontext
        self.cerebro.clienteDaAPI.roteiro = [resposta("feito aqui")]
        self.e.propor("Vídeo", "um roteiro", "", False)
        ate(lambda: self.terminadas)
        self.assertEqual((self.terminadas[0]["destino"], self.terminadas[0]["resultado"]), ("agente", "feito aqui"))
        self.assertNotIn("tarefa-escritorio", self.cerebro.historicos)        # a conversa do Jarvis não se mistura


class TesteChefeClaude(Base):
    def test_a_tarefa_inteira(self):
        t = self.contar([["criarAgente", agente("Pesquisa")], ["esperar", {"segundos": 20}], ["verEquipe", {}]])
        self.assertEqual((t["estado"], t["destino"]), ("pronta", "claude"), t["resultado"])
        self.assertIn("Agente 1 criado", t["resultado"])
        self.assertIn("Você disse: Tarefa da equipe: Loja", t["resultado"])
        self.assertEqual((len(self.cartoes), self.abertas), (1, [True]))      # um cartão só, e a sala sem tirar o foco
        self.assertFalse(self.e.ativa())
        self.assertEqual([m["estado"] for m in self.e.estado()["equipe"]], ["pronto", "pronto"])
        self.assertEqual(list(self.tmp.glob("claude_escritorio_*.json")), [])

    def test_a_sala_que_nao_abre_nao_prende_a_equipe(self):
        with mock.patch.object(self.e, "abrirJanela", side_effect=OSError("sem ilha")):
            self.e.propor("Loja", "x", str(self.projeto), True)
            ate(lambda: self.terminadas)
        self.assertEqual((self.terminadas[0]["estado"], self.e.ativa()), ("falhou", False))

    def test_um_que_nao_para_nao_impede_os_outros(self):
        e = self.equipe()
        e.agentes += [Membro(n, f"A{n}", "", "claude", "ler", 1000, n) for n in (1, 2)]
        e.chefe.claude, e.agentes[0].claude, e.agentes[1].claude = (mock.Mock() for _ in range(3))
        e.chefe.claude.parar.side_effect = OSError("acesso negado")
        self.e.log = mock.Mock()
        self.e._encerrar(e, False)
        for a in e.agentes:
            a.claude.parar.assert_called_once()
        self.assertIn("acesso negado", self.e.log.call_args[0][0])

    def test_sem_o_taskkill_o_processo_fecha(self):
        m = Membro(1, "Um", "", "claude", "ler", 1000, 1)
        c = mod.ClaudeDaEquipe(m, str(self.projeto), self.ponte.arquivo, FALSO, "x", lambda n: None, lambda t: None)
        c._processo = p = mock.Mock(pid=77, poll=lambda: None)
        with mock.patch.object(mod.subprocess, "run", side_effect=FileNotFoundError("taskkill")):
            c.parar()
        p.terminate.assert_called_once()

    def test_o_chefe_caiu_no_meio(self):
        e = [None]

        def chefiar(self_, eq, tarefa, aoAndar):
            e[0] = eq
            self.e.chamar("criarAgente", agente())
            self.rodar(eq)
            eq.chefe.claude = mod.ClaudeDaEquipe(eq.chefe, eq.pasta, self.ponte.arquivo, FALSO, "x", lambda n: None, lambda t: None)
            return eq.chefe.claude.turno("caia agora")
        with mock.patch.object(Escritorio, "_chefiar", chefiar):
            self.e.propor("Loja", "x", str(self.projeto), True)
            ate(lambda: self.terminadas)
        t = self.terminadas[0]
        self.assertEqual((t["estado"], len(self.cartoes), self.doGemini.pedidos), ("falhou", 1, []))
        for parte in ("limite de uso atingido", "não passei a chefia", "[Pesquisa] Você disse"):
            self.assertIn(parte, t["resultado"])

    @unittest.skipUnless(sys.platform == "win32", "job do Windows")
    def test_parar_tudo_mata_os_processos(self):
        for parar in (self.e.pararTudo, lambda: self.pilha.mudar(self.pilha.lista()[0]["id"], "cancelar"),
                      lambda: (self.pilha.fechar(), self.e.fechar())):               # a ordem de ControladorIlha.parar
            self.pilha.limpar()
            (self.projeto / "filho.pid").unlink(missing_ok=True)
            abertos, verdadeiro = [], claude_local.subprocess.Popen
            with mock.patch.object(claude_local.subprocess, "Popen", lambda *a, **k: abertos.append(verdadeiro(*a, **k)) or abertos[-1]):
                self.assertIn("Aprovado", self.e.propor("Loja", "ROTEIRO: " + json.dumps(
                    [["criarAgente", agente(subtarefa="demore com filho")], *[["esperar", {"segundos": 25}]] * 3]), str(self.projeto), True))
                ate(lambda: (self.projeto / "filho.pid").exists() and (self.projeto / "filho.pid").read_text())
            filho = int((self.projeto / "filho.pid").read_text())
            self.assertTrue(vivo(filho))
            parar()
            ate(lambda: not vivo(filho) and all(p.poll() is not None for p in abertos), 5)
            ate(lambda: not self.e.ativa())
            self.assertEqual({m["estado"] for m in self.e.estado()["equipe"]}, {"parado"})
            self.assertEqual(self.terminadas, [])


class TesteMcp(Base):
    def test_segredo(self):
        e = self.equipe()
        for segredo in ("errado", "", None):
            c = IlhaFalsa.__new__(IlhaFalsa)
            with self.assertRaises((EOFError, ConnectionError)):
                self.entrar(c, segredo).esperar("OK")
        certo = self.entrar(IlhaFalsa.__new__(IlhaFalsa), e.segredo)
        self.assertEqual({f["name"] for f in certo.esperar("OK")["ferramentas"]}, {f["name"] for f in mod.FERRAMENTAS})
        with self.assertRaises((EOFError, ConnectionError)):                  # outra sessão, com o segredo certo, enquanto o chefe está ligado
            self.entrar(IlhaFalsa.__new__(IlhaFalsa), e.segredo).esperar("OK")
        certo.enviar("RESPONDER", {"id": "x", "decisao": "permitir"})        # este papel não responde a permissões nem faz outra coisa
        certo.enviar("CHAMAR", {"id": 1, "ferramenta": "verEquipe", "argumentos": {}})
        self.assertTrue(certo.esperar("RESPOSTA")["ok"])
        for papel in ("gancho", "app"):                                       # e os outros papéis não chamam o Escritório
            i = IlhaFalsa(self.ponte.arquivo, papel=papel, app="email" if papel == "app" else "")
            self.addCleanup(i.fechar)
            i.enviar("CHAMAR", {"id": 1, "ferramenta": "criarAgente", "argumentos": agente()})
        time.sleep(0.2)
        self.assertEqual(e.agentes, [])
        self.e._encerrar(e, True)                                             # o segredo morre com a equipe
        certo.enviar("CHAMAR", {"id": 2, "ferramenta": "criarAgente", "argumentos": agente()})
        self.assertFalse(certo.esperar("RESPOSTA")["ok"])

    def entrar(self, i, segredo):
        import socket
        p = json.loads(self.ponte.arquivo.read_text(encoding="utf-8"))
        i.s = socket.create_connection(("127.0.0.1", p["porta"]), timeout=5)
        i.leitor = i.s.makefile("rb")
        self.addCleanup(i.fechar)
        i.enviar("ENTRAR", {"chave": p["chave"], "papel": "escritorio", "segredo": segredo})
        return i

    def test_linha_que_nao_entende_encerra_em_vez_de_prender_o_chefe(self):
        import socket
        for torta in (b"[]\n", b'{"action": "RESPOSTA"}\n'):
            s = socket.create_server(("127.0.0.1", 0))
            self.addCleanup(s.close)
            arquivo = self.tmp / "falsa.json"
            arquivo.write_text(json.dumps({"porta": s.getsockname()[1], "chave": "x"}), encoding="utf-8")
            p = subprocess.Popen([sys.executable, str(mod.MCP)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 env={**os.environ, "ILHA_PONTE": str(arquivo)})
            self.addCleanup(p.stdout.close)
            self.addCleanup(p.stdin.close)
            self.addCleanup(p.kill)
            con, _ = s.accept()
            self.addCleanup(con.close)
            con.sendall(b'{"action": "OK", "data": {"ferramentas": []}}\n' + torta)
            self.assertEqual(p.wait(10), 0, torta)

    def test_protocolo(self):
        e = self.equipe()
        p = subprocess.Popen([sys.executable, str(mod.MCP)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             env={**os.environ, "ILHA_PONTE": str(self.ponte.arquivo), "ESCRITORIO_SEGREDO": e.segredo})
        self.addCleanup(p.stdout.close)

        def pedir(linha):
            p.stdin.write((linha if isinstance(linha, bytes) else json.dumps({"jsonrpc": "2.0", **linha}).encode()) + b"\n")
            p.stdin.flush()

        def ler():
            return json.loads(p.stdout.readline())
        pedir({"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
        r = ler()["result"]
        self.assertEqual((r["protocolVersion"], r["capabilities"]), ("2025-06-18", {"tools": {}}))
        pedir({"method": "notifications/initialized"})                        # sem resposta
        pedir({"id": 2, "method": "ping"})
        self.assertEqual(ler(), {"jsonrpc": "2.0", "id": 2, "result": {}})
        pedir({"id": 3, "method": "tools/list"})
        ferramentas = {f["name"]: f for f in ler()["result"]["tools"]}
        self.assertEqual(set(ferramentas), {"criarAgente", "verEquipe", "esperar", "mandarRecado", "pararAgente"})
        self.assertIn("plano grátis", ferramentas["criarAgente"]["description"])
        self.assertFalse(ferramentas["criarAgente"]["inputSchema"]["additionalProperties"])
        pedir({"id": 4, "method": "nada"})
        self.assertEqual(ler()["error"]["code"], -32601)
        pedir(b"{torto")
        self.assertEqual(ler()["error"]["code"], -32700)
        pedir(b"[]")
        self.assertEqual(ler()["error"]["code"], -32600)
        pedir({"id": 5, "method": "tools/call", "params": {"name": "criarAgente", "arguments": {**agente(), "provedor": "x"}}})
        r = ler()["result"]
        self.assertTrue(r["isError"] and "provedor" in r["content"][0]["text"])
        e.agentes.append(Membro(1, "Um", "", "claude", "ler", 1000, 1))
        pedir({"id": 6, "method": "tools/call", "params": {"name": "esperar", "arguments": {"segundos": 2}}})
        pedir({"id": 7, "method": "ping"})                                    # "esperar" não prende o servidor
        self.assertEqual([ler()["id"], ler()["id"]], [7, 6])
        p.stdin.close()
        self.assertEqual(p.wait(5), 0)


class TestePermissoes(Base):
    def test_fila(self):
        """Dois agentes pedem juntos: o segundo só começa a vencer quando aparece. Os ganchos das outras sessões seguem como eram."""
        i = IlhaFalsa(self.ponte.arquivo)
        self.addCleanup(i.fechar)
        i.esperar("OK")
        um = emThread(lambda: self.ponte.pedir({"titulo": "um"}, 0.8))
        i.esperar("PEDIDO", lambda d: d["titulo"] == "um")
        dois = emThread(lambda: self.ponte.pedir({"titulo": "dois"}, 0.8))
        b = i.esperar("PEDIDO", lambda d: d["titulo"] == "dois")
        fora = emThread(lambda: self.ponte.pedir({"titulo": "outra sessão"}, 0.5, fila=False))
        i.esperar("PEDIDO", lambda d: d["titulo"] == "outra sessão")
        self.assertEqual(fora(), "expirou")                                   # conta desde que chegou, mesmo escondido
        self.assertEqual(um(), "expirou")
        vez = i.esperar("PEDIDO_VEZ")
        self.assertEqual(vez["id"], b["id"])
        self.assertGreater(vez["expiraEm"], b["expiraEm"] + 0.3)
        time.sleep(0.3)
        i.enviar("RESPONDER", {"id": b["id"], "decisao": "permitir"})
        self.assertEqual(dois(), {"decisao": "permitir"})
        self.assertEqual(self.ponte.pedir({}, 0.1), "expirou")                # nunca vira sim

    def test_o_cartao_diz_quem_pede(self):
        e = self.equipe()
        i = IlhaFalsa(self.ponte.arquivo)
        self.addCleanup(i.fechar)
        i.esperar("OK")
        self.e.chamar("criarAgente", agente("Código", modo="mexer", subtarefa="olhe o arquivo"))
        p = i.esperar("PEDIDO")
        self.assertEqual((p["titulo"], p["agente"], p["espera"]), ("Código quer usar Bash", "1", 110))
        ate(lambda: e.agentes[0].estado == "esperando")
        i.enviar("RESPONDER", {"id": p["id"], "decisao": "permitir"})
        self.assertEqual(self.rodar(e).resultado, "Tem 3 arquivos.")

    def test_sem_ilha_e_negado(self):
        e = self.equipe()
        self.e.chamar("criarAgente", agente("Código", modo="mexer", subtarefa="olhe o arquivo"))
        self.assertIn("negou", self.rodar(e).resultado)


class TesteSala(Base):
    def test_abre_e_fecha(self):
        app = IlhaFalsa(self.ponte.arquivo, papel="app", app="escritorio")
        self.addCleanup(app.fechar)
        app.esperar("OK")
        self.assertIn("ESCRITORIO_PARAR", ACOES_DOS_APPS)
        with mock.patch.object(mod, "FECHAR_DEPOIS", 0.1):
            self.contar([["verEquipe", {}]])
            app.esperar("ESCRITORIO_FECHAR")                                  # abriu sozinha, fecha sozinha
            self.e.abrir()
            self.e.abrirJanela = lambda semFoco: False                        # já estava aberta, pela pessoa
            self.terminadas.clear()
            self.contar([["verEquipe", {}]])
            time.sleep(0.3)
            self.assertFalse(self.e._sozinha)
            self.ponte.avisarApps("FIM")
            vistos = []
            while (env := json.loads(app.leitor.readline()))["action"] != "FIM":
                vistos.append(env["action"])
            self.assertNotIn("ESCRITORIO_FECHAR", vistos)

    @unittest.skipIf(os.environ.get("SEM_QT"), "sem Qt")
    def test_a_janela(self):
        import PySide6.QtQuick  # noqa: F401
        from PySide6.QtCore import QObject, QRectF
        from PySide6.QtWidgets import QApplication
        import app_janela
        app = QApplication.instance() or QApplication([])

        def girar(s):
            fim = time.time() + s
            while time.time() < fim:
                app.processEvents()
                time.sleep(0.005)
        self.motor, ponte, janela = app_janela.criar(self.tmp / "x.json", "escritorio", True)
        self.assertTrue(janela.property("_q_showWithoutActivating"))
        enviados = []
        ponte.enviar = lambda acao, dados=None: enviados.append(acao)
        for tela in (QRectF(0, 0, 1360, 768), QRectF(0, 0, 1920, 1040), QRectF(0, 0, 1280, 680)):
            ponte.areaLivre = lambda tela=tela: tela
            for posicao in ("esquerda", "centro", "direita"):
                ponte.recebido.emit("ESCRITORIO", {"ativa": False, "titulo": "", "posicao": posicao, "equipe": []})
                janela.posicionar()
                g = QRectF(janela.geometry())
                self.assertTrue(tela.contains(g) and g.bottom() <= tela.height() / 2, (tela, posicao, g))        # só na metade de cima
                if posicao != "centro":
                    self.assertGreaterEqual(g.left() if posicao == "esquerda" else tela.width() - g.right(), 14 + 490 + 8)
        janela.setProperty("parada", False)
        janela.show()
        relogio = janela.findChild(QObject, "relogioDaSala")
        self.assertFalse(relogio.property("running"))                         # ninguém se mexendo: não desenha

        def membro(mesa, estado, **k):
            return {"id": mesa, "mesa": mesa, "nome": f"A{mesa}", "funcao": "", "provedor": "gemini", "modo": "ler", "estado": estado, "acao": "",
                    "motivo": "", "tokens": 1500, "maxTokens": 30000, "ateCota": time.time() + 40, **k}
        ponte.recebido.emit("ESCRITORIO", {"ativa": True, "titulo": "", "posicao": "esquerda", "equipe": [membro(0, "trabalhando"), membro(1, "chegando")]})
        self.assertTrue(relogio.property("running"))
        janela.setProperty("escolhida", 1)
        ponte.recebido.emit("ESCRITORIO", {"ativa": True, "titulo": "", "posicao": "esquerda", "equipe": [membro(0, "cota"), membro(1, "cota")]})
        girar(6)                                                              # chegou à mesa
        self.assertFalse(relogio.property("running"))
        self.assertRegex(janela.property("detalhe"), r"A1: aguardando a cota do plano grátis, faltam \d+ s")
        fora = membro(1, "fora", aviso="gemini-3.5-flash-lite porque o gemini-3.8-flash não respondeu")
        ponte.recebido.emit("ESCRITORIO", {"ativa": True, "titulo": "", "posicao": "esquerda", "equipe": [membro(0, "cota"), fora]})
        self.assertIn("A1: esperando o Gemini responder", janela.property("detalhe"))
        self.assertIn("não respondeu · 1,5 mil de 30 mil", janela.property("gasto"))
        ponte.recebido.emit("ESCRITORIO", {"ativa": True, "titulo": "", "posicao": "esquerda", "equipe": [membro(0, "cota"), membro(1, "cota")]})
        self.assertIn("1,5 mil de 30 mil tokens", janela.property("gasto"))
        self.assertIn("Gemini", janela.property("gasto"))
        ponte.recebido.emit("ESCRITORIO_FECHAR", {})
        self.assertFalse(janela.isVisible())
        self.assertEqual(enviados, [])                                        # fechar a sala não para a equipe


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    unittest.main()
