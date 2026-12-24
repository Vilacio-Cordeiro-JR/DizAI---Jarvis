# SKILL — documentos: escrever um documento em PDF, texto ou Markdown e salvar em Documentos\Jarvis. Sem Word.
# O PDF é feito pelo Qt num processo à parte (pdf.py). Segurança em skills/_comum/controle.py.

import ctypes
import json
import os
import re
import subprocess
import sys
import unicodedata
import uuid
from importlib.util import find_spec
from itertools import count
from pathlib import Path

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _comum import controle  # noqa: E402

FORMATOS = ("pdf", "txt", "md")
MAX_DOCUMENTO, MAX_NOME = 100_000, 80
ESPERA_PDF = 60
RESERVADOS = re.compile(r"(?:con|prn|aux|nul|conin\$|conout\$|com[\d¹²³]|lpt[\d¹²³])\s*(?:\.|$)", re.I)      # nomes que o Windows não aceita
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _pasta():
    """Documentos\\Jarvis, no lugar em que o Windows diz que Documentos está (pode ser no OneDrive)."""
    documentos = Path.home() / "Documents"
    if sys.platform == "win32":
        qual = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID("FDD39AD0-238F-46AF-ADB4-6C85480369C7").bytes_le)
        caminho = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(qual), 0, None, ctypes.byref(caminho)) == 0:
            documentos = Path(caminho.value)
        ctypes.windll.ole32.CoTaskMemFree(caminho)
    return documentos / "Jarvis"


def _nome(titulo):
    """O título como nome de arquivo: sem barras, sinais proibidos, caracteres invisíveis nem nomes reservados."""
    nome = "".join(" " if c in '<>:"/\\|?*' or unicodedata.category(c)[0] in "CZ" else c for c in unicodedata.normalize("NFC", titulo))
    nome = " ".join(nome.split()).strip(". ")[:MAX_NOME].strip(". ") or "Documento"
    return f"Documento {nome}" if RESERVADOS.match(nome) else nome


def _semMarcas(texto):
    """Markdown -> texto simples, para o .txt: tira os sinais de título, negrito e citação."""
    texto = re.sub(r"^ {0,3}(?:#{1,6}|>) +", "", texto, flags=re.M)
    return re.sub(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1", r"\2", texto)


def _gerarPdf(titulo, texto, saida):
    # a plataforma "offscreen" do Qt não acha as fontes do Windows
    ambiente = {**os.environ, **({"QT_QPA_PLATFORM": "windows"} if sys.platform == "win32" else {})}
    try:
        r = subprocess.run([sys.executable, str(Path(__file__).with_name("pdf.py")), str(saida)], env=ambiente, timeout=ESPERA_PDF,
                           input=json.dumps({"titulo": titulo, "texto": texto}).encode(), capture_output=True, creationflags=SEM_JANELA)
    except subprocess.TimeoutExpired:
        raise controle.Bloqueado("o PDF demorou demais para ficar pronto") from None
    if r.returncode or not saida.is_file() or not saida.stat().st_size:
        controle.registrar(f"ERRO no PDF: {r.stderr.decode('utf-8', 'replace').strip()[-300:]}")
        raise controle.Bloqueado("não consegui gerar o PDF. Ofereça salvar em txt")


def _guardar(tmp, pasta, nome, formato):
    """Dá o nome final ao arquivo pronto. O rename do Windows recusa um nome que já existe: nunca grava por cima."""
    for n in count(1):
        alvo = pasta / (f"{nome}.{formato}" if n == 1 else f"{nome} ({n}).{formato}")
        if alvo.exists():
            continue
        try:
            os.rename(tmp, alvo)
            return alvo
        except FileExistsError:
            continue


def _abrir(caminho):
    try:
        if caminho.suffix == ".md":         # o Windows não tem programa para .md
            subprocess.Popen(["notepad.exe", str(caminho)])
        else:
            os.startfile(str(caminho))
        return True
    except OSError:
        return False


def criarDocumento(titulo, texto, formato="pdf"):
    titulo, texto = " ".join(str(titulo or "").split()), str(texto or "").strip()
    formato = str(formato or "pdf").lower().strip(" .")
    if formato not in FORMATOS:
        return "Não fiz: só crio pdf, txt ou md. Word (.docx) não dá neste PC: ofereça PDF."
    if not texto:
        return "Não fiz: faltou o texto. Escreva o documento inteiro no parâmetro texto."
    if len(texto) > MAX_DOCUMENTO:
        return f"Não fiz: texto longo demais (máximo {MAX_DOCUMENTO} caracteres). Divida em partes."
    if formato == "pdf" and not find_spec("PySide6"):
        return "Não fiz: falta o PySide6, que faz o PDF. Ofereça salvar em txt."
    if titulo and not re.match(r"#{1,2} ", texto):
        texto = f"# {titulo}\n\n{texto}"

    def acao(_):
        pasta, nome = _pasta(), _nome(titulo)
        pasta.mkdir(parents=True, exist_ok=True)
        tmp = pasta / f"{uuid.uuid4().hex}.tmp"
        try:
            if formato == "pdf":
                _gerarPdf(titulo or nome, texto, tmp)
            else:
                tmp.write_text((_semMarcas(texto) if formato == "txt" else texto) + "\n", encoding="utf-8")
            alvo = _guardar(tmp, pasta, nome, formato)
        finally:
            tmp.unlink(missing_ok=True)
        return f"Documento salvo em {alvo}" + (" e aberto na tela." if _abrir(alvo) else ". Não consegui abrir: a pessoa pode abrir pela pasta.")
    return controle.executar(f"criar o documento '{titulo[:MAX_NOME]}' ({formato})", acao, precisaGui=False)


INSTRUCOES = """Para criar um documento, relatório, carta ou currículo, use criarDocumento com o texto COMPLETO e pronto no parâmetro texto, em Markdown
(títulos com #, listas, **negrito**, tabelas). Não deixe partes para depois nem campos vagos: pergunte antes o que for essencial.
O formato é pdf, salvo se a pessoa pedir txt ou md. Não há Word neste PC: nunca prometa .docx; ofereça PDF.
Depois diga só que salvou e onde, em uma frase. Não leia o documento em voz alta nem repita o texto na resposta."""

# palavras que ligam esta skill (ver skills.py)
QUANDO = (r"documento|pdf\b|relatorio|carta\b|curriculo|contrato\b|markdown|docx?\b|word\b|arquivo (?:de texto|txt|md)\b|txt\b"
          r"|(?:escrev\w*|redij\w*|redig\w*|cri[ae]r?|ger[ae]r?|faz|faca|fazer)\b.{0,60}\b(?:salv|guard|arquivo)")

FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "criarDocumento",
        "description": "Cria um documento (PDF, txt ou md) com o texto dado, salva em Documentos\\Jarvis e abre. Não faz Word.",
        "parameters": {"type": "object", "properties": {
            "titulo": {"type": "string", "description": "Título, que também dá nome ao arquivo."},
            "texto": {"type": "string", "description": "O documento inteiro, em Markdown."},
            "formato": {"type": "string", "enum": list(FORMATOS), "description": "pdf se a pessoa não disser."}},
            "required": ["titulo", "texto"], "additionalProperties": False}}},
]
