"""Gmail, Yahoo, iCloud e outros, por IMAP e SMTP com uma senha de app. Lê sem marcar como lido, e não apaga: só move."""
import base64
import email
import email.policy
import email.utils
import imaplib
import re
import smtplib
import ssl
import threading
import time
import types
from datetime import datetime, timezone
from email.message import EmailMessage

from model.email.correio_base import MAXIMO, NOMES, TEMPO_LIMITE, Falhou, SemResposta, cortado, semHtml

imaplib._MAXLINE = max(imaplib._MAXLINE, 20_000_000)         # a lista de números de uma caixa grande vem numa linha só
INICIO = 64 * 1024                  # um e-mail até este tamanho vem inteiro de uma vez; de um maior, só o texto
PARADA = 240                        # segundos até uma conexão parada ser refeita
# guardaEnviado: o serviço põe sozinho em Enviados o que sai por SMTP
SERVICOS = {
    "gmail": {"imap": "imap.gmail.com", "smtp": "smtp.gmail.com", "portaSmtp": 465, "guardaEnviado": True},
    "yahoo": {"imap": "imap.mail.yahoo.com", "smtp": "smtp.mail.yahoo.com", "portaSmtp": 465, "guardaEnviado": True},
    "icloud": {"imap": "imap.mail.me.com", "smtp": "smtp.mail.me.com", "portaSmtp": 587},
}
# papel: a marca que o servidor põe na pasta, que vale em qualquer idioma, e os nomes de quem não põe marca
PASTAS = {"estrela": (r"\flagged", ()), "importantes": (r"\important", ()), "todos": (r"\all", ()),
          "enviados": (r"\sent", ("sent", "enviados", "sent items", "sent messages", "itens enviados")),
          "rascunhos": (r"\drafts", ("drafts", "draft", "rascunhos")),
          "arquivo": (r"\archive", ("archive", "arquivo", "arquivados")),
          "spam": (r"\junk", ("junk", "spam", "bulk", "bulk mail", "junk e-mail", "junk email", "lixo eletrônico")),
          "lixeira": (r"\trash", ("trash", "lixeira", "deleted items", "deleted messages", "itens excluídos"))}
# no Gmail estas não são pastas: são buscas em Todos os e-mails. Os Agendados não aparecem para outros programas
FILTROS = {"?adiados": "in:snoozed", "?compras": "category:purchases"}
DO_GMAIL = {"\\inbox", "\\sent", "\\important", "\\starred", "\\draft", "\\drafts", "\\muted", "\\trash", "\\spam", "\\junk", "\\all"}       # os marcadores que não são da pessoa
PASTA = re.compile(r'\((?P<marcas>[^)]*)\) (?:"(?P<divisor>(?:[^"\\]|\\.)*)"|NIL) (?P<nome>.+)$')
VARRER = 500                       # cabeçalhos por pedido
CAMPOS_LIMPEZA = "(UID FLAGS INTERNALDATE BODY.PEEK[HEADER.FIELDS (FROM SUBJECT MESSAGE-ID LIST-UNSUBSCRIBE)])"
CAMPOS = "(UID FLAGS INTERNALDATE BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT)])"


def _cabecalho(m, nome):
    try:
        return str(m[nome] or "")
    except Exception:                         # um cabeçalho torto não pode esconder o e-mail
        return ""


def _pessoa(m, nome):
    nomeDela, endereco = email.utils.parseaddr(_cabecalho(m, nome).replace("\n", " "))
    if not endereco:                          # um nome torto não esconde de quem é: a lista "nunca mexer em" da limpeza depende disto
        cru = next((str(v) for k, v in m.raw_items() if k.lower() == nome.lower()), "")
        endereco = email.utils.parseaddr(" ".join(cru.split()))[1]
    return endereco, nomeDela


def _conteudo(parte):
    try:
        return parte.get_content()
    except Exception:                         # conjunto de caracteres desconhecido
        return (parte.get_payload(decode=True) or b"").decode("latin-1")


def _legivel(nome):
    """O nome de uma pasta como a pessoa vê: o IMAP escreve os acentos em UTF-7 (Promo&AOcA9Q-es)."""
    if nome.startswith('"'):
        nome = re.sub(r"\\(.)", r"\1", nome[1:-1])

    def letras(m):
        try:
            return base64.b64decode(m[1].replace(",", "/") + "=" * (-len(m[1]) % 4)).decode("utf-16-be") if m[1] else "&"
        except ValueError:
            return m[0]
    return re.sub(r"&([^-]*)-", letras, nome)


