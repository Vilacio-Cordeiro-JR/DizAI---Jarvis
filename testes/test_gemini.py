"""Gemini: cota por minuto e por dia (Pacífico), 429, volta para o modelo local, router enxuto e o encaixe no cérebro."""
import sys
import tempfile
import unittest
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills")]
from model.ia import gemini  # noqa: E402
from model.ia.cerebro import NAO_FEZ, Cerebro  # noqa: E402


class Erro429(Exception):
    status_code = 429

    def __init__(self, texto):
        super().__init__(texto)
        self.body = texto


def resposta(texto="ok", tokens=100, ferramenta=None):
    chamadas = [NS(id="c1", type="function", function=NS(name=ferramenta, arguments="{}"))] if ferramenta else None
    return NS(choices=[NS(message=NS(content=texto, tool_calls=chamadas, role="assistant"), finish_reason="stop")],
              usage=NS(total_tokens=tokens))


class ClienteFalso:
    def __init__(self, roteiro):
        self.roteiro, self.pedidos = list(roteiro), []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kw):
        self.pedidos.append(kw)
        r = self.roteiro.pop(0)
        if isinstance(r, Exception):
            raise r
        return r(kw) if callable(r) else r


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.arquivo = Path(tmp.name) / "cota.json"
        self.agora, self.dia = [1000.0], ["2026-12-17"]
        self.cota = gemini.Cota(self.arquivo, relogio=lambda: self.agora[0], hoje=lambda: self.dia[0])
        self.dormidos, self.logs = [], []

    def novo(self, roteiro, local=None, config=None):
        self.cliente = ClienteFalso(roteiro)
        g = gemini.Gemini(config or {"gemini": {"chave": "k"}}, log=lambda t, tipo="info": self.logs.append((tipo, t)),
                          criarCliente=lambda: self.cliente, cota=self.cota, dormir=self.dormidos.append)
        if local:
            g.local = lambda: (local, "qwen3.5-dizai", nullcontext)
        return g


class TesteCota(Base):
    def test_dia_do_pacifico(self):
        # 17/12 às 23h em Brasília (UTC-3) = 02h UTC do dia 18 = ainda 17/12 às 18h no Pacífico
        self.assertEqual(gemini.diaNoPacifico(datetime(2026, 12, 18, 2, tzinfo=timezone.utc)), "2026-12-17")
        self.assertEqual(gemini.diaNoPacifico(datetime(2026, 12, 18, 8, 30, tzinfo=timezone.utc)), "2026-12-18")

    def test_limites_por_minuto_dia_e_virada(self):
        m = "gemini-3.8-flash"            # 5 por minuto, 20 por dia
        for _ in range(5):
            self.assertEqual(self.cota.reservar(m, 10), 0)
            self.cota.registrar(m, 10)
            self.agora[0] += 1
        self.assertAlmostEqual(self.cota.reservar(m, 10), 55)
        self.agora[0] += 60
        self.assertEqual(self.cota.reservar(m, 10), 0)
        self.cota.registrar(m, 200_000)
        self.agora[0] += 1
        self.assertAlmostEqual(self.cota.reservar(m, 60_000), 59)                 # TPM: espera o grande sair do minuto
        for _ in range(14):
            self.cota.registrar(m, 10)
        self.assertTrue(self.cota.esgotado(m))
        self.assertFalse(self.cota.esgotado("gemini-3.5-flash-lite"))
        outra = gemini.Cota(self.arquivo, hoje=lambda: "2026-12-17")            # ficou no arquivo
        self.assertTrue(outra.esgotado(m))
        self.dia[0] = "2026-12-18"
        self.assertFalse(self.cota.esgotado(m))


