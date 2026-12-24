"""Cuidado com o modelo do Ollama, com um Ollama de mentira. Rode:  python testes/test_modelo_local.py -v"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for var in ("API_KEY", "API_URL", "MODELO"):
    os.environ[var] = ""
from model import configuracao  # noqa: E402
import contexto_agente  # noqa: E402
from model.ia import modelo_local as m  # noqa: E402
from model.ia.cerebro import Cerebro  # noqa: E402
from model.ia.pesquisa import Groq, SemGroq, limpar  # noqa: E402
from model.pc.placa import Placa  # noqa: E402
from model.ia.repouso import Repouso  # noqa: E402


def ate(condicao, espera=5):
    fim = time.monotonic() + espera
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.02)
    return False


class TesteModeloLocal(unittest.TestCase):
    def ollama(self, *modelos, parametros=""):
        pedidos = []

        class Falso(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def _responder(self, dados):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(dados).encode())

            def do_GET(self):
                self._responder({"models": [{"name": n} for n in modelos]})

            def do_POST(self):
                pedidos.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self._responder({"status": "success", "parameters": parametros})
        s = ThreadingHTTPServer(("127.0.0.1", 0), Falso)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        return f"http://127.0.0.1:{s.server_address[1]}/v1", pedidos

    def test_cria_o_perfil_uma_vez_e_carrega(self):
        url, pedidos = self.ollama(m.BASE)
        m.preparar(url, m.PERFIL)
        self.assertEqual([p[0] for p in pedidos], ["/api/create", "/api/generate"])
        self.assertEqual(pedidos[0][1]["parameters"]["num_ctx"], 8192)
        url, pedidos = self.ollama(m.BASE, m.PERFIL + ":latest", parametros="num_ctx   8192\nnum_gpu 99\ntemperature 0.3\npresence_penalty 0")
        m.preparar(url, m.PERFIL)
        self.assertEqual([p[0] for p in pedidos], ["/api/show", "/api/generate"])
        self.assertEqual(pedidos[1][1], {"model": m.PERFIL, "keep_alive": m.FICAR})

    def test_atualiza_o_perfil_antigo(self):
        url, pedidos = self.ollama(m.BASE, m.PERFIL, parametros="num_ctx 8192\ntemperature 0.3\npresence_penalty 0")
        m.garantir(url, m.PERFIL)
        self.assertEqual([p[0] for p in pedidos], ["/api/show", "/api/create"])
        self.assertEqual(pedidos[1][1]["parameters"]["num_gpu"], 99)

    def test_diz_o_que_falta_baixar(self):
        url, _ = self.ollama("outro:latest")
        with self.assertRaisesRegex(ValueError, "ollama pull qwen3.5:9b"):
            m.preparar(url, m.PERFIL)

    def test_so_o_qwen_local_responde_sem_pensar(self):
        self.addCleanup(contexto_agente.visao.update, dict(contexto_agente.visao))
        for modo, modelo, esperado in (("local", m.PERFIL, "none"), ("nuvem", "qwen/qwen3.8-27b", None),
                                       ("nuvem", "openai/gpt-oss-20b", "low"), ("local", "llama3.2", None)):
            contexto_agente.visao["modo"] = modo
            self.assertEqual(contexto_agente.semPensar(modelo).get("reasoning_effort"), esperado, modelo)

    def test_localhost_vira_ipv4(self):
        for url, certo in (("http://localhost:11434/v1", "http://127.0.0.1:11434/v1"), ("http://LOCALHOST/v1", "http://127.0.0.1/v1"),
                           ("http://localhost.exemplo.com/v1", "http://localhost.exemplo.com/v1"), ("http://10.0.0.5:1/v1", "http://10.0.0.5:1/v1")):
            self.assertEqual(m.endereco(url), certo)

    def test_descarregar(self):
        url, pedidos = self.ollama(m.PERFIL)
        m.descarregar(url, m.PERFIL)
        self.assertEqual(pedidos, [("/api/generate", {"model": m.PERFIL, "keep_alive": 0})])

    def test_arquivo_antigo_passa_para_o_modelo_local_uma_vez(self):
        with tempfile.TemporaryDirectory() as tmp:
            arq = Path(tmp) / "c.json"
            arq.write_text('{"llm": {"modo": "nuvem"}}', encoding="utf-8")
            c = configuracao.carregar(arq)
            self.assertEqual(c["llm"]["modo"], "local")
            c["llm"]["modo"] = "nuvem"                 # a pessoa voltou atrás no painel
            configuracao.salvar(c, arq)
            self.assertEqual(configuracao.carregar(arq)["llm"]["modo"], "nuvem")


class TesteRepouso(unittest.TestCase):
    def setUp(self):
        self.feito = []
        self.r = Repouso(lambda *a: self.feito.append("carregou"), lambda *a: self.feito.append("soltou"))
        self.r.ESPERA = 0.4
        self.addCleanup(self.r.fechar)

    def test_dorme_sozinho_e_acorda_no_uso(self):
        self.r.configurar(("u", "m"))
        self.assertEqual((self.r.estado, self.feito), ("dormindo", []))      # ligar o agente não carrega nada
        with self.r.usando():
            self.assertEqual((self.r.estado, self.feito), ("acordado", ["carregou"]))
            time.sleep(0.7)
            self.assertEqual(self.r.estado, "acordado")                      # não dorme no meio do trabalho
        self.assertTrue(ate(lambda: self.r.estado == "dormindo"))
        self.assertEqual(self.feito, ["carregou", "soltou"])

    def test_conversa_aberta_segura_e_mudar_o_tempo_vale_na_hora(self):
        self.r.ESPERA = 30
        conversa = [True]
        self.r.segurar = lambda: conversa[0]
        self.r.configurar(("u", "m"))
        self.assertTrue(self.r.acordar())
        self.assertTrue(ate(lambda: self.r.estado == "acordado"))
        self.r._ate = 0
        time.sleep(0.3)
        self.assertEqual(self.r.estado, "acordado")
        self.r.acordar()
        conversa[0] = False
        self.r.esperar(0.1)
        self.assertTrue(ate(lambda: self.r.estado == "dormindo", 2))

    def test_o_prazo_do_ollama_e_renovado_depois_do_uso(self):
        self.r.ESPERA, self.r.RENOVAR = 1.5, 0.1
        self.r.configurar(("u", "m"))
        with self.r.usando():
            pass
        self.assertTrue(ate(lambda: self.feito == ["carregou", "carregou"], 1.4))
        self.assertTrue(ate(lambda: self.feito[2:] == ["soltou"], 4))       # renovar não conta como uso

    def test_o_que_muda_vai_no_fim_e_nao_fica_no_historico(self):
        pedidos = []

        def create(**kw):
            pedidos.append([dict(x) for x in kw["messages"]])
            return NS(choices=[NS(message=NS(content="oi", tool_calls=None))])
        c = Cerebro(cliente=NS(chat=NS(completions=NS(create=create))))
        c.conversar("c", "ana", "oi", agora="18:01")
        c.conversar("c", "ana", "tudo bem", agora="18:02")
        self.assertEqual(pedidos[0][0], pedidos[1][0])                       # as instruções não mudam com a hora
        self.assertIn("18:02", pedidos[1][-1]["content"])
        self.assertNotIn("18:0", str(pedidos[1][:-1]))
        self.assertNotIn("18:0", str(c.historicos["c"]))

    def test_pensa_so_quando_a_mensagem_pede_uma_skill(self):
        esforcos = []

        def create(**kw):
            esforcos.append((kw.get("reasoning_effort"), "tools" in kw))
            if len(esforcos) == 2:
                return NS(choices=[NS(message=NS(content=None, tool_calls=[NS(id="1", function=NS(name="obterHoraAtual", arguments="{}"))]))])
            return NS(choices=[NS(message=NS(content="ok", tool_calls=None))])
        c = Cerebro(cliente=NS(chat=NS(completions=NS(create=create))), modelo="qwen3.5-dizai")
        c.modo = "local"
        c.conversar("c", "ana", "tô cansado, trabalhei o dia todo", rodadas=3)
        c.conversar("c", "ana", "quanto é 387 vezes 46?", rodadas=3)
        self.assertEqual(esforcos, [("none", True), ("low", True), ("none", True)])     # depois da ferramenta, responde sem pensar
        self.assertFalse(c.pedeFerramenta("kkk boa"))
        self.assertTrue(all(map(c.pedeFerramenta, ("abre o spotify", "que dia cai o natal?", "me lembra de beber água", "vai chover?"))))

    def test_na_nuvem_nao_faz_nada(self):
        self.r.configurar(None)
        with self.r.usando():
            self.assertFalse(self.r.acordar())
        self.assertEqual((self.r.estado, self.feito), ("", []))

    def test_falha_ao_carregar_volta_a_dormir(self):
        avisos = []
        self.r._aquecer = lambda *a: 1 / 0
        self.r.log = lambda t, n="": avisos.append(t)
        self.r.configurar(("u", "m"))
        with self.r.usando():
            pass
        self.assertEqual(self.r.estado, "dormindo")
        self.assertIn("não carregou", avisos[0])

    def test_jogo_pausa_e_devolve(self):
        self.r.ESPERA, self.r.OLHAR = 30, 0
        jogo = [""]
        self.r.placa = NS(ocupadaPor=lambda: jogo[0])
        self.r.configurar(("u", "m"))
        with self.r.usando():
            jogo[0] = "cs2"
            time.sleep(0.3)
            self.assertEqual(self.r.estado, "acordado")                      # termina a resposta antes
        self.assertTrue(ate(lambda: self.r.estado == "pausado"))
        self.assertEqual((self.feito, self.r.programa), (["carregou", "soltou"], "cs2"))
        with self.r.usando():
            self.assertFalse(self.r.acordar())
        self.assertEqual(len(self.feito), 2)                                 # não carregou por cima do jogo
        jogo[0] = ""
        self.assertTrue(ate(lambda: self.r.estado == "dormindo"))

    def test_so_programa_pesado_conta_e_sem_piscar(self):
        uso = {}
        p = Placa(NS(ler=lambda: uso), {1: "cs2", 2: "llama-server", 3: "brave", 4: "leve", 5: "blender"}.get, ["Blender"])
        uso.update({2: (5600, 90), 3: (350, 80), 4: (600, 10), 5: (3000, 90)})
        self.assertEqual([p.ocupadaPor() for _ in range(3)], [""] * 3)
        uso[1] = (2500, 5)
        self.assertEqual([p.ocupadaPor() for _ in range(3)], ["", "cs2", "cs2"])
        del uso[1]
        self.assertEqual([p.ocupadaPor() for _ in range(4)], ["cs2"] * 3 + [""])
        uso[4] = (600, 70)                                                   # pouca memória, muito processamento
        self.assertEqual([p.ocupadaPor() for _ in range(2)], ["", "leve"])

    def test_com_jogo_a_conversa_vai_para_a_reserva(self):
        pedidos = []

        def create(model, messages, tools=None, **kw):
            pedidos.append((model, messages[0]["content"], {f["function"]["name"] for f in tools or []}))
            return NS(choices=[NS(message=NS(content="oi", tool_calls=None))])
        nuvem = NS(chat=NS(completions=NS(create=create)))
        c = Cerebro(cliente=NS())                                            # o local quebraria se fosse chamado
        c.repouso.estado, c.repouso.programa = "pausado", "cs2"
        self.assertIn("cs2 está usando a placa", c.conversar("c", "ana", "oi"))
        c.reserva = lambda: (nuvem, "gpt")
        self.assertEqual(c.conversar("c", "ana", "o que tem na tela?", rodadas=1), "oi")
        self.assertEqual((pedidos[0][0], "verTela" in pedidos[0][2]), ("gpt", False))
        self.assertIn("cs2 está usando a placa", pedidos[0][1])
        self.assertNotIn("c", c.historicos)                                  # a conversa local não foi junto


class TesteGroq(unittest.TestCase):
    def montar(self, responder, chave="k"):
        self.pedidos = []

        def create(**kw):
            self.pedidos.append(kw)
            r = responder(kw)
            if isinstance(r, Exception):
                raise r
            return NS(choices=[NS(message=NS(content=r))])
        cliente = NS(chat=NS(completions=NS(create=create)))
        return Groq({"llm": {"nuvem": {"url": "https://api.groq.com/openai/v1", "chave": chave, "modelo": "openai/gpt-oss-20b"}}},
                    lambda: cliente)

    @staticmethod
    def erro(codigo, espera="60"):
        e = RuntimeError(str(codigo))
        e.status_code, e.response = codigo, NS(headers={"retry-after": espera})
        return e

    def test_pesquisa_e_limpa_as_citacoes(self):
        g = self.montar(lambda kw: "É a **3.15**【1†L4-L7】.")
        self.assertEqual(g.perguntar("versão do Python?"), "É a 3.15.")
        self.assertEqual(self.pedidos[0]["tools"], [{"type": "browser_search"}])
        self.assertEqual(limpar(None), "")

    def test_no_limite_usa_o_outro_modelo(self):
        g = self.montar(lambda kw: self.erro(429) if kw["model"].endswith("-20b") else "ok")
        self.assertEqual(g.perguntar("x"), "ok")
        cliente, modelo = g.reserva()                                        # a conversa durante um jogo também troca
        r = cliente.chat.completions.create(model=modelo, messages=[])
        self.assertEqual((r.choices[0].message.content, self.pedidos[-1]["model"]), ("ok", "openai/gpt-oss-120b"))
        g = self.montar(lambda kw: self.erro(429))
        with self.assertRaisesRegex(SemGroq, "limite grátis"):
            g.perguntar("x")
        with self.assertRaisesRegex(SemGroq, "recusada"):
            self.montar(lambda kw: self.erro(401)).perguntar("x")
        with self.assertRaisesRegex(SemGroq, "falta a chave"):
            self.montar(lambda kw: "", chave="").perguntar("x")

    def skill(self, cerebro, pergunta, groq):
        contexto_agente.groq = groq
        self.addCleanup(setattr, contexto_agente, "groq", None)
        return cerebro.conversar("c", "ana", pergunta, rodadas=4)

    def test_skill_gratis_vem_antes_da_groq(self):
        def create(model, messages, tools=None, **kw):
            ultima = messages[-1]
            if ultima["role"] == "user":
                chamada = ("pesquisar", {"pergunta": "quanto é 2*3?"})
            elif "Antes, tente" in ultima["content"]:
                chamada = ("calcular", {"expressao": "2*3"})
            else:
                return NS(choices=[NS(message=NS(content="deu " + ultima["content"], tool_calls=None))])
            return NS(choices=[NS(message=NS(content=None, tool_calls=[
                NS(id="1", function=NS(name=chamada[0], arguments=json.dumps(chamada[1])))]))])
        c = Cerebro(cliente=NS(chat=NS(completions=NS(create=create))))
        g = self.montar(lambda kw: "da Groq")
        self.assertIn("6", self.skill(c, "quanto é 2*3?", g))
        self.assertEqual(self.pedidos, [])                           # não gastou
        self.assertEqual(self.skill(c, "quem foi Santos Dumont?", g), "da Groq")      # a resposta sai sem outra chamada


if __name__ == "__main__":
    unittest.main()
