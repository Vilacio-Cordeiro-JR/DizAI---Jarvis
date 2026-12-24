"""A caixa própria do Jarvis no Cloudflare (o Worker em email_worker), para quem tem um domínio."""
import json
import urllib.parse

from model.email.correio_base import Falhou, SemResposta, http

AQUI = {"localhost", "127.0.0.1"}


def endereco(url):
    """A URL limpa. Só https, para o token não ir aberto pela rede."""
    partes = urllib.parse.urlsplit(str(url).strip())
    if not partes.hostname or not (partes.scheme == "https" or partes.scheme == "http" and partes.hostname in AQUI):
        raise Falhou("o endereço da caixa tem de começar com https://")
    return f"{partes.scheme}://{partes.netloc}"


class Jarvis:
    def __init__(self, conta, segredo, guardar=None):
        self.url, self.token = endereco(conta["url"]), segredo

    def _pedir(self, metodo, caminho, corpo=None, **parametros):
        url = self.url + caminho + ("?" + urllib.parse.urlencode(parametros) if parametros else "")
        return http(metodo, url, corpo, {"Authorization": f"Bearer {self.token}"}, motivo=lambda d: str(d["erro"]))

    def _json(self, *a, **k):
        try:
            return json.loads(self._pedir(*a, **k))
        except ValueError as erro:
            raise SemResposta("a caixa respondeu algo que não entendi") from erro

    def conferir(self):
        self._json("GET", "/emails", limite=1)

    def pastas(self):
        return [{"id": "" if p == "entrada" else p, "papel": p, "nome": "", "naoLidos": self.listar("", True, 1, "", p)["naoLidos"]}
                for p in ("entrada", "arquivo", "lixeira")]

    def listar(self, busca, soNaoLidos, limite, mais, pasta="", contar=True):
        r = self._json("GET", "/emails", pasta=pasta or "entrada", busca=busca, naoLidos=int(soNaoLidos), limite=limite, antes=mais or 0)
        return {"itens": [{**e, "id": str(e["id"]), "para": "", "anexos": bool(e["anexos"])} for e in r["emails"]],
                "mais": str(r["emails"][-1]["id"]) if r["temMais"] else "", "naoLidos": r["naoLidos"]}

    def ler(self, id):
        e = parte = self._json("GET", f"/emails/{int(id)}")
        textos = [e["texto"]]
        while parte["parte"] < parte["partes"]:
            parte = self._json("GET", f"/emails/{int(id)}", parte=parte["parte"] + 1)
            textos.append(parte["texto"])
        return {**e, "texto": "".join(textos), "anexos": [{"id": str(a["n"]), "nome": a["nome"], "bytes": a["bytes"]} for a in e["anexos"]]}

    def marcar(self, id, lido):
        self._json("POST", f"/emails/{int(id)}", {"lido": lido})

    def mover(self, id, destino):
        self._json("POST", f"/emails/{int(id)}", {"pasta": destino})

    def anexo(self, id, a):
        return self._pedir("GET", f"/emails/{int(id)}/anexos/{int(a)}")

    def enviar(self, m):
        campos = {k: m[k] for k in ("para", "cc", "assunto", "texto")}
        if m.get("original"):
            campos["respondeA"] = int(m["original"]["id"])
        try:
            r = self._json("POST", "/rascunhos", campos)
        except SemResposta as erro:           # sem rascunho lá, nada saiu
            raise Falhou(str(erro)) from erro
        self._json("POST", f"/rascunhos/{r['id']}/enviar", {"versao": r["versao"]})
