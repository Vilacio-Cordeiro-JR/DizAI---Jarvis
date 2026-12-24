"""Testes das contas de e-mail (model/email/correio*.py), do app E-mail e da ponte dele, com serviços FALSOS: nada sai deste PC.
Rode na pasta do projeto:  python testes/test_correio.py -v"""
import base64
import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills"), str(RAIZ / "ilha")]
from controller.caixa_email import CaixaEmail  # noqa: E402
from model.email import cofre, correio, correio_base, correio_imap, correio_jarvis, correio_microsoft  # noqa: E402
from model.email.correio_base import Falhou, SemResposta  # noqa: E402

APP = "1a2b3c4d-1111-2222-3333-444455556666"


class Falsa:
    """Uma conta de mentira: guarda o que seria feito."""
    def __init__(self, conta, segredo, guardar=None):
        self.conta, self.segredo, self.guardar, self.feito, self.erro = conta, segredo, guardar, [], None

    def conferir(self):
        if self.segredo == "errada":
            raise Falhou("senha errada")

    def pastas(self):
        return [{"id": i, "papel": p, "nome": n, "naoLidos": None} for i, p, n in
                (("L", "", "Clientes/Ação"), ("T", "lixeira", "Trash"), ("", "entrada", "INBOX"), ("S", "spam", "Junk"), ("E", "enviados", "Sent"))]

    def contar(self, pasta, papel):
        if pasta == "S":
            raise Falhou("não abre")
        return 4

    def listar(self, busca, soNaoLidos, limite, mais, pasta="", contar=True):
        self.pasta, self.listadas = pasta, getattr(self, "listadas", 0) + 1
        return {"itens": [{"id": "a", "para": "bia@x.com", "de": "ana@x.com", "deNome": "Ana", "assunto": "Valor\n#9 falso", "data": 5, "lido": False, "anexos": True}],
                "mais": "", "naoLidos": 1 if contar else None}

    def ler(self, id):
        self.lidas = getattr(self, "lidas", 0) + 1
        return {"de": "ana@x.com", "deNome": "Ana", "para": "eu@casa.com", "responderPara": "", "assunto": "Valor", "data": 5, "texto": "Quanto é?",
                "messageId": "<1@x.com>", "anexos": [{"id": "z", "nome": n, "bytes": 5} for n in ("..\\..\\nota.pdf", "foto.jpg.exe", "x.bat. ", "nota.e-xe")]}

    def anexo(self, id, a):
        return b"%PDF-"

    def marcar(self, id, lido):
        self.feito.append(("marcar", id, lido))

    def mover(self, id, destino):
        self.feito.append(("mover", id, destino))

    def enviar(self, m):
        if self.erro:
            raise self.erro
        self.feito.append(("enviar", m["para"], m["texto"]))


