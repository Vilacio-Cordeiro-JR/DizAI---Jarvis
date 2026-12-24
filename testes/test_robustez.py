"""Testes do que não pode acontecer: fila que morre, resposta trocada, histórico que cresce sem fim, dado que vaza ou se perde.
Tudo falso: não usa a internet, a placa de vídeo, a voz nem a conta do Claude.   Rode na pasta do projeto:  python testes/test_robustez.py -v"""
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENTE))
for var in ("API_KEY", "API_URL", "MODELO"):
    os.environ[var] = ""

import contexto_agente  # noqa: E402
from controller import instantaneo  # noqa: E402
from controller.conexao import ConexaoServidor  # noqa: E402
from controller.nucleo import CHAT_LOCAL, Agente  # noqa: E402
from controller.usuario_servidor import UsuarioServidor  # noqa: E402
from model import arquivo  # noqa: E402
from model.ia import skills  # noqa: E402
from model.ia.cerebro import Cerebro  # noqa: E402
from model.ia.claude_local import ClaudeLocal  # noqa: E402
from model.ia.equipe import Equipe  # noqa: E402
from model.lembrancas.memoria import Memoria  # noqa: E402
from model.lembrancas.memoria_curta import MemoriaCurta  # noqa: E402
from model.ia.repouso import Repouso  # noqa: E402
from model.tarefas import Cancelada, Pilha, chatDa  # noqa: E402


def ate(condicao, espera=5):
    fim = time.monotonic() + espera
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.01)
    return False


def diz(texto=None, *chamadas):
    return NS(choices=[NS(message=NS(content=texto, tool_calls=[
        NS(id=f"c{n}", function=NS(name=nome, arguments=json.dumps(dados))) for n, (nome, dados) in enumerate(chamadas)] or None))])


class Modelo:
    """Devolve as respostas em ordem: resposta, erro ou função()."""
    def __init__(self, *respostas):
        self.respostas, self.pedidos = list(respostas), []
        self.chat = NS(completions=NS(create=self._criar))

    def _criar(self, **k):
        self.pedidos.append(k)
        r = self.respostas.pop(0) if self.respostas else diz("certo")
        r = r() if callable(r) else r
        if isinstance(r, Exception):
            raise r
        return r


class ComPasta(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)


class TestePilha(unittest.TestCase):
    def nova(self, destinos, executar, **k):
        p = Pilha(destinos, executar, **k)
        self.addCleanup(p.fechar)
        return p

    def test_um_erro_ao_escolher_o_destino_nao_mata_a_fila(self):
        def destinos(t):
            if t["titulo"] == "ruim":
                raise TypeError("limite que não é número")
            return ["a"]
        p = self.nova(destinos, lambda *a: "ok")
        p.criar("ruim", "x")
        p.criar("boa", "x")
        self.assertTrue(ate(lambda: p.ver(2)["estado"] == "pronta"))
        self.assertEqual(p.ver(1)["estado"], "falhou")
        self.assertIn("limite que não é número", p.ver(1)["resultado"])

    def test_um_erro_de_quem_mostra_nao_mata_a_fila(self):
        p = self.nova(lambda t: ["a"], lambda *a: "ok", aoMudar=lambda: 1 / 0)
        p.criar("uma", "x")
        self.assertTrue(ate(lambda: p.ver(1)["estado"] == "pronta"))

    def test_parou_sem_ninguem_mandar_nao_fica_trabalhando(self):
        def executar(*a):
            raise Cancelada()
        p = self.nova(lambda t: ["a"], executar)
        p.criar("uma", "x")
        self.assertTrue(ate(lambda: p.ver(1)["estado"] == "falhou"))

    def test_cada_execucao_tem_o_seu_historico(self):
        self.assertEqual([chatDa({"id": 7, "vez": v}) for v in (1, 2)] + [chatDa({"id": 7})], ["tarefa-7", "tarefa-7.2", "tarefa-7"])
        chats = []
        Equipe(NS(ferramentas=lambda: []), lambda chat, *a, **k: chats.append(chat) or "ok").executar(
            {"id": 7, "vez": 2, "titulo": "t", "descricao": "d", "autor": ""}, lambda: False, lambda t: None)
        self.assertTrue(chats and all(c.startswith("tarefa-7.2-") for c in chats), chats)


