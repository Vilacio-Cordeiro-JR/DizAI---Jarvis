"""Testes da skill codar: a pasta, os guias, a tarefa e a permissão. Sem internet e sem conta do Claude.
Rode na pasta do projeto:  python testes/test_codar.py -v"""
import importlib.util
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace as NS
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENTE))

import contexto_agente  # noqa: E402
from model.ia import claude_local, skills  # noqa: E402
from model.ia.claude_local import SEMPRE_PERGUNTAR, ClaudeLocal  # noqa: E402
from model.tarefas import Pilha  # noqa: E402

sys.path.insert(0, str(AGENTE / "skills"))
from _comum import controle  # noqa: E402

FALSO = [sys.executable, str(AGENTE / "testes" / "claude_falso.py")]
CARREGADA = next(s for s in skills.carregarSkills(AGENTE / "skills") if s.nome == "codar")
_spec = importlib.util.spec_from_file_location("codar_teste", AGENTE / "skills" / "codar" / "skill.py")
codar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(codar)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        # no Windows, a pasta temporária fica dentro de AppData, que a skill recusa
        sistema = mock.patch.dict(os.environ, {"LOCALAPPDATA": "", "APPDATA": ""})
        sistema.start()
        self.addCleanup(sistema.stop)
        self.base = self.tmp / "projetos"
        self.loja = self.projeto("Loja", {"app.py": "x", "tela.qml": "x"})

    def projeto(self, nome, arquivos):
        for arquivo, texto in arquivos.items():
            p = self.base / nome / arquivo
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(texto, encoding="utf-8")
        return self.base / nome


class TesteGuias(Base):
    def test_a_skill_carrega_e_todo_guia_do_indice_existe(self):
        self.assertIsNone(CARREGADA.erro)
        self.assertEqual(list(CARREGADA.funcoes), ["codar"])
        indice = codar._indice()
        listas = [*indice["tipos"].values(), indice["base"]]
        listas += [a.get(k, []) for a in indice["assuntos"].values() for k in ("padroes", "revisao", "testes")]
        usados = {g for lista in listas for g in lista}
        no_disco = {p.relative_to(codar.GUIAS).as_posix() for sub in ("ecc", "nossos") for p in (codar.GUIAS / sub).glob("*.md")}
        self.assertEqual(usados, no_disco)
        self.assertTrue((codar.GUIAS / "FLUXO.md").exists() and (codar.GUIAS / "ecc" / "LICENSE").exists())
        self.assertEqual(set(indice["tipos"]), set(codar.TIPOS))

    def test_so_texto_veio_do_ecc(self):
        self.assertEqual({p.suffix for p in codar.GUIAS.rglob("*") if p.is_file()}, {".md", ".json", ""})

    def guias(self, pasta, tipo="criar", dito=""):
        return codar._escolherGuias(pasta, tipo, dito)

    def test_escolhe_pelas_linguagens_da_pasta(self):
        primeiro, depois, nomes = self.guias(self.loja)
        self.assertEqual(set(nomes), {"Python", "QML/Qt"})
        self.assertIn("ecc/python-patterns.md", primeiro)
        self.assertIn("nossos/qml.md", primeiro)
        self.assertFalse(set(primeiro) & set(depois))
        self.assertNotIn("ecc/rust-patterns.md", primeiro + depois)

    def test_reconhece_frameworks_e_pula_dependencias(self):
        p = self.projeto("Site", {"package.json": '{"dependencies": {"react": "19"}}', "src/a.tsx": "x", "wrangler.jsonc": '{"name": "x"}',
                                  "node_modules/y/b.rb": "x"})
        nomes = self.guias(p)[2]
        self.assertTrue({"React", "JavaScript/TypeScript", "Cloudflare Workers"} <= set(nomes))
        self.assertNotIn("Ruby", nomes)
        self.assertIn("MAUI/Blazor", self.guias(self.projeto("App", {"a.csproj": "<UseMaui>true</UseMaui>", "b.cs": ""}))[2])

    def test_projeto_vazio_usa_o_que_a_pessoa_disse(self):
        vazio = self.base / "vazio"
        vazio.mkdir()
        self.assertEqual(self.guias(vazio, dito="um jogo em C++")[2], ["C++"])
        self.assertEqual(self.guias(vazio, dito="um serviço em C#")[2], ["C#/.NET"])
        self.assertEqual(self.guias(vazio, dito="arruma o javascript")[2], ["JavaScript/TypeScript"])     # e não Java
        self.assertEqual(self.guias(vazio, dito="qualquer coisa")[2], [])

    def test_revisar_comeca_pela_revisao(self):
        primeiro = self.guias(self.loja, "revisar")[0]
        self.assertEqual(primeiro[:2], ["ecc/code-reviewer.md", "ecc/security-reviewer.md"])
        self.assertIn("ecc/python-reviewer.md", primeiro)

    def test_quando_liga(self):
        for frase, liga in (("coda um filtro no projeto loja", True), ("corrige esse bug", True), ("cria um site pra mim", True),
                            ("programa um jogo da velha", True), ("me ajuda a refatorar", True), ("que horas sao", False),
                            ("abre o programa de musica", False), ("qual a previsao do tempo", False)):
            self.assertEqual(bool(CARREGADA.quando.search(frase)), liga, frase)