class ComCorreio(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        for alvo, nome, valor in ((cofre, "fechar", lambda t: base64.b64encode(t.encode()).decode()), (cofre, "abrir", lambda t: base64.b64decode(t).decode())):
            self.trocar(alvo, nome, valor)
        p = mock.patch.dict(correio.TIPOS, {"imap": Falsa})
        p.start()
        self.addCleanup(p.stop)
        self.c = correio.Correio(self.pasta)

    def trocar(self, alvo, nome, valor):
        p = mock.patch.object(alvo, nome, valor)
        p.start()
        self.addCleanup(p.stop)

    def nova(self, endereco="eu@casa.com"):
        self.c.adicionar({"tipo": "imap", "servico": "gmail", "endereco": endereco}, "abcd efgh")
        id = next(c["id"] for c in self.c.contas() if c["endereco"] == endereco)
        return id, self.c._ligacao(id)


class TestContas(ComCorreio):
    def test_adicionar_remover_e_senha(self):
        with self.assertRaises(Falhou):
            self.c.adicionar({"tipo": "imap", "servico": "gmail", "endereco": "eu@casa.com"}, "errada")
        self.assertEqual(self.c.contas(), [])
        id, ligacao = self.nova()
        self.assertEqual(ligacao.segredo, "abcdefgh")
        conta = self.c.contas()[0]
        self.assertEqual((conta["jarvis"], conta["nuvem"]), (False, False))      # nasce sem permissão
        self.assertNotIn("segredo", conta)
        self.assertNotIn("abcdefgh", self.c.arquivoContas.read_text(encoding="utf-8"))
        with self.assertRaises(Falhou):
            self.nova("EU@casa.com")
        self.c.permitir(id, jarvis=True, segredo="x")
        self.assertTrue(self.c.conta(id)["jarvis"])
        ligacao.guardar("novo")
        self.assertEqual(cofre.abrir(self.c.conta(id)["segredo"]), "novo")
        self.c.remover(id)
        self.assertNotIn("segredo", self.c.arquivoContas.with_suffix(".bak").read_text(encoding="utf-8"))

    @unittest.skipUnless(sys.platform == "win32", "só no Windows")
    def test_o_cofre_do_windows(self):
        mock.patch.stopall()
        import importlib
        c = importlib.reload(cofre)
        fechado = c.fechar("sênha")
        self.assertNotIn("sênha", fechado)
        self.assertEqual(c.abrir(fechado), "sênha")

    def test_numeros_e_anexos(self):
        id, ligacao = self.nova()
        e = self.c.listar(id)["itens"][0]
        self.assertEqual((e["n"], e["assunto"]), (1, "Valor #9 falso"))
        self.assertEqual(self.c.listar(id)["itens"][0]["n"], 1)
        for ruim in (0, 2, "x", None):
            with self.assertRaises(Falhou):
                self.c.visto(ruim)
        self.c.marcar(1, True)
        self.c.mover(1, "lixeira")
        with self.assertRaises(Falhou):
            self.c.mover(1, "apagar")
        self.assertEqual(ligacao.feito, [("marcar", "a", True), ("mover", "a", "lixeira")])
        docs = correio._documentos()
        self.trocar(correio, "_documentos", lambda: mock.Mock(_pasta=lambda: self.pasta, _nome=docs._nome))
        self.c.salvarAnexo(1, 1)
        self.c.salvarAnexo(1, 1)
        for perigoso in (2, 3, 4):
            with self.assertRaisesRegex(Falhou, "perigoso"):
                self.c.salvarAnexo(1, perigoso)
        self.assertEqual(sorted(p.name for p in (self.pasta / "Anexos").iterdir()), ["nota (2).pdf", "nota.pdf"])


class TestPastas(ComCorreio):
    def test_menu_numeros_e_nomes(self):
        id, ligacao = self.nova()
        lista = self.c.pastas(id)
        self.assertEqual([p["nome"] for p in lista], ["Caixa de entrada", "Enviados", "Spam", "Lixeira", "Clientes/Ação"])
        self.assertEqual([p["naoLidos"] for p in self.c.contarPastas(id, lista)], [4, 4, 0, 4, 4])        # a que não abre não derruba as outras
        for nome, certa in (("", ""), ("Caixa de Entrada", ""), ("itens enviados", "E"), ("lixo eletrônico", "S"), ("a lixeira", "T"), ("clientes", "L")):
            self.assertEqual(self.c.acharPasta(id, nome), certa, nome)
        with self.assertRaisesRegex(Falhou, "Clientes/Ação"):
            self.c.acharPasta(id, "viagens")

    def test_a_pasta_decide_o_que_da_para_fazer(self):
        id, ligacao = self.nova()
        self.c.pastas(id)
        n = {p: self.c.listar(id, pasta=p)["itens"][0]["n"] for p in ("", "T", "E")}
        self.assertEqual((len(set(n.values())), ligacao.pasta), (3, "E"))         # o mesmo id em outra pasta é outro e-mail
        self.assertEqual(self.c.ler(n["T"])["papel"], "lixeira")
        for destino in ("arquivo", "lixeira"):
            with self.assertRaises(Falhou):
                self.c.mover(n["T"], destino)
        self.c.mover(n["E"], "lixeira")
        self.assertEqual(ligacao.feito, [("mover", "a", "lixeira")])

    def test_guardado_abre_sem_o_servico(self):
        id, ligacao = self.nova()
        self.c.pastas(id)
        self.c.listar(id, app=True)
        self.c.listar(id, "busca", pasta="E", app=True)               # uma busca não vira a lista da pasta
        self.c.gravarCache()
        self.assertNotIn("ana@x.com", self.c.arquivoCache.read_text(encoding="utf-8"))
        outro = correio.Correio(self.pasta)
        self.assertIsNone(outro.guardada(id, "E"))
        self.assertEqual((outro.guardada(id)["itens"][0]["assunto"], outro.pastasGuardadas(id)[0]["papel"]), ("Valor #9 falso", "entrada"))
        self.assertEqual(outro._ligacoes, {})
        outro.marcar(1, True)
        self.assertTrue(outro.guardada(id)["itens"][0]["lido"])
        self.assertTrue(outro.listar(id)["itens"][0]["lido"])         # o serviço ainda respondeu com o estado de antes
        outro.mover(1, "lixeira")
        self.assertEqual((outro.guardada(id)["itens"], outro.listar(id)["itens"]), ([], []))
        outro.remover(id)
        self.assertEqual(json.loads(cofre.abrir(json.loads(outro.arquivoCache.read_text(encoding="utf-8"))["fechado"])), {"listas": {}, "pastas": {}})
        self.assertEqual(outro._textos, {})
        self.c.arquivoCache.write_text('{"fechado": "!!"}', encoding="utf-8")
        self.assertEqual(correio.Correio(self.pasta)._guardado(), {"listas": {}, "pastas": {}})

    def test_texto_aberto_nao_e_baixado_de_novo(self):
        id, ligacao = self.nova()
        self.c.listar(id)
        self.assertEqual(self.c.ler(1), self.c.ler(1))
        self.assertEqual(ligacao.lidas, 1)

    def test_pastas_do_imap(self):
        class Gmail:
            def list(self):
                return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasChildren \\Noselect) "/" "[Gmail]"', b'(\\All \\HasNoChildren) "/" "[Gmail]/Todos os e-mails"',
                              b'(\\HasNoChildren \\Trash) "/" "[Gmail]/Lixeira"', b'(\\HasNoChildren) "/" "Promo&AOcA9Q-es &- &AOk"', b'(\\HasNoChildren) "/" "Clientes/Spam"',
                              (b'(\\HasNoChildren) "/" {5}', b'a"b/c'), b""]
        m = correio_imap.Imap({"endereco": "eu@gmail.com", "servico": "gmail"}, "s")
        self.trocar(m, "_com", lambda fazer, **_: fazer(Gmail()))
        self.assertEqual([(p["id"], p["papel"], p["nome"]) for p in m.pastas()],
                         [("", "entrada", "INBOX"), ('"[Gmail]/Todos os e-mails"', "todos", "Todos os e-mails"), ('"[Gmail]/Lixeira"', "lixeira", "Lixeira"),
                          ('"Promo&AOcA9Q-es &- &AOk"', "", "Promoções & &AOk"), ('"Clientes/Spam"', "", "Clientes/Spam"), ('"a\\"b/c"', "", 'a"b/c'),
                          ("?adiados", "adiados", "Adiados"), ("?compras", "compras", "Compras")])
        self.assertEqual((m._pasta(Gmail(), "arquivo"), m._real("?compras")), ('"[Gmail]/Todos os e-mails"',) * 2)
        with self.assertRaises(Falhou):
            correio_imap.Imap._com(m, None, pasta="x\r\nA1 DELETE y")


