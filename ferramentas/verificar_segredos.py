"""VERIFICAR SEGREDOS — confere, antes de publicar, se algo da pessoa iria junto: chaves, senhas, contas, memórias, e-mails, caminhos do PC.

    python ferramentas/verificar_segredos.py                  a pasta do projeto
    python ferramentas/verificar_segredos.py --nome Ana       também procura este nome (o seu, por exemplo). Pode repetir
    python ferramentas/verificar_segredos.py OUTRA\\PASTA

Olha o que iria para o repositório: os arquivos que o git já guarda e os novos que o .gitignore não segura. Sem o git, olha a pasta toda,
inclusive dados/. Abre também o que está dentro dos .zip. Não olha os commits antigos.

Sai com 0 se está limpo, 1 se achou algo ou não conseguiu ler um arquivo, 2 se não havia o que conferir. Um segredo nunca aparece inteiro.
"""
import argparse
import io
import re
import subprocess
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
MAXIMO = 30_000_000         # bytes. Um arquivo maior não é aberto, e isso conta como problema
PULAR = {".git", "__pycache__", ".pytest_cache", "venv", ".venv", "node_modules"}        # só quando não há git

# ---- arquivos que nunca podem ir, pelo nome (em minúsculas) ----
PASTAS = {"dados", ".claude"}
DOS_DADOS = {f"{n}.json" for n in ("memoria", "memoria_dev", "memoria_base", "memoria_curta", "personalidades", "contas_email", "rascunhos_email",
                                   "cache_email", "limpeza_email", "limpeza_feita", "github", "avisos", "tarefas", "agenda", "anotacoes",
                                   "ponte_local", "controle_pc", "localidade", "midia_chaves", "gemini_cota")}
ARQUIVOS = re.compile(r"\.env.*|env\.txt|config_agente\..*|id_(?:rsa|dsa|ecdsa|ed25519)|minha_voz\.npy"
                      r"|.+\.(?:db|db-wal|db-shm|sqlite3?|pfx|p12|pem|key|kdbx|bak|log|tmp|quebrado\d*)")