class TesteTarefa(Base):
    def setUp(self):
        super().setUp()
        self.criadas = []
        self.problema = None
        pilha = NS(criar=lambda *a, **k: self.criadas.append((a, k)) or {"id": 7})
        router = NS(problema=lambda d: self.problema)
        for nome, valor in (("pilha", pilha), ("router", router), ("claude", NS(pasta=self.base))):
            p = mock.patch.object(contexto_agente, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        for alvo, nome, valor in ((claude_local, "recentes", lambda n=8: []), (codar, "EXTRAS", self.tmp / "extras")):
            p = mock.patch.object(alvo, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        ficha = contexto_agente.local.set(True)
        self.addCleanup(contexto_agente.local.reset, ficha)

    def test_cria_para_o_claude_na_pasta_certa(self):
        r = codar.codar("Filtro", "põe um filtro de data", "loja", "criar")
        self.assertIn("Tarefa 7 criada", r)
        (titulo, descricao, _, complexidade, destino, *_), extra = self.criadas[0]
        self.assertEqual((titulo, complexidade, destino), ("Filtro", "complexa", "claude"))
        self.assertEqual(extra["codigo"], {"pasta": str(self.loja), "ler": [str(codar.GUIAS)]})
        for pedaco in ("põe um filtro de data", str(self.loja), "FLUXO.md", "ecc/python-patterns.md"):
            self.assertIn(pedaco, descricao)

    def test_guias_da_pessoa_entram(self):
        codar.EXTRAS.mkdir()
        (codar.EXTRAS / "meu.md").write_text("x", encoding="utf-8")
        codar.codar("a", "b", "Loja")
        (_, descricao, *_), extra = self.criadas[0]
        self.assertIn("meu.md", descricao)
        self.assertEqual(extra["codigo"]["ler"], [str(codar.GUIAS), str(codar.EXTRAS)])

    def test_nao_cria(self):
        self.projeto("Loja nova", {"a.py": ""})
        for pasta, motivo in (("", "falta a pasta"), ("inexistente", "não achei"), ("oj", "mais de uma"), (str(Path.home()), "ampla demais"),
                              (Path.home().anchor, "ampla demais"), (str(Path.home() / ".claude"), "ampla demais"),
                              (str(self.loja / "app.py"), "é um arquivo"), (str(self.base / "x" / "y"), "não existe")):
            self.assertIn(motivo, codar.codar("a", "b", pasta), pasta)
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.base)}):
            self.assertIn("ampla demais", codar.codar("a", "b", str(self.loja)))
        self.problema = "falta entrar na conta"
        self.assertIn("falta entrar na conta", codar.codar("a", "b", "Loja"))
        self.problema = None
        contexto_agente.local.set(False)
        self.assertIn("só quem está neste PC", codar.codar("a", "b", "Loja"))
        self.assertEqual(self.criadas, [])

    def test_pasta_nova_so_com_o_sim(self):
        nova = self.base / "Novo"
        with mock.patch.object(controle, "confirmarMudanca", side_effect=controle.Bloqueado("a pessoa negou")):
            self.assertIn("negou", codar.codar("a", "b", str(nova)))
        self.assertFalse(nova.exists())
        with mock.patch.object(controle, "confirmarMudanca") as pergunta:
            codar.codar("a", "b", str(nova), linguagens="rust")
        self.assertTrue(pergunta.called and nova.is_dir())
        self.assertIn("ecc/rust-patterns.md", self.criadas[0][0][1])


