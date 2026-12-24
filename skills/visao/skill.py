# SKILL — visao: ver a tela, achar coisas nela e analisar fotos, vídeos e arquivos.
# Ver e analisar acontece na memória. Baixar ou guardar fotos e vídeos só com confirmação no PC.
# Permissões (painel do agente): "Permitir visão", usuários autorizados e "Pastas liberadas".

import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _comum import cidades, controle  # noqa: E402
from _comum import visao as v  # noqa: E402
from model.ia.skills import parametros as _p  # noqa: E402

PASTA_MIDIAS = cidades.PASTA_DADOS / "midias"
MAX_DOWNLOAD = 200 * 1024 * 1024
MAX_ARQUIVO_TEXTO = 50 * 1024 * 1024
IMAGENS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff"}
# o tipo que o site diz -> a extensão do arquivo baixado. Quem manda é esta lista, e não o nome no endereço
EXTENSOES = {"image/jpeg": ".jpg", "image/jpg": ".jpg", "image/pjpeg": ".jpg", "image/x-ms-bmp": ".bmp", "image/png": ".png", "image/gif": ".gif", "image/bmp": ".bmp", "image/webp": ".webp", "image/tiff": ".tif",
             "image/svg+xml": ".svg", "image/avif": ".avif", "image/heic": ".heic", "image/x-icon": ".ico", "image/vnd.microsoft.icon": ".ico",
             "video/mp4": ".mp4", "video/quicktime": ".mov", "video/webm": ".webm", "video/x-matroska": ".mkv", "video/x-msvideo": ".avi",
             "video/x-ms-wmv": ".wmv", "video/x-m4v": ".m4v", "video/x-flv": ".flv", "video/mpeg": ".mpg", "video/ogg": ".ogv", "video/3gpp": ".3gp"}
VIDEOS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".wmv", ".m4v", ".flv"}
TEXTOS = {".txt", ".md", ".csv", ".tsv", ".json", ".py", ".log", ".xml", ".html", ".htm", ".ini", ".cfg", ".yaml",
          ".yml", ".cs", ".js", ".ts", ".java", ".c", ".cpp", ".h", ".sql", ".bat", ".ps1", ".sh", ".css", ".toml"}


def _capturar(g):
    """Captura a tela na memória (não grava arquivo)."""
    controle.telaLivre()
    return g.screenshot()


# ---------- tela ----------
def verTela(pergunta="Descreva o que aparece na tela: janelas abertas, textos importantes e o que a pessoa parece estar fazendo."):
    def acao(g):
        visto = v.perguntar([_capturar(g)], f"Esta é uma captura da tela do computador. {pergunta}\n"
                            "Responda direto, em até 6 frases, sem introdução.", maxTokens=500)
        return f"Você olhou a tela agora e viu: {visto}"
    return controle.executar("ver a tela", acao, recurso="visao")


def localizarNaTela(descricao):
    def acao(g):
        tela = _capturar(g)
        reduzida, escala = v.reduzir(tela)
        texto = v.perguntar([reduzida], (
            f"Esta captura de tela tem {reduzida.width}x{reduzida.height} pixels. Encontre: {descricao}.\n"
            "Responda SOMENTE com JSON, sem mais nada: "
            '{"encontrado": true ou false, "x": coluna do centro em pixels desta imagem, '
            '"y": linha do centro em pixels desta imagem, "elemento": "o que você achou"}'), maxTokens=200)
        dados = v.extrairJson(texto)
        if not dados:
            return f"O modelo de visão não respondeu no formato esperado: {texto[:300]}"
        if not dados.get("encontrado"):
            return f"Não encontrei '{descricao}' na tela."
        try:
            x, y = round(float(dados["x"]) * escala), round(float(dados["y"]) * escala)
        except (KeyError, TypeError, ValueError):
            return f"O modelo de visão não deu coordenadas válidas: {texto[:300]}"
        largura, altura = tela.size
        if not (0 <= x < largura and 0 <= y < altura):
            return f"O modelo de visão deu um ponto fora da tela ({x}, {y}); tente descrever o elemento de outro jeito."
        return (f"Encontrei {dados.get('elemento') or descricao} perto de ({x}, {y}) na tela de {largura}x{altura}. "
                "A posição é aproximada: para clicar, use clicar(x, y) da skill mouse e confira com verTela.")
    return controle.executar(f"localizar na tela: {descricao}", acao, recurso="visao")


