"""O contrato das skills: o que o modelo lê (instruções, descrições, parâmetros) tem de bater com o que o código faz.
Um modelo pequeno segue o texto ao pé da letra: uma ferramenta citada que não existe vira uma chamada perdida.
Rode na pasta do agente:  python testes/test_skills_contrato.py -v"""
import ast
import inspect
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

AGENTE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENTE))

import contexto_agente  # noqa: E402
from controller import router  # noqa: E402
from model.ia import dispensa, skills  # noqa: E402

PASTA = AGENTE / "skills"
SKILLS = skills.carregarSkills(PASTA)
DO_CEREBRO = {"obterHoraAtual", "abrirSkill"}            # as que não moram numa skill (model/ia/cerebro.py)
NOMES = {n for s in SKILLS for n in s.funcoes} | DO_CEREBRO
CAMELO = re.compile(r"(?<![\w./\\-])[a-z]+(?:[A-Z][A-Za-z0-9]*)+(?!\w|[./\\-]\w)")
TIPOS = {"string", "integer", "number", "boolean", "array", "object"}


def parametros(descricao):
    return descricao["function"]["parameters"]


def textos(valor):
    """Todos os textos de uma descrição, também os que estão dentro dos parâmetros."""
    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, dict):
        for chave, v in valor.items():
            if chave not in ("enum", "required"):
                yield from textos(v)
    elif isinstance(valor, list):
        for v in valor:
            yield from textos(v)


class TestContrato(unittest.TestCase):
    def test_nomes_de_arquivos_tambem_nao_vao_para_a_nuvem(self):
        self.assertLessEqual({"lerArquivo", "listarArquivos"}, contexto_agente.DE_VISAO)

    def test_toda_skill_carrega(self):
        self.assertEqual({s.nome: s.erro for s in SKILLS if s.erro}, {})
        pastas = {p.name for p in PASTA.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))}
        self.assertEqual({s.nome for s in SKILLS}, pastas)
        self.assertEqual([s.nome for s in SKILLS if not s.descricao], [], "falta a primeira linha: # SKILL — nome: frase")

    def test_nenhum_nome_repetido(self):
        vezes = Counter([f["function"]["name"] for s in SKILLS for f in s.ferramentas] + sorted(DO_CEREBRO))
        self.assertEqual([n for n, q in vezes.items() if q > 1], [])

    def test_os_parametros_batem_com_a_funcao(self):
        erros = []
        for s in SKILLS:
            for f in s.ferramentas:
                nome, p = f["function"]["name"], parametros(f)
                props, obrig = p["properties"], p.get("required", [])
                funcao = inspect.signature(s.funcoes[nome]).parameters
                erros += [f"{nome}: '{x}' está na descrição, e não na função" for x in props if x not in funcao]
                erros += [f"{nome}: '{x}' é obrigatório, e não está descrito" for x in obrig if x not in props]
                erros += [f"{nome}: a função exige '{x}', e a descrição não diz" for x, a in funcao.items()
                          if a.default is a.empty and x not in obrig]
                erros += [f"{nome}: '{x}' sem tipo conhecido" for x, d in props.items() if d.get("type") not in TIPOS]
                erros += [f"{nome}: a lista '{x}' não diz do quê" for x, d in props.items() if d.get("type") == "array" and "items" not in d]
                erros += [f"{nome}: o padrão de '{x}' não está nas opções" for x, d in props.items()
                          if d.get("enum") and x in funcao and funcao[x].default not in (funcao[x].empty, None, "", *d["enum"])]
                if p.get("type") != "object" or p.get("additionalProperties") is not False or not f["function"].get("description", "").strip():
                    erros.append(f"{nome}: falta type, additionalProperties=False ou a descrição")
        self.assertEqual(erros, [])

    def test_as_ferramentas_citadas_existem(self):
        """Nas instruções e nas descrições, um nomeAssim é uma ferramenta ou um parâmetro da própria skill."""
        erros = []
        for s in SKILLS:
            dela = {x for f in s.ferramentas for x in parametros(f)["properties"]}
            opcoes = {str(o) for f in s.ferramentas for d in parametros(f)["properties"].values() for o in d.get("enum", ())}
            for texto in [s.instrucoes, *textos([[f["function"]["description"], parametros(f)] for f in s.ferramentas])]:
                erros += [f"{s.nome}: {x}" for x in CAMELO.findall(texto) if x not in NOMES | dela | opcoes | {"camelCase"}]
        self.assertEqual(erros, [])

    def test_as_respostas_citam_ferramentas_que_existem(self):
        """Os textos do código que mandam usar outra ferramenta: "use X", "chame X", "com X"."""
        erros = []
        for arquivo in [*PASTA.glob("*/skill.py"), *(PASTA / "_comum").glob("*.py")]:
            for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
                if isinstance(no, ast.Constant) and isinstance(no.value, str):
                    citadas = re.findall(rf"\b(?:[Uu]se|[Cc]hame|com|próximo passo é|desfazer:|tirar:) ({CAMELO.pattern})", no.value)
                    erros += [f"{arquivo.parent.name}: {x}" for x in citadas if x not in NOMES]
        self.assertEqual(erros, [])

    def test_as_skills_citadas_existem(self):
        nomes, erros = {s.nome for s in SKILLS}, []
        for s in SKILLS:
            erros += [f"{s.nome}: {x}" for x in re.findall(r"\b(?:da|a|\()\s*skill ([a-z_]+)\b", s.instrucoes)
                      if x not in nomes and x not in ("de", "do", "da")]
        self.assertEqual(erros, [])

    def test_as_listas_de_permissao_citam_o_que_existe(self):
        """Um nome trocado aqui abriria para a nuvem uma ferramenta que deveria ficar neste PC."""
        for nome, lista in (("DE_VISAO", contexto_agente.DE_VISAO), ("SO_LOCAL", contexto_agente.SO_LOCAL), ("DE_FORA", contexto_agente.DE_FORA),
                            ("FORA_DAS_TAREFAS", router.FORA_DAS_TAREFAS)):
            self.assertEqual(set(lista) - NOMES, set(), nome)
        self.assertEqual(dispensa.DAQUI - {s.nome for s in SKILLS}, set(), "dispensa.DAQUI")


if __name__ == "__main__":
    unittest.main()