class TestePedir(Base):
    def test_responde_e_conta(self):
        g = self.novo([resposta(tokens=321)])
        cliente, modelo = g.cliente("orquestrador")
        self.assertEqual(modelo, "gemini-3.8-flash")
        r = cliente.chat.completions.create(model=modelo, messages=[{"role": "user", "content": "oi"}], tools=[],
                                            reasoning_effort="none")
        self.assertEqual(r.choices[0].message.content, "ok")
        self.assertEqual(self.cliente.pedidos[0]["reasoning_effort"], "low")
        self.assertNotIn("tools", self.cliente.pedidos[0])
        self.assertEqual(self.cota.resumo()["gemini-3.8-flash"]["tokens"], 321)
        self.assertIn("Gemini (orquestrador, gemini-3.8-flash) respondeu", self.logs[-1][1])

    def test_429_por_minuto_vai_na_hora_para_a_groq(self):
        groq = ClienteFalso([resposta("da groq")])
        g = self.novo([Erro429('{"error": {"status": "RESOURCE_EXHAUSTED", "details": [{"retryDelay": "5s"}]}}')])
        g.groq = lambda: (groq, "openai/gpt-oss-20b")
        r = g.pedir("orquestrador", {"messages": [], "reasoning_effort": "low", "tools": [{"x": 1}]})
        self.assertEqual(r.choices[0].message.content, "da groq")
        self.assertEqual(self.dormidos, [])                       # não espera nem 5 s
        self.assertEqual(groq.pedidos[0]["tools"], [{"x": 1}])
        self.assertIn("mandou esperar 5 s). Respondeu a Groq", self.logs[-1][1])
        self.assertFalse(self.cota.esgotado("gemini-3.8-flash"))  # só este pedido foi para a reserva

    def test_minuto_cheio_nem_chama_o_google(self):
        groq = ClienteFalso([resposta("g")] * 6)
        g = self.novo([resposta()] * 5)
        g.groq = lambda: (groq, "openai/gpt-oss-20b")
        for _ in range(6):
            g.pedir("orquestrador", {"messages": []})
        self.assertEqual((len(self.cliente.pedidos), len(groq.pedidos)), (5, 1))

    def test_erro_qualquer_groq_falha_vai_para_o_local(self):
        falha = Exception("boom")
        falha.status_code = 503
        groq = ClienteFalso([Erro429("limite da groq")])
        local = ClienteFalso([resposta("do local")])
        g = self.novo([falha], local)
        g.groq = lambda: (groq, "openai/gpt-oss-20b")
        self.assertEqual(g.pedir("complexo", {"messages": []}).choices[0].message.content, "do local")
        self.assertIn("a Groq também falhou (429). Respondeu o modelo local", self.logs[-1][1])

    def test_429_do_dia_vai_para_o_local_e_marca_esgotado(self):
        local = ClienteFalso([resposta("do local"), resposta("do local de novo")])
        g = self.novo([Erro429("Quota exceeded for metric generate_content_free_tier_requests, GenerateRequestsPerDayPerProjectPerModel")], local)
        r = g.pedir("orquestrador", {"messages": [], "reasoning_effort": "low"})
        self.assertEqual(r.choices[0].message.content, "do local")
        self.assertEqual(local.pedidos[0]["model"], "qwen3.5-dizai")
        self.assertEqual(local.pedidos[0]["reasoning_effort"], "none")
        self.assertIn("Respondeu o modelo local", self.logs[-1][1])
        self.assertTrue(self.cota.esgotado("gemini-3.8-flash"))
        self.assertIn("cota de hoje", g.problema())
        g.pedir("orquestrador", {"messages": []})                   # nem tenta o Google de novo hoje
        self.assertEqual(len(self.cliente.pedidos), 1)

    def test_espera_longa_vai_para_o_local_e_sem_local_avisa(self):
        g = self.novo([Erro429('retryDelay": "45s"')])
        with self.assertRaises(gemini.SemCota):
            g.pedir("orquestrador", {"messages": []})

    def test_modelo_inexistente(self):
        e = Exception("not found")
        e.status_code = 404
        g = self.novo([e], ClienteFalso([resposta("local")]))
        self.assertEqual(g.pedir("complexo", {"messages": []}).choices[0].message.content, "local")
        self.assertIn("não existe", self.logs[-1][1])

    def test_sem_chave(self):
        g = gemini.Gemini({"gemini": {}}, cota=self.cota)
        import os
        if not os.getenv("GEMINI_API_KEY"):
            self.assertIsNone(g.cliente("orquestrador"))
            self.assertIn("falta a chave", g.problema())

    def test_modelo_pelo_painel_ou_padrao(self):
        g = gemini.Gemini({"gemini": {"chave": "k", "router": "gemini-x-lite"}}, cota=self.cota)
        self.assertEqual(g.modelo("router"), "gemini-x-lite")
        self.assertTrue(g.modelo("complexo").startswith("gemini"))

    def test_router_escolhe_so_do_catalogo(self):
        g = self.novo([resposta('```json\n{"skills": ["calendario", "inventada"]}\n```')])
        self.assertEqual(g.rotear("marca dentista amanhã", [("calendario", "agenda"), ("mouse", "mexe o mouse")]), {"calendario"})
        pedido = self.cliente.pedidos[0]
        self.assertEqual(pedido["model"], "gemini-3.5-flash-lite")
        self.assertIn("- calendario: agenda", pedido["messages"][0]["content"])
        self.assertNotIn("tools", pedido)


