"""Testes do catálogo do ecc (skills/catalogo_ecc). Nada é baixado nem executado, e os guias vão para uma pasta temporária.
Rode na pasta do projeto:  python testes/test_catalogo_ecc.py -v"""
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENTE))

import contexto_agente  # noqa: E402
from model.ia import skills  # noqa: E402
from model.texto import semAcento  # noqa: E402

SKILL = skills._carregarUma(AGENTE / "skills" / "catalogo_ecc")
if SKILL.erro:
    raise SystemExit(f"a skill não carregou: {SKILL.erro}")
G = SKILL.funcoes["buscarNoEcc"].__wrapped__.__globals__         # o módulo de verdade, para trocar as pastas
from _comum import controle  # noqa: E402


class Teste(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        self.perguntas, self.resposta = [], True
        for p in (mock.patch.dict(G, {"ATIVOS": self.pasta / "guias", "DA_CODAR": self.pasta / "codar", "CODAR": self.pasta / "codar"}),
                  mock.patch.object(controle, "ARQUIVO_LOG", self.pasta / "log"), mock.patch.object(controle.cidades, "PASTA_DADOS", self.pasta),
                  mock.patch.object(controle, "_confirmador", self.confirmar)):
            p.start()
            self.addCleanup(p.stop)
        ficha = contexto_agente.local.set(True)
        self.addCleanup(contexto_agente.local.reset, ficha)

    def confirmar(self, pergunta):
        self.perguntas.append(pergunta)
        return self.resposta

    def usar(self, nome, *a, **k):
        return SKILL.funcoes[nome](*a, **k)

    def guias(self):
        return sorted(p.name for p in (self.pasta / "guias").glob("*"))

    def test_catalogo_inteiro(self):
        itens = G["_catalogo"]()["itens"]
        self.assertGreater(len(itens), 600)
        self.assertEqual(len({i["id"] for i in itens}), len(itens))
        with zipfile.ZipFile(AGENTE / "skills" / "catalogo_ecc" / "textos.zip") as z:
            self.assertEqual(set(z.namelist()) - {"LICENSE"}, {f"{i['tipo']}/{i['nome']}.md" for i in itens if "sha" in i})
        for i in itens:
            self.assertTrue(i["pt"] and i["grupo"] in G["GRUPOS"] and i["valor"] in G["VALOR"] and i["tipo"] in G["TIPOS"], i["id"])
            if "sha" in i:
                G["_texto"](i)                       # o texto é o mesmo que foi auditado
            else:
                self.assertIn("soVer", i)

    def test_busca(self):
        for assunto, esperado in (("testes em C#", "skill:csharp-testing"), ("testes em Python", "skill:python-testing"), ("segurança", "security"),
                                  ("instalador para Windows", "skill:generating-python-installer"), ("banco de dados", "database-migrations"),
                                  ("Cloudflare", "mcp:cloudflare"), ("deixar mais rápido", "agente:performance-optimizer"), ("servidor MCP", "skill:mcp-server-patterns"),
                                  ("gastar menos tokens", "cost-aware-llm-pipeline"), ("voz em tempo real", "skill:latency-critical-systems")):
            r = self.usar("buscarNoEcc", assunto)
            self.assertIn(esperado, r, assunto)
            self.assertLessEqual(r.count("\n- ") + 1, 8)
        self.assertIn("não tem nada", self.usar("buscarNoEcc", "jardinagem"))
        self.assertIn("Grupos", self.usar("buscarNoEcc"))
        self.assertIn("hook:", self.usar("buscarNoEcc", tipo="hook"))
        self.assertIn("Tipo deve ser", self.usar("buscarNoEcc", "x", "nada"))

    def test_ver(self):
        r = self.usar("verItemDoEcc", "stop:session-end")
        self.assertIn("Risco", r)
        self.assertIn("Só consulta", r)
        self.assertIn("Use o id", self.usar("verItemDoEcc", "issue-review"))
        self.assertIn("não há", self.usar("verItemDoEcc", "../../segredo"))
        self.assertIn("Parte 1 de", self.usar("verItemDoEcc", "skill:python-testing", 1))
        self.assertIn("só tem", self.usar("verItemDoEcc", "skill:python-testing", 99))
        self.assertIn("verItemDoEcc", contexto_agente.DE_FORA)

    def test_ativar_e_desativar(self):
        self.assertIn("quando a skill codar estiver instalada", self.usar("ativarItemDoEcc", "python-testing"))
        self.assertEqual(self.guias(), ["ecc-skill-python-testing.md"])
        self.assertIn("python-testing", self.perguntas[0])
        self.assertIn("Pontos de atenção", self.perguntas[0])
        self.assertIn("já está ativo", self.usar("ativarItemDoEcc", "python-testing"))
        self.assertIn("[ativo]", self.usar("guiasAtivosDoEcc"))
        self.assertIn("Desativei", self.usar("desativarItemDoEcc", "python-testing"))
        self.assertEqual((self.guias(), len(self.perguntas)), ([], 1))

    def test_negado_ou_sem_painel_nao_grava(self):
        self.resposta = False
        self.assertIn("Não fiz", self.usar("ativarItemDoEcc", "python-testing"))
        with mock.patch.object(controle, "_confirmador", None):
            self.assertIn("Não fiz", self.usar("ativarItemDoEcc", "python-testing"))
        self.assertEqual(self.guias(), [])

    def test_quem_fala_pelo_servidor_nao_ativa(self):
        ficha = contexto_agente.local.set(False)
        self.addCleanup(contexto_agente.local.reset, ficha)
        self.assertIn("só quem está neste PC", self.usar("ativarItemDoEcc", "python-testing"))
        self.assertIn("só quem está neste PC", self.usar("desativarItemDoEcc", "python-testing"))
        self.assertEqual(self.perguntas, [])

    def test_hooks_nunca_sao_ativados(self):
        itens = G["_catalogo"]()["itens"]
        fechados = [i for i in itens if i["tipo"] in ("hook", "mcp", "resto") or i["grupo"] in ("ecc", "crip") or i["nome"] in
                    ("gateguard", "delivery-gate", "continuous-learning-v2", "hookify", "plankton-code-quality")]
        self.assertGreater(len(fechados), 100)
        for i in fechados:
            self.assertIn("só para consulta", self.usar("ativarItemDoEcc", i["id"]), i["id"])
        self.assertEqual((self.perguntas, self.guias()), ([], []))

    def test_nao_apaga_guia_editado_nem_ativa_texto_trocado(self):
        self.usar("ativarItemDoEcc", "python-testing")
        alvo = self.pasta / "guias" / "ecc-skill-python-testing.md"
        alvo.write_text(alvo.read_text(encoding="utf-8") + "minha nota\n", encoding="utf-8")
        self.assertIn("foi editado", self.usar("desativarItemDoEcc", "python-testing"))
        self.assertTrue(alvo.exists())
        item = next(i for i in G["_catalogo"]()["itens"] if i["id"] == "skill:api-design")
        with mock.patch.dict(item, {"sha": "0" * 64}):
            self.assertIn("mudou depois da auditoria", self.usar("ativarItemDoEcc", "api-design"))

    def test_o_que_a_codar_ja_trouxe(self):
        (self.pasta / "codar").mkdir()
        (self.pasta / "codar" / "python-testing.md").write_text("x", encoding="utf-8")
        self.assertIn("já vem na skill codar", self.usar("buscarNoEcc", "testes em Python"))
        self.assertIn("Não precisa", self.usar("ativarItemDoEcc", "python-testing"))

    def test_quando_liga(self):
        for frase, liga in (("o que o ecc tem para testes?", True), ("o que o E.C.C. tem de segurança", True), ("mostra o catálogo de guias", True),
                            ("ativa um guia de programação", True), ("abre o catálogo da loja", False), ("programa a função de login", False)):
            self.assertEqual(bool(SKILL.quando.search(semAcento(frase))), liga, frase)
        self.assertFalse(re.search(r"http", SKILL.instrucoes))


if __name__ == "__main__":
    unittest.main()
