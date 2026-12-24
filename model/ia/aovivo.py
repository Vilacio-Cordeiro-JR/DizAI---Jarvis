# AO VIVO — a resposta falada frase por frase, enquanto o modelo ainda escreve.
#
#   completar()  faz o pedido com stream e devolve a resposta inteira, no mesmo formato de sempre. Se o serviço não aceita, ou se
#                cai no meio, termina do modo antigo: sem repetir o que já foi dito e sem perder o resto.
#   Trechos      junta o que chega e solta uma frase por vez. O que sai em voz alta não volta atrás, então cada frase passa antes
#                pelas mesmas checagens da resposta inteira (model/ia/cerebro.py). Na dúvida ela fica: quem a diz é o fim do turno.
#
# Uma frase só sai quando a seguinte já começou. Uma frase sozinha pode ser "Vou abrir.", com a ferramenta logo atrás.
# A última nunca sai daqui: o texto final confere tudo de novo, e a voz diz o que faltou (voz/aovivo.py).

import re
from types import SimpleNamespace

from model.tarefas import Cancelada
from model.texto import semAcento

FIM = re.compile(r"[.!?…]+[\"”’')*_]*\s+(?=\S)|\n+\s*(?=\S)")
ABREVIADA = re.compile(r"(?:^|\s)(?:\d+|sr|sra|dr|dra|prof|profa|ex|av|art|obs|pag|vs|\w)\.\s*$", re.I)
# "[SILENCIO]", uma ferramenta escrita em texto, um raciocínio, um JSON: nada disso é para falar
NAO_E_FALA = re.compile(r"^\s*(?:[\[{<`(]|\W*\w+\()")
SILENCIO = re.compile(r"^\W*sil[eê]ncio\W*$", re.I)
PROMETE = re.compile(r"(?:^|[.!?,\n]\s*)(?:eu |ja )?(?:vou|irei|deixa eu|deixe-me|deixa comigo|um momento|um instante|so um (?:momento|instante|segundo)|aguarde|estou \w+ndo)\b")
CONTINUE = ("A conexão caiu depois do trecho acima, que a pessoa já ouviu. Escreva só o que falta para terminar a resposta, sem repetir nem "
            "comentar isso.")

_semStream = set()           # endereços que recusaram stream: não tenta de novo até reabrir o agente


def _recusou(cliente, agora=False):
    """Este serviço já recusou stream? agora: acabou de recusar."""
    endereco = str(getattr(cliente, "base_url", "") or "")
    if agora and endereco:
        _semStream.add(endereco)
    elif agora:
        try:
            cliente.semStream = True
        except AttributeError:
            pass
    return endereco in _semStream or getattr(cliente, "semStream", False) is True


class Trechos:
    """aoTrecho(texto): uma frase pode ser dita. barrar(texto até aqui) -> True: daqui em diante, nada mais sai antes do fim.
    podeUsarFerramenta: uma frase que promete ("vou abrir") espera, porque a ferramenta pode vir logo atrás."""

    def __init__(self, aoTrecho, cancelado=lambda: False, barrar=lambda texto: False, podeUsarFerramenta=False):
        self.aoTrecho, self.cancelado, self.barrar, self.podeUsarFerramenta = aoTrecho, cancelado, barrar, podeUsarFerramenta
        self.texto = self.dito = ""          # tudo o que chegou, e o começo que já foi solto
        self.parado = False

    def escreveu(self, pedaco):
        self.texto += pedaco
        if self.parado:
            return
        de = len(self.dito)
        while m := FIM.search(self.texto, de):
            de = m.end()
            ate = self.texto[:m.end()]
            if ABREVIADA.search(ate) or ate.count("```") % 2 or not re.search(r"\w", ate[len(self.dito):]):
                continue
            if self._naoSai(ate):
                self.parado = True
                return
            frase, self.dito = ate[len(self.dito):], ate
            self.aoTrecho(frase)

    def _naoSai(self, ate):
        return NAO_E_FALA.match(ate) or SILENCIO.match(ate) or self.podeUsarFerramenta and PROMETE.search(semAcento(ate)) or self.barrar(ate)


def _resposta(conteudo, chamadas=()):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=conteudo or None, tool_calls=list(chamadas) or None))])


def _naoAceita(erro):
    """O serviço (ou um cliente que não é o da OpenAI) recusou o stream? Os outros erros são do pedido, e quem trata é o cérebro."""
    return isinstance(erro, TypeError) or getattr(erro, "status_code", None) in (400, 404, 405, 415, 422, 501) and "stream" in str(erro).lower()