class TesteCerebro(unittest.TestCase):
    def test_a_ultima_tentativa_nunca_devolve_nada(self):
        class Erro(Exception):
            def __init__(self, codigo):
                super().__init__("erro")
                self.status_code = codigo
        with mock.patch("model.ia.cerebro.time.sleep"):
            for fim, esperado in ((diz(""), "Sem resposta."), (Erro(500), Erro)):
                c = Cerebro(cliente=Modelo(Erro(503), Erro(503), fim), modelo="qwen3.5-dizai")
                c.modo = "local"
                with mock.patch.object(c, "_consertar", lambda *a: "Sem resposta."):
                    if esperado is Erro:
                        self.assertRaises(Erro, c.conversar, "a", "ana", "oi", rodadas=2)
                    else:
                        self.assertEqual(c.conversar("a", "ana", "oi", rodadas=2), esperado)

    def test_avisos_sozinhos_nao_crescem_sem_fim(self):
        c = Cerebro(cliente=Modelo())
        for n in range(200):
            c.lembrar("local", f"aviso {n}")
        h = c.historicos["local"]
        self.assertLessEqual(len(h), c.LIMITE_HISTORICO)
        self.assertEqual((h[0]["role"], h[-1]["content"]), ("system", "aviso 199"))

    def test_conversa_nova_enquanto_o_modelo_acorda(self):
        # a pessoa clica em "Conversa nova" com o modelo carregando, e o pedido depois dá erro no meio
        c = Cerebro(cliente=Modelo(diz(None, ("obterHoraAtual", {})), OSError("caiu")))
        with self.assertRaises(OSError):
            c.conversar("a", "ana", "que horas são?", rodadas=2, lembrancas=lambda nuvem: c.esquecer("a") or "")
        h = c.historicos["a"]
        self.assertFalse(any(m.get("tool_calls") for m in h), h)           # uma chamada sem fim faria a API recusar tudo depois
        self.assertIn("deu erro no meio", h[-1]["content"])