# ---------- arquivos ----------
def _ler(alvo):
    """O texto de um arquivo. O Windows ainda grava muitos em ANSI (cp1252), e o PowerShell, em UTF-16."""
    dados = alvo.read_bytes()
    if dados.startswith((b"\xff\xfe", b"\xfe\xff")):
        return dados.decode("utf-16", errors="replace")
    try:
        return dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        return dados.decode("cp1252", errors="replace")


def _arquivo(caminho):
    alvo = controle.caminhoLiberado(caminho)
    if not alvo.is_file():
        raise controle.Bloqueado(f"'{alvo}' não é um arquivo")
    return alvo


def analisarImagem(caminho, pergunta="Descreva esta imagem em detalhes."):
    def acao(_):
        alvo = _arquivo(caminho)
        if alvo.suffix.lower() not in IMAGENS:
            return f"'{alvo.name}' não parece uma imagem. Para outros arquivos use lerArquivo ou analisarVideo."
        Image, _d = v._pil()
        with Image.open(alvo) as img:
            img.load()
            info = f"Imagem {alvo.name} ({img.width}x{img.height}). "
            return info + v.perguntar([img.copy()], pergunta)
    return controle.executar(f"analisar imagem {caminho}", acao, recurso="visao", precisaGui=False)


def analisarVideo(caminho, pergunta="Descreva o que acontece neste vídeo.", quadros=6):
    quadros = max(2, min(int(quadros), 12))

    def acao(_):
        alvo = _arquivo(caminho)
        if alvo.suffix.lower() not in VIDEOS:
            return f"'{alvo.name}' não parece um vídeo ({', '.join(sorted(VIDEOS))})."
        try:
            import cv2
        except ImportError:
            return "Não fiz: falta o OpenCV para abrir vídeos. Rode: python -m pip install opencv-python"
        Image, _d = v._pil()
        video = cv2.VideoCapture(str(alvo))
        try:
            total = int(video.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            fps = video.get(cv2.CAP_PROP_FPS) or 0
            largura = int(video.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            altura = int(video.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            if total <= 0 or fps <= 0:
                return f"Não consegui ler o vídeo {alvo.name}."
            duracao = total / fps
            lista = []
            for i in range(quadros):
                numero = int((i + 0.5) * total / quadros)
                video.set(cv2.CAP_PROP_POS_FRAMES, numero)
                ok, quadro = video.read()
                if ok:
                    segundos = numero / fps
                    lista.append((Image.fromarray(cv2.cvtColor(quadro, cv2.COLOR_BGR2RGB)),
                                  f"t={int(segundos // 60):02d}:{int(segundos % 60):02d}"))
        finally:
            video.release()
        if not lista:
            return f"Não consegui extrair quadros de {alvo.name}."
        folha = v.mosaico(lista)
        info = (f"Vídeo {alvo.name}: {int(duracao // 60)}min{int(duracao % 60):02d}s, {largura}x{altura}, "
                f"{fps:.0f} quadros/s. Analisei {len(lista)} quadros espalhados (o som não é analisado). ")
        return info + v.perguntar([folha], (
            f"Esta imagem junta {len(lista)} quadros de um vídeo, em ordem, da esquerda para a direita e de cima "
            f"para baixo, cada um com o tempo no canto. {pergunta}"))
    return controle.executar(f"analisar vídeo {caminho}", acao, recurso="visao", precisaGui=False)


def _textoDe(alvo):
    ext = alvo.suffix.lower()
    if ext in TEXTOS:
        if alvo.stat().st_size > MAX_ARQUIVO_TEXTO:
            raise controle.Bloqueado("arquivo de texto grande demais (máx. 50 MB)")
        return _ler(alvo)
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            raise controle.Bloqueado("falta o pypdf para ler PDF. Rode: python -m pip install pypdf")
        leitor = PdfReader(str(alvo))
        paginas = [f"--- página {n} ---\n{p.extract_text() or ''}" for n, p in enumerate(leitor.pages, 1)]
        return f"PDF com {len(leitor.pages)} página(s).\n" + "\n".join(paginas)
    if ext == ".docx":
        try:
            import docx
        except ImportError:
            raise controle.Bloqueado("falta o python-docx para ler Word. Rode: python -m pip install python-docx")
        documento = docx.Document(str(alvo))
        partes = [p.text for p in documento.paragraphs if p.text.strip()]
        for t in documento.tables:
            for linha in t.rows:
                partes.append(" | ".join(c.text.strip() for c in linha.cells))
        return "\n".join(partes)
    if ext in (".xlsx", ".xlsm"):
        try:
            import openpyxl
        except ImportError:
            raise controle.Bloqueado("falta o openpyxl para ler Excel. Rode: python -m pip install openpyxl")
        livro = openpyxl.load_workbook(str(alvo), read_only=True, data_only=True)
        partes = []
        for aba in livro.worksheets:
            partes.append(f"--- aba {aba.title} ---")
            for n, linha in enumerate(aba.iter_rows(values_only=True)):
                if n >= 300:
                    partes.append("(mais linhas omitidas)")
                    break
                partes.append("\t".join("" if c is None else str(c) for c in linha))
        livro.close()
        return "\n".join(partes)
    return None


def lerArquivo(caminho, maxCaracteres=12000):
    maxCaracteres = max(500, min(int(maxCaracteres), 40000))

    def acao(_):
        alvo = _arquivo(caminho)
        ext = alvo.suffix.lower()
        if ext in IMAGENS:
            return "É uma imagem: use analisarImagem."
        if ext in VIDEOS:
            return "É um vídeo: use analisarVideo."
        texto = _textoDe(alvo)
        if texto is None:
            return (f"Não sei ler arquivos {ext or 'sem extensão'}. Leio texto e código, PDF, Word (.docx) "
                    "e Excel (.xlsx), e analiso imagens e vídeos.")
        corte = ""
        if len(texto) > maxCaracteres:
            corte = f"\n\n[cortado: mostrando {maxCaracteres} de {len(texto)} caracteres]"
            texto = texto[:maxCaracteres]
        return f"Conteúdo de {alvo.name}:\n{texto}{corte}"
    return controle.executar(f"ler arquivo {caminho}", acao, recurso="visao", precisaGui=False)


def listarArquivos(pasta=""):
    def acao(_):
        if not str(pasta).strip():
            pastas = controle.config()["pastasPermitidas"]
            if not pastas:
                return "Nenhuma pasta liberada. Quem estiver no PC pode liberar pastas no painel do agente."
            return "Pastas liberadas:\n" + "\n".join(f"- {p}" for p in pastas)
        alvo = controle.caminhoLiberado(pasta)
        if not alvo.is_dir():
            return f"'{alvo}' não é uma pasta."
        itens = sorted(alvo.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        linhas = []
        for p in itens[:100]:
            if p.is_dir():
                linhas.append(f"[pasta] {p.name}")
            else:
                linhas.append(f"{p.name} ({p.stat().st_size / 1024:,.0f} KB)".replace(",", "."))
        mais = f"\n(... e mais {len(itens) - 100})" if len(itens) > 100 else ""
        return f"{alvo}:\n" + ("\n".join(linhas) or "(vazia)") + mais
    return controle.executar(f"listar arquivos {pasta}", acao, recurso="visao", precisaGui=False)


# ---------- guardar / baixar (sempre com permissão no PC) ----------
def _nomeDeArquivo(nome):
    """Só o nome, sem pasta nem o que o Windows não aceita."""
    nome = re.sub(r'[<>:"|?*\x00-\x1f]', " ", nome.replace("\\", "/").rpartition("/")[2])
    nome = " ".join(nome.split()).strip(". ")[-80:].strip(". ")
    return f"midia {nome}".strip() if not nome or re.match(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)", nome, re.I) else nome


def baixarMidia(url, nome=""):
    url = str(url).strip()
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        return "Não fiz: o endereço deve começar com http:// ou https://."

    def acao(_):
        destinoNome = _nomeDeArquivo(str(nome).strip() or urllib.parse.unquote(Path(urllib.parse.urlparse(url).path).name))
        pedido = urllib.request.Request(url, headers={"User-Agent": "AgenteIA/1.0"})
        with urllib.request.urlopen(pedido, timeout=30) as resposta:
            tipo = (resposta.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if not tipo.startswith(("image/", "video/")):
                return f"Não baixei: o endereço não é uma foto nem um vídeo (tipo '{tipo or 'desconhecido'}')."
            if tipo not in EXTENSOES:
                return f"Não baixei: não conheço este formato de foto ou vídeo ('{tipo}')."
            if Path(destinoNome).suffix.lower() not in IMAGENS | VIDEOS | set(EXTENSOES.values()):       # um .exe não vira foto por o site dizer que é
                destinoNome += EXTENSOES[tipo]
            PASTA_MIDIAS.mkdir(parents=True, exist_ok=True)
            destino = PASTA_MIDIAS / destinoNome
            n = 1
            while destino.exists():
                destino = PASTA_MIDIAS / f"{Path(destinoNome).stem}_{n}{Path(destinoNome).suffix}"
                n += 1
            total = 0
            try:
                with open(destino, "wb") as arquivo:
                    while bloco := resposta.read(1024 * 256):
                        total += len(bloco)
                        if total > MAX_DOWNLOAD:
                            raise controle.Bloqueado("o arquivo passa de 200 MB")
                        arquivo.write(bloco)
            except Exception:
                destino.unlink(missing_ok=True)          # a internet caiu no meio: não deixa meio arquivo
                raise
        return f"Baixei {destino.name} ({total / 1024:,.0f} KB) em {destino}.".replace(",", ".")

    return controle.executar(f"baixar e guardar no PC: {url}", acao, recurso="visao", precisaGui=False,
                             perigosa="baixa uma foto ou vídeo da internet e guarda no PC", sempreConfirmar=True)


TEXTO = {"type": "string"}
QUANDO = r"tela|ve\b|ver\b|veja|vendo|viu|olh|enxerg|imagem|foto|video|arquivo|pdf|planilha|document|mostr|ler\b|leia|pasta|baix|descrev"   # palavras que ligam esta skill (ver skills.py)

FERRAMENTAS = [
    {"type": "function", "function": {"name": "verTela",
        "description": "Olha a tela do PC agora e responde à pergunta sobre o que aparece nela. Não salva nada.",
        "parameters": _p({"pergunta": TEXTO}, [])}},
    {"type": "function", "function": {"name": "localizarNaTela",
        "description": "Acha um botão, campo, ícone ou texto na tela e devolve as coordenadas (x, y) para clicar.",
        "parameters": _p({"descricao": {"type": "string", "description": "ex.: 'botão Salvar', 'campo de busca'"}}, ["descricao"])}},
    {"type": "function", "function": {"name": "analisarImagem",
        "description": "Analisa uma foto ou imagem do PC (pasta liberada) e responde à pergunta.",
        "parameters": _p({"caminho": TEXTO, "pergunta": TEXTO}, ["caminho"])}},
    {"type": "function", "function": {"name": "analisarVideo",
        "description": "Analisa um vídeo do PC (pasta liberada) por quadros espalhados ao longo dele (sem o som).",
        "parameters": _p({"caminho": TEXTO, "pergunta": TEXTO, "quadros": {"type": "integer", "minimum": 2, "maximum": 12}}, ["caminho"])}},
    {"type": "function", "function": {"name": "lerArquivo",
        "description": "Lê o texto de um arquivo do PC (pasta liberada): texto, código, CSV, JSON, PDF, Word (.docx) e Excel (.xlsx).",
        "parameters": _p({"caminho": TEXTO, "maxCaracteres": {"type": "integer"}}, ["caminho"])}},
    {"type": "function", "function": {"name": "listarArquivos",
        "description": "Sem pasta: mostra as pastas liberadas. Com pasta: lista os arquivos dela.",
        "parameters": _p({"pasta": TEXTO}, [])}},
    {"type": "function", "function": {"name": "baixarMidia",
        "description": "Baixa uma foto ou vídeo da internet e guarda no PC. Sempre pede permissão a quem está no PC.",
        "parameters": _p({"url": TEXTO, "nome": TEXTO}, ["url"])}},
]
