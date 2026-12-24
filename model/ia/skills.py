# SKILLS DO AGENTE — cada skill é uma pasta dentro de skills/
#
#   skills/<nome>/SKILL.md   instruções extras para a IA (opcional)
#   skills/<nome>/skill.py   ferramentas no molde do minicurso (opcional):
#       INSTRUCOES = "..."               (opcional, somado às instruções)
#       QUANDO = r"clima|chuv"            (opcional: a skill só vai para o modelo quando a conversa tem uma destas
#                                         palavras, sem acentos. Sem QUANDO, vai sempre. Menos texto = mais rápido)
#       FERRAMENTAS = [ {descrição no formato da OpenAI}, ... ]
#       def nomeDaFerramenta(argumentos): ...   (uma função com o mesmo "name")
#
# Importar aceita: uma pasta, um .zip (com a pasta ou os arquivos na raiz),
# um .py (vira skill.py) ou um .md (vira SKILL.md).
# Atenção: um skill.py é código Python e roda com as permissões do agente.

import importlib.util
import re
import shutil
import sys
import zipfile
from pathlib import Path

from model import arquivo as disco

PASTA_SKILLS = Path(__file__).resolve().parents[2] / "skills"


def parametros(props, obrig):
    """Os parâmetros de uma ferramenta no formato da OpenAI, para os skill.py."""
    return {"type": "object", "properties": props, "required": obrig, "additionalProperties": False}


class Skill:
    def __init__(self, nome, pasta):
        self.nome = nome
        self.pasta = pasta
        self.descricao = ""     # uma frase, para o painel: a primeira linha do skill.py, "# SKILL — nome: frase"
        self.instrucoes = ""
        self.ferramentas = []   # descrições (formato OpenAI)
        self.funcoes = {}       # nome da ferramenta -> função Python
        self.quando = None      # expressão que liga a skill; None = sempre ligada
        self.erro = None

    def resumo(self):
        if self.erro:
            return f"{self.nome}: ERRO — {self.erro}"
        nomes = ", ".join(self.funcoes) or "sem ferramentas"
        return f"{self.nome}: {nomes}" + (" + instruções" if self.instrucoes else "")


def _nomeValido(texto):
    nome = re.sub(r"[^0-9A-Za-z_\-]", "_", texto.strip()).strip("_-")
    if not nome:
        raise ValueError("nome de skill inválido")
    return nome


def _carregarUma(pasta):
    skill = Skill(pasta.name, pasta)
    try:
        md = pasta / "SKILL.md"
        if md.exists():
            skill.instrucoes = md.read_text(encoding="utf-8").strip()
            frases = (linha.strip() for linha in skill.instrucoes.splitlines())
            skill.descricao = next((x for x in frases if x and not x.startswith(("#", "---", "name:"))), "").removeprefix("description:").strip()
        py = pasta / "skill.py"
        if py.exists():
            primeira = py.read_text(encoding="utf-8-sig").partition("\n")[0]
            if primeira.startswith("# SKILL") and ":" in primeira:
                frase = primeira.partition(":")[2].strip()
                skill.descricao = frase[:1].upper() + frase[1:]
            nomeModulo = f"skill_{_nomeValido(pasta.name)}"
            sys.modules.pop(nomeModulo, None)          # recarrega sempre do disco
            spec = importlib.util.spec_from_file_location(nomeModulo, py)
            modulo = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(modulo)
            extra = getattr(modulo, "INSTRUCOES", "").strip()
            if extra:
                skill.instrucoes = (skill.instrucoes + "\n" + extra).strip()
            quando = getattr(modulo, "QUANDO", None)
            skill.quando = re.compile(rf"\b(?:{quando})") if quando else None
            for descricao in getattr(modulo, "FERRAMENTAS", []):
                nome = descricao["function"]["name"]
                funcao = getattr(modulo, nome, None)
                if not callable(funcao):
                    raise ValueError(f"a ferramenta '{nome}' não tem função com o mesmo nome em skill.py")
                skill.ferramentas.append(descricao)
                skill.funcoes[nome] = funcao
        if not skill.instrucoes and not skill.funcoes:
            raise ValueError("a pasta não tem SKILL.md nem skill.py")
    except (Exception, SystemExit) as erro:         # um script importado pode chamar sys.exit(), e isso fecharia o agente
        skill.erro = f"{type(erro).__name__}: {erro}"
        skill.ferramentas, skill.funcoes = [], {}
    return skill


