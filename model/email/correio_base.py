"""O que as três ligações de e-mail (correio_imap, correio_microsoft, correio_jarvis) têm em comum: erros, HTTP e texto.

Cada ligação é uma classe com: conferir(), pastas(), listar(busca, soNaoLidos, limite, mais, pasta, contar), ler(id),
marcar(id, lido), mover(id, destino), anexo(id, a) e enviar(mensagem). Os ids são textos que só ela entende. listar devolve {itens, mais, naoLidos}
(com contar=False, naoLidos pode vir None: contar(id) diz depois).
pastas devolve [{id, papel, nome, naoLidos}]: a caixa de entrada tem o id "", e papel é uma chave de NOMES ou "" (pasta da pessoa).
Para a limpeza (model/email/limpeza.py): varrer(pasta, aoAndar), criarPasta(nome), moverVarios(ids, pasta), acharMensagens(pasta, messageIds)
e, onde um e-mail pode estar em várias pastas (Gmail), marcadores(ids).
Quem não sabe os números de uma vez devolve naoLidos None e tem contar(id)."""
import json
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from http.client import HTTPException

# as pastas que todo serviço tem, com qualquer nome, na ordem do menu. O número dos rascunhos é o total
NOMES = {"entrada": "Caixa de entrada", "estrela": "Com estrela", "adiados": "Adiados", "enviados": "Enviados", "compras": "Compras",
         "importantes": "Importantes", "saida": "Caixa de saída", "rascunhos": "Rascunhos", "todos": "Todos os e-mails", "arquivo": "Arquivo",
         "spam": "Spam", "lixeira": "Lixeira"}
TEMPO_LIMITE = 20
MAXIMO = 40 * 1024 * 1024
TEXTO_MAXIMO = 400_000
ENDERECO = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}", re.I)


class Falhou(Exception):
    """Não foi feito. A mensagem é para a pessoa."""


class SemResposta(Falhou):
    """O pedido pode ter chegado, mas a resposta não voltou: não dá para saber se foi feito."""


class _SemDesvio(urllib.request.HTTPRedirectHandler):
    """Um redirecionamento levaria o token para outro endereço."""
    def redirect_request(self, *_):
        return None


_abrir = urllib.request.build_opener(_SemDesvio).open


def http(metodo, url, corpo=None, cabecalhos=None, formulario=None, motivo=lambda dados: ""):
    """Devolve os bytes. motivo(dados): tira do JSON de erro a frase que explica."""
    cabecalhos = {"User-Agent": "AgenteIA/1.0", "Accept": "application/json", **(cabecalhos or {})}
    dados = None
    if formulario is not None:
        dados = urllib.parse.urlencode(formulario).encode()
    elif corpo is not None:
        dados, cabecalhos["Content-Type"] = json.dumps(corpo).encode(), "application/json"
    elif metodo == "POST":
        dados = b""
    try:
        with _abrir(urllib.request.Request(url, method=metodo, data=dados, headers=cabecalhos), timeout=TEMPO_LIMITE) as r:
            resposta = r.read(MAXIMO + 1)
    except urllib.error.HTTPError as erro:
        try:
            frase = motivo(json.loads(erro.read(20_000)))
        except (ValueError, KeyError, TypeError, AttributeError, OSError):
            frase = ""
        falha = (SemResposta if erro.code >= 500 else Falhou)(frase or f"o serviço de e-mail respondeu com o erro {erro.code}")
        falha.codigo = erro.code
        raise falha from erro
    except (OSError, ValueError, HTTPException) as erro:         # HTTPException: a resposta veio cortada
        raise SemResposta("não consegui falar com o serviço de e-mail (sem internet ou fora do ar)") from erro
    if len(resposta) > MAXIMO:
        raise Falhou("a resposta é grande demais")
    return resposta


def limpo(texto):
    """Uma linha só, sem caracteres invisíveis nem os que invertem a ordem do texto."""
    return " ".join("".join(" " if unicodedata.category(c)[0] == "C" else c for c in str(texto or "")).split())


class _Texto(HTMLParser):
    FORA = {"script", "style", "title", "template", "noscript"}
    BLOCOS = {"br", "p", "div", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "blockquote", "hr"}

    def __init__(self):
        super().__init__()
        self.partes, self.fora = [], ""

    def handle_starttag(self, tag, _):
        if not self.fora and tag in self.FORA:
            self.fora = tag
        elif tag in self.BLOCOS:
            self.partes.append("\x01")

    def handle_startendtag(self, tag, _):
        if tag in self.BLOCOS:
            self.partes.append("\x01")

    def handle_endtag(self, tag):
        if tag == self.fora:
            self.fora = ""

    def handle_data(self, dados):
        if not self.fora:
            self.partes.append(dados.replace("\x01", ""))


def semHtml(html):
    leitor = _Texto()
    leitor.feed(html[:1_000_000])
    leitor.close()
    texto = re.sub(r"\s+", " ", "".join(leitor.partes))
    return re.sub(r"\n{3,}", "\n\n", re.sub(r" ?\x01 ?", "\n", texto)).strip()


def cortado(texto):
    texto = (texto or "").replace("\r\n", "\n").strip()
    return texto if len(texto) <= TEXTO_MAXIMO else texto[:TEXTO_MAXIMO] + "\n[o resto do texto não coube aqui]"
