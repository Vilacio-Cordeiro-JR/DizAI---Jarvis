"""Testes das skills do agente. Rode na pasta do projeto:  python testes/test_skills.py -v"""
import json
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path

AGENTE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENTE))

from model.ia import skills  # noqa: E402
from model.ia.cerebro import Cerebro  # noqa: E402

NS = types.SimpleNamespace

SKILL_PY = '''
INSTRUCOES = "Use dobrar para dobrar números."
def dobrar(numero):
    return numero * 2
FERRAMENTAS = [{"type": "function", "function": {"name": "dobrar", "description": "dobra",
    "parameters": {"type": "object", "properties": {"numero": {"type": "number"}}, "required": ["numero"]}}}]
'''


class ClienteFalso:
    """Pede a ferramenta indicada na 1ª chamada e devolve o resultado dela como texto na 2ª."""

    def __init__(self, ferramenta, argumentos):
        self.ferramenta, self.argumentos, self.chamadas = ferramenta, argumentos, []
        self.chat = NS(completions=self)

    def create(self, **kw):
        self.chamadas.append(kw)
        if len(self.chamadas) == 1:
            tc = NS(id="t1", function=NS(name=self.ferramenta, arguments=json.dumps(self.argumentos)))
            return NS(choices=[NS(message=NS(content=None, tool_calls=[tc]))])
        return NS(choices=[NS(message=NS(content="resultado " + kw["messages"][-1]["content"], tool_calls=None))])