class TesteNucleo(ComPasta):
    def agente(self, *respostas):
        self.modelo = Modelo(*respostas)
        a = Agente(cerebro=Cerebro(cliente=self.modelo))
        a.nome = "Jarvis"
        self.eventos = []
        a.ouvintes.append(self.eventos.append)
        return a

    def falas(self):
        return [e[4] for e in self.eventos if e[0] == "fala" and e[1] == "agente"]

    def test_a_senha_gerada_nao_vai_para_o_registro_nem_para_a_voz_da_internet(self):
        a = self.agente(diz(None, ("gerarSenha", {})))
        privadas = []
        a.ouvintes.append(lambda e: e[0] == "fala" and e[1] == "agente" and privadas.append(a.falaPrivada))
        a.conversarLocal("gera uma senha forte", "ana")
        self.assertTrue(ate(self.falas))
        senha = self.falas()[0].removeprefix("Senha: ")
        self.assertEqual(len(senha), 16)
        self.assertNotIn(senha, str([e for e in self.eventos if e[0] != "fala"]))
        self.assertEqual(privadas, [True])

    def test_um_recado_com_erro_nao_cala_o_agente(self):
        a = self.agente(diz("oi!"))
        with mock.patch.object(a.cerebro, "lembrar", side_effect=ValueError("fimMinutos")):
            a.recado("Terminei.")
            self.assertTrue(ate(lambda: self.falas() == ["Terminei."]))
        a.conversarLocal("tudo bem com você hoje?", "ana")
        self.assertTrue(ate(lambda: self.falas() == ["Terminei.", "oi!"]))

    def test_erro_fora_do_modelo_tambem_tem_resposta(self):
        a = self.agente()
        with mock.patch.object(a, "_retomar", side_effect=KeyError("x")):
            a.conversarLocal("oi", "ana")
            self.assertTrue(ate(self.falas))
        self.assertIn("problema", self.falas()[0])

    def test_o_pedido_do_whatsapp_nao_fica_no_disco_nem_interrompido(self):
        a = self.agente(diz(None, ("verMensagensWhatsapp", {})), lambda: a.trocar(a._turno, "correcao") or diz("Prontinho."))
        c = a.cerebro
        c.curta = MemoriaCurta(self.pasta / "curta.json", c, (CHAT_LOCAL,), None, lambda t: "")
        c.funcoesDasSkills["verMensagensWhatsapp"] = lambda: "Nada novo."
        a.conversarLocal("o que a Bia me mandou no zap?", "ana")
        self.assertTrue(ate(lambda: (self.pasta / "curta.json").exists() and not a.ocupado()))
        time.sleep(0.1)
        self.assertNotIn("Bia", (self.pasta / "curta.json").read_text(encoding="utf-8"))

    def test_mensagem_torta_do_servidor_nao_derruba_a_leitura(self):
        s = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(s.close)
        a = self.agente()
        a.conectar("127.0.0.1", s.getsockname()[1], "jarvis")
        con, _ = s.accept()
        self.addCleanup(con.close)
        bom = json.dumps({"action": "ACK_CONNECT", "data": {"user": {"name": "jarvis"}, "chats": []}}).encode()
        con.sendall(b'[1]\n{"action": "CHAT_UPDATED", "data": {"members": ["jarvis"]}}\n\xff\xfe\n' + bom + b"\n")
        self.assertTrue(ate(lambda: ("status", "conectado", "jarvis") in self.eventos))
        self.assertTrue(any(e[0] == "log" and "Não entendi" in e[2] for e in self.eventos))
        con.close()
        self.assertTrue(ate(lambda: not a.conectado()))

    def test_o_pedido_que_saiu_da_fila_ja_conta_como_ocupado(self):
        a, vistos = self.agente(diz("oi!")), []
        pensar = a._pensar
        a._pensar = lambda chat, sim: (vistos.append((sim, a.ocupado(), a.trabalhoLocal.empty())), pensar(chat, sim))
        a.conversarLocal("tudo bem com você hoje?", "ana")
        self.assertTrue(ate(lambda: len(vistos) == 2 and not a.ocupado()))
        self.assertEqual(vistos, [(True, True, True), (False, True, True)])
        a.recado("Terminei.")
        trocado = a.novoTurno()
        a.trocar(trocado, "correcao")
        a.trabalhoLocal.put(("ana", "x", "local", trocado))
        self.assertTrue(ate(lambda: trocado["acabou"] and not a.ocupado()))          # nenhum caminho o deixa ocupado para sempre

    def test_json_fundo_demais_nao_derruba_a_leitura(self):
        recebidos, quedas = [], []
        c = ConexaoServidor(recebidos.append, quedas.append)
        c.conectado, c.arquivo = True, iter(["[" * 200000 + "\n", '{"action": "PONG"}\n'])
        with mock.patch.object(c, "_fechar"):
            c._ler()
        self.assertEqual((recebidos, quedas), ([{"action": "PONG"}], ["conexão encerrada pelo servidor"]))

    def test_mensagem_torta_nao_derruba_a_ligacao_da_pessoa(self):
        avisos = []
        u = UsuarioServidor(lambda acao, dados: avisos.append(acao))
        u.nome, u.querConectado = "Ana", True
        for torto in ({"action": "CHAT_UPDATED", "data": {"members": ["ana"]}}, {"action": "MESSAGE_RECEIVED", "data": "oi"}):
            u._aoReceber(torto, u._geracao)
        self.assertEqual(avisos, ["SERVIDOR_ERRO"] * 2)


class TesteClaude(ComPasta):
    def test_uma_pergunta_nao_derruba_a_outra(self):
        """A tarefa pausada só percebe depois: enquanto isso a seguinte não pode começar, senão a antiga fecharia o Claude dela."""
        c = ClaudeLocal(lambda *a: None, self.pasta, self.pasta / "ponte.json", comando=[sys.executable, str(AGENTE / "testes" / "claude_falso.py")])
        self.addCleanup(c.parar)
        parar, saiu, respostas = threading.Event(), [], []

        def antiga():
            try:
                c.perguntar("demore", parar.is_set)
            except Cancelada:
                saiu.append(True)
        threading.Thread(target=antiga, daemon=True).start()
        self.assertTrue(ate(lambda: c.ocupado))
        parar.set()
        threading.Thread(target=lambda: respostas.append(c.perguntar("oi")), daemon=True).start()
        self.assertTrue(ate(lambda: respostas, 15))
        self.assertEqual(saiu, [True])

    def test_o_erro_da_consulta_some_quando_ela_volta(self):
        c = ClaudeLocal(lambda *a: None, self.pasta, self.pasta / "ponte.json", comando=["x"])
        with mock.patch.object(c, "_rodar", side_effect=OSError("sem rede")):
            c._consultar()
        self.assertIn("sem rede", c.erro)
        with mock.patch.object(c, "_rodar", return_value='{"loggedIn": false}'):
            c._consultar()
        self.assertEqual(c.erro, "")