def _cru(nome):
    """O contrário de _legivel: o nome como o IMAP escreve, entre aspas."""
    def codigo(m):
        return "&" + base64.b64encode(m[0].encode("utf-16-be")).decode().rstrip("=").replace("/", ",") + "-"
    nome = re.sub(r"[^\x20-\x7e]+", codigo, nome.replace("&", "&-"))
    return '"' + re.sub(r'(["\\])', r"\\\1", nome) + '"'


def _numeros(faixas):
    """"3:5,9" vira [3, 4, 5, 9]."""
    todos = []
    for f in faixas.split(","):
        de, _, ate = f.partition(":")
        todos += range(int(de), int(ate or de) + 1)
    return todos


def _linha(dados):
    """A resposta numa linha só: o que veio separado (literal) volta para o lugar, entre aspas. O conteúdo dos e-mails fica de fora."""
    pedacos = []
    for d in dados:
        if isinstance(d, tuple):
            valor = b"" if b"BODY[" in d[0].upper().rpartition(b" ")[0][-80:] else re.sub(rb'(["\\])', rb"\\\1", d[1])
            d = re.sub(rb"\{\d+\}$", b"", d[0]) + b'"' + valor + b'"'
        pedacos.append(d or b"")
    return b"".join(pedacos).decode("latin-1")


def _partes(resposta):
    """As partes de um e-mail, sem baixar nenhuma: [(seção, tipo, codificação, bytes)] tiradas do BODYSTRUCTURE. [] se não é multipart."""
    pilha = [[]]
    for m in re.finditer(r'(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+)', resposta):
        if m[1]:
            pilha.append([])
        elif m[2]:
            fechada = pilha.pop()
            pilha[-1].append(fechada)
        else:
            pilha[-1].append(m[3] if m[3] is not None else m[4])

    def achar(no):
        for i, x in enumerate(no):
            if isinstance(x, str) and x.upper() == "BODYSTRUCTURE":
                return no[i + 1]
            achado = achar(x) if isinstance(x, list) else None
            if achado:
                return achado

    def folhas(no, secao):
        if not isinstance(no[0], list):
            return [(secao, f"{no[0]}/{no[1]}".lower(), str(no[5]).lower(), int(no[6]))]
        filhas = no[:next((i for i, x in enumerate(no) if not isinstance(x, list)), len(no))]
        return [f for i, x in enumerate(filhas) for f in folhas(x, f"{secao}.{i + 1}".lstrip("."))]
    try:
        raiz = achar(pilha[0])
        return folhas(raiz, "") if raiz and isinstance(raiz[0], list) else []
    except (IndexError, ValueError, TypeError):
        return []


def _servidor(nome):
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])", str(nome), re.I):
        raise Falhou("o nome do servidor não está certo")
    return str(nome)