class TestSkills(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.pasta = self.base / "skills"
        self.pasta.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def _arquivo(self, nome, conteudo):
        p = self.base / nome
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(conteudo, encoding="utf-8")
        return p

    def test_skill_de_exemplo_calculadora(self):
        nomes = [s.nome for s in skills.carregarSkills(AGENTE / "skills")]
        self.assertIn("calculadora", nomes)
        c = Cerebro(cliente=ClienteFalso("calcular", {"expressao": "12*3 + 4/2"}))
        self.assertIn("calcular", [f["function"]["name"] for f in c.ferramentas()])
        self.assertEqual(c.conversar(1, "ana", "quanto é 12*3+4/2?"), "resultado 38")
        self.assertIn("Skill calculadora", c.historicos[1][0]["content"])

    def test_calculadora_rejeita_codigo(self):
        calc = [s for s in skills.carregarSkills(AGENTE / "skills") if s.nome == "calculadora"][0]
        self.assertIn("Erro", calc.funcoes["calcular"]("__import__('os').system('x')"))
        self.assertIn("divisão por zero", calc.funcoes["calcular"]("1/0"))

    def test_conta_de_contar_nao_liga_a_calculadora(self):
        c = Cerebro(cliente=ClienteFalso("calcular", {}))
        for frase, liga in (("me conta uma curiosidade sobre gatos", False), ("conta mais sobre isso", False), ("conta como foi", False),
                            ("me conte outra piada", False), ("conta-me tudo", False), ("faz a conta pra mim", True),
                            ("conta de 3 vezes 4", True), ("Quanto dá isso?", True), ("soma as contas do mês", True)):
            skill = "calculadora" in c.skillsParaConversa([{"role": "user", "content": f"ana: {frase}"}])
            self.assertEqual(skill, liga, frase)
        self.assertFalse(c.pedeFerramenta("me conta uma curiosidade sobre gatos"))      # não pensa à toa

    def test_importar_py(self):
        nome = skills.importarSkill(self._arquivo("dobro.py", SKILL_PY), self.pasta)
        self.assertEqual(nome, "dobro")
        self.assertTrue((self.pasta / "dobro" / "skill.py").exists())
        s = skills.carregarSkills(self.pasta)[0]
        self.assertIsNone(s.erro)
        self.assertEqual(s.funcoes["dobrar"](21), 42)

    def test_importar_md(self):
        skills.importarSkill(self._arquivo("educado.md", "Sempre diga por favor."), self.pasta)
        s = skills.carregarSkills(self.pasta)[0]
        self.assertEqual((s.nome, s.instrucoes, s.funcoes), ("educado", "Sempre diga por favor.", {}))

    def test_importar_pasta(self):
        self._arquivo("minha skill/skill.py", SKILL_PY)
        self._arquivo("minha skill/SKILL.md", "Texto do md.")
        nome = skills.importarSkill(self.base / "minha skill", self.pasta)
        self.assertEqual(nome, "minha_skill")
        s = skills.carregarSkills(self.pasta)[0]
        self.assertIn("Texto do md.", s.instrucoes)
        self.assertIn("Use dobrar", s.instrucoes)

    def test_importar_zip_com_pasta_e_sem_pasta(self):
        z1 = self.base / "qualquer.zip"
        with zipfile.ZipFile(z1, "w") as z:
            z.writestr("dobro/skill.py", SKILL_PY)
            z.writestr("dobro/SKILL.md", "md")
        self.assertEqual(skills.importarSkill(z1, self.pasta), "dobro")
        z2 = self.base / "solto.zip"
        with zipfile.ZipFile(z2, "w") as z:
            z.writestr("SKILL.md", "só instruções")
        self.assertEqual(skills.importarSkill(z2, self.pasta), "solto")
        self.assertEqual(sorted(s.nome for s in skills.carregarSkills(self.pasta)), ["dobro", "solto"])

    def test_zip_com_caminho_inseguro_e_recusado(self):
        z1 = self.base / "mal.zip"
        with zipfile.ZipFile(z1, "w") as z:
            z.writestr("SKILL.md", "x")
            z.writestr("../fora.txt", "x")
        with self.assertRaises(ValueError):
            skills.importarSkill(z1, self.pasta)
        self.assertFalse((self.base / "fora.txt").exists())

    def test_importar_uma_ruim_nao_apaga_a_que_funciona(self):
        skills.importarSkill(self._arquivo("boa.md", "instruções"), self.pasta)
        with zipfile.ZipFile(self.base / "boa.zip", "w") as z:
            z.writestr("SKILL.md", "x")
            z.writestr("../fora.txt", "x")
        with self.assertRaises(ValueError):
            skills.importarSkill(self.base / "boa.zip", self.pasta)
        self.assertEqual([(s.nome, s.instrucoes) for s in skills.carregarSkills(self.pasta)], [("boa", "instruções")])
        self.assertEqual([p.name for p in self.pasta.iterdir()], ["boa"])

    def test_skill_com_erro_nao_derruba_as_outras(self):
        skills.importarSkill(self._arquivo("quebrada.py", "isso nao e python ("), self.pasta)
        skills.importarSkill(self._arquivo("ok.md", "ok"), self.pasta)
        res = {s.nome: s for s in skills.carregarSkills(self.pasta)}
        self.assertIn("SyntaxError", res["quebrada"].erro)
        self.assertIsNone(res["ok"].erro)

    def test_ferramenta_sem_funcao_vira_erro(self):
        sem = SKILL_PY.replace("def dobrar", "def outra")
        skills.importarSkill(self._arquivo("sem.py", sem), self.pasta)
        self.assertIn("não tem função", skills.carregarSkills(self.pasta)[0].erro)

    def test_recarregar_sem_reiniciar_mantem_historico(self):
        c = Cerebro(cliente=ClienteFalso("dobrar", {"numero": 5}), pastaSkills=self.pasta)
        self.assertEqual([f["function"]["name"] for f in c.ferramentas()], ["obterHoraAtual"])
        c.conversar(1, "ana", "oi")  # sem a skill: "Ferramenta não cadastrada."
        self.assertEqual(c.historicos[1][3]["content"], "Ferramenta não cadastrada.")
        skills.importarSkill(self._arquivo("dobro.py", SKILL_PY), self.pasta)
        c.recarregarSkills()
        self.assertIn("dobrar", c.funcoesDasSkills)
        self.assertIn("Use dobrar", c.historicos[1][0]["content"])
        self.assertEqual(len(c.historicos[1]), 5)
        c.clienteDaAPI = ClienteFalso("dobrar", {"numero": 5})
        self.assertEqual(c.conversar(1, "ana", "dobra 5"), "resultado 10")

    def test_reimportar_substitui_e_recarrega_codigo_novo(self):
        skills.importarSkill(self._arquivo("dobro.py", SKILL_PY), self.pasta)
        skills.importarSkill(self._arquivo("dobro.py", SKILL_PY.replace("numero * 2", "numero * 3")), self.pasta)
        self.assertEqual(skills.carregarSkills(self.pasta)[0].funcoes["dobrar"](2), 6)

    def test_ferramenta_repetida_e_ignorada(self):
        hora = SKILL_PY.replace('"dobrar"', '"obterHoraAtual"').replace("def dobrar", "def obterHoraAtual")
        skills.importarSkill(self._arquivo("hora.py", hora), self.pasta)
        c = Cerebro(cliente=ClienteFalso("x", {}), pastaSkills=self.pasta)
        self.assertEqual(len(c.ferramentas()), 1)
        self.assertIn("repetida", c.skills[0].erro)

    def test_erro_dentro_da_ferramenta_volta_como_texto(self):
        skills.importarSkill(self._arquivo("dobro.py", SKILL_PY), self.pasta)
        c = Cerebro(cliente=ClienteFalso("dobrar", {"errado": 1}), pastaSkills=self.pasta)
        self.assertIn("Erro na ferramenta dobrar", c.conversar(1, "ana", "x"))

    def test_formato_invalido(self):
        with self.assertRaises(ValueError):
            skills.importarSkill(self._arquivo("x.txt", "a"), self.pasta)


if __name__ == "__main__":
    unittest.main()