def _juntarChamada(chamadas, pedaco):
    """As chamadas de ferramenta chegam em pedaços. O Ollama antigo manda todas com o índice 0: um id novo é outra chamada."""
    funcao, id = getattr(pedaco, "function", None), getattr(pedaco, "id", None)
    indice = getattr(pedaco, "index", None)
    atual = next((c for c in reversed(chamadas) if c["indice"] == indice), None)
    if atual is None or id and atual["id"] and id != atual["id"]:
        atual = {"indice": indice, "id": id or "", "nome": "", "dados": ""}
        chamadas.append(atual)
    atual["id"] = atual["id"] or id or ""
    atual["nome"] += getattr(funcao, "name", None) or ""
    atual["dados"] += getattr(funcao, "arguments", None) or ""


def completar(cliente, argumentos, trechos):
    """Como cliente.chat.completions.create(**argumentos), mas com as frases saindo por trechos enquanto chegam."""
    criar = cliente.chat.completions.create
    if trechos is None or getattr(cliente, "gemini", False) or _recusou(cliente):
        return criar(**argumentos)
    try:
        fluxo = criar(stream=True, **argumentos)
    except Exception as erro:
        if not _naoAceita(erro):
            raise
        _recusou(cliente, agora=True)
        return criar(**argumentos)
    if hasattr(fluxo, "choices"):            # não entendeu o pedido de stream e já mandou tudo
        return fluxo
    chamadas, terminou = [], False
    try:
        for parte in fluxo:
            if trechos.cancelado():
                raise Cancelada()
            for escolha in getattr(parte, "choices", None) or ():
                delta = getattr(escolha, "delta", None)
                for pedaco in getattr(delta, "tool_calls", None) or ():
                    trechos.parado = True
                    _juntarChamada(chamadas, pedaco)
                if getattr(delta, "content", None):
                    trechos.escreveu(delta.content)
                terminou = terminou or bool(getattr(escolha, "finish_reason", None))
        if not terminou and not chamadas and not trechos.texto:
            raise ConnectionError("o modelo não mandou nada")
        if not terminou:
            raise ConnectionError("a resposta parou no meio")
    except Cancelada:
        raise
    except Exception as erro:
        return _terminar(cliente, argumentos, trechos, erro)
    finally:
        fechar = getattr(fluxo, "close", None)     # o serviço para de escrever quando a conexão fecha
        if fechar:
            try:
                fechar()
            except Exception:
                pass
    return _resposta(trechos.texto, [SimpleNamespace(id=c["id"] or f"chamada{n}", function=SimpleNamespace(name=c["nome"], arguments=c["dados"] or "{}"))
                                     for n, c in enumerate(chamadas) if c["nome"]])


def _terminar(cliente, argumentos, trechos, erro):
    """O stream caiu. Nada foi dito: pede de novo, inteiro, do modo antigo. Já disse uma parte: pede só o que falta."""
    trechos.parado = True
    if trechos.cancelado():
        raise Cancelada()
    if not trechos.dito:
        if "tool" in str(erro).lower() or getattr(erro, "status_code", None):
            raise erro                       # o cérebro sabe o que fazer: abrir a skill certa, esperar o limite, pensar mais
        return cliente.chat.completions.create(**argumentos)
    semFerramentas = {k: v for k, v in argumentos.items() if k != "tools"}
    semFerramentas["messages"] = argumentos["messages"] + [{"role": "assistant", "content": trechos.dito.strip()}, {"role": "user", "content": CONTINUE}]
    r = cliente.chat.completions.create(**semFerramentas)
    return _resposta(trechos.dito + semRepetir(trechos.dito, r.choices[0].message.content or ""))


def semRepetir(dito, resto):
    """Alguns modelos repetem o começo em vez de continuar: tira as primeiras frases que já foram ditas."""
    ouvidas = [_igual(f) for f in re.split(r"(?<=[.!?…])\s+|\n+", dito) if _igual(f)]
    resto = resto.strip()
    while resto:
        m = re.match(r".+?(?:[.!?…]+(?=\s|$)|\n|$)\s*", resto, re.S)
        if not m or _igual(m.group()) not in ouvidas:
            return resto
        ouvidas = ouvidas[ouvidas.index(_igual(m.group())) + 1:]
        resto = resto[m.end():]
    return ""


def _igual(frase):
    return " ".join(re.findall(r"\w+", semAcento(frase)))
