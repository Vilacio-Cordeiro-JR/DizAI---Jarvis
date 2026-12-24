"""Testes da pilha de tarefas e do agent router. Sem internet, sem servidor e sem conta do Claude.
Rode na pasta do projeto:  python testes/test_tarefas.py -v"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

AGENTE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENTE))
sys.path.insert(0, str(AGENTE / "testes"))
for var in ("API_KEY", "API_URL", "MODELO"):
    os.environ[var] = ""

import contexto_agente  # noqa: E402
from model.ia.cerebro import Cerebro  # noqa: E402
from controller.controlador_ilha import ControladorIlha  # noqa: E402
from controller.conversa import despediu, modeloPedido  # noqa: E402
from controller.nucleo import CHAT_LOCAL, Agente  # noqa: E402
from model.tarefas import Cancelada, Pilha  # noqa: E402
from test_ilha import IlhaFalsa  # noqa: E402
from test_voz import EscutaFalsa, ate  # noqa: E402
from voz import fala  # noqa: E402


class TestePilha(unittest.TestCase):
    def nova(self, executar, destinos=lambda t: ["a"], **kw):
        p = Pilha(destinos, executar, **kw)
        self.addCleanup(p.fechar)
        return p

    def test_prioridade_passa_na_frente_sem_interromper(self):
        ordem, soltar = [], threading.Event()

        def fazer(t, d, cancelado, andar):
            ordem.append(t["titulo"])
            soltar.wait(5)
            return "ok"
        p = self.nova(fazer)
        p.criar("primeira", "x")
        self.assertTrue(ate(lambda: p.trabalhando() == 1))
        for titulo, prioridade in (("baixa", "baixa"), ("normal", "normal"), ("urgente", "alta"), ("parada", "alta")):
            p.criar(titulo, "x", prioridade)
        self.assertIsNone(p.mudar(5, "pausar"))
        self.assertEqual([t["titulo"] for t in p.lista()], ["primeira", "urgente", "normal", "baixa", "parada"])
        soltar.set()
        self.assertTrue(ate(lambda: len(ordem) == 4 and p.trabalhando() == 0))
        self.assertEqual(ordem, ["primeira", "urgente", "normal", "baixa"])
        p.mudar(5, "retomar")
        self.assertTrue(ate(lambda: p.ver(5)["estado"] == "pronta"))

    def test_pausar_no_meio_e_retomar_sem_repetir(self):
        vistos, entrou, soltar = [], threading.Event(), threading.Event()

        def fazer(t, d, cancelado, andar):
            vistos.append(t["passos"])
            if len(vistos) == 1:
                andar("abrirApp: Abri a Calculadora.")
                entrou.set()
                soltar.wait(5)                                  # uma ferramenta que já começou termina
                if cancelado():
                    raise Cancelada()
            return "ok"
        p = self.nova(fazer)
        p.criar("uma", "x")
        self.assertTrue(entrou.wait(5))
        self.assertIsNone(p.mudar(1, "pausar"))
        self.assertEqual(p.ver(1)["estado"], "pausada")
        p.mudar(1, "retomar")                                   # antes de a execução antiga perceber
        self.assertTrue(ate(lambda: p.ver(1)["estado"] == "pronta"))
        soltar.set()
        time.sleep(0.1)
        self.assertEqual((vistos, p.ver(1)["resultado"]), ([[], ["abrirApp: Abri a Calculadora."]], "ok"))

    def test_destinos_diferentes_em_paralelo(self):
        juntos = threading.Barrier(2, timeout=5)
        p = self.nova(lambda t, d, c, a: (juntos.wait(), d)[1], destinos=lambda t: [t["pedidoPara"]])
        p.criar("um", "x", destino="a")
        p.criar("dois", "x", destino="b")
        self.assertTrue(ate(lambda: [t["resultado"] for t in p.lista()] == ["b", "a"]))

    def test_falha_tenta_o_proximo_e_depois_desiste(self):
        acabou = []

        def fazer(t, d, c, a):
            if d == "a" or "ruim" in t["titulo"]:
                raise OSError("caiu")
            return "feito por " + d
        p = self.nova(fazer, destinos=lambda t: ["a", "b"], aoTerminar=acabou.append)
        p.criar("boa", "x")
        self.assertTrue(ate(lambda: p.ver(1)["estado"] == "pronta"))
        p.criar("ruim", "x")
        self.assertTrue(ate(lambda: len(acabou) == 2))
        self.assertEqual([(t["estado"], t["resultado"]) for t in acabou], [("pronta", "feito por b"), ("falhou", "b: caiu")])

    def test_cancelar_em_andamento(self):
        acabou, saiu = [], threading.Event()

        def fazer(t, d, cancelado, a):
            ate(cancelado, 5)
            saiu.set()
            raise Cancelada()
        p = self.nova(fazer, aoTerminar=acabou.append)
        p.criar("longa", "x")
        self.assertTrue(ate(lambda: p.trabalhando() == 1))
        p.mudar(1, "cancelar")
        self.assertTrue(saiu.wait(5))
        self.assertEqual((p.ver(1)["estado"], acabou), ("cancelada", []))
        self.assertIn("já acabou", p.mudar(1, "retomar"))

    def test_reabrir_nao_recomeca_sozinho(self):
        with tempfile.TemporaryDirectory() as tmp:
            arquivo, feitas = Path(tmp) / "tarefas.json", []
            p = self.nova(lambda t, d, c, a: ate(c, 5), arquivo=arquivo)
            p.criar("mexer no pc", "x")
            self.assertTrue(ate(lambda: p.trabalhando() == 1))
            p.fechar()
            q = self.nova(lambda t, d, c, a: feitas.append(1), arquivo=arquivo)
            time.sleep(0.2)
            self.assertEqual((q.ver(1)["estado"], feitas), ("pausada", []))
            q.mudar(1, "retomar")
            self.assertTrue(ate(lambda: q.ver(1)["estado"] == "pronta"))     # já gravou: a pasta pode sair
            self.assertEqual(feitas, [1])


class LLM:
    """Faz o papel do modelo. roteiro(modelo, mensagens, ferramentas) -> texto ou (ferramenta, argumentos)."""
    def __init__(self, roteiro):
        self.chamadas = []

        def create(model, messages, tools=None, **kw):
            nomes = [f["function"]["name"] for f in tools or []]
            self.chamadas.append((model, messages, nomes))
            r = roteiro(model, messages, nomes)
            chamadas = None if isinstance(r, str) else [NS(id="c1", function=NS(name=r[0], arguments=json.dumps(r[1])))]
            return NS(choices=[NS(message=NS(content=r if chamadas is None else None, tool_calls=chamadas))])
        self.chat = NS(completions=NS(create=create))


def ultima(mensagens):
    # o agente anexa um bloco do sistema (hora, pedido anterior), que não é fala da pessoa
    return mensagens[-1]["role"], mensagens[-1]["content"].split("\n\n(Informações do sistema", 1)[0]


class TesteRouter(unittest.TestCase):
    """Conversa -> criarTarefa -> router -> destino -> resultado de volta na conversa."""

    def montar(self, roteiro, modelos=None, **router):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.llm = LLM(roteiro)
        self.agente = Agente(cerebro=Cerebro(cliente=self.llm, modelo="rapido"))
        self.config = {"servidor": {"host": "127.0.0.1", "porta": 1, "nome": "agente", "apiKey": ""},
                       "ilha": {"ativa": True, "usuario": "ana", "conectarServidor": False}, "router": router,
                       "modelos": modelos or {}}
        self.c = ControladorIlha(self.agente, self.config, arquivo=Path(tmp.name) / "ponte.json")
        falso = [sys.executable, str(AGENTE / "testes" / "claude_falso.py")]
        self.c.claude._comando = self.c.claudeTarefas._comando = falso
        self.c.router._clienteForte = lambda: (self.llm, "potente")
        self.c.iniciar()
        self.addCleanup(self.c.parar)
        self.assertTrue(ate(lambda: self.c.claude.limites, 20))
        self.ilha = IlhaFalsa(self.c.ponte.arquivo)
        self.addCleanup(self.ilha.fechar)
        self.ilha.esperar("SERVIDOR")

    def tarefa(self, **extra):
        return {"titulo": "Relatório", "descricao": "faça o relatório", "complexidade": "simples", **extra}

    def roteiro(self, trabalho, **tarefa):
        """O modelo rápido cria a tarefa quando ouve "crie" e conversa no resto; trabalho() responde às tarefas."""
        def r(modelo, mensagens, ferramentas):
            if "em segundo plano" in mensagens[0]["content"].split("# Agora")[-1][-900:]:
                return trabalho(modelo, mensagens, ferramentas)
            papel, texto = ultima(mensagens)
            if papel == "tool":
                return "Certo, criei."
            return ("criarTarefa", self.tarefa(**tarefa)) if "crie" in texto else "oi!"
        return r

    def falaDe(self, pedaco):
        return self.ilha.esperar("FALA", lambda d: d["quem"] == "agente" and pedaco in d["texto"])

    def test_conversa_continua_enquanto_trabalha(self):
        soltar = threading.Event()

        def trabalho(modelo, mensagens, ferramentas):
            if ultima(mensagens)[0] == "user":
                self.assertFalse({"criarTarefa", "encerrarConversa"} & set(ferramentas))
                return "obterHoraAtual", {}
            soltar.wait(10)
            return "relatório pronto"
        self.montar(self.roteiro(trabalho))
        self.agente.conversarLocal("crie um relatório", "ana")
        self.falaDe("Certo, criei.")
        self.ilha.esperar("TAREFAS", lambda d: d["trabalhando"] == 1 and "obterHoraAtual" in d["tarefas"][0]["andamento"])
        self.agente.conversarLocal("e aí?", "ana")          # a tarefa ainda está rodando
        self.falaDe("oi!")
        self.assertEqual(self.c.pilha.trabalhando(), 1)
        self.assertIn("1. Relatório [trabalhando", self.llm.chamadas[-1][1][-1]["content"])
        soltar.set()
        self.assertEqual(self.falaDe("Terminei")["texto"], "Terminei “Relatório”. relatório pronto")
        historico = self.agente.cerebro.historicos
        self.assertIn("relatório pronto", historico[CHAT_LOCAL][-1]["content"])
        self.assertTrue(ate(lambda: "tarefa-1" not in historico))

    def test_media_pedida_ao_modelo_forte(self):
        self.montar(self.roteiro(lambda modelo, m, f: f"feito pelo {modelo}", complexidade="media", destino="forte"),
                    forte={"url": "http://x/v1", "chave": "k", "modelo": "potente"})
        self.agente.conversarLocal("crie", "ana")
        self.falaDe("(Modelo forte). feito pelo potente")

    def test_automatico_usa_gemini_groq_e_local_sem_o_claude(self):
        self.montar(self.roteiro(lambda modelo, m, f: f"feito pelo {modelo}", complexidade="complexa"))
        self.assertEqual(self.c.router.ordem("complexa"), ["gemini", "nuvem", "agente"])
        self.agente.conversarLocal("crie", "ana")
        self.falaDe("feito pelo rapido")                     # sem chave do Gemini nem da Groq, o próprio agente faz

    def test_decisao_e_conteudo_vao_para_o_claude_sem_perguntar(self):
        for tipo in ("decisao", "conteudo"):
            self.montar(self.roteiro(None, complexidade=tipo), modelos={"decisoes": "claude"})
            self.agente.conversarLocal("crie", "ana")
            self.falaDe("(Claude). Você disse")

    def test_sem_o_claude_o_proprio_agente_responde_e_avisa(self):
        self.montar(self.roteiro(None, complexidade="conteudo"), modelos={"decisoes": "claude"})
        self.c.claude.logado = False
        self.agente.conversarLocal("crie", "ana")
        self.falaDe("Certo, criei.")
        self.assertEqual(self.c.pilha.lista(), [])
        ditas = [m["content"] for _, ms, _ in self.llm.chamadas for m in ms if m["role"] == "tool"]
        self.assertTrue(any("não está disponível (falta entrar na conta" in d for d in ditas))

    def test_uma_conversa_tres_modelos(self):
        nuvem = LLM(lambda modelo, m, f: f"nuvem {len([x for x in m if x['role'] == 'user'])}")
        self.montar(lambda modelo, m, f: f"local {len([x for x in m if x['role'] == 'user'])}")
        self.agente.cerebro.reserva = lambda: (nuvem, "gpt")
        self.c.groq.problema = lambda: None
        estado = lambda m: self.ilha.esperar("ESTADO", lambda d: d["modelo"] == m)  # noqa: E731
        self.agente.conversarLocal("segredo", "ana")
        self.falaDe("local 1")
        self.ilha.enviar("CONVERSA_MODELO", {"modelo": "groq"})
        estado("groq")
        self.ilha.enviar("MENSAGEM", {"texto": "oi"})
        self.assertEqual(self.falaDe("nuvem 1")["autor"], "agente · Groq")            # não levou a conversa local
        self.ilha.enviar("MENSAGEM", {"texto": "Fala com o Claude"})
        estado("claude")
        self.falaDe("quem responde é o Claude")
        self.ilha.enviar("MENSAGEM", {"texto": "olá"})
        self.assertEqual(self.falaDe("Você disse: olá")["autor"], "Claude")
        self.ilha.enviar("MENSAGEM", {"texto": "volta pro local"})
        self.falaDe("o modelo local")
        self.ilha.enviar("MENSAGEM", {"texto": "e aí"})
        self.falaDe("local 2")
        self.assertEqual(len(self.c.falas), 12)
        self.ilha.enviar("CONVERSA_NOVA", {})
        self.ilha.esperar("HISTORICO", lambda d: d["falas"] == [])
        self.ilha.enviar("MENSAGEM", {"texto": "do zero"})
        self.falaDe("local 1")

    def test_claude_por_voz(self):
        self.montar(lambda *a: "oi")
        v, faladas = self.c.voz, []
        v._simulada, v._criarEscuta = True, EscutaFalsa
        v._criarFala = lambda **kw: fala.Fala(carregar=lambda: lambda t: (t, 1), tocar=lambda a, t, p: faladas.append(a), **kw)
        v.ligar()
        v.escuta.dizer("agente, fala com o Claude", False)
        self.assertTrue(ate(lambda: "Pronto, agora quem responde é o Claude." in faladas))
        v.escuta.dizer("olá", False)
        self.assertTrue(ate(lambda: "(voz) olá" in " ".join(faladas), 15))
        v.escuta.dizer("valeu, tchau", False)
        self.assertTrue(ate(lambda: not v.conversando))
        self.assertTrue(ate(lambda: self.agente.modeloDaConversa == "local"))      # o principal volta, logo depois de a conversa fechar
        self.assertEqual(faladas[-1], "Até mais!")
        self.c.claude.logado = False
        v.escuta.dizer("agente, usa o Claude", False)
        self.assertTrue(ate(lambda: "falta entrar na sua conta" in " ".join(faladas)))
        self.assertEqual(self.agente.modeloDaConversa, "local")

    def test_frases_que_trocam_de_modelo(self):
        for frase, esperado in (("Fala com o Claude", "claude"), ("quero falar com o Cloud, por favor", "claude"),
                                ("usa a Groq", "groq"), ("muda para o grok", "groq"), ("Volta pro modelo local.", "local"),
                                ("volta para o local", "local"), ("passa pro Claude", "claude"),
                                ("pede pro Claude revisar o código", None), ("crie e passa pro Claude", None),
                                ("usa o Claude para fazer um post", None), ("fala sobre o Claude", None), ("qual o local?", None)):
            self.assertEqual(modeloPedido(frase), esperado, frase)
        for frase, esperado in (("Tchau!", True), ("obrigado, era só isso", True), ("até mais, Claude", True),
                                ("escreve um tchau em inglês", False), ("e agora?", False)):
            self.assertEqual(despediu(frase), esperado, frase)

    def test_pedido_direto_ao_claude_nao_pergunta(self):
        self.montar(self.roteiro(None, complexidade="simples", destino="Claude"))
        self.agente.conversarLocal("crie, e pede pro Claude fazer", "ana")
        self.falaDe("(Claude). Você disse")

    def test_pedido_ao_claude_vale_mesmo_se_o_modelo_esquecer(self):
        self.montar(self.roteiro(None, complexidade="simples"))
        self.agente.conversarLocal("crie e passa pro Claude", "ana")
        self.falaDe("(Claude). Você disse")

    def test_regras_de_disponibilidade(self):
        self.montar(lambda *a: "oi", modelos={"tarefas": "claude"})
        r, c = self.c.router, self.c.claude
        ordem = lambda complexidade: r.destinos({"pedidoPara": "", "complexidade": complexidade})  # noqa: E731
        self.assertEqual(ordem("complexa"), ["claude", "agente"])
        c.limites = [{"rotulo": "5 horas", "porcento": 95.0}]
        self.assertEqual((ordem("complexa"), r.problema("claude")), (["agente"], "limite de 5 horas em 95%"))
        c.limites, c.logado = [], False
        self.assertIn("falta entrar na conta", r.problema("claude"))
        self.assertIn("claude: indisponível, falta entrar na conta", r.descrever(self.c.pilha))
        self.agente.agentesVistos.append("Ana-Bot")
        self.assertEqual((r.reconhecer("@ana-bot"), r.reconhecer("zé"), r.reconhecer("")), ("servidor:Ana-Bot", None, ""))

    def test_so_vao_as_skills_que_a_conversa_pede(self):
        def r(modelo, mensagens, ferramentas):
            papel, texto = ultima(mensagens)
            if papel == "user" and "mil" in texto:
                return "abrirSkill", {"nome": "calculadora"}
            if papel == "tool" and "aberta" in texto:
                return "calcular", {"expressao": "2*3"}
            return "pronto " + texto if papel == "tool" else "oi"
        self.montar(r)
        cerebro = self.agente.cerebro
        self.assertEqual(cerebro.conversar("a", "ana", "bom dia", rodadas=1), "oi")
        nomes = self.llm.chamadas[-1][2]
        self.assertIn("criarTarefa", nomes)
        self.assertFalse({"clicar", "verTela", "calcular"} & set(nomes))
        self.assertLess(len(nomes), 12)
        self.assertIn("6", cerebro.conversar("b", "ana", "mil coisas", rodadas=1))     # abrir não gasta a rodada
        cerebro.conversar("c", "ana", "O que você está vendo?")
        self.assertIn("verTela", self.llm.chamadas[-1][2])
        cerebro.conversar("b", "ana", "e agora?")
        self.assertIn("calcular", self.llm.chamadas[-1][2])                             # usada há pouco, continua ligada

    def test_despedida_nao_gasta_outra_chamada(self):
        self.montar(lambda *a: ("encerrarConversa", {"despedida": "Até mais!"}))
        contexto_agente.local.set(True)
        self.addCleanup(contexto_agente.local.set, False)
        self.c.voz.conversando = True
        self.assertEqual(self.agente.cerebro.conversar("a", "ana", "(voz) era só isso", rodadas=4), "Até mais!")
        self.assertEqual(len(self.llm.chamadas), 1)

    def test_ferramenta_escrita_como_texto_e_executada(self):
        self.montar(lambda *a: 'EncerrarConversa("Até mais, Ana!")')
        contexto_agente.local.set(True)
        self.addCleanup(contexto_agente.local.set, False)
        self.c.voz.conversando = True
        self.assertEqual(self.agente.cerebro.conversar("a", "ana", "(voz) tchau", rodadas=4), "Até mais, Ana!")
        self.assertTrue(self.c.voz._encerrando)
        texto = 'A função calcular("2*3") devolve 6.'          # só citar a ferramenta não a executa
        self.montar(lambda *a: texto)
        self.assertEqual(self.agente.cerebro.conversar("b", "ana", "conta", rodadas=4), texto)

    def test_ferramenta_fora_da_lista_abre_a_skill_dela(self):
        def r(modelo, mensagens, ferramentas):
            if mensagens[-1]["role"] == "tool":
                return "deu " + mensagens[-1]["content"]
            if "calcular" in ferramentas:
                return "calcular", {"expressao": "2*3"}
            raise RuntimeError("400 tool call validation failed: attempted to call tool 'calcular' which was not in request.tools")
        self.montar(r)
        self.assertIn("6", self.agente.cerebro.conversar("a", "ana", "mil coisas", rodadas=2))

    def test_ferramenta_proibida_vira_resposta_em_texto(self):
        def r(modelo, mensagens, ferramentas):
            if "não existe aqui" in mensagens[-1]["content"]:
                return "bom dia!"
            raise RuntimeError("400 attempted to call tool 'iniciarConversa' which was not in request.tools")
        self.montar(r)
        self.assertEqual(self.agente.cerebro.conversar("a", "ana", "(voz) bom dia", rodadas=2,
                                                       semFerramentas={"iniciarConversa"}), "bom dia!")

    def test_limite_por_minuto_espera_e_avisa(self):
        vezes = []

        def r(*a):
            vezes.append(1)
            if len(vezes) == 1:
                erro = RuntimeError("429")
                erro.status_code, erro.response = 429, NS(headers={"retry-after": "0.1"})
                raise erro
            return "oi"
        self.montar(r)
        avisos = []
        self.assertEqual(self.agente.cerebro.conversar("a", "ana", "oi", aoUsarFerramenta=lambda *x: avisos.append(x)), "oi")
        self.assertEqual(avisos, [("limite do modelo", "o serviço pediu para esperar 1 s")])

    def test_chave_recusada_explica_o_que_fazer(self):
        def recusar(*a):
            erro = RuntimeError("401")
            erro.status_code = 401
            raise erro
        self.montar(recusar)
        self.agente.conversarLocal("bom dia", "ana")
        self.falaDe("a chave da API foi recusada")

    def test_quem_esta_fora_nao_cria_tarefa(self):
        self.montar(lambda *a: "oi")
        f = self.agente.cerebro.funcoesDasSkills
        self.assertIn("só quem está neste PC", f["criarTarefa"]("a", "b"))
        self.assertIn("só quem está neste PC", f["mudarTarefa"](1, "cancelar"))
        self.assertEqual(self.c.pilha.lista(), [])


if __name__ == "__main__":
    unittest.main()
