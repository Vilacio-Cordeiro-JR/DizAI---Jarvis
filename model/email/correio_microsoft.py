"""Outlook, Hotmail, Live e Microsoft 365, pela Microsoft Graph. A pessoa entra na página da Microsoft com um código: o agente nunca
vê a senha. Precisa do ID de um aplicativo registrado por ela (o passo a passo está no README)."""
import json
import re
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from model.email.correio_base import Falhou, SemResposta, cortado, http

LOGIN = "https://login.microsoftonline.com/common/oauth2/v2.0/"
GRAPH = "https://graph.microsoft.com/v1.0/me"
PERMISSOES = "offline_access User.Read Mail.ReadWrite Mail.Send"
PASTAS = {"entrada": "inbox", "arquivo": "archive", "lixeira": "deleteditems", "enviados": "sentitems", "rascunhos": "drafts",
          "spam": "junkemail", "saida": "outbox", "adiados": "scheduled"}
MAXIMO_DE_PASTAS = 300
ID_DO_APP = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)


def _login(caminho, **campos):
    try:
        return json.loads(http("POST", LOGIN + caminho, formulario=campos, motivo=lambda d: str(d["error"]) + "|" + str(d.get("error_description", ""))))
    except ValueError as erro:
        raise SemResposta("a Microsoft respondeu algo que não entendi") from erro


def comecar(app):
    """Pede o código que a pessoa digita na página da Microsoft."""
    if not ID_DO_APP.fullmatch(app):
        raise Falhou("o ID do aplicativo não está certo: ele tem 36 caracteres, como 1a2b3c4d-....")
    try:
        r = _login("devicecode", client_id=app, scope=PERMISSOES)
    except SemResposta:
        raise
    except Falhou as erro:
        raise Falhou("a Microsoft não aceitou o ID do aplicativo: " + ((str(erro).partition("|")[2] or str(erro)).splitlines() or [""])[0][:200]) from erro
    pagina = str(r.get("verification_uri") or "")
    if not re.fullmatch(r"https://(?:[a-z0-9-]+\.)*(?:microsoft|microsoftonline)\.com/[\w/.-]*", pagina):
        pagina = "https://www.microsoft.com/link"
    return {"codigo": r["user_code"], "pagina": pagina, "aparelho": r["device_code"], "intervalo": int(r.get("interval", 5)),
            "fim": time.monotonic() + int(r["expires_in"])}


def esperar(app, pedido, cancelado):
    """Espera a pessoa entrar. cancelado: um threading.Event. Devolve o refresh token."""
    intervalo = pedido["intervalo"]
    while not cancelado.wait(intervalo):
        if time.monotonic() > pedido["fim"]:
            raise Falhou("o código venceu. Comece de novo")
        try:
            return _login("token", grant_type="urn:ietf:params:oauth:grant-type:device_code", client_id=app,
                          device_code=pedido["aparelho"])["refresh_token"]
        except SemResposta:
            continue
        except Falhou as erro:
            codigo, _, frase = str(erro).partition("|")
            if codigo == "slow_down":
                intervalo += 5
            elif codigo == "authorization_declined":
                raise Falhou("a entrada foi recusada na página da Microsoft") from erro
            elif codigo != "authorization_pending":
                raise Falhou("a Microsoft não deixou entrar: " + ((frase.splitlines() or [codigo])[0])[:200]) from erro
    raise Falhou("cancelado")


def _juntos(*pedidos):
    """Faz os pedidos ao mesmo tempo. Devolve as respostas na ordem."""
    with ThreadPoolExecutor(len(pedidos)) as grupo:
        return [f.result() for f in [grupo.submit(p) for p in pedidos]]


def _q(id):
    return urllib.parse.quote(id, safe="")