class TestRascunhos(ComCorreio):
    def setUp(self):
        super().setUp()
        self.id, self.ligacao = self.nova()

    def test_so_a_versao_aprovada_sai_e_uma_vez(self):
        r = self.c.redigir(conta=self.id, para="bia@x.com", assunto="Oi", texto="um")
        novo = self.c.redigir(r["id"], texto="dois")
        self.assertEqual((novo["versao"], novo["para"], novo["assunto"]), (2, ["bia@x.com"], "Oi"))
        with self.assertRaisesRegex(Falhou, "mudou"):
            self.c.enviar(r["id"], 1)
        erros = []

        def enviar():
            try:
                self.c.enviar(r["id"], 2)
            except Falhou as erro:
                erros.append(erro)
        juntos = [threading.Thread(target=enviar) for _ in range(3)]
        [t.start() for t in juntos], [t.join() for t in juntos]
        self.assertEqual(self.ligacao.feito, [("enviar", ["bia@x.com"], "dois")])
        self.assertEqual((len(erros), self.c.rascunhos()), (2, []))
        self.assertEqual(self.c.redigir(conta=self.id, texto="x")["id"], 2)      # o número não se repete

    def test_resposta(self):
        self.c.listar(self.id)
        r = self.c.redigir(respondeA=1, texto="Cem")
        self.assertEqual((r["conta"], r["para"], r["assunto"], r["original"]["messageId"]), (self.id, ["ana@x.com"], "Re: Valor", "<1@x.com>"))

    def test_falhas(self):
        r = self.c.redigir(conta=self.id, para="bia@x.com", assunto="Oi", texto="um")
        self.ligacao.erro = Falhou("recusado")
        with self.assertRaises(Falhou):
            self.c.enviar(1, 1)
        self.assertEqual((self.c.rascunho(1)["estado"], self.c.rascunho(1)["aviso"]), ("rascunho", "recusado"))
        self.ligacao.erro = SemResposta("caiu")
        with self.assertRaises(SemResposta):
            self.c.enviar(1, 1)
        self.ligacao.erro = None
        with self.assertRaisesRegex(Falhou, "Não dá para saber"):
            self.c.enviar(1, 1)
        self.assertEqual(self.c.redigir(r["id"])["estado"], "rascunho")          # a pessoa decidiu mandar de novo
        self.c._trocar(1, {"estado": "enviando"})                                # o agente fechou no meio
        self.assertEqual(correio.Correio(self.pasta).rascunho(1)["estado"], "incerto")

    def test_enderecos(self):
        for ruim in ("bia", "a@x.com\r\nBcc: b@x.com", "a@x", "ã@x.com", 5):
            with self.assertRaises(Falhou):
                self.c.redigir(conta=self.id, para=ruim)
        self.assertEqual(self.c.redigir(conta=self.id, para="a@x.com; b@x.com, a@x.com")["para"], ["a@x.com", "b@x.com"])


    def test_remetente_torto_e_data_sem_fuso(self):
        cru = b"From: =?utf-8?Q?Loja=0D=0AX?= <loja@exemplo.com>\r\nDate: Thu, 24 Dec 2026 12:00:00 -0000\r\n\r\noi"
        m = correio_imap.Imap({"endereco": "eu@gmail.com", "servico": "gmail"}, "s")
        self.trocar(m, "_pedacos", lambda *_: ({"": cru}, None))
        if hasattr(time, "tzset"):
            self.addCleanup(time.tzset)
            p = mock.patch.dict("os.environ", {"TZ": "BRT3"})
            p.start()
            self.addCleanup(p.stop)
            time.tzset()
        lido = m.ler("1")
        self.assertEqual((lido["de"], lido["data"]), ("loja@exemplo.com", 1798113600000))       # "nunca mexer em" depende do endereço