class TesteRepouso(unittest.TestCase):
    def test_trocar_de_modelo_enquanto_carrega_nao_deixa_o_velho_na_placa(self):
        naPlaca, segue = set(), threading.Event()

        def aquecer(url, modelo):
            segue.wait(5)
            naPlaca.add(modelo)
        r = Repouso(aquecer, lambda url, modelo: naPlaca.discard(modelo))
        self.addCleanup(r.fechar)
        r.configurar(("u", "m"))
        r.acordar()
        r.configurar(None)                 # a pessoa escolheu a nuvem
        time.sleep(0.1)
        segue.set()
        self.assertTrue(r._pronto.wait(5))
        self.assertTrue(ate(lambda: not naPlaca), naPlaca)

    def test_o_ollama_pendurado_ao_renovar_nao_segura_quem_chama(self):
        chamadas, solta = [], threading.Event()
        self.addCleanup(solta.set)
        r = Repouso(lambda *a: chamadas.append(1) or len(chamadas) > 1 and solta.wait(10), lambda *a: None)
        r.RENOVAR = 0
        r.configurar(("u", "m"))
        with r.usando():
            pass
        threading.Thread(target=r._manter, daemon=True).start()
        self.assertTrue(ate(lambda: len(chamadas) == 2))
        chamou = threading.Event()
        threading.Thread(target=lambda: (r.acordar(), chamou.set()), daemon=True).start()
        self.assertTrue(chamou.wait(1))


class TesteDisco(ComPasta):
    def test_arquivo_salvo_com_bom_nao_e_quebrado(self):
        arq = self.pasta / "config.json"
        arquivo.gravar(arq, {"a": 1})
        arq.write_text('{"a": 2}', encoding="utf-8-sig")             # como o PowerShell grava
        self.assertEqual(arquivo.ler(arq, {}), {"a": 2})
        self.assertFalse(arq.with_suffix(".quebrado").exists())

    def test_importar_uma_skill_com_a_pasta_travada_nao_perde_a_antiga(self):
        destino = self.pasta / "skills"
        (destino / "oi").mkdir(parents=True)
        (destino / "oi" / "SKILL.md").write_text("antiga", encoding="utf-8")
        nova = self.pasta / "oi.md"
        nova.write_text("nova", encoding="utf-8")
        original = Path.replace

        def trocar(de, para):
            if de.name.startswith(".nova"):
                raise PermissionError("o OneDrive está usando")
            return original(de, para)
        with mock.patch.object(Path, "replace", trocar), mock.patch.object(arquivo, "ESPERAS", ()):
            self.assertRaises(PermissionError, skills.importarSkill, nova, destino)
        self.assertEqual((destino / "oi" / "SKILL.md").read_text(encoding="utf-8"), "antiga")
        skills.importarSkill(nova, destino)
        self.assertEqual((destino / "oi" / "SKILL.md").read_text(encoding="utf-8"), "nova")
        self.assertEqual([p.name for p in destino.iterdir()], ["oi"])

    def test_um_script_que_sai_nao_fecha_o_agente(self):
        (self.pasta / "sai").mkdir()
        (self.pasta / "sai" / "skill.py").write_text("import sys\nsys.exit(1)\n", encoding="utf-8")
        skill, = skills.carregarSkills(self.pasta)
        self.assertIn("SystemExit", skill.erro)

    def test_a_memoria_com_problema_nao_impede_a_conversa(self):
        vetores = [[1.0, 0.0]]
        m = Memoria(self.pasta / "memoria.json", lambda textos, pergunta=False: vetores * len(textos))
        m.adicionar("Ana gosta de café")
        vetores[0] = [1.0, 0.0, 0.0]                                 # o modelo passou a dar vetores de outro tamanho
        self.assertEqual(m.contexto("café?"), "")
        self.assertIn("na memória", m.erro)


class TesteVolume(unittest.TestCase):
    def test_aumentar_em_dez_nao_e_ir_para_dez(self):
        with mock.patch.object(contexto_agente, "relogio", None):
            for frase, esperado in (
                    ("aumenta o volume em 10", ("pressionarTecla", {"tecla": "volumeup", "vezes": 5})),
                    ("abaixa o som em vinte por cento", ("pressionarTecla", {"tecla": "volumedown", "vezes": 10})),
                    ("aumenta o volume para 50", ("definirVolume", {"nivel": 50})), ("volume em 30", ("definirVolume", {"nivel": 30})),
                    ("coloca o volume em 30", ("definirVolume", {"nivel": 30}))):
                self.assertEqual(instantaneo.interpretar(frase), esperado, frase)


if __name__ == "__main__":
    unittest.main()