class TesteDisjuntor(Base):
    M = "gemini-3.8-flash"

    @staticmethod
    def erro(codigo=None, nome="Erro"):
        e = type(nome, (Exception,), {})("falhou")
        e.status_code = codigo
        return e

    def test_prazo_por_papel(self):
        g = self.novo([resposta("{}"), resposta(), resposta()])
        for papel in ("router", "orquestrador", "complexo"):
            g.pedir(papel, {"messages": []})
        self.assertEqual([p["timeout"] for p in self.cliente.pedidos], [3, 8, 90])

    def test_caiu_vai_direto_para_a_reserva_e_dobra_ate_o_teto(self):
        g = self.novo([self.erro(503), self.erro(nome="APITimeoutError"), self.erro(nome="APIConnectionError")] + [self.erro(500)] * 3
                      + [resposta(), self.erro(503)], ClienteFalso([resposta("local")] * 20))
        for espera in (60, 120, 240, 480, 600, 600):
            g.pedir("orquestrador", {"messages": []})
            self.assertAlmostEqual(g.castigo(self.M), espera)
            feitos = len(self.cliente.pedidos)
            self.assertEqual(g.pedir("orquestrador", {"messages": []}).choices[0].message.content, "local")
            self.assertEqual(len(self.cliente.pedidos), feitos)          # nem tentou o Google
            self.assertEqual(g.castigo("gemini-3.5-flash-lite"), 0)      # o castigo é de um modelo só
            self.agora[0] += espera
        g.pedir("orquestrador", {"messages": []})                        # voltou: zera
        g.pedir("orquestrador", {"messages": []})
        self.assertAlmostEqual(g.castigo(self.M), 60)

    def test_erro_do_pedido_ou_da_cota_nao_abre(self):
        g = self.novo([self.erro(400), self.erro(404), Erro429("x")], ClienteFalso([resposta("local")] * 3))
        for _ in range(3):
            g.pedir("orquestrador", {"messages": []})
            self.assertEqual(g.castigo(self.M), 0)
        self.assertEqual(len(self.cliente.pedidos), 3)


class TesteNoCerebro(Base):
    def rotear(self, pergunta, antes=lambda g: None):
        """As mensagens que o router recebeu nesta pergunta."""
        pedidas = []
        g = self.novo([resposta("Certo.")], ClienteFalso([resposta("Certo.")]))
        g.rotear = lambda texto, catalogo: pedidas.append(texto) or {"calendario"}
        antes(g)
        c = Cerebro()
        c.configurar("local", "http://127.0.0.1:9/v1", "", "qwen3.5-dizai")
        c.reserva = lambda: g.cliente("orquestrador")
        self.assertEqual(c.conversar("x", "ana", pergunta, naNuvem=True, rodadas=2), "Certo.")
        return pedidas

    def test_so_roteia_quando_faz_diferenca(self):
        livre = "me explica por que o céu fica azul"
        self.assertEqual(self.rotear(livre), [livre])
        self.assertEqual(self.rotear("(voz) oi, tudo bem contigo?"), [])              # até 4 palavras
        self.assertEqual(self.rotear("marca dentista amanhã às 3 da tarde"), [])       # as palavras já acharam a skill
        self.assertEqual(self.rotear(livre, lambda g: g._castigar("gemini-3.8-flash")), [])
        self.assertEqual(self.rotear(livre, lambda g: g.cota.esgotar("gemini-3.8-flash")), [])

    def test_conversa_leva_so_as_skills_do_router(self):
        def orquestrador(kw):
            nomes = {f["function"]["name"] for f in kw.get("tools") or []}
            self.ferramentas = nomes
            return resposta("Marcado.")
        g = self.novo([resposta('{"skills": ["calendario"]}'), orquestrador])
        c = Cerebro()
        c.configurar("local", "http://127.0.0.1:9/v1", "", "qwen3.5-dizai")
        c.reserva = lambda: g.cliente("orquestrador")
        r = c.conversar("x", "ana", "preciso que você avise o doutor sobre mim", naNuvem=True, rodadas=2)
        self.assertEqual(r, "Marcado.")
        self.assertIn("marcarEvento", self.ferramentas)
        self.assertNotIn("moverMouse", self.ferramentas)          # o resto fica de fora (só o nome, pelo abrirSkill)