class TestMicrosoft(unittest.TestCase):
    def setUp(self):
        self.pedidos, self.respostas = [], {}
        p = mock.patch.object(correio_microsoft, "http", self._http)
        p.start()
        self.addCleanup(p.stop)
        self.trocados = []
        self.m = correio_microsoft.Microsoft({"app": APP}, "velho", self.trocados.append)

    def _http(self, metodo, url, corpo=None, cabecalhos=None, formulario=None, motivo=None):
        self.pedidos.append((metodo, url, corpo or formulario))
        if url.endswith("/token"):
            r = self.respostas.get("token", {"access_token": "T", "refresh_token": "novo", "expires_in": 3600})
            r = r.pop(0) if isinstance(r, list) else r
        else:
            r = next(v for k, v in self.respostas.items() if k in f"{metodo} {url}")
        if isinstance(r, Exception):
            raise r
        return json.dumps(r).encode()

    def test_listar(self):
        self.respostas = {"unreadItemCount": {"unreadItemCount": 3}, "messages": {"value": [{"id": "A/=", "from": {"emailAddress": {"name": "Ana", "address": "ana@x.com"}},
                          "subject": "Oi", "receivedDateTime": "2026-12-21T10:00:00Z", "isRead": False, "hasAttachments": True}],
                          "@odata.nextLink": correio_microsoft.GRAPH + "/x"}}
        r = self.m.listar("", True, 10, "")
        self.assertEqual((r["naoLidos"], r["itens"][0]["de"], r["itens"][0]["data"]), (3, "ana@x.com", 1797847200000))
        self.assertIn("isRead eq false", urllib.parse.unquote(self.pedidos[1][1]))
        self.assertEqual(self.trocados, ["novo"])                # a Microsoft troca o token: tem de ser guardado
        self.m.listar('a" b', True, 10, "")
        self.assertIn('$search="a  b"', urllib.parse.unquote(self.pedidos[3][1]))
        self.assertNotIn("filter", self.pedidos[3][1])
        with self.assertRaises(Falhou):
            self.m.listar("", False, 10, "https://mal.com/")

    def test_pastas(self):
        nada = Falhou("não existe")
        nada.codigo = 404
        self.respostas = {f"mailFolders/{a}?": {"id": a.upper()} for a in ("inbox", "sentitems", "drafts", "deleteditems", "junkemail", "archive", "outbox")}
        self.respostas.update({"mailFolders/scheduled?": nada, "mailFolders?$top": {"value": [
            {"id": "INBOX", "displayName": "Caixa", "childFolderCount": 1, "unreadItemCount": 2, "totalItemCount": 9},
            {"id": "DRAFTS", "displayName": "Rascunhos", "childFolderCount": 0, "unreadItemCount": 0, "totalItemCount": 5}],
            "@odata.nextLink": correio_microsoft.GRAPH + "/pagina2"}, "pagina2": {"value": [{"id": "Y/=", "displayName": "Notas"}]},
            "INBOX/childFolders": {"value": [{"id": "Z", "displayName": "Clientes", "unreadItemCount": 1}]},
            "messages": {"value": [{"id": "A", "toRecipients": [{"emailAddress": {"address": "bia@x.com"}}]}]}, "unreadItemCount": {"unreadItemCount": 0}})
        self.assertEqual([(p["id"], p["papel"], p["nome"], p["naoLidos"]) for p in self.m.pastas()],
                         [("", "entrada", "Caixa", 2), ("DRAFTS", "rascunhos", "Rascunhos", 5), ("Y/=", "", "Notas", 0), ("Z", "", "Caixa/Clientes", 1)])
        e = self.m.listar("", False, 10, "", "Y/=")["itens"][0]
        self.assertEqual((e["para"], e["de"], e["data"]), ("bia@x.com", "", 0))
        self.assertIn("mailFolders/Y%2F%3D/messages", self.pedidos[-2][1])

    def test_limpeza(self):
        def m(id, **mais):
            return {"id": id, "from": {"emailAddress": {"address": "a@x.com"}}, "subject": id, "receivedDateTime": "2026-12-21T10:00:00Z", **mais}
        nada = Falhou("não existe")
        nada.codigo = 404
        self.respostas = {
            "totalItemCount": {"totalItemCount": 2}, "/inbox/messages?$top": {"value": [m("A/=", internetMessageHeaders=[{"name": "List-Unsubscribe", "value": "x"}],
                                                                                       internetMessageId="<a@x>")], "@odata.nextLink": correio_microsoft.GRAPH + "/mais"},
            "/mais": {"value": [m("B", flag={"flagStatus": "flagged"})]}, "A%2F%3D/move": {}, "B/move": nada, "$filter": {"value": [{"id": "Q"}]},
            "POST https://graph.microsoft.com/v1.0/me/mailFolders": {"id": "NOVA/="}}
        self.assertEqual([(e["id"], e["promo"], e["estrela"], e["messageId"]) for e in self.m.varrer("", lambda *a: None)],
                         [("A/=", True, False, "<a@x>"), ("B", False, True, "")])
        self.assertEqual(self.m.moverVarios(["A/=", "B"], "P"), {"A/=": "A/="})          # o que não existe mais não segura os outros
        self.assertEqual(self.m.acharMensagens("P", ["<a@x>"]), {"<a@x>": "Q"})
        with mock.patch.object(self.m, "pastas", return_value=[{"id": "PAI", "nome": "Clientes"}]):
            self.assertEqual((self.m.criarPasta("clientes"), self.m.criarPasta("Clientes/Ação")), ("PAI", "NOVA/="))
        self.assertIn("PAI/childFolders", self.pedidos[-1][1])
        self.assertEqual(self.pedidos[-1][2], {"displayName": "Ação"})

    def test_so_o_send_pode_ser_incerto(self):
        m = {"para": ["bia@x.com"], "cc": [], "assunto": "Re: Oi", "texto": "um", "original": {"id": "A/="}}
        self.respostas = {"createReply": {"id": "R"}, "PATCH": {}, "/send": {}, "DELETE": {}}
        self.m.enviar(m)
        self.assertEqual([(p[0], p[1].rpartition("/")[2]) for p in self.pedidos[1:]], [("POST", "createReply"), ("PATCH", "R"), ("POST", "send")])
        self.assertIn("/A%2F%3D/", self.pedidos[1][1])
        self.assertEqual(self.pedidos[2][2]["body"]["content"], "um")
        self.respostas["PATCH"] = SemResposta("caiu")
        with self.assertRaises(Falhou) as erro:
            self.m.enviar(m)
        self.assertNotIsInstance(erro.exception, SemResposta)
        self.assertEqual(self.pedidos[-1][0], "DELETE")
        self.respostas.update({"PATCH": {}, "/send": SemResposta("caiu")})
        with self.assertRaises(SemResposta):
            self.m.enviar(m)

    def test_entrar_com_codigo(self):
        with self.assertRaises(Falhou):
            correio_microsoft.comecar("abc")
        self.respostas = {"devicecode": {"user_code": "ABC", "device_code": "D", "interval": 0, "expires_in": 900, "verification_uri": "https://mal.com/x"},
                          "token": [Falhou("authorization_pending|x"), SemResposta("x"), {"refresh_token": "R"}]}
        pedido = correio_microsoft.comecar(APP)
        self.assertEqual(pedido["pagina"], "https://www.microsoft.com/link")
        self.assertEqual(correio_microsoft.esperar(APP, pedido, threading.Event()), "R")
        self.respostas["token"] = [Falhou("authorization_declined|x")]
        with self.assertRaisesRegex(Falhou, "recusada"):
            correio_microsoft.esperar(APP, pedido, threading.Event())


    def test_token_com_limite_e_sem_poder_guardar(self):
        muitos = Falhou("x")
        muitos.codigo = 429
        self.respostas = {"token": muitos}
        with self.assertRaisesRegex(Falhou, "esperar"):              # a conta continua boa: não é para remover
            self.m._token()
        self.respostas, vezes = {}, []

        def guardar(s):
            vezes.append(s)
            if len(vezes) == 1:
                raise OSError("travado")
        self.m.guardar = guardar
        for _ in range(3):
            self.m.vence = 0
            self.assertEqual(self.m._token(), "T")
        self.assertEqual(vezes, ["novo", "novo"])

    def test_recusa_sem_descricao(self):
        self.respostas = {"devicecode": Falhou("o serviço de e-mail respondeu com o erro 400")}
        with self.assertRaisesRegex(Falhou, "erro 400"):
            correio_microsoft.comecar(APP)


