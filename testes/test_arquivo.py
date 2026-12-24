"""Nada do que está guardado some: arquivo travado, quebrado, cópia .bak e o que a pessoa mandou esquecer."""
import inspect
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills")]
import contexto_agente  # noqa: E402
from _comum import cidades, controle  # noqa: E402
from model.apps import agenda  # noqa: E402
from model import arquivo, configuracao, tarefas  # noqa: E402
from model.lembrancas import memoria, memoria_base, memoria_curta  # noqa: E402
from model.ia.skills import carregarSkills  # noqa: E402


def travado(*a, **k):
    raise PermissionError(13, "preso pelo OneDrive")


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        self.arq = self.pasta / "x.json"
        for alvo in (mock.patch.object(arquivo, "ESPERAS", (0, 0)),):
            alvo.start()
            self.addCleanup(alvo.stop)

    def preso(self):
        return mock.patch.object(Path, "read_text", travado)

    def texto(self, sufixo=".json", nome="x"):
        return (self.pasta / (nome + sufixo)).read_text(encoding="utf-8")


class TesteArquivo(Base):
    def test_grava_le_e_guarda_a_anterior(self):
        self.assertEqual(arquivo.ler(self.arq, {"vazio": 1}), {"vazio": 1})
        arquivo.gravar(self.arq, {"n": 1})
        arquivo.gravar(self.arq, {"n": "ção"})
        self.assertEqual((arquivo.ler(self.arq, {}), json.loads(self.texto(".bak"))), ({"n": "ção"}, {"n": 1}))
        self.assertEqual(sorted(p.name for p in self.pasta.iterdir()), ["x.bak", "x.json"])       # nenhum .tmp sobra

    def test_trava_passageira_tenta_de_novo(self):
        arquivo.gravar(self.arq, {"n": 1})
        ler, vezes = Path.read_text, []

        def umaVez(p, *a, **k):
            vezes.append(p)
            return travado() if len(vezes) == 1 else ler(p, *a, **k)
        with mock.patch.object(Path, "read_text", umaVez):
            self.assertEqual(arquivo.ler(self.arq, {}), {"n": 1})
        trocar, vezes2 = Path.replace, []

        def trocaUmaVez(p, d):
            vezes2.append(p)
            return travado() if len(vezes2) == 1 else trocar(p, d)
        with mock.patch.object(Path, "replace", trocaUmaVez):
            arquivo.gravar(self.arq, {"n": 2})
        self.assertEqual(arquivo.ler(self.arq, {}), {"n": 2})

    def test_travado_de_vez_da_erro_e_nao_e_vazio(self):
        arquivo.gravar(self.arq, {"n": 1})
        with self.preso(), self.assertRaises(OSError):
            arquivo.ler(self.arq, {})
        with mock.patch.object(Path, "replace", travado), self.assertRaises(OSError):
            arquivo.gravar(self.arq, {"n": 2})
        self.assertEqual((arquivo.ler(self.arq, {}), list(self.pasta.glob("*.tmp"))), ({"n": 1}, []))

    def test_quebrado_vai_para_o_lado_e_volta_da_copia(self):
        arquivo.gravar(self.arq, {"n": 1})
        arquivo.gravar(self.arq, {"n": 2})
        for lixo, lado in (('{"n": 2', ".quebrado"), ("[1]", ".quebrado2"), ("", ".quebrado3")):
            self.arq.write_text(lixo, encoding="utf-8")
            self.assertEqual(arquivo.ler(self.arq, {}), {"n": 1})
            self.assertEqual((self.texto(lado), json.loads(self.texto())), (lixo, {"n": 1}))
        self.arq.write_bytes(b"\xff\xfe\x00")
        (self.pasta / "x.bak").write_text("{", encoding="utf-8")
        self.assertEqual(arquivo.ler(self.arq, {"vazio": 1}), {"vazio": 1})
        self.assertEqual((self.arq.exists(), (self.pasta / "x.quebrado4").exists()), (False, True))

    def test_esquecer_limpa_a_copia(self):
        arquivo.gravar(self.arq, {"n": "segredo"})
        arquivo.gravar(self.arq, {"n": ""}, esquecer=True)
        self.assertNotIn("segredo", self.texto(".bak"))

    def test_varias_threads(self):
        def mexer(n):
            for _ in range(10):
                arquivo.gravar(self.arq, {"n": n})
                arquivo.ler(self.arq, {})["n"]
        fios = [threading.Thread(target=mexer, args=(n,)) for n in range(4)]
        [f.start() for f in fios]
        [f.join() for f in fios]
        self.assertEqual(sorted(p.name for p in self.pasta.iterdir()), ["x.bak", "x.json"])