class TesteRespostaQuebrada(unittest.TestCase):
    BUGADA = "Guardei i\n\nThis ... …\n\n …\n\n...\n\nOops…\n\n...\n\nOops\n\nSeems ...\n\n...\n\nWe …\n\nSorry\n\n.........…\n\nOkay\n\n…… Probably"

    def test_reconhece(self):
        from model.ia.cerebro import quebrada
        self.assertTrue(quebrada(self.BUGADA))
        self.assertTrue(quebrada(""))
        self.assertTrue(quebrada("linha\nlinha\nlinha\nlinha"))
        for boa in ("Guardei a piada: por que o cachorro não fala com o gato? Porque ele não mia.",
                    "São 10h... e o tempo está bom.", "Na semana que vem:\n- Dentista sexta às 15h\n- Reunião segunda às 10h",
                    "Ok!", "Oops, errei a conta: são 42."):
            self.assertFalse(quebrada(boa), boa)

    def test_refaz_uma_vez_e_senao_avisa(self):
        c = Cerebro()
        c.configurar("local", "http://127.0.0.1:9/v1", "", "qwen3.5-dizai")
        for refeita, sai in (("Essa piada é boa.", "Essa piada é boa."), ("Guardei a piada.", NAO_FEZ)):    # sem ferramenta, não guardou
            cliente = ClienteFalso([resposta(self.BUGADA), resposta(refeita)])
            self.assertEqual(c.conversar("x", "ana", "guarda essa piada", cliente=cliente, modelo="m"), sai)
        cliente = ClienteFalso([resposta(self.BUGADA), resposta("...\n...\n...")])
        r = c.conversar("y", "ana", "oi", cliente=cliente, modelo="m")
        self.assertIn("saiu embaralhada", r)
        self.assertNotIn("Oops", r)

    def test_chamada_feita_pela_groq_vai_ao_gemini_com_assinatura_neutra(self):
        chamada = {"id": "c1", "type": "function", "function": {"name": "x", "arguments": "{}"}}
        real = {**chamada, "extra_content": {"google": {"thought_signature": "abc"}}}
        mensagens = [{"role": "user", "content": "oi"}, {"role": "assistant", "content": None, "tool_calls": [chamada]},
                     {"role": "assistant", "content": None, "tool_calls": [real, chamada]}]
        cliente = ClienteFalso([resposta()])
        g = gemini.Gemini({"gemini": {"chave": "k"}}, criarCliente=lambda: cliente, cota=gemini.Cota(Path(tempfile.mkdtemp()) / "c.json"))
        g.pedir("orquestrador", {"messages": mensagens})
        enviadas = cliente.pedidos[0]["messages"]
        self.assertEqual(enviadas[1]["tool_calls"][0]["extra_content"],
                         {"google": {"thought_signature": "skip_thought_signature_validator"}})
        self.assertEqual(enviadas[2], mensagens[2])                  # as reais vão iguais
        self.assertNotIn("extra_content", chamada)                   # o histórico não muda

    def test_assinatura_do_gemini_volta_para_ele_e_nao_vai_para_a_groq(self):
        ext = {"google": {"thought_signature": "abc"}}
        chamada = NS(id="c1", type="function", function=NS(name="obterHoraAtual", arguments="{}"), model_extra={"extra_content": ext})
        primeira = NS(choices=[NS(message=NS(content=None, tool_calls=[chamada], role="assistant"), finish_reason="tool_calls")],
                      usage=NS(total_tokens=10))
        cliente = ClienteFalso([primeira, resposta("São 10h.")])
        c = Cerebro()
        c.configurar("local", "http://127.0.0.1:9/v1", "", "qwen3.5-dizai")
        self.assertEqual(c.conversar("z", "ana", "que horas são?", cliente=cliente, modelo="m", rodadas=2), "São 10h.")
        enviada = next(m for m in cliente.pedidos[1]["messages"] if m.get("tool_calls"))
        self.assertEqual(enviada["tool_calls"][0]["extra_content"], ext)
        groq = ClienteFalso([resposta("g")])
        g = gemini.Gemini({"gemini": {"chave": "k"}}, criarCliente=lambda: ClienteFalso([Erro429("x")]),
                          cota=gemini.Cota(Path(tempfile.mkdtemp()) / "c.json"))
        g.groq = lambda: (groq, "openai/gpt-oss-20b")
        g.pedir("orquestrador", {"messages": cliente.pedidos[1]["messages"]})
        self.assertNotIn("extra_content", next(m for m in groq.pedidos[0]["messages"] if m.get("tool_calls"))["tool_calls"][0])


if __name__ == "__main__":
    unittest.main()
