"""Testes da criação de mídia: o briefing, o limite, a conferência do que o Claude escreve, o desenho e o modal da ilha.
O Claude é falso (claude_midia_falso.py): nada de internet, conta ou cota. As mídias são geradas de verdade, em pastas temporárias.
Rode na pasta do projeto:  python testes/test_midia.py -v      Com JARVIS_CAPTURAS=pasta, guarda as telas e as mídias lá."""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
for pasta in (AGENTE / "skills", AGENTE / "ilha", AGENTE):
    sys.path.insert(0, str(pasta))
if sys.platform != "win32":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import contexto_agente  # noqa: E402
from controller import midia as controle  # noqa: E402
from controller.midia import Midia  # noqa: E402
from controller.ponte_local import PonteLocal  # noqa: E402
from controller.router import FORA_DAS_TAREFAS  # noqa: E402
from model import configuracao  # noqa: E402
from model.criacao import midia, midia_claude, midia_externa  # noqa: E402
from model.criacao import midia_validar as validar  # noqa: E402
from model.criacao.midia_validar import ErroMidia  # noqa: E402
from model.ia.skills import _carregarUma  # noqa: E402
from model.texto import semAcento  # noqa: E402

SKILL = _carregarUma(AGENTE / "skills" / "midia")
FALSO = AGENTE / "testes" / "claude_midia_falso.py"
CAPTURAS = os.environ.get("JARVIS_CAPTURAS")
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">%s</svg>'
GATO = SVG % ("<defs><radialGradient id='c'><stop offset='0' stop-color='#ffd9a0'/><stop offset='1' stop-color='#e0956a'/></radialGradient></defs>"
              "<rect width='1024' height='1024' fill='#1d2b4a'/><circle cx='780' cy='230' r='110' fill='#ffe9a8'/>"
              "<path d='M300 420 L340 230 L460 350 H560 L680 230 L720 420 Q760 760 510 780 Q260 760 300 420Z' fill='url(#c)'/>"
              "<circle cx='420' cy='500' r='34'/><circle cx='600' cy='500' r='34'/><path d='M480 590 H540 L510 625Z' fill='#7a3b2a'/>"
              "<text x='512' y='940' font-size='90' fill='#fff' text-anchor='middle' font-family='Segoe UI'>Café do Gato</text>")
ROTEIRO = {"fundo": "#101a33", "pecas": {"sol": "<circle r='90' fill='#ffcf6b'/>", "morro": "<path d='M0 720 L0 520 Q400 380 1280 540 L1280 720Z' fill='#2b3d6b'/>"},
           "cenas": [{"seg": 1.5, "camadas": [{"peca": "sol", "x": 950, "y": [600, 220]}, {"peca": "morro"},
                                              {"texto": "Olá, manhã", "x": 640, "y": 120, "tam": 72, "opacidade": [0, 1], "de": 0, "ate": 0.5}]},
                     {"seg": 1.5, "entra": "fade", "fundo": "#3a2c14", "camadas": [{"svg": "<rect x='-60' y='-60' width='120' height='120' fill='#5aa9ff'/>",
                                                                                 "x": [[0, 200], [1.5, 1000]], "y": 360, "giro": [0, 180], "escala": [1, 2]}]}]}
MESA = {"cores": {"madeira": "#9a6a3a"}, "pecas": [
    {"forma": "cilindro", "raio": 1.2, "altura": 0.12, "pos": [0, 1, 0], "cor": "madeira"},
    {"forma": "caixa", "tam": [0.1, 1, 0.1], "pos": [0.8, 0.5, 0], "cor": "madeira", "repete": {"n": 4, "giro": [0, 90, 0]}},
    {"forma": "torno", "perfil": [[0, 1.06], [0.25, 1.06], [0.32, 1.3], [0.18, 1.6]], "cor": "#4c7fd9"}, {"forma": "esfera", "raio": 0.15, "pos": [0, 1.8, 0], "cor": "#e05a5a"}]}
CUBO = "".join(f"v {x} {y} {z}\n" for x in (0, 1) for y in (0, 1) for z in (0, 1)) + "usemtl azul\nf 1 2 4 3\nf 5 7 8 6\nf 1 5 6 2\nf 3 4 8 7\nf 1 3 7 5\nf 2 6 8 4\n"


def ate(condicao, segundos=20):
    fim = time.time() + segundos
    while not condicao():
        if time.time() > fim:
            raise AssertionError("não aconteceu a tempo")
        time.sleep(0.02)


class TesteBriefing(unittest.TestCase):
    def test_curto_limpo_e_sem_comandos(self):
        b = midia.briefing("imagem", "um cartaz\ncom `!rm` @C:/segredo.txt, a senha é Xy12!abc", "", (1024, 1024))
        t = midia.texto(b)
        self.assertTrue(t.startswith("/jarvis-midia:imagem fase: previa\npedido: um cartaz com"))
        self.assertNotIn("Xy12", t)
        self.assertNotIn("`", t)
        self.assertNotIn("@C:", t)             # o Claude Code abriria o arquivo e mandaria o conteúdo
        self.assertLess(len(t), 400)
        self.assertEqual(len(midia.briefing("imagem", "a" * 9000)["pedido"]), midia.MAX_PEDIDO)

    def test_tamanhos(self):
        for dito, tipo, certo in (("", "imagem", (1024, 1024)), ("1920x1080", "imagem", (1920, 1080)), ("Retrato", "imagem", (1024, 1536)), ("vertical", "video", (1080, 1920)),
                                  ("9000 por 9000", "imagem", (4096, 4096)), ("4000x2000", "video", (1920, 960)), ("grandão", "3d", (1280, 720))):
            self.assertEqual(midia.tamanho(dito, tipo), certo, dito)

    def test_estimativa_e_limites(self):
        for tipo in midia.TIPOS:
            previa, final = midia.estimar(tipo)
            self.assertLess(previa, final)
            self.assertLess(previa + final, 20_000)                        # um pedido normal cabe no limite de fábrica
        c = midia.configuracao({"midia": {"limiteTokens": 9000, "limites": {"video": 30_000}}})
        self.assertEqual([midia.limite(c, t) for t in midia.TIPOS], [9000, 30_000, 9000])
        self.assertEqual([midia.proximoLimite(g, 20_000) for g in (100, 20_000, 20_500, 41_000)], [20_000, 40_000, 40_000, 60_000])
        self.assertEqual(midia.configuracao({})["limiteTokens"], 20_000)   # um arquivo de antes, sem a parte nova

    def test_frase_do_supervisor(self):
        for frase, liga in (("cria um vídeo no modo supervisor", True), ("deixa no supervisor", True), ("Liga o supervisor nessa", True), ("(voz) coloca essa no supervisor.", True),
                            ("desenha um supervisor de obras", False), ("coloca o supervisor no fundo da imagem", False), ("sem modo supervisor", False),
                            ("o que é o modo supervisor?", False), ("não liga o modo supervisor", False), ('cartaz escrito "modo supervisor"', False), ("desliga o supervisor", False), ("", False)):
            self.assertEqual(midia.pedeSupervisor(frase), liga, frase)

    def test_realista(self):
        for frase, sim in (("uma foto de um cachorro", True), ("algo fotorrealista", True), ("estilo realista", True), ("um logo de fotossíntese", False), ("um gato em desenho", False)):
            self.assertEqual(midia.realista(frase), sim, frase)

    def test_nomes_e_pasta(self):
        self.assertEqual([midia.nomeDeArquivo(n) for n in ("Café do Gato!", "CON", "../../x", "🐱")], ["cafe-do-gato", "midia-con", "x", "criacao"])
        with tempfile.TemporaryDirectory() as tmp:
            c = {"pasta": tmp}
            a, b = midia.criarPasta(c, "imagem", "Gato"), midia.criarPasta(c, "imagem", "Gato")
            self.assertNotEqual(a, b)
            self.assertEqual(a.parent, Path(tmp).resolve())
            self.assertTrue((a / "trabalho").is_dir())