class Imap:
    def __init__(self, conta, segredo, guardar=None):
        self.endereco, self.senha = conta["endereco"], segredo
        s = SERVICOS.get(conta.get("servico")) or {"imap": conta.get("imap"), "smtp": conta.get("smtp"),
                                                   "portaSmtp": int(conta.get("portaSmtp") or 587)}
        self.servidor, self.smtp, self.portaSmtp = _servidor(s["imap"]), _servidor(s["smtp"]), s["portaSmtp"]
        self.gmail, self.guardaEnviado = conta.get("servico") == "gmail", s.get("guardaEnviado", False)
        self.nome = conta.get("nome", "")
        # duas conexões: abrir e listar não esperam a contagem das pastas nem o que é marcado ou movido
        self._frente, self._fundo = (types.SimpleNamespace(trava=threading.RLock(), m=None, usada=0) for _ in range(2))
        self._destinos = {}                   # {papel: id da pasta}

    # ---- conexão ----
    def _entrar(self):
        try:
            m = imaplib.IMAP4_SSL(self.servidor, 993, ssl_context=ssl.create_default_context(), timeout=TEMPO_LIMITE)
        except (OSError, imaplib.IMAP4.error) as erro:
            raise SemResposta(f"não consegui falar com {self.servidor}") from erro
        try:
            m.login(self.endereco, self.senha)
        except imaplib.IMAP4.abort as erro:
            raise SemResposta(f"{self.servidor} fechou a conexão") from erro
        except (imaplib.IMAP4.error, UnicodeError) as erro:
            m.shutdown()
            raise Falhou(f"{self.servidor} não aceitou o endereço ou a senha de app") from erro
        return m

    def _com(self, fazer, escreve=False, pasta="INBOX", fundo=False, reabrir=True):
        """fazer(m) com a pasta aberta (None = nenhuma). Uma conexão que caiu é refeita uma vez.
        reabrir=False: se a pasta já está aberta, não pergunta de novo o que há nela."""
        if pasta is not None and not re.fullmatch(r"[\x20-\x7e]+", pasta):
            raise Falhou("essa pasta não existe")
        c = self._fundo if fundo else self._frente
        with c.trava:
            for tentativa in (1, 2):
                nova = c.m is None or time.monotonic() - c.usada > PARADA
                try:
                    if nova:
                        self._sair(c)
                        c.m = self._entrar()
                        c.m.aberta = None
                    if pasta is not None and (reabrir or c.m.aberta not in ((pasta, escreve), (pasta, True))):
                        c.m.aberta = None
                        c.m.total = int(self._ok(c.m.select(pasta, readonly=not escreve))[0] or 0)
                        c.m.validade = (c.m.response("UIDVALIDITY")[1] or [None])[0] or b"0"
                        c.m.aberta = (pasta, escreve)
                    r = fazer(c.m)
                    c.usada = time.monotonic()
                    return r
                except (imaplib.IMAP4.abort, OSError) as erro:
                    self._sair(c)
                    if nova or tentativa == 2:
                        raise SemResposta(f"a conexão com {self.servidor} caiu") from erro
                except imaplib.IMAP4.error as erro:
                    self._sair(c)
                    raise Falhou(f"{self.servidor} recusou o pedido") from erro

    @staticmethod
    def _sair(c):
        if c.m is not None:
            try:
                c.m.shutdown()
            except OSError:
                pass
            c.m = None

    def fechar(self):
        for c in (self._frente, self._fundo):
            with c.trava:
                self._sair(c)

    @staticmethod
    def _ok(resposta):
        if resposta[0] != "OK":
            raise Falhou("o servidor de e-mail recusou o pedido")
        return resposta[1]

    @classmethod
    def _sabe(cls, m):
        """O que o servidor sabe fazer. Pergunta depois de entrar: o Gmail só conta tudo aí."""
        if not hasattr(m, "sabe"):
            m.sabe = b" ".join(cls._ok(m.capability())).decode("ascii", "replace").upper().split()
        return m.sabe

    @staticmethod
    def _onde(id):
        """O id de um e-mail é validade.uid.pasta: o uid só vale dentro da pasta."""
        return id.split(".", 2)[2]

    def _uid(self, m, id):
        validade, uid, _ = id.split(".", 2)
        if validade != m.validade.decode() or not uid.isdigit():
            raise Falhou("este e-mail mudou de lugar: liste de novo")
        return uid

    # ---- caixa ----
    def conferir(self):
        self._com(lambda m: None)
        self._smtp().close()

    def _lista(self, m):
        """As pastas do servidor: {id, papel, nome}. O id é o nome cru, como o servidor escreve."""
        achadas = []
        for d in self._ok(m.list()):
            a = PASTA.match(_linha([d]))      # um nome com caracteres difíceis vem separado
            marcas = a["marcas"].lower().split() if a else ()
            if not a or r"\noselect" in marcas or r"\nonexistent" in marcas:
                continue
            divisor, nome = (a["divisor"] or "")[-1:], _legivel(a["nome"])
            if divisor:                       # [Gmail]/x e INBOX.x são do serviço, e não pastas que a pessoa criou
                nome = re.sub(rf"^(?:\[(?:Gmail|Google Mail)\]|INBOX){re.escape(divisor)}", "", nome, flags=re.I).replace(divisor, "/")
            entrada = nome.upper() == "INBOX"
            achadas.append({"id": "" if entrada else a["nome"], "nome": nome, "papel": "entrada" if entrada else
                            next((p for p, (marca, _) in PASTAS.items() if marca in marcas), "")})
        com = {a["papel"] for a in achadas}
        for papel, (_, nomes) in PASTAS.items():
            sem = next((a for a in achadas if not a["papel"] and a["nome"].lower() in nomes), None)
            if papel not in com and sem:
                sem["papel"] = papel
        self._destinos = {a["papel"]: a["id"] for a in reversed(achadas)}
        return achadas

    def pastas(self):
        achadas = self._com(self._lista, pasta=None, fundo=True)
        if self.gmail and any(a["papel"] == "todos" for a in achadas):
            achadas += [{"id": f, "papel": f[1:], "nome": NOMES[f[1:]]} for f in FILTROS]
        return [{**a, "naoLidos": None} for a in achadas]

    def contarVarias(self):
        """{id: {UNSEEN, MESSAGES}} de todas as pastas numa pergunta só, se o servidor souber."""
        def fazer(m):
            if "LIST-STATUS" not in self._sabe(m):
                return []
            r = m._simple_command("LIST", '""', '"*"', "RETURN", "(STATUS (UNSEEN MESSAGES))")
            m.response("LIST")
            return m.response("STATUS")[1] if self._ok(r) else []
        try:
            linhas = self._com(fazer, pasta=None, fundo=True)
        except SemResposta:
            raise
        except Falhou:                        # diz que sabe, mas não respondeu: conta uma por uma
            return {}
        achadas = (re.match(r"(.+) \(([^()]*)\)$", _linha([d]).strip()) for d in linhas)
        return {"" if a[1].strip('"').upper() == "INBOX" else a[1].strip('"'): {k: int(n) for k, n in re.findall(r"(UNSEEN|MESSAGES) (\d+)", a[2].upper())}
                for a in achadas if a}

    def contar(self, pasta, papel="", varias=None):
        """Quantos não lidos (nos rascunhos, quantos ao todo)."""
        if pasta in FILTROS:
            return self._com(lambda m: len(self._procurar(m, FILTROS[pasta], True)), pasta=self._real(pasta), fundo=True)
        o = "MESSAGES" if papel == "rascunhos" else "UNSEEN"
        pronto = (varias or {}).get(pasta.strip('"'), {}).get(o)
        if pronto is not None:
            return pronto
        dados = self._com(lambda m: self._ok(m.status(pasta or "INBOX", f"({o})")), pasta=None, fundo=True)
        return int(re.search(rf"{o} (\d+)".encode(), dados[-1])[1])

    def _real(self, pasta):
        if pasta not in FILTROS:
            return pasta or "INBOX"
        todos = self._destinos.get("todos") or self._com(lambda m: self._pasta(m, "todos"), pasta=None, fundo=True)
        if not todos:
            raise Falhou("o Gmail não está mostrando Todos os e-mails para outros programas: ligue nas configurações dele, em Marcadores")
        return todos

    def _procurar(self, m, busca, soNaoLidos):
        criterios = ["UNSEEN"] if soNaoLidos else []
        if busca:
            m.literal = busca.encode()
            criterios = ["CHARSET", "UTF-8", *criterios, "X-GM-RAW" if self.gmail else "TEXT"]
        return self._ok(m.uid("SEARCH", *(criterios or ["ALL"])))[0].split()

    def listar(self, busca, soNaoLidos, limite, mais, pasta="", contar=True):
        real, filtro = self._real(pasta), FILTROS.get(pasta, "")

        def fazer(m):
            if not (busca or filtro or soNaoLidos):
                return {**self._pagina(m, real, limite, mais), "naoLidos": len(self._procurar(m, "", True)) if contar else None}
            naoLidos = self._procurar(m, filtro, True) if contar or soNaoLidos and not busca else None
            uids = naoLidos if soNaoLidos and not busca else self._procurar(m, f"{filtro} {busca}".strip(), soNaoLidos)
            uids = sorted((int(u) for u in uids if not mais or int(u) < int(mais)), reverse=True)
            pagina = uids[:limite]
            itens = self._cabecalhos(m.uid("FETCH", ",".join(map(str, pagina)), CAMPOS)) if pagina else {}
            return {"itens": [{"id": f"{m.validade.decode()}.{u}.{real}", **itens[u]} for u in pagina if u in itens],
                    "mais": str(pagina[-1]) if len(uids) > limite else "", "naoLidos": None if naoLidos is None else len(naoLidos)}
        return self._com(fazer, pasta=real)

    def _pagina(self, m, pasta, limite, mais):
        """Os mais novos pela posição na pasta, sem pedir a lista de tudo o que há nela. mais: o uid e a posição do último mostrado.
        Se algo foi apagado no meio, as posições só diminuem: pode repetir (e o uid tira o repetido), mas nunca pular."""
        uid, ate, itens = 0, m.total, {}
        if mais:
            uid, posicao = map(int, mais.split("."))
            ate = min(posicao - 1, ate)
        while ate > 0 and not itens:
            de = max(1, ate - limite + 1)
            itens = {u: i for u, i in self._cabecalhos(m.fetch(f"{de}:{ate}", CAMPOS)).items() if not uid or u < uid}
            ate = de - 1
        return {"itens": [{"id": f"{m.validade.decode()}.{u}.{pasta}", **itens[u]} for u in sorted(itens, reverse=True)],
                "mais": f"{min(itens)}.{ate + 1}" if itens and ate else ""}

    def _cabecalhos(self, resposta, limpeza=False):
        dados, itens = self._ok(resposta), {}
        for i, d in enumerate(dados):
            if not isinstance(d, tuple):
                continue
            depois = dados[i + 1] if i + 1 < len(dados) and isinstance(dados[i + 1], bytes) else b""
            sobre = d[0] + b" " + depois      # alguns servidores mandam as marcas depois do cabeçalho
            uid = re.search(rb"\bUID (\d+)", sobre)
            quando = re.search(rb'INTERNALDATE "([^"]+)"', sobre)
            if not uid:
                continue
            try:
                data = int(datetime.strptime(quando[1].decode().strip(), "%d-%b-%Y %H:%M:%S %z").timestamp() * 1000)
            except (TypeError, ValueError):
                data = 0
            c = email.message_from_bytes(d[1], policy=email.policy.default)
            de, nome = _pessoa(c, "From")
            if limpeza:
                itens[int(uid[1])] = {"de": de, "deNome": nome, "assunto": _cabecalho(c, "Subject"), "data": data, "estrela": rb"\flagged" in sobre.lower(),
                                      "messageId": _cabecalho(c, "Message-ID").strip(), "promo": bool(_cabecalho(c, "List-Unsubscribe"))}
                continue
            itens[int(uid[1])] = {"de": de, "deNome": nome, "para": _cabecalho(c, "To"), "assunto": _cabecalho(c, "Subject") or "(sem assunto)", "data": data,
                                  "lido": rb"\seen" in sobre.lower(), "anexos": False}
        return itens

    def _pedacos(self, id, quais):
        """Só alguns pedaços de um e-mail: {seção: bytes} e a linha com o resto da resposta."""
        def fazer(m):
            dados = self._ok(m.uid("FETCH", self._uid(m, id), f"({quais})"))
            achados = {}
            for d in dados:
                secao = re.search(rb"BODY\[([^\]]*)\](?:<\d+>)? \{\d+\}$", d[0], re.I) if isinstance(d, tuple) else None
                if secao:
                    achados[secao[1].decode("ascii").upper()] = d[1]
            return achados, _linha(dados)
        return self._com(fazer, pasta=self._onde(id), reabrir=False)

    def _mensagem(self, id):
        """O e-mail inteiro, com os anexos."""
        def fazer(m):
            uid = self._uid(m, id)
            tamanho = re.search(rb"RFC822\.SIZE (\d+)", b" ".join(x for x in self._ok(m.uid("FETCH", uid, "(RFC822.SIZE)")) if isinstance(x, bytes)))
            if not tamanho:
                raise Falhou("este e-mail não está mais nesta pasta")
            if int(tamanho[1]) > MAXIMO:
                raise Falhou("este e-mail é grande demais")
            bruto = next((d[1] for d in self._ok(m.uid("FETCH", uid, "(BODY.PEEK[])")) if isinstance(d, tuple)), None)
            if bruto is None:
                raise Falhou("este e-mail não está mais nesta pasta")
            return bruto
        return email.message_from_bytes(self._com(fazer, pasta=self._onde(id), reabrir=False), policy=email.policy.default)

    @staticmethod
    def _anexos(m):
        return [p for p in m.walk() if not p.is_multipart() and (p.get_content_disposition() == "attachment" or p.get_filename())]

    def _soTexto(self, id, inicio, resposta):
        """De um e-mail grande baixa o texto e os nomes dos anexos. None: não deu, e é preciso baixar tudo."""
        partes = _partes(resposta)
        if not partes or len(partes) > 100:
            return None
        plano = [p for p in partes if p[1] == "text/plain"][:1]
        achados, _ = self._pedacos(id, " ".join([f"BODY.PEEK[{p[0]}.MIME]" for p in partes] + [f"BODY.PEEK[{p[0]}]" for p in plano]))

        def montar(p, corpo=b""):
            return email.message_from_bytes(achados.get(f"{p[0]}.MIME", b"") + corpo, policy=email.policy.default)
        soltas = {p: montar(p) for p in partes}
        anexos = [p for p, m in soltas.items() if m.get_content_disposition() == "attachment" or m.get_filename()]
        texto = ""
        for tipo in ("text/plain", "text/html"):
            p = next((p for p in partes if p[1] == tipo and p not in anexos), None)
            if p is None:
                continue
            if p[0] not in achados:
                achados.update(self._pedacos(id, f"BODY.PEEK[{p[0]}]")[0])
            if p[0] not in achados:
                return None
            bruto = str(_conteudo(montar(p, achados[p[0]])))
            texto = semHtml(bruto) if tipo == "text/html" else bruto
            if texto.strip():
                break
        return texto, [{"id": f"s{p[0]}", "nome": soltas[p].get_filename() or f"anexo-{i + 1}", "bytes": p[3] * 57 // 78 if p[2] == "base64" else p[3]}
                       for i, p in enumerate(anexos)]

    def ler(self, id):
        achados, resposta = self._pedacos(id, f"BODYSTRUCTURE BODY.PEEK[]<0.{INICIO}>")
        if "" not in achados:
            raise Falhou("este e-mail não está mais nesta pasta")
        m, partes = email.message_from_bytes(achados[""], policy=email.policy.default), None
        if len(achados[""]) >= INICIO:
            partes = self._soTexto(id, achados[""], resposta)
            if partes is None:
                m = self._mensagem(id)
        texto, anexos = partes or self._tudo(m)
        de, nome = _pessoa(m, "From")
        try:
            quando = email.utils.parsedate_to_datetime(_cabecalho(m, "Date"))         # "-0000" é UTC, e vem sem fuso
            data = int((quando if quando.tzinfo else quando.replace(tzinfo=timezone.utc)).timestamp() * 1000)
        except (ValueError, TypeError, OverflowError, OSError):
            data = 0
        return {"de": de, "deNome": nome, "para": _cabecalho(m, "To"), "responderPara": _pessoa(m, "Reply-To")[0],
                "assunto": _cabecalho(m, "Subject") or "(sem assunto)", "data": data, "texto": cortado(texto),
                "messageId": _cabecalho(m, "Message-ID").strip(), "referencias": _cabecalho(m, "References"), "anexos": anexos}

    def _tudo(self, m):
        texto = ""
        for tipo in ("plain", "html"):
            parte = m.get_body((tipo,))
            if parte is not None:
                bruto = str(_conteudo(parte))
                texto = semHtml(bruto) if tipo == "html" else bruto
                if texto.strip():
                    break
        return texto, [{"id": str(i), "nome": p.get_filename() or f"anexo-{i + 1}", "bytes": len(p.get_payload(decode=True) or b"")}
                       for i, p in enumerate(self._anexos(m))]

    def anexo(self, id, a):
        if re.fullmatch(r"s\d+(\.\d+)*", str(a)):          # só ele, sem baixar o resto do e-mail
            limite = MAXIMO * 3 // 2
            achados, _ = self._pedacos(id, f"BODY.PEEK[{a[1:]}.MIME] BODY.PEEK[{a[1:]}]<0.{limite}>")
            corpo = achados.get(a[1:])
            if corpo is None:
                raise Falhou("não achei esse anexo")
            if len(corpo) >= limite:
                raise Falhou("este anexo é grande demais")
            m = email.message_from_bytes(achados.get(f"{a[1:]}.MIME", b"") + corpo)
            return corpo if m.is_multipart() else m.get_payload(decode=True) or b""
        anexos = self._anexos(self._mensagem(id))
        if not str(a).isdigit() or int(a) >= len(anexos):
            raise Falhou("não achei esse anexo")
        return anexos[int(a)].get_payload(decode=True) or b""

    def marcar(self, id, lido):
        self._com(lambda m: self._ok(m.uid("STORE", self._uid(m, id), "+FLAGS" if lido else "-FLAGS", r"(\Seen)")),
                  escreve=True, pasta=self._onde(id), fundo=True, reabrir=False)

    def _pasta(self, m, qual):
        if not self._destinos:
            self._lista(m)
        por = self._destinos
        return por.get(qual) or (por.get("todos") if qual == "arquivo" else None)          # no Gmail, arquivar é ficar só em Todos

    def mover(self, id, destino):
        def fazer(m):
            uid, pasta = self._uid(m, id), self._pasta(m, destino)
            if not pasta:
                raise Falhou(f"esta conta não tem a pasta de {'arquivo' if destino == 'arquivo' else 'lixeira'}")
            self._levar(m, uid, pasta)
        self._com(fazer, escreve=True, pasta=self._onde(id), fundo=True, reabrir=False)

    def _levar(self, m, uids, pasta):
        sabe = self._sabe(m)
        if "MOVE" in sabe:
            self._ok(m.uid("MOVE", uids, pasta))
        elif "UIDPLUS" in sabe:           # tira só estes, e não tudo o que outro programa marcou para apagar
            self._ok(m.uid("COPY", uids, pasta))
            self._ok(m.uid("STORE", uids, "+FLAGS", r"(\Deleted)"))
            self._ok(m.uid("EXPUNGE", uids))
        else:
            raise Falhou("o servidor desta conta não sabe mover e-mails com segurança")

    # ---- limpeza ----
    def varrer(self, pasta, aoAndar, limite=None):
        """Remetente, assunto e data de tudo o que há na pasta, ou só dos mais novos. promo: o Gmail pôs em Promoções; nos outros, tem link de descadastro."""
        real = pasta or "INBOX"

        def procurar(m):
            return m.validade.decode(), [int(u) for u in self._procurar(m, "", False)], set(self._procurar(m, "category:promotions", False) if self.gmail else ())
        validade, uids, promos = self._com(procurar, pasta=real, fundo=True)
        achados = []
        uids = sorted(uids, reverse=True)[:limite]
        for n in range(0, len(uids), VARRER):
            lote = uids[n:n + VARRER]

            def buscar(m):
                if m.validade.decode() != validade:
                    raise Falhou("a caixa mudou no meio da simulação: tente de novo")
                return self._cabecalhos(m.uid("FETCH", ",".join(map(str, lote)), CAMPOS_LIMPEZA), limpeza=True)
            itens = self._com(buscar, pasta=real, fundo=True, reabrir=False)
            achados += [{**itens[u], "id": f"{validade}.{u}.{real}", "promo": str(u).encode() in promos if self.gmail else itens[u]["promo"]}
                        for u in lote if u in itens]
            aoAndar(n + len(lote), len(uids))
        return achados

    def marcadores(self, ids):
        """No Gmail, {id: os marcadores feitos pela pessoa ou pela limpeza} de e-mails da mesma pasta. Um que não veio não está na resposta:
        dele não se sabe. None se neste servidor cada e-mail fica numa pasta só."""
        def buscar(m):
            if "X-GM-EXT-1" not in self._sabe(m):
                return None
            uids, linhas, segue = {int(self._uid(m, i)): i for i in ids}, [], False
            for d in self._ok(m.uid("FETCH", ",".join(map(str, sorted(uids))), "(UID X-GM-LABELS)")):
                if segue:                      # um nome com caracteres difíceis vem separado, e a linha continua depois dele
                    linhas[-1] += _linha([d])
                else:
                    linhas.append(_linha([d]))
                segue = isinstance(d, tuple)
            achados = {}
            for linha in linhas:
                nomes = re.search(r'X-GM-LABELS \(((?:"(?:[^"\\]|\\.)*"|[^"()])*)\)', linha)
                uid = re.search(r"\bUID (\d+)", linha[:nomes.start()] + linha[nomes.end():]) if nomes else None
                if uid and int(uid[1]) in uids:
                    lidos = map(_legivel, re.findall(r'"(?:[^"\\]|\\.)*"|[^\s"]+', nomes[1]))
                    achados[uids[int(uid[1])]] = [n for n in lidos if n.lower() not in DO_GMAIL]
            return achados
        return self._com(buscar, pasta=self._onde(ids[0]), fundo=True, reabrir=False)

    def criarPasta(self, nome):
        """O id da pasta com esse nome. Cria se ainda não existe."""
        def achar():
            return next((p["id"] for p in self.pastas() if p["nome"].lower() == nome.lower() and p["id"] not in FILTROS), None)
        achada = achar()
        if achada:
            return achada

        def criar(m):
            divisor = next((a["divisor"][-1:] for a in map(PASTA.match, map(lambda d: _linha([d]), self._ok(m.list()))) if a and a["divisor"]), "/")
            cru = nome.replace("/", divisor)
            for inteiro in (cru, f"INBOX{divisor}{cru}"):           # alguns servidores só deixam criar dentro da INBOX
                if m.create(_cru(inteiro))[0] == "OK":
                    m.subscribe(_cru(inteiro))
                    return
            raise Falhou(f"o servidor não deixou criar o marcador {nome}")
        self._com(criar, pasta=None, fundo=True)
        achada = achar()
        if not achada:
            raise Falhou(f"criei o marcador {nome}, mas o servidor não o mostra para outros programas")
        return achada

    def moverVarios(self, ids, destino):
        """Todos da mesma pasta. Devolve {id: id novo, ou None se o servidor não disse} dos que foram."""
        destino = destino or "INBOX"

        def fazer(m):
            uids = {int(self._uid(m, i)): i for i in ids}
            m.response("COPYUID")             # joga fora a resposta de um pedido anterior
            self._levar(m, ",".join(map(str, sorted(uids))), destino)
            novos = [x for x in m.response("COPYUID")[1] or () if x]
            if not novos:
                return dict.fromkeys(ids)
            foram = {}
            for resposta in novos:
                validade, de, para = resposta.decode("ascii").split()
                foram.update({uids[a]: f"{validade}.{b}.{destino}" for a, b in zip(_numeros(de), _numeros(para)) if a in uids})
            return foram
        return self._com(fazer, escreve=True, pasta=self._onde(ids[0]), fundo=True, reabrir=False)

    def acharMensagens(self, pasta, messageIds):
        def fazer(m):
            achados = {}
            for i in messageIds:
                if re.fullmatch(r"<[\x21\x23-\x5b\x5d-\x7e]{1,900}>", i):
                    uids = self._ok(m.uid("SEARCH", "HEADER", "Message-ID", f'"{i}"'))[0].split()
                    if uids:
                        achados[i] = f"{m.validade.decode()}.{uids[-1].decode()}.{pasta or 'INBOX'}"
            return achados
        return self._com(fazer, pasta=pasta or "INBOX", fundo=True)

    # ---- envio ----
    def _smtp(self):
        """Conectado e com a senha aceita. Uma falha aqui é certeza de que nada saiu."""
        seguro, s = ssl.create_default_context(), None
        try:
            # local_hostname: sem isto, o nome deste PC iria no e-mail
            if self.portaSmtp == 465:
                s = smtplib.SMTP_SSL(self.smtp, 465, local_hostname="[127.0.0.1]", timeout=TEMPO_LIMITE, context=seguro)
            else:
                s = smtplib.SMTP(self.smtp, self.portaSmtp, local_hostname="[127.0.0.1]", timeout=TEMPO_LIMITE)
                s.starttls(context=seguro)
            s.login(self.endereco, self.senha)
            return s
        except (OSError, UnicodeError) as erro:     # os erros do smtplib também são OSError
            if s is not None:
                s.close()
            if isinstance(erro, smtplib.SMTPAuthenticationError):
                raise Falhou(f"{self.smtp} não aceitou o endereço ou a senha de app") from erro
            raise Falhou(f"não consegui entrar em {self.smtp} para enviar") from erro

    def enviar(self, m):
        e = EmailMessage(policy=email.policy.SMTP)
        e["From"] = email.utils.formataddr((self.nome, self.endereco))
        e["To"] = ", ".join(m["para"])
        if m["cc"]:
            e["Cc"] = ", ".join(m["cc"])
        e["Subject"], e["Date"] = m["assunto"], email.utils.localtime()
        e["Message-ID"] = email.utils.make_msgid(domain=self.endereco.rpartition("@")[2])
        original = (m.get("original") or {}).get("messageId") or ""
        if re.fullmatch(r"<[\x21-\x3b\x3d\x3f-\x7e]{1,900}>", original):
            antes = re.findall(r"<[\x21-\x3b\x3d\x3f-\x7e]{1,900}>", m["original"].get("referencias") or "")[-8:]
            e["In-Reply-To"], e["References"] = original, " ".join([*antes, original])
        e.set_content(m["texto"])
        s = self._smtp()
        try:
            recusados = s.send_message(e, self.endereco, [*m["para"], *m["cc"]])
        except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError, smtplib.SMTPNotSupportedError) as erro:
            raise Falhou(f"{self.smtp} recusou o e-mail: {self._motivo(erro)}") from erro
        except OSError as erro:
            raise SemResposta(f"a conexão com {self.smtp} caiu durante o envio") from erro
        finally:
            s.close()
        if not self.guardaEnviado:
            self._guardarEnviado(e)
        return sorted(recusados)

    @staticmethod
    def _motivo(erro):
        if isinstance(erro, smtplib.SMTPRecipientsRefused):
            erro = next(iter(erro.recipients.items()))
            return f"{erro[0]}: {erro[1][1].decode('utf-8', 'replace')[:200]}"
        texto = getattr(erro, "smtp_error", b"")
        return (texto.decode("utf-8", "replace") if isinstance(texto, bytes) else str(texto))[:200] or "sem motivo"

    def _guardarEnviado(self, e):
        def fazer(m):
            pasta = self._pasta(m, "enviados")
            if pasta:
                m.append(pasta, r"(\Seen)", None, e.as_bytes())
        try:
            self._com(fazer, pasta=None, fundo=True)
        except Falhou:                        # já saiu: a cópia é só um extra
            pass