def carregarSkills(pasta=PASTA_SKILLS):
    """Lê todas as skills da pasta. Uma skill com erro não derruba as outras."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    skills = []
    for sub in sorted(pasta.iterdir(), key=lambda p: p.name.lower()):
        if sub.is_dir() and not sub.name.startswith((".", "_")):
            skills.append(_carregarUma(sub))
    return skills


def importarSkill(origem, pasta=PASTA_SKILLS, substituir=True):
    """Copia uma skill (pasta, .zip, .py ou .md) para skills/<nome>/ e devolve o nome."""
    origem = Path(origem)
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    if not origem.exists():
        raise FileNotFoundError(f"não encontrei {origem}")

    ext = origem.suffix.lower()
    nome = nomeDaImportada(origem)
    destino = pasta / nome
    if destino.exists():
        if not substituir:
            raise FileExistsError(f"a skill '{nome}' já existe")

    nova = pasta / f".nova_{nome}"         # com ponto, não é carregada. A antiga só sai depois de a nova estar inteira
    velha = pasta / f".velha_{nome}"
    shutil.rmtree(nova, ignore_errors=True)
    try:
        if origem.is_dir():
            shutil.copytree(origem, nova, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        elif ext == ".zip":
            _extrairZip(origem, nova)
        elif ext == ".py":
            nova.mkdir()
            shutil.copy2(origem, nova / "skill.py")
        elif ext == ".md":
            nova.mkdir()
            shutil.copy2(origem, nova / "SKILL.md")
        else:
            raise ValueError("formato não suportado: use uma pasta, .zip, .py ou .md")
        shutil.rmtree(velha, ignore_errors=True)
        if destino.exists():
            disco._insistir(lambda: destino.replace(velha))
        try:
            disco._insistir(lambda: nova.replace(destino))
        except OSError:                    # o OneDrive segurou a pasta: a antiga volta para o lugar
            if velha.exists():
                disco._insistir(lambda: velha.replace(destino))
            raise
    finally:
        shutil.rmtree(nova, ignore_errors=True)
        if destino.exists():
            shutil.rmtree(velha, ignore_errors=True)
    return nome


def nomeDaImportada(origem):
    """O nome da pasta que a skill vai ganhar em skills/."""
    origem = Path(origem)
    nome = _nomeValido(origem.name if origem.is_dir() else origem.stem)
    return (_nomeDoZip(origem) if origem.suffix.lower() == ".zip" and origem.is_file() else None) or nome


def _nomeDoZip(arquivo):
    """Se o zip tem uma única pasta na raiz, usa o nome dela."""
    with zipfile.ZipFile(arquivo) as z:
        raizes = {n.split("/")[0] for n in z.namelist() if n.strip("/")}
        if len(raizes) == 1 and any("/" in n for n in z.namelist()):
            return _nomeValido(raizes.pop())
    return None


def _extrairZip(arquivo, destino):
    with zipfile.ZipFile(arquivo) as z:
        nomes = [n for n in z.namelist() if n.strip("/") and "__pycache__" not in n]
        raizes = {n.split("/")[0] for n in nomes}
        prefixo = raizes.pop() + "/" if len(raizes) == 1 and any("/" in n for n in nomes) else ""
        destino.mkdir(parents=True)
        base = destino.resolve()
        for n in nomes:
            relativo = n[len(prefixo):] if prefixo else n
            if not relativo or n.endswith("/"):
                continue
            alvo = (destino / relativo).resolve()
            if base not in alvo.parents:   # proteção contra "../" no zip
                raise ValueError(f"caminho inseguro no zip: {n}")
            alvo.parent.mkdir(parents=True, exist_ok=True)
            with z.open(n) as src, open(alvo, "wb") as dst:
                shutil.copyfileobj(src, dst)