# ---- o que nunca pode estar dentro de um arquivo ----
_ANTES = r"(?<![A-Za-z0-9_-])"
CHAVES = [(nome, re.compile(padrao)) for nome, padrao in (
    ("chave da Groq", _ANTES + r"gsk_[A-Za-z0-9]{16,}"),
    ("chave do Google", _ANTES + r"AIza[\w-]{30,}"),
    ("segredo do Google", _ANTES + r"GOCSPX-[\w-]{20,}"),
    ("token do GitHub", _ANTES + r"(?:gh[pousr]_[A-Za-z0-9]{16,}|github_pat_\w{20,})"),
    ("chave da Anthropic", _ANTES + r"sk-ant-[\w-]{16,}"),
    ("chave da OpenAI", _ANTES + r"sk-(?!ant-)(?=[\w-]*\d)[\w-]{16,}"),
    ("token do Slack", _ANTES + r"xox[abeprs]-[\w-]{10,}"),
    ("chave da AWS", _ANTES + r"(?:AKIA|ASIA)[0-9A-Z]{16}(?![0-9A-Z])"),
    ("outro token conhecido", _ANTES + r"(?:glpat-[\w-]{16,}|hf_[A-Za-z0-9]{20,}|npm_[A-Za-z0-9]{30,}|[rs]k_live_\w{16,}|ya29\.[\w-]{20,})"),
    ("JWT", _ANTES + r"eyJ[\w-]{8,}\.eyJ[\w-]{8,}(?:\.[\w-]*)?"),
    ("chave privada", r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY(?: BLOCK)?-----"),
)]
_NOME = r"(?:senha|password|passwd|passphrase|pwd|secret|segredo|token|api_?key|apikey|chave)"
SENHAS = (
    re.compile(_NOME + r"\w*[\"']?\s*(?::|=(?!=))\s*[\"']([^\"'\s]{6,})[\"']", re.I),                    # senha = "..."  "senha": "..."
    re.compile(r"^\s*(?:export\s+|set\s+)?[A-Z][A-Z0-9_]*(?:KEY|TOKEN|SECRET|SENHA|PASSWORD|PWD)[A-Z0-9_]*=([^\s\"'#]{6,})", re.M),      # como num .env
    re.compile(r"://[^\s/:@\"'<>{}]+:([^\s/@\"'<>{}]{6,})@"),                                              # https://nome:senha@site
)
# não é um valor: um exemplo a preencher, uma variável, um pedaço de código
MODELO = re.compile(r"SUA_|YOUR[-_]|xxx|\*\*\*|\.\.\.|[<>{}()\\\[\]]|^\$|%s|^%.*%$|exemplo|example|placeholder|changeme", re.I)
EMAIL = re.compile(r"(?<![\w.+%-])([\w.+%-]+)@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})\b")
CAMINHO = re.compile(r"\b[A-Za-z]:(?:\\+|/+)(?:Users|Usu[áa]rios)(?:\\+|/+)([^\\/\"'<>|:*?\r\n%{}$]{1,40})", re.I)

# ---- exceções: cada uma diz por quê ----
# nomes de exemplo num caminho do Windows
SEM_DONO = {"public", "default", "you", "me", "nome", "name", "username", "user", "usuario", "fulano", "ana", "bia", "eu", "x"}
DE_EXEMPLO = re.compile(r"(?:.+\.)?(?:example|exemplo|empresa-de-exemplo)\.[a-z.]+|(?:x|y|a|b|casa|empresa|banco|mail\.loja)\.com(?:\.br)?")
NAO_E_CAIXA = {"git@github.com", "noreply@anthropic.com"}          # o endereço do git por SSH e a assinatura dos commits
# contas de pessoas: num teste, só com um destes nomes inventados. Nos outros sites (nubank, latam...) o endereço do teste é inventado
PESSOAIS = re.compile(r"(?:gmail|googlemail|hotmail|outlook|live|msn|yahoo|ymail|icloud|me|aol|uol|bol|terra|ig|globo|proton|protonmail|pm|gmx|zoho)"
                      r"\.(?:com|me|net|ch)(?:\.br)?", re.I)
INVENTADOS = {"ana", "bia", "eu", "amiga"}
# guias de programação de terceiros (ecc, MIT), cheios de exemplos de código. Neles só valem as regras de chave
DE_TERCEIROS = ("skills/codar/guias/ecc/", "skills/catalogo_ecc/textos.zip!")
# chaves falsas dos testes, que provam que o programa as reconhece: (arquivo, regra, começo, tamanho). Uma outra no mesmo arquivo é pega
FALSAS = {
    ("testes/test_segredos.py", "chave do Google", "AIzaSyD-123456", 39),
    ("testes/test_segredos.py", "chave da OpenAI", "sk-proj-abcdef", 27),
    ("testes/test_segredos.py", "JWT", "eyJhbGciOiJIUz", 38),
    ("testes/test_segredos.py", "chave privada", "-----BEGIN RSA", 31),
    ("testes/test_skill_cli.py", "token do GitHub", "ghp_abcdefghij", 20),
}
SENHAS_FALSAS = {"segredo1", "segredo9"}         # só em testes/: endereços de banco inventados, que o programa tem de limpar


def esconder(valor):
    """O começo, para achar no arquivo, e o tamanho. Um valor curto não mostra nada."""
    return f"{valor[:4]}... ({len(valor)} letras)" if len(valor) >= 16 else f"({len(valor)} letras)"


def listar(pasta):
    """(caminhos relativos com "/", veio do git?)"""
    try:
        r = subprocess.run(["git", "-C", str(pasta), "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True)
        if r.returncode == 0:
            nomes = sorted(set(r.stdout.decode("utf-8", "surrogateescape").split("\0")) - {""})
            return [n for n in nomes if (pasta / n).exists() or (pasta / n).is_symlink()], True          # apagado e ainda sem commit: não está aqui
    except OSError:              # sem o git instalado
        pass
    todos = (p.relative_to(pasta) for p in pasta.rglob("*") if p.is_file())
    return sorted(p.as_posix() for p in todos if not PULAR & set(p.parts)), False


def proibido(nome):
    """O motivo de este arquivo nunca poder ir, ou None."""
    *pastas, arquivo = nome.lower().split("/")
    for p in pastas:
        if p in PASTAS:
            return f"a pasta {p}/ é só deste PC"
    if arquivo in DOS_DADOS:
        return "é o nome de um arquivo de dados/, com coisas da pessoa"
    return "este tipo de arquivo é só deste PC" if ARQUIVOS.fullmatch(arquivo) else None


def _texto(dados):
    for marca, codigo in ((b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):       # o Bloco de Notas antigo e o PowerShell 5 gravam assim
        if dados.startswith(marca):
            return dados.decode(codigo, "replace")
    return dados.decode("utf-8", "replace")


def noTexto(nome, texto, nomes=()):
    """[(linha, o que é, o valor escondido)]"""
    achados, terceiro, teste = [], nome.startswith(DE_TERCEIROS), nome.startswith("testes/")

    def achou(inicio, tipo, mostra):
        achados.append((texto.count("\n", 0, inicio) + 1, tipo, mostra))

    vistos = []                  # onde já há uma chave: a mesma não aparece de novo como senha
    for tipo, padrao in CHAVES:
        for m in padrao.finditer(texto):
            vistos.append(m.span())
            if (nome, tipo, m[0][:14], len(m[0])) not in FALSAS:
                achou(m.start(), tipo, esconder(m[0]))
    if not terceiro:
        for padrao in SENHAS:
            for m in padrao.finditer(texto):
                falsa = MODELO.search(m[1]) or not _pareceSenha(m[1]) or teste and m[1] in SENHAS_FALSAS
                if not falsa and not any(a < m.end(1) and m.start(1) < b for a, b in vistos):
                    vistos.append(m.span(1))
                    achou(m.start(1), "senha ou chave escrita no arquivo", esconder(m[1]))
        for m in EMAIL.finditer(texto):
            quem, site = m[1].lower(), m[2].lower()
            livre = m[0].lower() in NAO_E_CAIXA or DE_EXEMPLO.fullmatch(site) or teste and (quem in INVENTADOS or not PESSOAIS.fullmatch(site))
            if not livre:
                achou(m.start(), "e-mail", f"{m[1][:2]}...@{m[2]}")
        for m in CAMINHO.finditer(texto):
            if m[1].strip().lower() not in SEM_DONO and "..." not in m[1]:
                achou(m.start(), "caminho com o nome do usuário do PC", f"{m[0][:m.start(1) - m.start()]}{m[1][:2]}...")
    for n in nomes:
        for m in re.finditer(rf"(?<!\w){re.escape(n)}(?!\w)", texto, re.I):
            achou(m.start(), "nome procurado", n)
    return sorted(achados)


def _pareceSenha(valor):
    """Uma palavra só ("obrigatória", "github") é texto do programa. Uma senha mistura letras com números ou sinais."""
    return bool(re.search(r"\d", valor) and re.search(r"[^\W\d_]", valor) or re.search(r"[@#!&*+=?]", valor))


def _abrirZip(nome, dados):
    """(nome dentro do zip, conteúdo). Um arquivo com senha ou grande demais vem com None."""
    with zipfile.ZipFile(io.BytesIO(dados)) as z:
        for i in z.infolist():
            if not i.is_dir():
                yield f"{nome}!{i.filename}", None if i.file_size > MAXIMO or i.flag_bits & 1 else z.read(i)


def conferir(pasta, nomes=()):
    """([(arquivo, linha ou 0, o que é, detalhe)], quantos arquivos, veio do git?)"""
    pasta = Path(pasta)
    arquivos, doGit = listar(pasta)
    achados = []
    for nome in arquivos:
        motivo = proibido(nome)
        if motivo:
            achados.append((nome, 0, "arquivo que não pode ir", motivo))
            continue
        alvo = pasta / nome
        try:
            if alvo.is_symlink() or not alvo.is_file():
                raise OSError("é um atalho ou outro repositório dentro deste")
            if alvo.stat().st_size > MAXIMO:
                raise OSError("grande demais")
            dados = alvo.read_bytes()
            partes = [(nome, dados)]
            if zipfile.is_zipfile(io.BytesIO(dados)):
                partes = list(_abrirZip(nome, dados))
        except (OSError, zipfile.BadZipFile, NotImplementedError, RuntimeError) as erro:
            achados.append((nome, 0, "não consegui conferir", str(getattr(erro, "strerror", None) or erro)))
            continue
        for parte, conteudo in partes:
            if parte != nome and (motivo := proibido(parte.partition("!")[2])):
                achados.append((parte, 0, "arquivo que não pode ir", motivo))
            elif conteudo is None:
                achados.append((parte, 0, "não consegui conferir", "tem senha ou é grande demais"))
            else:
                achados += [(parte, *a) for a in noTexto(parte, _texto(conteudo), nomes)]
    return achados, len(arquivos), doGit


def main(argumentos=None):
    p = argparse.ArgumentParser(description="Confere se há segredos ou dados pessoais no que seria publicado.")
    p.add_argument("pasta", nargs="?", type=Path, default=RAIZ)
    p.add_argument("--nome", action="append", default=[], help="um nome para procurar também (pode repetir)")
    a = p.parse_args(argumentos)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    achados, quantos, doGit = conferir(a.pasta, [n for n in a.nome if n.strip()])
    if not quantos:
        print(f"Não há arquivos para conferir em {a.pasta}.")
        return 2
    for arquivo, linha, tipo, detalhe in achados:
        print(f"{arquivo}{f':{linha}' if linha else ''}  {tipo}: {detalhe}")
    print(f"\n{quantos} arquivos conferidos ({'os que o git publicaria' if doGit else 'a pasta toda: o git não respondeu aqui'}). "
          + (f"{len(achados)} problema(s). Não publique antes de resolver." if achados else "Nada encontrado."))
    return int(bool(achados))


if __name__ == "__main__":
    sys.exit(main())