class TesteQuemUsa(Base):
    def memoria(self):
        def embutir(textos, pergunta=False):
            return [memoria._normal([hash(t + str(k)) % 97 - 48 for k in range(16)]) for t in textos]
        return memoria.Memoria(self.arq, embutir)

    def test_memoria_travada_ao_abrir(self):
        self.memoria().adicionar("Bianca mora em Curitiba")
        with self.preso():
            m = self.memoria()
            self.assertIn("Não consegui abrir", m.grafo()["erro"])
            with self.assertRaises(OSError):
                m.adicionar("Bianca gosta de pizza")
        m.adicionar("Bianca gosta de pizza")                # o arquivo soltou: junta, em vez de começar do zero
        self.assertEqual((len(self.memoria().itens()), m.erro), (2, ""))

    def test_memoria_que_nao_grava_volta_ao_disco(self):
        m = self.memoria()
        m.adicionar("Bianca mora em Curitiba")
        with mock.patch.object(Path, "replace", travado), self.assertRaises(OSError):
            m.apagar(1)
        self.assertEqual(len(m.itens()), 1)

    def test_esquecido_nao_volta_pela_copia(self):
        m = self.memoria()
        m.adicionar("Bianca mora em Curitiba")
        m.adicionar("Bianca tem diabetes")
        m.apagar(2)
        self.assertNotIn("diabetes", self.texto(".bak"))
        self.arq.write_text("{", encoding="utf-8")
        self.assertEqual([i["texto"] for i in self.memoria().itens()], ["Bianca mora em Curitiba"])
        m = self.memoria()
        m.editar(1, "Bianca mora em Londrina")
        self.assertNotIn("Curitiba", self.texto(".bak"))

    def test_memoria_base(self):
        memoria_base.MemoriaBase(self.arq).escrever("foco", "lançar o app")
        with self.preso():
            b = memoria_base.MemoriaBase(self.arq)
            self.assertIn("# Memória base", b.texto())       # travado, conversa com a semente
            with self.assertRaises(OSError):
                b.escrever("jeito", "seco")
        b.escrever("jeito", "seco")
        self.assertEqual(memoria_base.MemoriaBase(self.arq).ler("foco"), "lançar o app")
        b.escrever("foco", "")
        self.assertNotIn("lançar", self.texto(".bak"))

    def test_agenda_e_anotacoes(self):
        self.addCleanup(contexto_agente.local.reset, contexto_agente.local.set(True))
        notas = next(s for s in carregarSkills(RAIZ / "skills") if s.nome == "anotacoes").funcoes
        with mock.patch.object(agenda, "ARQUIVO", self.arq), \
                mock.patch.dict(inspect.unwrap(notas["salvarNota"]).__globals__, ARQUIVO=self.pasta / "n.json"):
            agenda.criar("Dentista", date(2026, 12, 24))
            notas["salvarNota"]("um")
            with self.preso():
                with self.assertRaises(OSError):
                    agenda.criar("Ceia", date(2026, 12, 24))
                with self.assertRaises(OSError):
                    notas["salvarNota"]("dois")
            agenda.criar("Ceia", date(2026, 12, 24))
            notas["salvarNota"]("dois")
            self.assertEqual(len(agenda.entre(date(2026, 12, 24), date(2026, 12, 24))), 2)
            self.assertIn("um", notas["listarAnotacoes"]())
            notas["apagarAnotacao"](1)
            agenda.apagar(1)
            self.assertNotIn("Dentista", self.texto(".bak"))
            self.assertNotIn('"um"', self.texto(".bak", "n"))
            self.arq.write_text('{"proximoId": 3, "eventos": [{"id": 2, "ti', encoding="utf-8")
            agenda.criar("Nova", date(2026, 12, 25))
            self.assertEqual([e["titulo"] for e in agenda._ler()["eventos"]], ["Ceia", "Nova"])

    def test_memoria_curta_travada_junta_o_que_foi_dito(self):
        chat, cerebro = "local", SimpleNamespace(historicos={}, _historico=lambda c: [])
        nova = lambda: memoria_curta.MemoriaCurta(self.arq, cerebro, (chat,), None, None, relogio=lambda: 1000.0)  # noqa: E731
        c = nova()
        c.anotar(chat, "pessoa", "antes")
        c.gravar()
        with self.preso():
            c = nova()
            c.anotar(chat, "pessoa", "durante")
            c.gravar()
        self.assertNotIn("durante", self.texto())            # não foi por cima
        c.gravar()
        self.assertEqual([f["texto"] for f in nova()._conversas[chat]["falas"]], ["antes", "durante"])
        self.assertIn("antes", c.texto(chat))

    def test_tarefas_travadas_e_malformadas(self):
        def pilha():
            p = tarefas.Pilha(lambda t: [], lambda *a: "", arquivo=self.arq)
            self.addCleanup(p.fechar)
            return p
        self.arq.write_text(json.dumps([{"id": 1, "titulo": "Antiga", "estado": "pronta"}, {"titulo": "Sem número"}, "lixo"]), encoding="utf-8")
        with self.preso():
            p = pilha()
            self.assertEqual((p.criar("Nova", "x")["id"], len(json.loads(self.arq.read_bytes()))), (1, 3))
        p.criar("Outra", "y")
        por = {t["titulo"]: t for t in p.lista()}
        self.assertEqual((set(por), por["Nova"]["id"]), ({"Antiga", "Sem número", "Nova", "Outra"}, 1))
        self.assertEqual((len({t["id"] for t in por.values()}), por["Sem número"]["estado"]), (4, "pausada"))

    def test_permissoes(self):
        with mock.patch.object(controle, "ARQUIVO_CONFIG", self.arq):
            controle.salvarConfig({"ativo": True, "usuariosPermitidos": ["Ana"]})
            with self.preso():
                self.assertFalse(controle.config()["ativo"])       # sem conseguir ler, nada é permitido
                with self.assertRaises(OSError):
                    controle.salvarConfig({"visaoAtiva": True})
            self.assertEqual(controle.config()["usuariosPermitidos"], ["Ana"])
            controle.salvarConfig({"ativo": False})
            self.arq.write_text("{", encoding="utf-8")
            self.assertFalse(controle.config()["ativo"])           # a cópia não traz de volta o que foi desligado

    def test_configuracao(self):
        c = configuracao.carregar(self.arq)
        c["gemini"]["chave"] = "AIza-falsa"
        configuracao.salvar(c, self.arq)
        with self.preso():
            c = configuracao.carregar(self.arq)
        self.addCleanup(configuracao.naoLidos.clear)
        with self.assertRaises(OSError):
            configuracao.salvar(c, self.arq)
        c = configuracao.carregar(self.arq)
        self.assertEqual(c["gemini"]["chave"], "AIza-falsa")
        configuracao.salvar(c, self.arq)
        self.arq.write_text(self.texto()[:40], encoding="utf-8")
        self.assertEqual(configuracao.carregar(self.arq)["gemini"]["chave"], "AIza-falsa")

    def test_nome_de_fabrica_so_vale_para_quem_chega_agora(self):
        with mock.patch.dict(configuracao.PADRAO["servidor"], nome="Jarvis"), mock.patch.dict(os.environ, AGENTE_NOME=""):
            self.assertEqual(configuracao.carregar(self.arq)["servidor"]["nome"], "Jarvis")          # sem nada salvo
            for salvo, nome in (({"servidor": {"nome": "agente"}}, "agente"), ({"servidor": {"nome": "Sexta"}}, "Sexta"), ({"voz": {"ligada": True}}, "agente"),
                                ({"servidor": None}, "agente"), ({"servidor": {"porta": 9100}}, "agente")):
                self.arq.write_text(json.dumps(salvo), encoding="utf-8")
                self.assertEqual(configuracao.carregar(self.arq)["servidor"]["nome"], nome, salvo)

    def test_cidade(self):
        with mock.patch.object(cidades, "ARQUIVO_LOCALIDADE", self.arq):
            cidades.salvarCidade(cidades.buscar("Curitiba"))
            self.assertEqual(cidades.cidadeConfigurada()["nome"], "Curitiba")

    def test_copias_da_configuracao_ficam_fora_do_git(self):
        self.assertIn("config_agente.*", (RAIZ / ".gitignore").read_text(encoding="utf-8").split())


if __name__ == "__main__":
    unittest.main()