class Microsoft:
    def __init__(self, conta, segredo, guardar=None):
        """guardar(segredo): a Microsoft troca o token de tempos em tempos."""
        self.app, self.renovar, self.guardar = conta["app"], segredo, guardar or (lambda s: None)
        self.guardado = segredo
        self.acesso, self.vence, self._trava = "", 0, threading.Lock()
        self._papeis = None                   # {id da pasta: papel}

    def _token(self):
        with self._trava:
            if time.monotonic() > self.vence:
                try:
                    r = _login("token", grant_type="refresh_token", client_id=self.app, refresh_token=self.renovar, scope=PERMISSOES)
                except SemResposta:
                    raise
                except Falhou as erro:
                    if getattr(erro, "codigo", 0) == 429:              # pedidos demais: a conta continua boa
                        raise Falhou("a Microsoft pediu para esperar: muitos pedidos em pouco tempo") from erro
                    raise Falhou("a Microsoft pediu para entrar de novo: remova a conta e adicione outra vez") from erro
                self.acesso, self.vence = r["access_token"], time.monotonic() + int(r["expires_in"]) - 120
                self.renovar = r.get("refresh_token") or self.renovar
                if self.renovar != self.guardado:
                    try:
                        self.guardar(self.renovar)
                        self.guardado = self.renovar
                    except (Falhou, OSError):          # o arquivo está travado: o e-mail abre assim mesmo, e a próxima renovação tenta de novo
                        pass
            return self.acesso

    def _pedir(self, metodo, url, corpo=None):
        if not url.startswith(GRAPH):
            raise Falhou("endereço inesperado")
        try:
            token = self._token()
        except SemResposta as erro:           # o pedido em si nem saiu
            raise Falhou(str(erro)) from erro
        try:
            return http(metodo, url, corpo, {"Authorization": f"Bearer {token}",
                                             "Prefer": 'IdType="ImmutableId", outlook.body-content-type="text"'},
                        motivo=lambda d: str(d["error"]["message"])[:300])
        except Falhou as erro:
            if getattr(erro, "codigo", 0) == 401:
                self.vence = 0
            raise

    def _json(self, *a):
        try:
            return json.loads(self._pedir(*a))
        except ValueError as erro:
            raise SemResposta("a Microsoft respondeu algo que não entendi") from erro

    def conferir(self):
        """Devolve o endereço da conta."""
        r = self._json("GET", GRAPH + "?$select=mail,userPrincipalName")
        return r.get("mail") or r["userPrincipalName"]

    def _papel(self):
        """O nome das pastas muda com o idioma da conta: a Microsoft diz o id de cada uma pelo apelido."""
        if self._papeis is None:
            def id(apelido):
                try:
                    return self._json("GET", f"{GRAPH}/mailFolders/{apelido}?$select=id")["id"]
                except Falhou as erro:
                    if getattr(erro, "codigo", 0) != 404:           # nem toda conta tem todas
                        raise
            ids = _juntos(*(lambda a=a: id(a) for a in PASTAS.values()))
            self._papeis = {i: papel for i, papel in zip(ids, PASTAS) if i}
        return self._papeis

    def pastas(self):
        campos, achadas = "?$top=100&$select=id,displayName,childFolderCount,unreadItemCount,totalItemCount", []
        fila = [("", f"{GRAPH}/mailFolders{campos}")]
        while fila and len(achadas) < MAXIMO_DE_PASTAS:
            dentro, url = fila.pop(0)
            r = self._json("GET", url)
            if r.get("@odata.nextLink"):
                fila.append((dentro, r["@odata.nextLink"]))
            for p in r["value"]:
                papel, nome = self._papel().get(p["id"], ""), dentro + (p.get("displayName") or "(sem nome)")
                achadas.append({"id": "" if papel == "entrada" else p["id"], "papel": papel, "nome": nome,
                                "naoLidos": p.get("totalItemCount" if papel == "rascunhos" else "unreadItemCount") or 0})
                if p.get("childFolderCount"):
                    fila.append((nome + "/", f"{GRAPH}/mailFolders/{_q(p['id'])}/childFolders{campos}"))
        return achadas

    def contar(self, pasta, papel=""):
        campo = "totalItemCount" if papel == "rascunhos" else "unreadItemCount"
        return self._json("GET", f"{GRAPH}/mailFolders/{_q(pasta or 'inbox')}?$select={campo}")[campo]

    def listar(self, busca, soNaoLidos, limite, mais, pasta="", contar=True):
        url = f"{GRAPH}/mailFolders/{_q(pasta or 'inbox')}/messages?"
        if mais:
            r = self._json("GET", mais)
        else:
            campos = {"$select": "id,from,toRecipients,subject,receivedDateTime,isRead,hasAttachments", "$top": limite}
            if busca:                         # a Graph não aceita busca junto com filtro ou ordem
                campos["$search"] = '"' + busca.replace("\\", " ").replace('"', " ") + '"'
            else:
                campos["$orderby"] = "receivedDateTime desc"
                if soNaoLidos:
                    campos["$filter"] = "receivedDateTime ge 1990-01-01T00:00:00Z and isRead eq false"
            r = self._json("GET", url + urllib.parse.urlencode(campos, quote_via=urllib.parse.quote))
        itens = [{"id": m["id"], **self._de(m), "para": self._para(m), "assunto": m.get("subject") or "(sem assunto)", "data": self._data(m),
                  "lido": bool(m.get("isRead")), "anexos": bool(m.get("hasAttachments"))} for m in r["value"]]
        return {"itens": [i for i in itens if not (soNaoLidos and i["lido"])], "mais": r.get("@odata.nextLink") or "",
                "naoLidos": self.contar(pasta) if contar else None}

    @staticmethod
    def _de(m):
        e = (m.get("from") or {}).get("emailAddress") or {}
        nome = e.get("name") or ""
        return {"de": e.get("address") or "", "deNome": "" if nome == e.get("address") else nome}

    @staticmethod
    def _para(m):
        return ", ".join(p["emailAddress"].get("address") or "" for p in m.get("toRecipients") or ())

    @staticmethod
    def _data(m):
        if not m.get("receivedDateTime"):     # um rascunho pode não ter
            return 0
        return int(datetime.fromisoformat(m["receivedDateTime"].replace("Z", "+00:00")).timestamp() * 1000)

    def ler(self, id):
        campos = "id,from,replyTo,toRecipients,subject,receivedDateTime,body,hasAttachments"
        m, anexos = _juntos(lambda: self._json("GET", f"{GRAPH}/messages/{_q(id)}?$select={campos}"),
                            lambda: self._json("GET", f"{GRAPH}/messages/{_q(id)}/attachments?$select=id,name,size")["value"])
        return {**self._de(m), "para": self._para(m),
                "responderPara": next((p["emailAddress"].get("address") or "" for p in m.get("replyTo") or ()), ""),
                "assunto": m.get("subject") or "(sem assunto)", "data": self._data(m), "texto": cortado((m.get("body") or {}).get("content")),
                "anexos": [{"id": a["id"], "nome": a.get("name") or "anexo", "bytes": a.get("size") or 0} for a in anexos
                           if a.get("@odata.type", "#microsoft.graph.fileAttachment") == "#microsoft.graph.fileAttachment"]}

    def marcar(self, id, lido):
        self._pedir("PATCH", f"{GRAPH}/messages/{_q(id)}", {"isRead": lido})

    def mover(self, id, destino):
        self._pedir("POST", f"{GRAPH}/messages/{_q(id)}/move", {"destinationId": PASTAS[destino]})

    # ---- limpeza ----
    def varrer(self, pasta, aoAndar, limite=None):
        """promo: tem link de descadastro."""
        pasta = f"{GRAPH}/mailFolders/{_q(pasta or 'inbox')}"
        campos = "id,from,subject,receivedDateTime,flag,internetMessageId,internetMessageHeaders"
        total = self._json("GET", f"{pasta}?$select=totalItemCount")["totalItemCount"]
        url, achados = f"{pasta}/messages?$top=100&$select={campos}", {}
        while url:
            r = self._json("GET", url)
            for m in r["value"]:
                achados[m["id"]] = {
                    "id": m["id"], **self._de(m), "assunto": m.get("subject") or "", "data": self._data(m), "messageId": m.get("internetMessageId") or "",
                    "estrela": (m.get("flag") or {}).get("flagStatus") == "flagged",
                    "promo": any(str(h.get("name")).lower() == "list-unsubscribe" for h in m.get("internetMessageHeaders") or ())}
            aoAndar(len(achados), max(total, len(achados)))
            url = r.get("@odata.nextLink") if not limite or len(achados) < limite else None
        return list(achados.values())[:limite]

    def criarPasta(self, nome):
        """O id da pasta com esse nome ("Pai/Filha" também). Cria o que falta."""
        existem, pai, caminho = {p["nome"].lower(): p["id"] for p in self.pastas()}, "", ""
        for parte in nome.split("/"):
            caminho = f"{caminho}/{parte}".lstrip("/")
            onde = f"{GRAPH}/mailFolders/{_q(pai)}/childFolders" if pai else f"{GRAPH}/mailFolders"
            pai = existem.get(caminho.lower()) or self._json("POST", onde, {"displayName": parte})["id"]
        return pai

    def moverVarios(self, ids, destino):
        """O id não muda quando o e-mail muda de pasta (ImmutableId). Um que não foi não segura os outros."""
        def um(id):
            try:
                self._pedir("POST", f"{GRAPH}/messages/{_q(id)}/move", {"destinationId": destino or "inbox"})
                return True
            except SemResposta:
                raise
            except Falhou as erro:
                if getattr(erro, "codigo", 0) != 404:
                    raise
                return False                  # não existe mais
        with ThreadPoolExecutor(4) as grupo:
            return {i: i for i, foi in zip(ids, grupo.map(um, ids)) if foi}

    def acharMensagens(self, pasta, messageIds):
        achados = {}
        for i in messageIds:
            filtro = urllib.parse.quote("internetMessageId eq '" + i.replace("'", "''") + "'", safe="")
            r = self._json("GET", f"{GRAPH}/mailFolders/{_q(pasta or 'inbox')}/messages?$select=id&$filter={filtro}")["value"]
            if r:
                achados[i] = r[0]["id"]
        return achados

    def anexo(self, id, a):
        return self._pedir("GET", f"{GRAPH}/messages/{_q(id)}/attachments/{_q(a)}/$value")

    def enviar(self, m):
        """Monta o rascunho no Outlook e manda. Só a última chamada envia: uma falha antes dela é certeza de que nada saiu."""
        corpo = {"subject": m["assunto"], "body": {"contentType": "Text", "content": m["texto"]},
                 "toRecipients": [{"emailAddress": {"address": x}} for x in m["para"]],
                 "ccRecipients": [{"emailAddress": {"address": x}} for x in m["cc"]]}
        id = ""
        try:
            if m.get("original"):             # mantém a conversa; o corpo é trocado inteiro pelo que a pessoa aprovou
                id = self._json("POST", f"{GRAPH}/messages/{_q(m['original']['id'])}/createReply")["id"]
                self._pedir("PATCH", f"{GRAPH}/messages/{_q(id)}", corpo)
            else:
                id = self._json("POST", f"{GRAPH}/messages", corpo)["id"]
        except Falhou as erro:
            self._descartar(id)
            raise Falhou(str(erro)) from erro
        try:
            self._pedir("POST", f"{GRAPH}/messages/{_q(id)}/send")
        except SemResposta:
            raise
        except Falhou:
            self._descartar(id)
            raise

    def _descartar(self, id):
        if id:
            try:
                self._pedir("DELETE", f"{GRAPH}/messages/{_q(id)}")
            except Falhou:
                pass