class TesteConferir(unittest.TestCase):
    def recusa(self, fazer, trecho):
        with self.assertRaises(ErroMidia) as e:
            fazer()
        self.assertIn(trecho, str(e.exception))

    def test_svg_bom(self):
        validar.svg(GATO)
        validar.svg(SVG % "<defs><g id='a'><rect width='9' height='9' fill='#1e9999'/></g></defs><use href='#a' x='4'/>")

    def test_svg_ruim(self):
        for dentro, trecho in (("<script>x</script>", "<script>"), ("<image href='http://x/a.png'/>", "<image>"), ("<rect onclick='x()'/>", "scripts"),
                               ("<rect fill='url(http://x/a)'/>", "para fora"), ("<use href='C:/a.svg#x'/>", "para fora"), ("<use href='file:///a#x'/>", "para fora"),
                               ("<rect style='fill:url(\"\\\\\\\\pc\\a\")'/>", "para fora"), ("<style>@import 'x'</style>", "<style>"), ("<filter/>", "degradês"),
                               ("<clipPath/>", "use mask"), ("<use href='#nada'/>", "não existe"), ("<g id='a'><use href='#a'/></g>", "si mesmo"), ("<g>", "XML"),
                               ("<rect width='1e30'/>", "grande demais"), ("<rect/>" * 1600, "1500"), ("<g>" * 60 + "</g>" * 60, "grupos demais")):
            self.recusa(lambda: validar.svg(SVG % dentro), trecho)
        self.recusa(lambda: validar.svg('<!DOCTYPE svg [<!ENTITY a "b">]>' + SVG % ""), "DOCTYPE")
        self.recusa(lambda: validar.svg(SVG % ("<path d='" + "M0 0" * 20_000 + "'/>")), "KB")
        bomba = "<defs><g id='a0'><rect/></g>" + "".join(f"<g id='a{i}'>" + f"<use href='#a{i - 1}'/>" * 10 + "</g>" for i in range(1, 7)) + "</defs><use href='#a6'/>"
        self.recusa(lambda: validar.svg(SVG % bomba), "repete formas demais")

    def test_roteiro(self):
        r = validar.roteiro(json.dumps(ROTEIRO), 6)
        self.assertAlmostEqual(r["segundos"], 6)                           # o tempo é ajustado ao pedido, sem voltar ao Claude
        self.assertEqual(r["cenas"][0]["camadas"][0]["y"], [[0, 600.0], [3.0, 220.0]])
        self.assertAlmostEqual(validar.roteiro(json.dumps(ROTEIRO), 0, maximo=2)["segundos"], 2)
        for muda, trecho in (({"cenas": []}, "cenas"), ({"cenas": [{"seg": 1, "camadas": [{"peca": "lua"}]}]}, "não existe"), ({"pecas": {"a": "<script/>"}}, "a peça a"),
                             ({"cenas": [{"seg": 1, "camadas": [{"texto": "a", "x": "9"}]}]}, "um número"), ({"cenas": [{"seg": 1e9, "camadas": []}]}, "seg"),
                             ({"audio": "x.mp3"}, "audio"), ({"cenas": [{"seg": 1, "camadas": [{"texto": "a", "peca": "sol"}]}]}, "um só"),
                             ({"cenas": [{"seg": 1, "camadas": [{"texto": "a"}] * 15}]}, "14")):
            self.recusa(lambda: validar.roteiro(json.dumps({**ROTEIRO, **muda}), 3), trecho)
        for muda in ({"cenas": [{"seg": 1, "camadas": [{"peca": ["sol"]}]}]}, {"cenas": [{"seg": 10 ** 400, "camadas": []}]}):
            with self.assertRaises(ErroMidia):
                validar.roteiro(json.dumps({**ROTEIRO, **muda}), 3)
        for texto in ("{", "[]", '{"cenas": NaN}', "[" * 5000):
            self.assertRaises(ErroMidia, validar.roteiro, texto, 3)

    def test_modelo_e_obj(self):
        self.assertEqual(len(validar.modelo(json.dumps(MESA))["pecas"]), 4)
        for peca, trecho in (({"forma": "blob"}, "forma"), ({"forma": "malha", "v": [[0, 0, 0]] * 3, "f": [[0, 1, 9]]}, "vértice 9"), ({"forma": "esfera", "raio": -1}, "raio"),
                             ({"forma": "caixa", "repete": {"n": 9999}}, "repete"), ({"forma": "caixa", "cor": "roxo"}, "cor")):
            self.recusa(lambda: validar.modelo(json.dumps({"pecas": [peca]})), trecho)
        m = validar.obj(CUBO, "newmtl azul\nKd 0 0 1\n")
        self.assertEqual((m["pecas"][0]["cor"], len(m["pecas"][0]["f"])), ("#0000ff", 6))
        for texto, trecho in (("v 0 0", "x, y e z"), ("v 0 0 0\nf 1 2 3", "não existe"), ("v 0 0 0", "nenhuma face"), ("v a b c", "número"), (CUBO + "f 1 2 3\n" * 13_000, "12000")):
            self.recusa(lambda: validar.obj(texto), trecho)

    def test_so_le_da_pasta(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp) / "trabalho"
            pasta.mkdir()
            self.recusa(lambda: validar.ler(pasta, "imagem", 40), "não escreveu")
            (Path(tmp) / "fora.svg").write_text(GATO, encoding="utf-8")
            try:
                (pasta / "arte.svg").symlink_to(Path(tmp) / "fora.svg")
            except OSError:
                return                                                     # o Windows pede permissão para criar atalhos
            self.recusa(lambda: validar.ler(pasta, "imagem", 40), "não é um arquivo desta pasta")