class TesteClaude(Base):
    """O que chega ao programa claude (o falso), na pasta certa e com a permissão exigida."""

    def claude(self):
        c = ClaudeLocal(lambda a, d: None, self.tmp, self.tmp / "ponte.json", comando=FALSO)
        self.addCleanup(c.parar)
        self.abertos = []
        self.global_ = False                        # os ganchos da pessoa em ~/.claude, e não os deste PC
        p = mock.patch.object(claude_local.instalar_claude, "ligado", lambda *a: self.global_)
        p.start()
        self.addCleanup(p.stop)
        verdadeiro = claude_local.subprocess.Popen

        def popen(args, **k):
            if "--input-format" in args:
                self.abertos.append((args, k["cwd"], json.loads(Path(args[args.index("--settings") + 1]).read_text(encoding="utf-8"))))
            return verdadeiro(args, **k)
        p = mock.patch.object(claude_local.subprocess, "Popen", popen)
        p.start()
        self.addCleanup(p.stop)
        return c

    def test_codigo_roda_na_pasta_e_sempre_pergunta(self):
        c = self.claude()
        guias = str(codar.GUIAS)
        self.assertIn("Você disse", c.perguntar("oi", codigo={"pasta": str(self.loja), "ler": [guias, str(self.tmp / "nao_existe")]}))
        args, pasta, config = self.abertos[0]
        self.assertEqual(pasta, str(self.loja))
        self.assertEqual([args[i + 1] for i, a in enumerate(args) if a == "--add-dir"], [guias])
        self.assertEqual(config["permissions"], {"deny": claude_local.negadas(), "ask": SEMPRE_PERGUNTAR})
        self.assertTrue({"Edit", "Write", "Bash", "PowerShell"} <= set(SEMPRE_PERGUNTAR))
        self.assertIn("PermissionRequest", config["hooks"])
        self.assertEqual(args[args.index("--permission-mode") + 1], "default")
        self.assertFalse([a for a in args if "dangerously" in a])

        c.perguntar("de novo")                      # a tarefa seguinte, que não é de código, não herda nada
        args, pasta, config = self.abertos[1]
        self.assertEqual((pasta, "--add-dir" in args, config["permissions"]), (self.tmp, False, {"deny": claude_local.negadas()}))

    def test_o_que_e_do_jarvis_fica_fechado(self):
        """As memórias, as contas, as chaves e os logins: "deny" nas ferramentas de arquivo, em toda sessão que o Jarvis abre."""
        raiz = self.tmp / "jarvis [1]"
        for p in ("capturas", "guias_codigo", "escritorio", "outra"):
            (raiz / "dados" / p).mkdir(parents=True)
        base = "//" + raiz.as_posix().lstrip("/").replace("[", "?").replace("]", "?")
        with mock.patch.object(claude_local, "PASTA", raiz):
            todas = claude_local.negadas(raiz.parent, raiz, raiz / "dados")          # trabalhar na pasta de cima, ou na própria, não abre nada
            for alvo in ("dados", "config_agente.*", ".env*"):
                self.assertLessEqual({f"Read({base}/{alvo})", f"Edit({base}/{alvo})"}, set(todas))
            self.assertLessEqual({"Read(~/.dizai)", "Edit(~/.dizai)"}, set(todas))
            guias = claude_local.negadas(raiz, str(raiz / "dados" / "guias_codigo"))        # os guias da pessoa moram em dados/: só eles se abrem
            self.assertFalse([r for r in guias if r in (f"Read({base}/dados)", f"Read({base}/dados/guias_codigo)")])
            self.assertLessEqual({f"{f}({base}/dados/{p})" for f in ("Read", "Edit") for p in ("*.*", "capturas", "escritorio", "midias", "outra")}, set(guias))
            self.assertLessEqual({f"Read({base}/config_agente.*)", "Read(~/.dizai)"}, set(guias))
            rascunho = claude_local.negadas(raiz / "dados" / "escritorio")
            self.assertIn(f"Read({base}/dados/guias_codigo)", rascunho)
            self.assertNotIn(f"Edit({base}/dados/escritorio)", rascunho)
        with mock.patch.object(claude_local, "PASTA", PureWindowsPath(r"C:\Users\Ana\Meus Programas\Jarvis")):
            self.assertIn("Read(//c/Users/Ana/Meus Programas/Jarvis/dados)", claude_local.negadas())

    def test_um_gancho_por_pedido_e_a_regra_sempre(self):
        c, codigo = self.claude(), {"pasta": str(self.loja), "ler": []}
        for self.global_ in (False, True):
            self.abertos.clear()
            c.perguntar("oi", codigo=codigo)
            c.perguntar("oi")
            (_, _, doCodar), (_, _, daIlha) = self.abertos
            self.assertEqual((doCodar["permissions"]["ask"], "ask" in daIlha["permissions"]), (SEMPRE_PERGUNTAR, False))
            for config in (doCodar, daIlha):
                if self.global_:                    # o da pessoa já leva o pedido à ilha
                    self.assertEqual(config["hooks"], {})
                    continue
                self.assertEqual(set(config["hooks"]), {"PermissionRequest", "PreToolUse"})
                for grupos in config["hooks"].values():       # {evento: [grupo]}: fora disso o Claude Code recusa o arquivo inteiro
                    self.assertEqual((type(grupos), len(grupos), len(grupos[0]["hooks"]), grupos[0]["hooks"][0]["timeout"]), (list, 1, 1, 120))

    def test_o_falso_recusa_o_formato_errado(self):
        arq = self.tmp / "torto.json"
        arq.write_text(json.dumps({"hooks": {"PermissionRequest": {"matcher": "*", "hooks": []}}, "permissions": {"ask": ["Edit"]}}), encoding="utf-8")
        r = claude_local.subprocess.run([*FALSO, "--settings", str(arq)], input=b"", capture_output=True)
        self.assertIn(b"did not load", r.stderr)

    def test_ligar_os_ganchos_reabre_a_sessao(self):
        c = self.claude()
        c.perguntar("oi")
        self.global_ = True
        with mock.patch.object(claude_local.instalar_claude, "aplicar"):
            c.ligarAvisos(True)
        self.assertIn("continuando", c.turno("de novo"))
        self.assertEqual([len(a[2]["hooks"]) for a in self.abertos], [2, 0])

    def test_sem_a_ilha_para_responder_nada_e_permitido(self):
        self.assertIn("negou", self.claude().perguntar("mexa no arquivo", codigo={"pasta": str(self.loja), "ler": []}))

    def test_pasta_que_sumiu(self):
        with self.assertRaises(OSError):
            self.claude().perguntar("oi", codigo={"pasta": str(self.tmp / "sumiu"), "ler": []})

    def test_a_pilha_leva_e_guarda_a_pasta(self):
        vistos, acabou = [], threading.Event()
        arquivo = self.tmp / "tarefas.json"
        p = Pilha(lambda t: ["claude"], lambda t, *a: vistos.append(t.get("codigo")) or "ok", aoTerminar=lambda t: acabou.set(), arquivo=arquivo)
        self.addCleanup(p.fechar)
        p.criar("x", "y", codigo={"pasta": "p", "ler": []})
        self.assertTrue(acabou.wait(5))
        self.assertEqual(vistos, [{"pasta": "p", "ler": []}])
        self.assertEqual(json.loads(arquivo.read_text(encoding="utf-8"))[0]["codigo"]["pasta"], "p")
        self.assertNotIn("codigo", p.criar("comum", "z"))

    def test_o_router_entrega_a_pasta_ao_claude(self):
        from controller.router import FORA_DAS_TAREFAS, Router
        pedidos = []
        tarefas = NS(perguntar=lambda texto, c, a, codigo=None: pedidos.append(codigo) or "ok")
        r = Router(NS(), {"router": {"claude": "sempre"}}, NS(limites=[]), tarefas, lambda p: True)
        t = {"titulo": "x", "descricao": "y", "complexidade": "complexa", "pedido": "", "autor": ""}
        with mock.patch("model.lembrancas.memoria.dev", None):
            r.executar({**t, "codigo": {"pasta": "p"}}, "claude", lambda: False, lambda x: None)
            r.executar(t, "claude", lambda: False, lambda x: None)
        self.assertEqual(pedidos, [{"pasta": "p"}, None])
        self.assertIn("codar", FORA_DAS_TAREFAS)      # uma tarefa não cria outra


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    unittest.main()