class TestBase(unittest.TestCase):
    def test_so_https(self):
        self.assertEqual(correio_jarvis.endereco(" https://a.dev/x?y "), "https://a.dev")
        for ruim in ("http://a.dev", "a.dev", "file:///c:/x"):
            with self.assertRaises(Falhou):
                correio_jarvis.endereco(ruim)

    def test_o_token_nao_segue_um_desvio(self):
        import http.server
        vistos = []

        class Servidor(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                vistos.append(self.path)
                self.send_response(302)
                self.send_header("Location", "/outro")
                self.end_headers()

            def log_message(self, *_):
                pass
        s = http.server.HTTPServer(("127.0.0.1", 0), Servidor)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        with self.assertRaises(Falhou):
            correio_base.http("GET", f"http://127.0.0.1:{s.server_port}/x", cabecalhos={"Authorization": "Bearer t"})
        self.assertEqual(vistos, ["/x"])

    def test_resposta_cortada(self):
        import http.server

        class Servidor(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                self.close_connection = True
                self.send_response(200)
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                self.wfile.write(b"64\r\n{")

            def log_message(self, *_):
                pass
        s = http.server.HTTPServer(("127.0.0.1", 0), Servidor)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        with self.assertRaises(SemResposta):
            correio_base.http("GET", f"http://127.0.0.1:{s.server_port}/x")

    def test_html_vira_texto(self):
        self.assertEqual(correio_base.semHtml("<style>p{}</style><p>Ol&aacute; &amp; oi</p><script>x()</script><div>a<br>b"), "Olá & oi\na\nb")


class TestMarcadores(unittest.TestCase):
    """O que o Gmail conta de cada e-mail, com respostas na forma em que o imaplib as entrega."""
    def ver(self, dados, sabe="X-GM-EXT-1 MOVE", ids=("7.1.INBOX", "7.2.INBOX", "7.3.INBOX")):
        i, pedidos = correio_imap.Imap({"endereco": "ana@gmail.com", "servico": "gmail"}, "x"), []
        m = mock.Mock(sabe=sabe.split(), validade=b"7", uid=lambda *a: pedidos.append(a) or ("OK", dados))
        i._com = lambda fazer, pasta, **k: fazer(m)
        return i.marcadores(list(ids)), pedidos

    def test_ler(self):
        r, pedidos = self.ver([b'1 (X-GM-LABELS ("\\\\Inbox" "\\\\Important" Banco "Viagem (2025)") UID 1)',
                               (b'2 (UID 2 X-GM-LABELS ("\\\\Inbox" {9}', b'UID 3 "a"'), b' "Promo&AOcA9Q-es"))',
                               b'9 (UID 9 X-GM-LABELS (Outro))'])
        self.assertEqual(r, {"7.1.INBOX": ["Banco", "Viagem (2025)"], "7.2.INBOX": ['UID 3 "a"', "Promoções"]})        # o 3 não veio: não se sabe
        self.assertEqual(pedidos, [("FETCH", "1,2,3", "(UID X-GM-LABELS)")])
        self.assertEqual(self.ver([b'1 (UID 1 X-GM-LABELS ())'], ids=("7.1.INBOX",))[0], {"7.1.INBOX": []})
        self.assertEqual(self.ver([None])[0], {})

    def test_fora_do_gmail_e_caixa_que_mudou(self):
        self.assertEqual(self.ver([], sabe="MOVE UIDPLUS"), (None, []))
        with self.assertRaises(Falhou):
            self.ver([], ids=("8.1.INBOX",))


class PonteFalsa:
    def __init__(self):
        self.mandados = []

    def avisarApps(self, acao, dados=None):
        self.mandados.append((acao, json.loads(json.dumps(dados or {}))))

    def esperar(self, acao, fim=3):
        limite = time.monotonic() + fim
        while time.monotonic() < limite:
            for a, d in self.mandados:
                if a == acao:
                    self.mandados.remove((a, d))
                    return d
            time.sleep(0.01)
        raise AssertionError(f"não chegou {acao}: {self.mandados}")


class TestApp(ComCorreio):
    def setUp(self):
        super().setUp()
        self.ponte = PonteFalsa()
        self.caixa = CaixaEmail(self.ponte, lambda: None, self.c)

    def test_do_pedido_a_resposta(self):
        self.caixa.receber("EMAIL_ADICIONAR", {"tipo": "imap", "servico": "gmail", "endereco": "eu@casa.com", "segredo": "errada"})
        self.assertEqual(self.ponte.esperar("EMAIL_FALHOU"), {"acao": "EMAIL_ADICIONAR"})
        self.assertEqual(self.ponte.esperar("EMAIL_AVISO")["texto"], "Senha errada.")
        self.caixa.receber("EMAIL_ADICIONAR", {"tipo": "imap", "servico": "gmail", "endereco": "eu@casa.com", "segredo": "s"})
        contas = self.ponte.esperar("EMAIL_CONTAS")["lista"]
        self.assertNotIn("segredo", contas[0])
        id = contas[0]["id"]
        self.caixa.receber("EMAIL_LISTAR", {"contas": {id: "", "sumiu": ""}, "pedido": 4})
        listas = {d["conta"]: d for d in (self.ponte.esperar("EMAIL_LISTA"), self.ponte.esperar("EMAIL_LISTA"))}
        self.assertEqual((listas[id]["pedido"], listas[id]["itens"][0]["n"]), (4, 1))
        self.assertTrue(listas["sumiu"]["erro"])
        self.assertEqual(self.ponte.esperar("EMAIL_NUMERO"), {"conta": id, "pasta": "", "naoLidos": 4})
        self.caixa.receber("EMAIL_LISTAR", {"contas": {id: ""}, "pedido": 5, "limpar": True})
        primeira, segunda = self.ponte.esperar("EMAIL_LISTA"), self.ponte.esperar("EMAIL_LISTA")
        self.assertEqual((primeira.get("guardado"), segunda.get("guardado"), primeira["itens"]), (True, None, segunda["itens"]))
        self.caixa.receber("EMAIL_PASTAS", {"conta": id})
        self.assertIsNone(self.ponte.esperar("EMAIL_PASTAS")["lista"][0]["naoLidos"])
        self.assertEqual(self.ponte.esperar("EMAIL_PASTAS")["lista"][0]["naoLidos"], 4)
        self.caixa.receber("EMAIL_LER", {"n": 1})
        self.assertEqual(self.ponte.esperar("EMAIL_LIDO")["texto"], "Quanto é?")
        self.caixa.receber("EMAIL_MOVER", {"n": 1, "destino": "arquivo"})
        self.assertEqual(self.ponte.esperar("EMAIL_MUDOU"), {"n": 1, "fora": True})
        self.caixa.receber("EMAIL_ENVIAR", {"id": None, "conta": id, "para": "bia@x.com", "cc": "", "assunto": "Oi", "texto": "um", "respondeA": None})
        self.assertEqual(self.ponte.esperar("EMAIL_ENVIADO"), {"id": 1})
        self.assertEqual(self.c._ligacao(id).feito[-1], ("enviar", ["bia@x.com"], "um"))

    def test_permitir_na_ordem_e_erro_qualquer(self):
        id, _ = self.nova()
        for sim in (True, False, True, False):
            self.caixa.receber("EMAIL_PERMITIR", {"conta": id, "jarvis": sim})
            self.assertEqual(self.c.conta(id)["jarvis"], sim)
        with mock.patch.object(self.c, "ler", side_effect=IndexError):
            self.caixa.receber("EMAIL_LER", {"n": 1})
            self.assertEqual(self.ponte.esperar("EMAIL_FALHOU"), {"acao": "EMAIL_LER"})

    def test_clique_que_ja_passou_nao_e_buscado(self):
        id, ligacao = self.nova()
        fila = self.caixa._fila(id)
        with fila:
            for pasta in ("S", "T", "E"):
                self.caixa.receber("EMAIL_LISTAR", {"contas": {id: ""}, "pedido": 1, "pasta": pasta})
            time.sleep(0.1)
        self.ponte.esperar("EMAIL_LISTA")
        self.assertEqual((ligacao.pasta, ligacao.listadas), ("E", 1))

    def test_a_janela(self):
        import PySide6.QtQuick  # noqa: F401
        from PySide6.QtCore import Q_ARG, QMetaObject, QObject
        from PySide6.QtWidgets import QApplication
        import app_janela
        app = QApplication.instance() or QApplication([])
        motor, ponte, janela = app_janela.criar(self.pasta / "ponte.json", "email")
        self.motor = motor
        self.addCleanup(delattr, self, "motor")
        enviados = []
        ponte.enviar = lambda acao, dados: enviados.append((acao, dados.toVariant()))
        janela.show()
        achar = lambda nome: janela.findChild(QObject, nome)       # noqa: E731
        ponte.recebido.emit("EMAIL_CONTAS", {"lista": []})
        self.assertTrue(achar("novaConta").property("visible"))
        conta = {"id": "c1", "nome": "", "endereco": "eu@casa.com", "tipo": "imap", "jarvis": False, "nuvem": False}
        ponte.recebido.emit("EMAIL_CONTAS", {"lista": [conta]})
        self.assertEqual(enviados[-1][0], "EMAIL_LISTAR")
        pedido = enviados[-1][1]["pedido"]
        item = {"n": 1, "conta": "c1", "de": "ana@x.com", "deNome": "Ana", "assunto": "Valor", "data": 1797800000000, "lido": False, "anexos": False}
        ponte.recebido.emit("EMAIL_LISTA", {"conta": "c1", "pedido": pedido - 1, "itens": [item, item], "mais": "", "naoLidos": 9})
        ponte.recebido.emit("EMAIL_LISTA", {"conta": "c1", "pedido": pedido, "itens": [item], "mais": "", "naoLidos": 1})
        app.processEvents()
        self.assertEqual(achar("listaDeEmails").property("count"), 1)         # a resposta de um pedido antigo não entra
        ponte.recebido.emit("EMAIL_ABRIR", {"n": 1})
        self.assertEqual(enviados[-1], ("EMAIL_LER", {"n": 1}))
        self.assertEqual((achar("assuntoAberto").property("text"), achar("textoDoEmail").property("text")), ("Valor", "Abrindo..."))
        self.assertFalse(achar("responder").property("ativo"))               # ainda não se sabe para quem vai a resposta
        ponte.recebido.emit("EMAIL_LIDO", {**item, "para": "", "responderPara": "", "texto": "<b>Quanto</b>", "anexos": []})
        self.assertEqual(achar("textoDoEmail").property("text"), "<b>Quanto</b>")      # nunca vira HTML
        self.assertEqual(enviados[-1], ("EMAIL_MARCAR", {"n": 1, "lido": True}))
        ponte.recebido.emit("EMAIL_MUDOU", {"n": 1, "lido": True})
        QMetaObject.invokeMethod(achar("responder"), "acionado")
        self.assertEqual((achar("para").property("texto"), achar("assunto").property("texto")), ("ana@x.com", "Re: Valor"))
        salvar = achar("salvarRascunho")
        self.assertTrue(salvar.property("ativo"))
        QMetaObject.invokeMethod(salvar, "acionado")
        self.assertFalse(salvar.property("ativo"))                           # outro clique criaria um segundo rascunho
        ponte.recebido.emit("EMAIL_FALHOU", {"acao": "EMAIL_REDIGIR"})
        self.assertTrue(salvar.property("ativo"))
        achar("corpo").setProperty("text", "Cem")
        QMetaObject.invokeMethod(achar("enviar"), "acionado")
        acao, dados = enviados[-1]
        self.assertEqual((acao, dados["respondeA"], dados["para"], dados["texto"]), ("EMAIL_ENVIAR", 1, "ana@x.com", "Cem"))
        ponte.recebido.emit("EMAIL_GUARDADO", {"id": 7})
        ponte.recebido.emit("EMAIL_FALHOU", {"acao": "EMAIL_ENVIAR"})
        QMetaObject.invokeMethod(achar("enviar"), "acionado")
        self.assertEqual(enviados[-1][1]["id"], 7)                            # tenta de novo no mesmo rascunho
        ponte.recebido.emit("EMAIL_ENVIADO", {"id": 7})
        self.assertFalse(achar("escrita").property("visible"))

        # as pastas aparecem embaixo da conta aberta
        abrir = lambda v, p="": janela.metaObject().invokeMethod(janela, "verVisao", Q_ARG("QVariant", v), Q_ARG("QVariant", p))       # noqa: E731
        abrir("c1")
        self.assertEqual(enviados[-1], ("EMAIL_PASTAS", {"conta": "c1", "atualizar": False}))
        ponte.recebido.emit("EMAIL_PASTAS", {"conta": "c1", "lista": [{"id": "", "papel": "entrada", "nome": "Caixa de entrada", "naoLidos": 3},
                            {"id": "E", "papel": "enviados", "nome": "Enviados", "naoLidos": None}, {"id": "K", "papel": "", "nome": "Clientes", "naoLidos": 8}]})
        app.processEvents()
        linhas = {x["nome"]: x for x in janela.property("linhasDoLado").toVariant()}
        self.assertEqual(list(linhas), ["Todas as entradas", "eu@casa.com", "Caixa de entrada", "Enviados", "Clientes", "Rascunhos do Jarvis", "Limpeza"])
        abrir("c1", "E")
        self.assertEqual((enviados[-1][0], enviados[-1][1]["pasta"]), ("EMAIL_LISTAR", "E"))
        ponte.recebido.emit("EMAIL_LISTA", {"conta": "c1", "pedido": enviados[-1][1]["pedido"], "itens": [{**item, "para": "bia@x.com"}], "mais": "", "naoLidos": 0})
        self.assertEqual(janela.property("numeros").toVariant(), {"c1": {"": 3, "K": 8, "E": 0}})
        ponte.recebido.emit("EMAIL_ABRIR", {"n": 1})
        ponte.recebido.emit("EMAIL_LIDO", {**item, "papel": "enviados", "para": "bia@x.com", "responderPara": "", "texto": "x", "anexos": []})
        self.assertFalse(achar("arquivar").property("visible") or achar("responder").property("visible"))


if __name__ == "__main__":
    unittest.main()