class TesteContador(unittest.TestCase):
    def test_nao_conta_duas_vezes(self):
        c = midia_claude.Contador()
        uso = {"input_tokens": 100, "cache_creation_input_tokens": 2000, "cache_read_input_tokens": 700, "output_tokens": 1}
        c.evento({"type": "stream_event", "event": {"type": "message_start", "message": {"id": "a", "usage": uso}}})
        for _ in range(3):
            c.evento({"type": "assistant", "message": {"id": "a", "content": [{"type": "text", "text": "x" * 3000}], "usage": uso}})
        self.assertEqual((c.novos, c.lidos, c.exato), (2101, 700, False))
        c.evento({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"partial_json": "y" * 3000}}})
        self.assertEqual(c.novos, 3100)                                    # a saída ao vivo é estimada
        c.evento({"type": "stream_event", "event": {"type": "message_delta", "usage": {"output_tokens": 900}}})
        self.assertEqual((c.novos, c.exato), (3000, True))                 # e trocada pelo número certo
        c.evento({"type": "result", "usage": {**uso, "output_tokens": 950}})
        self.assertEqual((c.novos, c.lidos), (3050, 700))

    def test_sem_os_pedacos(self):
        c = midia_claude.Contador()
        c.evento({"type": "assistant", "message": {"id": "a", "content": [{"text": "x" * 6000}], "usage": {"input_tokens": 10, "output_tokens": 1}}})
        self.assertGreater(c.novos, 2000)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.ponte = PonteLocal(self.tmp / "ponte.json").iniciar()
        self.addCleanup(self.ponte.parar)
        self.mandados, self.respostas, self.perguntas = [], [], []
        self.ponte.avisar = lambda acao, dados=None: self.mandados.append((acao, json.loads(json.dumps(dados or {}))))
        self.ponte.temIlha = lambda: True
        self.ponte.pedir = self.pedir
        self.config = {"midia": {**configuracao.PADRAO["midia"], "pasta": str(self.tmp / "saida")}}
        self.roteiro = self.tmp / "roteiro.json"
        self.sim, self.cartoes, self.recados, self.abertos, self.semClaude, self.cartoesDaConversa = True, [], [], [], None, []
        self.m = self.novo()

    def novo(self):
        m = Midia(self.config, self.ponte, lambda: self.semClaude, lambda: [sys.executable, str(FALSO), str(self.roteiro)],
                  lambda pedido: self.cartoes.append(pedido) or self.sim, lambda texto, porVoz, **k: self.cartoesDaConversa.append(k.get("cartao")) or self.recados.append(texto), abrir=self.abertos.append)
        self.addCleanup(m.fechar)
        return m

    def pedir(self, dados, espera=60, id=None, cancelado=None, fila=True):
        self.perguntas.append(dados)
        r = self.respostas.pop(0) if self.respostas else "expirou"
        return {"decisao": "respondido", "respostas": {dados["perguntas"][0]["question"]: r}} if r != "expirou" else r

    def claude(self, *rodadas):
        self.roteiro.write_text(json.dumps(rodadas), encoding="utf-8")

    def chamadas(self):
        try:
            return [json.loads(x) for x in Path(f"{self.roteiro}.log").read_text(encoding="utf-8").splitlines()]
        except FileNotFoundError:
            return []

    def estado(self):
        return self.m.item["estado"] if self.m.item else None

    def espera(self, estado, segundos=30):
        ate(lambda: self.estado() == estado, segundos)

    def esperaRecado(self, trecho):
        """O recado sai logo depois de o estado mudar, em outra linha de execução."""
        try:
            ate(lambda: self.recados and trecho in self.recados[-1], 10)
        except AssertionError:
            self.fail(f"{trecho!r} não está no último recado: {self.recados}")

    def criar(self, tipo="imagem", titulo="Café do Gato", pedido="um gato numa cafeteria", **k):
        return self.m.criar(tipo, titulo, pedido, **k)


class TesteFluxo(Base):
    def test_da_aprovacao_ao_arquivo(self):
        self.claude({"escreve": {"arte.svg": GATO}}, {"escreve": {"arte.svg": GATO.replace("#ffe9a8", "#ffffff")}, "lida": 3000})
        self.assertIn("segundo plano", self.criar())
        cartao = self.cartoes[0]
        for trecho in ("um gato numa cafeteria", "Estimativa", "1024x1024", "Limite: ao passar de 20 mil"):
            self.assertIn(trecho, cartao["descricao"])
        self.assertIn("cota", cartao["motivo"])
        self.espera("previa")
        self.assertEqual(self.m.item["gasto"], 2 * (100 + 2000 + 500))
        p = self.m.publico()
        self.assertTrue(p["imagem"].startswith("file:") and p["podeAceitar"] and p["visivel"])
        self.esperaRecado("Quer a versão final")
        self.assertEqual(len(self.chamadas()), 1)                          # a final espera o sim
        self.assertIsNone(self.m.aprovar("lua branca"))
        self.espera("pronta")
        pasta = Path(self.m.item["pasta"])
        self.assertEqual(sorted(a.name for a in pasta.iterdir()), ["cafe-do-gato.png", "cafe-do-gato.svg", "trabalho"])
        self.assertIn("#ffffff", (pasta / "cafe-do-gato.svg").read_text(encoding="utf-8"))
        primeira, segunda = self.chamadas()
        self.assertIn("lua branca", segunda["texto"])
        self.assertNotIn("/jarvis-midia", segunda["texto"])                # o guia já está na conversa
        self.assertEqual(segunda["args"][segunda["args"].index("--resume") + 1], primeira["args"][primeira["args"].index("--session-id") + 1])
        self.assertEqual((self.m.item["gasto"], self.m.item["porFase"]), (10_400, {"previa": 5200, "final": 5200}))
        self.esperaRecado("10 mil tokens")
        self.assertIsNone(self.m.abrir())
        self.assertIsNone(self.m.abrir(pasta=True))
        self.assertEqual(self.abertos, [pasta / "cafe-do-gato.png", pasta])

    def test_a_sessao_e_enxuta(self):
        self.claude({"escreve": {"arte.svg": GATO}})
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_ENTRYPOINT": "x"}):
            self.criar()
            self.espera("previa")
            self.assertNotIn("CLAUDE_CODE_ENTRYPOINT", midia_claude._ambiente())
        c = self.chamadas()[0]
        a = c["args"]
        self.assertEqual((a[a.index("--setting-sources") + 1], a[a.index("--tools") + 1], a[a.index("--permission-mode") + 1]), ("", "Write,Edit", "dontAsk"))
        self.assertTrue({"--strict-mcp-config", "--restricted", "--include-partial-messages"} <= set(a))
        self.assertEqual([a[i + 1] for i, x in enumerate(a) if x == "--plugin-dir"], [str(midia.PLUGIN)])
        self.assertFalse(any("gato numa" in x for x in a))                      # o pedido vai pela entrada, nunca na linha de comando
        self.assertEqual(Path(c["pasta"]), Path(self.m.item["pasta"]) / "trabalho")
        self.assertLess(len(midia_claude.SISTEMA), 500)

    def test_plugins_de_fora(self):
        extra = self.tmp / "extra"
        extra.mkdir()
        s = midia_claude.Sessao([sys.executable, str(FALSO), str(self.roteiro)], self.tmp / "saida", plugins=[str(extra), str(self.tmp / "nao-existe"), ""])
        (self.tmp / "saida").mkdir()
        a = s.argumentos("x", False)
        self.assertEqual([a[i + 1] for i, x in enumerate(a) if x == "--plugin-dir"], [str(midia.PLUGIN), str(extra)])
        self.assertIn("Write,Edit,Read,Skill", a)
        regras = json.loads(Path(a[a.index("--settings") + 1]).read_text(encoding="utf-8"))["permissions"]      # lê os guias, mas não o que é do Jarvis
        self.assertEqual((regras["allow"], regras["deny"]), (["Edit(./**)", "Read"], midia_claude.claude_local.negadas()))

    def test_os_guias_existem(self):
        json.loads((midia.PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        for nome in ("imagem", "video", "objeto3d"):
            self.assertIn(f"name: {nome}\n", (midia.PLUGIN / "skills" / nome / "SKILL.md").read_text(encoding="utf-8"))

    def test_os_exemplos_dos_guias_passam(self):
        for nome, conferir in (("video", lambda t: validar.roteiro(t, 3)), ("objeto3d", validar.modelo)):
            t = (midia.PLUGIN / "skills" / nome / "SKILL.md").read_text(encoding="utf-8")
            exemplo, _ = json.JSONDecoder().raw_decode(t[t.index('{"fundo'):])
            conferir(json.dumps(exemplo))

    def test_sem_o_sim_nada_roda(self):
        self.sim = False
        self.assertIn("não autorizou", self.criar())
        self.assertEqual((self.estado(), self.chamadas(), (self.tmp / "saida").exists()), (None, [], False))
        self.ponte.temIlha = lambda: False
        self.assertIn("não está aberta", self.criar())
        self.assertEqual(len(self.cartoes), 1)

    def test_claude_ausente_deslogado_e_desligado(self):
        self.semClaude = "o Claude Code não está instalado"
        self.assertIn("não está instalado", self.criar())
        self.semClaude = None
        self.config["midia"]["ativo"] = False
        self.assertIn("desligada", self.criar())
        self.config["midia"]["ativo"] = True
        self.assertEqual(self.cartoes, [])
        self.claude({"conta": True}, {"escreve": {"arte.svg": GATO}})
        self.criar()
        self.espera("pausada")
        self.assertIn("Falta entrar na sua conta", self.m.item["motivo"])
        self.assertIsNone(self.m.continuar())                              # depois de entrar, segue de onde estava
        self.espera("previa")

    def test_claude_antigo(self):
        self.claude({})
        with mock.patch.object(midia_claude, "_ajuda", lambda comando: "--tools"):
            self.criar()
            self.espera("pausada")
        self.assertIn("claude update", self.m.item["motivo"])

    def test_uma_por_vez(self):
        self.claude({"escreve": {"arte.svg": GATO}})
        self.criar()
        self.espera("previa")
        self.assertIn("uma por vez", self.criar(titulo="Outra"))
        self.m.cancelar()
        self.assertFalse(Path(self.m.item["pasta"]).exists())              # os rascunhos saem, e a pasta vazia também
        self.claude({"escreve": {"arte.svg": GATO}})
        self.assertIn("Começou", self.criar(titulo="Outra"))
        self.espera("previa")

    def test_a_previa_basta(self):
        self.claude({"escreve": {"arte.svg": GATO}})
        self.criar(tamanho="1600x1600")
        self.espera("previa")
        gasto = self.m.item["gasto"]
        self.assertIsNone(self.m.aceitar())
        self.espera("pronta")
        self.assertEqual((len(self.chamadas()), self.m.item["gasto"]), (1, gasto))         # nenhum token a mais
        from PIL import Image
        with Image.open(self.m.item["resultado"]["principal"]) as i:
            self.assertEqual(i.size, (1600, 1600))

    def test_correcao_uma_vez_por_fase(self):
        self.claude({"escreve": {"arte.svg": SVG % "<script/>"}}, {"escreve": {"arte.svg": GATO}})
        self.criar()
        self.espera("previa")
        self.assertIn("<script>", self.chamadas()[1]["texto"])
        self.assertEqual(self.m.item["correcoes"], 1)
        ruim = {"escreve": {"arte.svg": "<svg"}, "criada": 500}
        self.claude(ruim, ruim, {"escreve": {"arte.svg": GATO}})
        self.m.aprovar()
        self.espera("pausada")
        self.assertIn("XML", self.m.item["motivo"])
        self.assertEqual(len(self.chamadas()), 4)                          # corrigiu uma vez e parou
        self.assertIsNone(self.m.aceitar())                                # a prévia continua valendo, mesmo com o arquivo estragado
        self.espera("pronta")
        self.assertEqual((Path(self.m.item["pasta"]) / "cafe-do-gato.svg").read_text(encoding="utf-8"), GATO)

    def test_tentativa_de_escrever_fora(self):
        self.claude({"escreve": {"../../fora.svg": GATO}})
        self.criar()
        self.espera("pausada")
        self.assertIn("fora da pasta", self.m.item["motivo"])
        self.assertEqual(list(self.tmp.rglob("fora.svg")), [])

    def test_parar_e_continuar(self):
        self.claude({"escreve": {"nota.svg": "a"}, "dorme": 30}, {"escreve": {"arte.svg": GATO}})
        self.criar()
        ate(lambda: self.m._sessao and self.m._sessao.contador.novos > 2000)
        processo = self.m._sessao._processo
        self.m.parar()
        self.espera("pausada")
        self.assertIsNotNone(processo.poll())
        self.assertGreater(self.m.item["gasto"], 2000)
        self.assertIsNone(self.m.continuar())
        self.espera("previa")
        self.assertIn("--resume", self.chamadas()[1]["args"])
        self.assertIn("Continue de onde parou", self.chamadas()[1]["texto"])

    def test_cancelar_no_meio(self):
        self.claude({"escreve": {"arte.svg": GATO}, "dorme": 30})
        self.criar()
        ate(lambda: self.m._sessao and self.m._sessao.contador.novos > 2000)
        processo, pasta = self.m._sessao._processo, Path(self.m.item["pasta"])
        self.m.cancelar()
        self.assertEqual(self.estado(), "cancelada")
        self.assertIsNotNone(processo.poll())
        time.sleep(0.3)
        self.assertEqual((self.estado(), pasta.exists()), ("cancelada", False))

    def test_conversa_perdida_recomeca(self):
        self.claude({"escreve": {"arte.svg": GATO}}, {"semSessao": True}, {"escreve": {"arte.svg": GATO}})
        self.criar()
        self.espera("previa")
        self.m.aprovar()
        self.espera("pronta")
        self.assertIn("--session-id", self.chamadas()[2]["args"])
        self.assertIn("/jarvis-midia:imagem fase: final", self.chamadas()[2]["texto"])

    def test_erro_do_claude(self):
        self.claude({"erro": "Usage limit reached"})
        self.criar()
        self.espera("pausada")
        self.assertIn("Usage limit reached", self.m.item["motivo"])

    def test_o_desenhista_caiu(self):
        self.claude({"escreve": {"arte.svg": GATO}})
        with mock.patch.object(controle, "DESENHO", self.tmp / "nao-existe.py"):
            self.criar()
            self.espera("pausada")
        self.assertIn("Não consegui desenhar", self.m.item["motivo"])
        self.assertTrue(self.m.publico()["soDesenho"])
        self.assertIsNone(self.m.continuar())                              # só desenha de novo: o Claude não é chamado
        self.espera("previa")
        self.assertEqual(len(self.chamadas()), 1)

    def test_retoma_depois_de_fechar_o_jarvis(self):
        self.claude({"escreve": {"arte.svg": GATO}, "dorme": 30}, {"escreve": {"arte.svg": GATO}})
        self.criar(supervisor=True)
        ate(lambda: self.m._sessao and self.m._sessao.contador.novos > 2000)
        self.m.fechar()
        self.m = self.novo()
        self.assertEqual((self.estado(), self.m.item["supervisor"]), ("pausada", False))
        self.assertGreater(self.m.item["gasto"], 2000)
        self.assertIsNone(self.m.continuar())
        self.espera("previa")
        self.assertIn("--resume", self.chamadas()[1]["args"])


class TesteLimite(Base):
    def setUp(self):
        super().setUp()
        self.config["midia"]["limiteTokens"] = 5000

    GASTAO = {"escreve": {"nota.svg": "a"}, "criada": 6000, "dorme": 30}
    CURTA = {"escreve": {"arte.svg": GATO}, "criada": 100}

    def test_para_e_acaba_logo(self):
        self.respostas = [controle.ACABAR]
        self.claude(self.GASTAO, self.CURTA)
        self.criar()
        self.espera("previa")
        pergunta = self.perguntas[0]
        self.assertEqual([o["label"] for o in pergunta["perguntas"][0]["options"]], [controle.ACABAR, controle.CONTINUAR, controle.DEIXAR])
        self.assertIn("até 10 mil", pergunta["perguntas"][0]["options"][1]["description"])
        self.assertIn("Acabe já", self.chamadas()[1]["texto"])
        self.assertIn("--resume", self.chamadas()[1]["args"])

    def test_continua_ate_o_proximo(self):
        self.respostas = [controle.CONTINUAR]
        self.claude(self.GASTAO, {**self.GASTAO, "criada": 2000, "dorme": 3})
        self.criar()
        ate(lambda: len(self.perguntas) == 1 and self.estado() == "criando" or self.estado() == "criando" and self.m.item["limite"] > 5000)
        self.assertEqual(self.m.item["limite"], 10_000)
        ate(lambda: len(self.perguntas) == 2)                              # passou de 2X: pergunta de novo
        self.espera("pausada")
        self.assertEqual(self.m.publico()["proximo"], 15_000)

    def test_para_no_meio_de_um_arquivo_grande(self):
        """O texto ainda está sendo escrito, e o Claude só diz o gasto no fim: a estimativa ao vivo para antes."""
        self.claude({"escreve": {"arte.svg": GATO}, "criada": 100, "letras": 60_000, "saida": 20_000})
        self.criar()
        self.espera("pausada")
        self.assertLess(self.m.item["gasto"], 7000)
        self.assertFalse((Path(self.m.item["pasta"]) / "trabalho" / "arte.svg").exists())

    def test_sem_resposta_fica_parado(self):
        self.claude(self.GASTAO, self.CURTA)
        self.criar()
        ate(lambda: self.recados)
        self.esperaRecado("sem gastar mais nada")
        gasto = self.m.item["gasto"]
        time.sleep(0.5)
        self.assertEqual((self.estado(), self.m.item["gasto"], len(self.chamadas()), self.m._sessao), ("pausada", gasto, 1, None))
        self.assertIsNone(self.m.continuar())                              # e pode ser retomado depois
        self.espera("previa")

    def test_o_teto_do_acabar_logo(self):
        self.config["midia"]["limiteAcabar"] = 1500
        self.respostas = [controle.ACABAR]
        self.claude(self.GASTAO, {**self.GASTAO, "criada": 3000})
        self.criar()
        ate(lambda: self.estado() == "pausada" and "Acabar logo" in self.m.item["motivo"])
        self.assertEqual(len(self.chamadas()), 2)
        self.assertEqual(len(self.perguntas), 1)

    def test_acabar_logo_aproveita_o_que_ja_serve(self):
        self.config["midia"]["limiteAcabar"] = 1500
        self.respostas = [controle.ACABAR]
        self.claude({"escreve": {"arte.svg": GATO}, "criada": 2400}, {**self.GASTAO, "criada": 3000})
        self.criar()
        self.espera("previa")

    def test_botao_da_ilha_fecha_o_cartao(self):
        fechados, solta = [], threading.Event()
        self.ponte.cancelar = lambda id: fechados.append(id) or solta.set()
        self.ponte.pedir = lambda dados, espera, id: solta.wait(10) and "cancelado"
        self.claude(self.GASTAO, self.CURTA)
        self.criar()
        ate(lambda: self.m._pedido)
        self.m.receber("MIDIA_CONTINUAR", {})
        self.espera("previa")
        self.assertEqual(len(fechados), 1)
        self.assertFalse(any("sem gastar" in r for r in self.recados))

    def test_supervisor(self):
        self.claude({"escreve": {"arte.svg": GATO}, "criada": 9000}, {"escreve": {"arte.svg": GATO}, "criada": 9000})
        self.criar(supervisor=True)
        self.assertIn("MODO SUPERVISOR", self.cartoes[0]["descricao"])
        self.espera("previa")
        self.assertEqual(self.perguntas, [])
        self.assertGreater(self.m.item["gasto"], 15_000)
        self.assertTrue(self.m.publico()["supervisor"])
        self.m.aprovar()                                                   # a versão cara continua pedindo o sim
        self.espera("pronta")
        self.esperaRecado("Relatório do modo supervisor: 38 mil tokens novos (prévia 19 mil, final 19 mil)")
        self.assertFalse(self.m.item["supervisor"])                        # voltou sozinho ao normal
        self.claude(self.GASTAO)
        self.criar(titulo="Outra")
        self.espera("pausada")

    def test_supervisor_desligado_no_meio(self):
        self.claude({**self.GASTAO, "criada": 4000, "dorme": 1.5})
        self.criar(supervisor=True)
        ate(lambda: self.m._sessao and self.m._sessao.contador.novos > 4000)
        self.assertIsNone(self.m.supervisor(False))
        self.espera("pausada")


class TesteExterna(Base):
    PROGRAMA = "import os,sys; from PIL import Image; assert os.environ['CHAVE_X'] == 'k'; Image.new('RGB', (int(sys.argv[3]), 40), 'red').save(sys.argv[2])"

    def ligar(self, **k):
        self.config["midia"]["imagem"] = {"ferramenta": "externa", "externa": {"nome": "Pintor", "custo": "R$ 0,20 por imagem", "chave": "pintor", "variavel": "CHAVE_X", **k}}
        p = mock.patch.object(midia_externa, "CHAVES", self.tmp / "chaves.json")
        p.start()
        self.addCleanup(p.stop)
        for nome in ("fechar", "abrir"):
            p = mock.patch.object(midia_externa.cofre, nome, lambda t: t[::-1])
            p.start()
            self.addCleanup(p.stop)

    def test_foto_sem_ferramenta(self):
        r = self.criar(pedido="uma foto de um cachorro", realista=True)
        self.assertIn("falta uma ferramenta de imagem", r)
        self.assertIn("cofre", r)
        self.assertIn("cara de filmagem", self.criar("video", realista=True))
        self.assertEqual((self.cartoes, self.chamadas()), ([], []))

    def test_por_comando(self):
        self.ligar(comando=[sys.executable, "-c", self.PROGRAMA, "{pedido}", "{saida}", "{largura}"])
        self.assertIn("não está no cofre", self.criar(realista=True))
        midia_externa.guardar("pintor", "k")
        self.assertIn("ferramenta de imagem", self.criar(realista=True))
        self.assertIn("R$ 0,20", self.cartoes[0]["descricao"])
        self.espera("pronta")
        self.assertTrue(Path(self.m.item["resultado"]["principal"]).read_bytes().startswith(b"\x89PNG"))
        self.assertEqual(self.chamadas(), [])

    def test_bat_recusado(self):
        self.ligar(chave="", comando=["C:\\x\\gerar.CMD", "{pedido}"])      # o cmd executaria um & do pedido
        self.assertIn(".bat ou .cmd", self.criar(realista=True))
        self.assertEqual(self.cartoes, [])

    def test_de_fora_nao_continua_no_claude(self):
        self.ligar(chave="", comando=[sys.executable, "-c", "import time; time.sleep(30)"])
        self.criar(realista=True)
        ate(lambda: midia_externa._abertos)
        p = next(iter(midia_externa._abertos))
        self.m.fechar()
        self.assertIsNotNone(p.wait(5))                                  # nada fica rodando
        self.m = self.novo()
        self.assertEqual(self.estado(), "pausada")
        self.assertEqual((self.m.continuar(), self.m.acabar()), (controle.DE_FORA,) * 2)
        self.assertEqual(self.chamadas(), [])

    def test_matar_leva_os_filhos_no_windows(self):
        p = mock.Mock(pid=77, poll=lambda: None)
        with mock.patch.object(midia_externa, "SEM_JANELA", 1), mock.patch.object(midia_externa.subprocess, "run") as rodar:
            midia_externa.matar(p)
        self.assertEqual(rodar.call_args[0][0], ["taskkill", "/T", "/F", "/PID", "77"])
        p.kill.assert_called_once()

    def test_por_mcp(self):
        servidor = self.tmp / "mcp.py"
        servidor.write_text("import base64, io, json, sys\nfrom PIL import Image\nfor l in sys.stdin:\n    m = json.loads(l)\n    if 'id' not in m: continue\n"
                            "    r = {}\n    if m['method'] == 'tools/call':\n        b = io.BytesIO(); Image.new('RGB', (m['params']['arguments']['width'], 9)).save(b, 'PNG')\n"
                            "        r = {'content': [{'type': 'image', 'data': base64.b64encode(b.getvalue()).decode()}]}\n"
                            "    print(json.dumps({'jsonrpc': '2.0', 'id': m['id'], 'result': r}), flush=True)\n", encoding="utf-8")
        self.ligar(chave="", mcp=[sys.executable, str(servidor)], ferramentaMcp="gerar")
        self.criar(realista=True)
        self.espera("pronta")
        self.assertTrue(Path(self.m.item["resultado"]["principal"]).is_file())

    def test_ferramenta_que_falha(self):
        self.ligar(chave="", comando=[sys.executable, "-c", "print('oi')"])
        self.criar(realista=True)
        ate(lambda: self.recados)
        self.esperaRecado("sem entregar")


class TesteGravador(unittest.TestCase):
    """O opencv falhando no meio, com o arquivo preso enquanto está aberto, como no Windows."""
    def test_solta_o_arquivo_e_diz_o_erro_verdadeiro(self):
        import desenhar_midia
        abertos = set()

        class Gravador:
            def __init__(self, nome, *a):
                assert not abertos, "o arquivo ainda está aberto"
                abertos.add(self)

            def isOpened(self):
                return True

            def write(self, quadro):
                raise Erro("disco cheio")

            def release(self):
                abertos.discard(self)

        class Erro(Exception):
            pass
        falso = mock.Mock(error=Erro, VideoWriter=Gravador, VideoWriter_fourcc=lambda *a: 0)

        def apagar(caminho, missing_ok=False):
            if abertos:
                raise PermissionError("em uso")
        antes = os.getcwd()
        self.addCleanup(os.chdir, antes)
        with tempfile.TemporaryDirectory() as pasta, mock.patch.dict(sys.modules, cv2=falso), mock.patch.object(Path, "unlink", apagar), \
                mock.patch.object(desenhar_midia, "_matriz", lambda q: q):
            with self.assertRaisesRegex(OSError, "disco cheio"):
                desenhar_midia.mp4(lambda i: i, 3, 24, 10, 10, Path(pasta) / "a.mp4", lambda k: None)

            def quebrar(i):
                raise ValueError("quadro torto")
            with self.assertRaisesRegex(ValueError, "quadro torto"):             # um erro que não é do opencv também solta
                desenhar_midia.mp4(quebrar, 3, 24, 10, 10, Path(pasta) / "a.mp4", lambda k: None)
            self.assertEqual((os.getcwd(), abertos), (antes, set()))
            os.chdir(antes)


class TesteDesenho(Base):
    """As mídias de verdade, pelo mesmo caminho do Jarvis."""

    def guardar(self, *arquivos):
        for a in arquivos if CAPTURAS else ():
            shutil.copy(a, Path(CAPTURAS) / f"midia_{Path(a).name}")

    def test_png(self):
        self.claude({"escreve": {"arte.svg": GATO}})
        self.criar()
        self.espera("previa")
        self.m.aceitar()
        self.espera("pronta")
        from PIL import Image
        final = self.m.item["resultado"]["principal"]
        with Image.open(final) as i:
            self.assertEqual((i.size, i.convert("RGB").getpixel((780, 230))), ((1024, 1024), (255, 233, 168)))
        self.guardar(final)

    def test_desenho_vazio(self):
        self.claude({"escreve": {"arte.svg": SVG % "<g/>"}}, {"escreve": {"arte.svg": GATO}})
        self.criar()
        self.espera("previa")
        self.assertIn("vazio", self.chamadas()[1]["texto"])

    def test_mp4(self):
        import cv2
        self.claude({"escreve": {"roteiro.json": json.dumps(ROTEIRO)}})
        with mock.patch.object(Midia, "_ffmpeg", lambda self: ""):
            self.criar("video", "Manhã", "o sol nasce", duracao=3)
            self.espera("previa")
            self.assertEqual(self.m.item["previa"]["tira"]["quadros"], 6)          # três por cena: ainda não é o vídeo
            self.m.aceitar()
            self.espera("pronta", 60)
        r = self.m.item["resultado"]
        v = cv2.VideoCapture(r["principal"])
        quadros, cores = 0, []
        while True:
            leu, q = v.read()
            if not leu:
                break
            quadros += 1
            cores.append(q[10, 10].tolist())
        v.release()
        self.assertAlmostEqual(quadros, 72, delta=1)
        self.assertGreater(cores[-1][2], cores[0][2] + 20)                 # a segunda cena tem outro fundo
        self.assertEqual((r["tira"]["quadros"], len(self.chamadas())), (48, 1))
        self.guardar(r["principal"], r["tira"]["arquivo"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "sem ffmpeg neste PC")
    def test_ffmpeg_e_narracao(self):
        import cv2
        sys.path.insert(0, str(AGENTE / "ilha"))
        import desenhar_midia as d
        import numpy as np
        from PySide6.QtGui import QGuiApplication
        app = QGuiApplication.instance() or QGuiApplication([])
        falas = []

        def faber(pasta, *a):
            return lambda frase: (falas.append(frase) or (np.sin(np.arange(22050) / 20) * 0.3).astype("float32"), 22050)
        (self.tmp / "trabalho").mkdir()
        (self.tmp / "trabalho" / "roteiro.json").write_text(json.dumps({**ROTEIRO, "narracao": [{"em": 0.2, "fala": "Bom dia."}, {"em": 0.4, "fala": "Vamos."}]}), encoding="utf-8")
        t = {"tipo": "video", "fase": "final", "trabalho": str(self.tmp / "trabalho"), "saida": str(self.tmp), "nome": "fala", "marca": "final-1", "largura": 320, "altura": 180,
             "fps": 12, "kb": 48, "duracao": 3, "maximo": 30, "narracao": True, "voz": {}, "ffmpeg": shutil.which("ffmpeg")}
        from voz import fala
        with mock.patch.object(fala, "_faber", faber), mock.patch.object(d, "dizer", lambda **k: None):
            r = d.desenhar(dict(t))
            self.assertEqual((r["aviso"], falas), ("", ["Bom dia.", "Vamos."]))
            v = cv2.VideoCapture(str(self.tmp / "fala.mp4"))
            self.assertAlmostEqual(v.get(cv2.CAP_PROP_FRAME_COUNT), 36, delta=1)
            v.release()
            self.assertIn(b"mp4a", (self.tmp / "fala.mp4").read_bytes())
            r = d.desenhar({**t, "ffmpeg": ""})
            self.assertIn("sem som", r["aviso"])                           # diz, e não finge
        self.assertIn("sem som", r["detalhe"])
        del app

    def test_3d(self):
        import cv2
        self.claude({"escreve": {"modelo.json": json.dumps(MESA)}})
        self.criar("3d", "Mesa", "uma mesa com vaso")
        self.espera("previa")
        self.m.aceitar()
        self.espera("pronta", 60)
        r, pasta = self.m.item["resultado"], Path(self.m.item["pasta"])
        self.assertEqual(sorted(r["arquivos"]), ["mesa-giro.mp4", "mesa.mtl", "mesa.obj", "mesa.png"])
        v = cv2.VideoCapture(r["principal"])
        self.assertAlmostEqual(v.get(cv2.CAP_PROP_FRAME_COUNT), 96, delta=1)
        v.release()
        volta = validar.obj((pasta / "mesa.obj").read_text(encoding="utf-8"), (pasta / "mesa.mtl").read_text(encoding="utf-8"))
        self.assertEqual({p["cor"] for p in volta["pecas"]}, {"#9a6a3a", "#4c7fd9", "#e05a5a"})
        self.guardar(pasta / "mesa.png", r["principal"])

    def test_obj_do_claude(self):
        self.claude({"escreve": {"modelo.obj": CUBO, "modelo.mtl": "newmtl azul\nKd 0.1 0.3 0.9\n"}})
        self.criar("3d", "Cubo", "um cubo azul em obj")
        self.espera("previa")
        from PIL import Image
        with Image.open(self.m.item["previa"]["previa"]) as i:
            r, g, b = i.convert("RGB").getpixel((320, 180))
        self.assertGreater(b, r + 40)


class TesteSkill(Base):
    def setUp(self):
        super().setUp()
        for nome, valor in (("midia", self.m),):
            p = mock.patch.object(contexto_agente, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        self.fichas = [(v, v.set(x)) for v, x in ((contexto_agente.local, True), (contexto_agente.pedido, "cria uma imagem de um gato"), (contexto_agente.nuvem, False))]
        self.addCleanup(lambda: [v.reset(f) for v, f in self.fichas])

    def usar(self, nome, *a, **k):
        return SKILL.funcoes[nome](*a, **k)

    def dizer(self, frase):
        contexto_agente.pedido.set(frase)

    def test_quando_liga(self):
        self.assertIsNone(SKILL.erro)
        for frase, liga in (("cria uma imagem de um gato", True), ("faz um logo pra minha loja", True), ("Gere um vídeo de 10 segundos", True), ("quero um objeto 3d de cadeira", True),
                            ("desenha um dragão", True), ("faz a versão final", True), ("deixa no modo supervisor", True), ("que horas são", False), ("abre o youtube", False),
                            ("cria uma tarefa", False), ("faz um resumo do pdf", False)):
            self.assertEqual(bool(SKILL.quando.search(semAcento(frase))), liga, frase)
        self.assertTrue(set(SKILL.funcoes) <= FORA_DAS_TAREFAS)

    def test_criar(self):
        self.claude({"escreve": {"arte.svg": GATO}}, {"escreve": {"arte.svg": GATO}})
        self.assertIn("stand by", self.usar("criarMidia", "imagem", "um gato", ferramenta="local"))
        self.assertIn("falta dizer", self.usar("criarMidia", "imagem", ""))
        self.assertIn("tipo tem de ser", self.usar("criarMidia", "musica", "um samba"))
        self.assertEqual(self.cartoes, [])
        self.assertIn("Começou", self.usar("criarMidia", "imagem", "um gato"))
        self.assertNotIn("SUPERVISOR", self.cartoes[0]["descricao"])
        self.espera("previa")
        self.dizer("como ficou?")                                          # o modelo quis aprovar sozinho
        self.assertIn("não disse claramente", self.usar("mudarMidia", "final"))
        self.dizer("não gostei, espera")
        self.assertIn("não disse claramente", self.usar("mudarMidia", "final"))
        self.dizer("gostei, faz a final com fundo azul")
        self.assertIn("Começou a versão final", self.usar("mudarMidia", "final", "fundo azul"))
        self.espera("pronta")
        self.assertIn("pronta", self.usar("mudarMidia", "ver"))

    def test_supervisor_so_com_a_frase_dela(self):
        self.claude({"escreve": {"arte.svg": GATO}, "dorme": 1}, {})
        self.usar("criarMidia", "imagem", "um gato no modo supervisor")    # o modelo pôs a palavra; a pessoa, não
        self.assertFalse(self.m.item["supervisor"])
        self.assertIn("só liga quando a pessoa manda", self.usar("mudarMidia", "supervisor"))
        self.dizer("deixa no supervisor")
        self.assertIn("Liguei", self.usar("mudarMidia", "supervisor"))
        self.assertTrue(self.m.item["supervisor"])
        self.usar("mudarMidia", "normal")
        self.assertFalse(self.m.item["supervisor"])

    def test_particular_de_fora_e_fechada(self):
        with mock.patch.dict(SKILL.funcoes["criarMidia"].__globals__, {"trazParticular": lambda texto, pedido: "Rua das Flores" in texto}):
            self.assertIn("algo particular", self.usar("criarMidia", "imagem", "a casa da Rua das Flores"))
        contexto_agente.local.set(False)
        self.assertIn("só quem está neste PC", self.usar("criarMidia", "imagem", "um gato"))
        contexto_agente.local.set(True)
        with mock.patch.object(contexto_agente, "midia", None):
            self.assertIn("ilha não está aberta", self.usar("mudarMidia", "ver"))
        self.assertEqual(self.cartoes, [])


class TesteModal(Base):
    """O modal de verdade, dentro da ilha, sem janela na tela e sem avisos do QML."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtGui import QGuiApplication
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def abrir(self, posicao="esquerda", largura=1920, altura=1040):
        from PySide6.QtCore import QRect
        import ilha
        tela = mock.Mock(primaryScreen=lambda: NS(availableGeometry=lambda: QRect(0, 0, largura, altura)), platformName=lambda: "offscreen")
        p = mock.patch.object(ilha, "QGuiApplication", tela)
        p.start()
        self.addCleanup(p.stop)
        motor, ponte, janela = ilha.criar(self.tmp / "ponte.json")
        self.avisos = []
        motor.warnings.connect(lambda lista: self.avisos.extend(a.toString() for a in lista))
        self.motores = [*getattr(self, "motores", []), motor]
        self.enviados = []
        ponte.enviar = lambda acao, dados=None: self.enviados.append(acao)
        self.addCleanup(janela.close)
        janela.abrir("agente")
        janela.setProperty("fixada", True)
        apps = [{"id": i, "nome": i, "icone": "x", "chave": False, "ligado": False} for i in ("calendario", "email")]
        ponte.recebido.emit("LAYOUT", {"posicao": posicao, "largura": 440 if posicao == "centro" else 300, "altura": 354, "apps": apps})
        return ponte, janela

    def achar(self, item, nome):
        fila = [item.contentItem()]
        while fila:
            i = fila.pop()
            if i.objectName() == nome:
                return i
            fila += i.childItems()
        self.fail(f"não achei {nome}")

    def girar(self, segundos=0.45):
        fim = time.time() + segundos
        while time.time() < fim:
            self.app.processEvents()
            time.sleep(0.01)

    def foto(self, janela, nome):
        self.girar()
        figura = janela.grabWindow()
        self.assertFalse(figura.isNull())
        if CAPTURAS:
            figura.save(str(Path(CAPTURAS) / f"midia_{nome}.png"))
        self.assertEqual(self.avisos, [])

    def mostra(self, ponte, janela, nome):
        ponte.recebido.emit("MIDIA", json.loads(json.dumps(self.m.publico())))
        self.foto(janela, nome)
        return {n: self.achar(janela, n).isVisible() for n in ("midiaAprovar", "midiaAceitar", "midiaAcabar", "midiaContinuar", "midiaParar", "midiaCancelar", "midiaAbrir", "midiaPasta")}

    def clicar(self, janela, nome):
        self.achar(janela, nome).acionado.emit()
        self.girar(0.05)

    def test_o_caminho_todo(self):
        ponte, janela = self.abrir()
        self.assertFalse(self.achar(janela, "midiaPlayer").isVisible())
        largura = janela.width()
        fotografou = []
        self.m.permitir = lambda pedido: fotografou.append(self.mostra(ponte, janela, "1_briefing")) or True
        self.claude({"escreve": {"arte.svg": GATO}, "dorme": 1.5, "lida": 4000}, {"escreve": {"arte.svg": GATO}, "criada": 4000})
        self.criar(estilo="desenho animado")
        self.assertFalse(any(fotografou[0].values()))                      # o sim é no cartão da ilha
        self.assertGreater(janela.width(), largura + 400)
        ate(lambda: self.m._gasto and self.m._gasto > 2000)
        v = self.mostra(ponte, janela, "2_criando")
        self.assertEqual([k for k, x in v.items() if x], ["midiaParar", "midiaCancelar"])
        self.espera("previa")
        v = self.mostra(ponte, janela, "3_previa")
        self.assertEqual([k for k, x in v.items() if x], ["midiaAprovar", "midiaAceitar", "midiaCancelar"])
        self.clicar(janela, "midiaCancelar")
        self.assertNotIn("MIDIA_CANCELAR", self.enviados)                  # o primeiro clique só pergunta
        self.clicar(janela, "midiaAprovar")
        self.assertEqual(self.enviados[-1], "MIDIA_APROVAR")
        self.m.aprovar()
        self.espera("pronta")
        ate(lambda: self.recados and self.recados[-1].startswith("Pronto"))
        cartao = self.cartoesDaConversa[-1]                                # o resultado vai para a conversa, e o modal sai da frente
        self.assertEqual((cartao["estado"], [b["acao"] for b in cartao["botoes"]]), ("pronto", ["CARTAO_ABRIR", "CARTAO_PASTA"]))
        self.assertTrue(cartao["imagem"].startswith("file:///"))
        self.assertFalse(self.m.publico()["visivel"])
        self.m.mostrar()
        v = self.mostra(ponte, janela, "4_pronta")
        self.assertEqual([k for k, x in v.items() if x], ["midiaAbrir", "midiaPasta"])
        for nome, acao in (("midiaAbrir", "MIDIA_ABRIR"), ("midiaPasta", "MIDIA_PASTA"), ("midiaFechar", "MIDIA_FECHAR")):
            self.clicar(janela, nome)
            self.assertEqual(self.enviados[-1], acao)
        self.m.mostrar(False)
        ponte.recebido.emit("MIDIA", self.m.publico())
        self.girar(0.2)
        self.assertEqual((self.achar(janela, "midiaPlayer").isVisible(), janela.width()), (False, largura))

    def test_limite_supervisor_e_video(self):
        ponte, janela = self.abrir(largura=1360, altura=728)
        self.config["midia"]["limites"] = {"video": 6000}
        self.claude({"escreve": {"roteiro.json": json.dumps(ROTEIRO)}, "criada": 2000}, {"escreve": {"nota.json": "{}"}, "criada": 3000, "dorme": 20})
        self.criar("video", "O sol nasce na serra e ilumina a cidade inteira", "o sol nasce atrás de um morro", duracao=3)
        self.espera("previa")
        v = self.mostra(ponte, janela, "5_previa_video")
        self.assertTrue(self.achar(janela, "midiaQuadro").isVisible() and v["midiaAprovar"])
        antes = self.achar(janela, "midiaQuadro").property("n")
        self.girar(1)
        self.assertNotEqual(self.achar(janela, "midiaQuadro").property("n"), antes)        # os quadros andam
        self.m.aprovar()
        self.espera("pausada")
        v = self.mostra(ponte, janela, "6_limite")
        self.assertEqual([k for k, x in v.items() if x], ["midiaAceitar", "midiaAcabar", "midiaContinuar", "midiaCancelar"])
        self.assertIn("Continuar até 12 mil", self.achar(janela, "midiaContinuar").property("texto"))
        self.m.supervisor(True)
        self.m.item["estado"] = "criando"
        self.mostra(ponte, janela, "7_supervisor")
        self.assertTrue(self.achar(janela, "midiaSupervisor").isVisible())
        self.m.item["estado"] = "pausada"
        self.m.aceitar()
        self.espera("pronta", 60)
        self.mostra(ponte, janela, "8_video_pronto")

    def test_cabe_dos_tres_lados(self):
        from PySide6.QtGui import QRegion
        self.claude({"escreve": {"modelo.json": json.dumps(MESA)}})
        self.criar("3d", "Mesa", "uma mesa")
        self.espera("previa")
        for largura, altura in ((1360, 728), (1920, 1040)):
            for posicao in ("esquerda", "centro", "direita"):
                ponte, janela = self.abrir(posicao, largura, altura)
                ponte.recebido.emit("MIDIA", self.m.publico())
                self.foto(janela, f"lado_{posicao}_{largura}")
                a, painel, coluna = (janela.property(n).toRect() for n in ("areaMidia", "painel", "coluna"))
                self.assertFalse(a.intersects(painel) or a.intersects(coluna), (posicao, largura))
                self.assertTrue(a.x() >= 0 and a.right() < largura and a.bottom() < altura and a.y() >= altura // 2, (posicao, a))
                certa = QRegion(painel) + QRegion(coluna) + QRegion(a)     # fora destes três os cliques passam
                ate(lambda: self.app.processEvents() or janela.mask().translated(janela.position()) == certa, 3)
                janela.close()

    def test_externa_e_erros(self):
        ponte, janela = self.abrir()
        self.claude({"escreve": {"arte.svg": SVG % "<script/>"}}, {"escreve": {"arte.svg": SVG % "<image/>"}})
        self.criar()
        self.espera("pausada")
        self.m._nota = ""
        self.mostra(ponte, janela, "9_erro")
        self.assertIn("<image>", self.achar(janela, "midiaMotivo").property("text"))


if __name__ == "__main__":
    unittest.main()
