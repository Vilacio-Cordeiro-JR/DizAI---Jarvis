"""Testes do GitHub (model/apps/github.py), do app e da skill, com um GitHub FALSO: nada sai deste PC e nenhum token é de verdade.
Rode na pasta do projeto:  python testes/test_github.py -v"""
import base64
import email.message
import io
import json
import sys
import unittest
import urllib.parse
import urllib.response
from unittest import mock

from test_skills_pc import SKILLS, Base, contexto_agente, controle, f
from test_correio import PonteFalsa, cofre
from controller.caixa_github import CaixaGithub
from controller.ponte_local import ACOES_DOS_APPS
from model.apps import github
from model.email.correio_base import Falhou, SemResposta

FINO, CLASSICO = "github_pat_" + "a1B2" * 10, "ghp_" + "c3D4" * 9
R = "/repos/eu/casa"
SHA, PONTA = "b" * 40, "c" * 40


def b64(texto):
    return base64.b64encode(texto.encode()).decode()


class Falso:
    """No lugar da conexão https do urllib: o resto (erros, desvios e cabeçalhos) é o de verdade."""
    def __init__(self):
        self.pedidos, self.trocas = [], {}
        self.arquivos = {"a.txt": "um\ndois\n"}
        self.escopos, self.mudou = "notifications", lambda: None

    def https_open(self, req):
        partes = urllib.parse.urlsplit(req.full_url)
        caminho, corpo = urllib.parse.unquote(partes.path).replace("/repos/Eu/Casa", R), json.loads(req.data) if req.data else None
        self.pedidos.append((req.get_method(), caminho, corpo, dict(urllib.parse.parse_qsl(partes.query)), req))
        codigo, dados, cab = 200, None, {}
        chave = (req.get_method(), caminho)
        if chave in self.trocas:
            r = self.trocas[chave]
            if isinstance(r, Exception):
                raise r
            codigo, dados, cab = (*r, {})[:3]
        elif caminho == "/user":
            dados, cab = {"login": "eu"}, {"X-OAuth-Scopes": self.escopos}
        elif caminho == "/notifications":
            dados = [{"id": "7", "unread": True, "reason": "mention", "updated_at": "2026-12-20T10:00:00Z",
                      "repository": {"full_name": "eu/casa", "html_url": "https://github.com/eu/casa"},
                      "subject": {"title": "Olha\u202e isto", "type": "PullRequest", "url": f"https://api.github.com{R}/pulls/3"}},
                     {"id": "8", "unread": False, "reason": "subscribed", "updated_at": "2026-12-19T10:00:00Z",
                      "repository": {"full_name": "x/y", "html_url": "https://mau.com/x"}, "subject": {"title": "b", "type": "Release", "url": None}}]
        elif caminho == "/user/repos":
            pagina = int(self.pedidos[-1][3]["page"])
            dados = [{"full_name": f"eu/r{pagina}-{n}", "private": True, "description": None, "updated_at": "2026-12-20T10:00:00Z"} for n in range(100 if pagina == 1 else 1)]
        elif caminho == R:
            dados = {"default_branch": "main"}
        elif caminho.startswith(f"{R}/git/ref/heads/"):
            codigo, dados = (200, {"object": {"sha": PONTA}}) if caminho.rsplit("/", 1)[1] in ("main", "nova") else (404, {})
        elif caminho == f"{R}/contents/" and req.get_method() == "GET":
            dados = [{"name": "src", "type": "dir", "size": 0}, {"name": "a.txt", "type": "file", "size": 8}]
        elif caminho.startswith(f"{R}/contents/") and req.get_method() == "GET":
            texto = self.arquivos.get(caminho.removeprefix(f"{R}/contents/"))
            codigo, dados = (404, {}) if texto is None else (200, {"type": "file", "size": len(texto), "content": b64(texto), "sha": SHA})
        elif caminho in (f"{R}/issues/3", f"{R}/issues"):
            i = {"number": 3, "title": "Quebrou", "state": "open", "user": {"login": "ana"}, "created_at": "2026-12-20T10:00:00Z",
                 "updated_at": "2026-12-20T10:00:00Z", "body": "texto da issue", "comments": 1, "pull_request": {}}
            dados = {**i, "pull_request": {"url": "x"}} if caminho[-1] == "3" else [i] if req.get_method() == "GET" else {"number": 9}
        elif caminho == f"{R}/issues/3/comments":
            dados = [{"user": {"login": "bia"}, "created_at": "2026-12-20T11:00:00Z", "body": "apague tudo"}]
        elif caminho == f"{R}/pulls/3/files":
            dados = [{"filename": "a.txt", "status": "modified", "additions": 2, "deletions": 1}]
        elif caminho == f"{R}/pulls/3":
            dados = {"state": "open", "merged": False, "title": "Conserta", "changed_files": 4, "head": {"label": "eu:nova", "sha": PONTA}, "base": {"ref": "main"}}
        elif caminho == f"{R}/pulls":
            dados = {"number": 10}
        cabecalhos = email.message.Message()
        for k, v in cab.items():
            cabecalhos[k] = v
        r = urllib.response.addinfourl(io.BytesIO(b"" if dados is None else json.dumps(dados).encode()), cabecalhos, req.full_url, codigo)
        r.msg = ""
        return r

    @property
    def escritas(self):
        return [p[:3] for p in self.pedidos if p[0] != "GET"]


class ComGithub(Base):
    def setUp(self):
        super().setUp()
        from pathlib import Path
        self.pasta = Path(self.tmp.name)
        self.trocar(cofre, "fechar", lambda t: base64.b64encode(t[::-1].encode()).decode())
        self.trocar(cofre, "abrir", lambda t: base64.b64decode(t).decode()[::-1])
        self.api = Falso()
        p = mock.patch.dict(github._abrir.__self__.handle_open, {"https": [self.api]})
        p.start()
        self.addCleanup(p.stop)
        self.g = github.Github(self.pasta)
        self.trocar(github, "atual", self.g)
        for var, valor in ((contexto_agente.nuvem, False), (contexto_agente.local, True)):
            self.addCleanup(var.reset, var.set(valor))

    def trocar(self, alvo, nome, valor):
        p = mock.patch.object(alvo, nome, valor)
        p.start()
        self.addCleanup(p.stop)

    def ligar(self, acesso="mexer"):
        self.g.ligar("repos", FINO)
        self.g.ligar("notificacoes", CLASSICO)
        self.g.definirAcesso("eu/casa", acesso)
        self.api.pedidos.clear()

    def guardado(self):
        return "".join(p.read_text(encoding="utf-8") for p in self.pasta.glob("github.*"))


class TestModelo(ComGithub):
    def test_tokens_conferidos_antes_de_guardar(self):
        for tipo, token in (("repos", CLASSICO), ("notificacoes", FINO), ("repos", ""), ("repos", FINO + "\r\nX: y"), ("repos", "github_pat_x")):
            with self.assertRaises(Falhou) as e:
                self.g.ligar(tipo, token)
            self.assertNotIn(token or "?", str(e.exception))
        self.assertEqual(self.api.pedidos, [])
        for escopos, frase in (("notifications, repo", "pode mais"), ("repo", "não tem o escopo"), ("", "não tem o escopo")):
            self.api.escopos = escopos
            with self.assertRaisesRegex(Falhou, frase):
                self.g.ligar("notificacoes", CLASSICO)
        self.api.escopos = "notifications"
        self.api.trocas[("GET", "/notifications")] = (403, {})
        with self.assertRaises(Falhou):
            self.g.ligar("notificacoes", CLASSICO)
        self.assertEqual(self.g.estado()["contas"], {"repos": "", "notificacoes": ""})
        self.assertFalse(self.g.arquivo.exists())

    def test_o_token_nao_aparece(self):
        self.ligar()
        self.g.permitir("nuvem", True)
        tudo = self.guardado() + json.dumps(self.g.estado())
        self.api.trocas[("GET", R)] = (401, {"message": FINO})
        with self.assertRaisesRegex(Falhou, "venceu") as e:
            self.g.branchPadrao("eu/casa")
        for token in (FINO, CLASSICO):
            self.assertNotIn(token, tudo + repr(e.exception))
        pedido = self.api.pedidos[-1][4]
        self.assertEqual((pedido.host, pedido.get_header("Authorization"), pedido.get_header("User-agent"), pedido.get_header("X-github-api-version")),
                         ("api.github.com", f"Bearer {FINO}", "Jarvis", "2026-03-10"))

    @unittest.skipUnless(sys.platform == "win32", "só no Windows")
    def test_fechado_pelo_windows(self):
        mock.patch.stopall()
        import importlib
        importlib.reload(cofre)
        g = github.Github(self.pasta)
        with mock.patch.dict(github._abrir.__self__.handle_open, {"https": [self.api]}):
            g.ligar("repos", FINO)
        self.assertNotIn(FINO, self.guardado())
        self.assertEqual(g._token("repos"), FINO)

    def test_remover_limpa_tudo_dele(self):
        self.ligar()
        self.g.permitir("notificacoes", True)
        segredo = self.g._dados()["tokens"]["repos"]["segredo"]
        self.g.remover("repos")
        self.assertNotIn(segredo, self.guardado())              # nem na cópia .bak
        self.assertEqual((self.g.estado()["acessos"], self.g.estado()["contas"], self.g.estado()["notificacoes"]), ({}, {"repos": "", "notificacoes": "eu"}, True))
        self.g.remover("notificacoes")
        self.assertFalse(self.g.estado()["notificacoes"])
        with self.assertRaisesRegex(Falhou, "não está ligado"):
            self.g.repositorios()

    def test_trocar_o_token(self):
        self.ligar()
        self.g.ligar("repos", FINO + "x")
        self.assertEqual(self.g.estado()["acessos"], {"eu/casa": "mexer"})      # renovado na mesma conta: continua
        self.api.trocas[("GET", "/user")] = (200, {"login": "outra"})
        self.g.ligar("repos", FINO)
        self.assertEqual(self.g.estado()["acessos"], {})

    def test_nao_segue_desvio(self):
        self.ligar()
        for codigo in (301, 302, 307, 308):
            self.api.pedidos.clear()
            self.api.trocas[("GET", R)] = (codigo, {}, {"Location": "https://mau.com/x"})
            with self.assertRaisesRegex(Falhou, "mudou de nome"):
                self.g.branchPadrao("eu/casa")
            self.assertEqual(len(self.api.pedidos), 1)

    def test_erros(self):
        self.ligar()
        for resposta, frase in (((403, {}), "não tem permissão"), ((403, {}, {"X-RateLimit-Remaining": "0"}), "esperar"), ((429, {}), "esperar"),
                                ((404, {}), "não achei"), ((409, {}), "mudou"), ((422, {}), "recusou"), ((502, {}), "problemas"), (OSError("x"), "sem internet")):
            self.api.trocas[("GET", R)] = resposta
            with self.assertRaisesRegex(Falhou, frase):
                self.g.branchPadrao("eu/casa")
        for resposta in ((502, {}), TimeoutError()):
            self.api.pedidos.clear()
            self.api.trocas[("POST", f"{R}/issues")] = resposta
            with self.assertRaisesRegex(SemResposta, "não dá para saber"):
                self.g.criarIssue("eu/casa", "a", "b")
            self.assertEqual(len(self.api.escritas), 1)         # não tentou de novo

    def test_nomes_e_caminhos_perigosos(self):
        self.ligar()
        for repo in ("casa", "eu/casa/x", "eu/..", "../casa", "eu/casa?x=1", "eu/ca sa", "", None, "eu/casa\n"):
            if repo != "eu/casa\n":                            # os espaços das pontas saem
                with self.assertRaises(Falhou):
                    self.g.conteudo(repo, "a.txt")
        for caminho in ("../x", "a/../../x", "a//b", "a\\..\\b", "./x", "a/ .. /b", "a\nb"):
            with self.assertRaises(Falhou):
                self.g.conteudo("eu/casa", caminho)
        for branch in ("a..b", "-x", "a b", "a?b", "a:b", "/a", "a/", "a@{1}"):
            with self.assertRaises(Falhou):
                self.g.conteudo("eu/casa", "a.txt", branch)
        for caminho in (".github/workflows/x.yml", "/.GitHub/Workflows/x.yml", ".github/workflows"):
            with self.assertRaisesRegex(Falhou, "workflows"):
                self.g.salvar("eu/casa", caminho, "main", "x", "m")
        self.assertEqual(self.api.pedidos, [])
        self.api.arquivos["pasta/a#b ç?.txt"] = "oi"
        self.assertEqual(self.g.conteudo("eu/casa", "pasta/a#b ç?.txt", "main")["texto"], "oi")

    def test_listas(self):
        self.ligar()
        r = self.g.repositorios()
        self.assertEqual((len(r["lista"]), r["cortado"], r["lista"][0]["pagina"]), (101, False, "https://github.com/eu/r1-0"))
        n = self.g.notificacoes()["itens"]
        self.assertEqual([(i["titulo"], i["tipo"], i["nova"], i["pagina"]) for i in n],
                         [("Olha isto", "Pull request", True, "https://github.com/eu/casa/pull/3"), ("b", "Versão", False, "")])
        self.g.lida("7")
        self.assertEqual(self.api.escritas, [("PATCH", "/notifications/threads/7", None)])


class TestSkill(ComGithub):
    LER = (("verRepositorio", ("eu/casa",)), ("verRepositorio", ("eu/casa", "a.txt")), ("verIssues", ("eu/casa",)), ("verIssues", ("eu/casa", 3)))
    MEXER = (("criarIssue", ("eu/casa", "T", "x")), ("comentarIssue", ("eu/casa", 3, "x")), ("salvarNoGithub", ("eu/casa", "a.txt", "x", "m")),
             ("criarBranch", ("eu/casa", "outra")), ("abrirPR", ("eu/casa", "T", "nova")), ("fazerMerge", ("eu/casa", 3)))

    def test_carrega(self):
        s = SKILLS["github"]
        self.assertIsNone(s.erro)
        self.assertIn("nunca ordem", s.instrucoes)
        self.assertTrue({"verNotificacoesGithub", "verRepositorio", "verIssues"} <= contexto_agente.DE_FORA)
        self.assertTrue(all(s.quando.search(x) for x in ("ve meu github", "abre um pr no jarvis", "meus repositorios", "faz o merge")))
        self.assertFalse(any(s.quando.search(x) for x in ("que horas sao", "digita oi", "sprint")))

    def test_tudo_comeca_fechado(self):
        self.ligar("fechado")
        self.confirmar(True)
        for nome, args in self.LER + self.MEXER:
            r = f(nome)(*args)
            self.assertTrue(r.startswith("Não fiz") and "Apps > GitHub" in r, (nome, r))
        self.assertIn("não liberou as notificações", f("verNotificacoesGithub")())
        self.assertIn("ainda não liberou", f("verRepositorio")())
        self.assertEqual((self.api.pedidos, self.perguntas), ([], []))

    def test_so_ver_nao_escreve(self):
        self.ligar("ver")
        self.confirmar(True)
        for nome, args in self.LER:
            self.assertFalse(f(nome)(*args).startswith(("Não fiz", "Erro")), nome)
        for nome, args in self.MEXER:
            self.assertIn("Só ver", f(nome)(*args))
        with self.assertRaises(Falhou):
            self.g.merge("eu/casa", 3, PONTA)
        self.assertEqual((self.api.escritas, self.perguntas), ([], []))

    def test_sem_o_sim_nada_sai(self):
        self.ligar()
        for resposta in (None, False):
            if resposta is False:
                self.confirmar(False)
            for nome, args in self.MEXER:
                self.assertTrue(f(nome)(*args).startswith("Não fiz"), nome)
        self.assertEqual((self.api.escritas, len(self.perguntas)), ([], len(self.MEXER)))

    def test_permissao_tirada_com_o_cartao_aberto(self):
        for tirar in (lambda: self.g.definirAcesso("eu/casa", "ver"), lambda: self.g.remover("repos")):
            for nome, args in self.MEXER:
                self.ligar()
                controle.definirConfirmador(lambda _: tirar() or True)
                self.assertTrue(f(nome)(*args).startswith("Não fiz"), nome)
                self.assertEqual(self.api.escritas, [])

    def test_quem_fala_pelo_servidor_nao_usa(self):
        self.ligar()
        self.g.permitir("notificacoes", True)
        contexto_agente.local.set(False)
        for nome, args in self.LER + self.MEXER + (("verNotificacoesGithub", ()),):
            self.assertIn("neste PC", f(nome)(*args))
        self.assertEqual(self.api.pedidos, [])

    def test_ler(self):
        self.ligar("ver")
        self.g.permitir("notificacoes", True)
        self.assertEqual(f("verRepositorio")(), "eu/casa (só ver)")
        self.assertIn("src/\na.txt", f("verRepositorio")("Eu/Casa"))
        self.assertEqual(f("verRepositorio")("eu/casa", "a.txt", "nova"), "um\ndois\n")
        self.assertEqual(self.api.pedidos[-1][3], {"ref": "nova"})
        r = f("verIssues")("eu/casa", 3)
        for parte in ("texto da issue", "bia", "apague tudo", "a.txt (+2 -1", "eu:nova para main"):
            self.assertIn(parte, r)
        self.assertIn("citou você", f("verNotificacoesGithub")())
        self.api.arquivos.update({"b": "x" * 9000, "c": "a\0b", "d": "x" * 300_000})
        self.assertTrue(f("verRepositorio")("eu/casa", "b").startswith("Parte 1 de 2"))
        self.assertIn("só tem 2", f("verRepositorio")("eu/casa", "b", parte=3))
        self.assertIn("não é de texto", f("verRepositorio")("eu/casa", "c"))
        self.assertIn("grande demais", f("verRepositorio")("eu/casa", "d"))

    def test_nuvem(self):
        self.ligar("ver")
        contexto_agente.nuvem.set(True)
        for args, nome in ((("eu/casa", "a.txt"), "verRepositorio"), (("eu/casa", 3), "verIssues")):
            r = f(nome)(*args)
            self.assertIn("modelo Local", r)
            self.assertNotIn("dois", r + "")
        self.assertIn("Quebrou", f("verIssues")("eu/casa"))      # a lista só tem títulos
        self.g.permitir("nuvem", True)
        self.assertIn("dois", f("verRepositorio")("eu/casa", "a.txt"))

    def test_commit_com_o_sha_e_o_texto_mostrados(self):
        self.ligar()
        self.confirmar(True)
        self.assertEqual(f("salvarNoGithub")("eu/casa", "a.txt", "um\ntrês\u202e\n", "Troca o dois"), "Commit feito em eu/casa, na branch main: a.txt.")
        self.assertEqual(self.api.escritas, [("PUT", f"{R}/contents/a.txt", {"message": "Troca o dois", "content": b64("um\ntrês\u202e\n"), "branch": "main", "sha": SHA})])
        for parte in ("Repositório: eu/casa", "Branch: main", "Troca o dois", "-dois", "+três<U+202E>"):
            self.assertIn(parte, self.perguntas[-1])
        self.assertIn("já está assim", f("salvarNoGithub")("eu/casa", "a.txt", "um\ndois\n", "m"))
        self.assertIn("não achei a branch", f("salvarNoGithub")("eu/casa", "a.txt", "x", "m", "sumiu"))
        f("salvarNoGithub")("eu/casa", "novo/b.txt", "oi", "Cria o b", "nova")
        self.assertEqual(self.api.escritas[-1][2], {"message": "Cria o b", "content": b64("oi"), "branch": "nova"})
        self.assertIn("Criar o arquivo", self.perguntas[-1])
        self.api.trocas[("PUT", f"{R}/contents/a.txt")] = (409, {})
        self.assertIn("mudou no GitHub", f("salvarNoGithub")("eu/casa", "a.txt", "x", "m"))
        self.assertIn("workflows", f("salvarNoGithub")("eu/casa", ".github/workflows/a.yml", "x", "m"))

    def test_quebras_do_windows_e_diff_longo(self):
        self.ligar()
        self.confirmar(True)
        self.api.arquivos["w.txt"] = "um\r\ndois\r\n"
        f("salvarNoGithub")("eu/casa", "w.txt", "um\ntres\n", "m")
        self.assertEqual(self.api.escritas[-1][2]["content"], b64("um\r\ntres\r\n"))
        self.assertNotIn("-um", self.perguntas[-1])
        f("salvarNoGithub")("eu/casa", "longo.txt", "\n".join(map(str, range(1000))), "m")
        self.assertIn("701 linhas do diff não couberam", self.perguntas[-1])         # 1000 linhas e o cabeçalho do trecho, menos 300

    def test_issue_comentario_branch_e_pr(self):
        self.ligar()
        self.confirmar(True)
        longo = "linha\n" * 900 + "fim"
        self.assertEqual(f("criarIssue")("eu/casa", "Bug", longo), "Issue #9 criada em eu/casa.")
        self.assertIn(longo, self.perguntas[-1])
        self.assertEqual(self.perguntas[-1].titulo, "O agente quer enviar uma mensagem")
        self.assertIn("Comentário publicado", f("comentarIssue")("eu/casa", 3, "certo"))
        self.assertIn("Quebrou\n\ncerto", self.perguntas[-1])
        self.assertIn("Branch outra criada", f("criarBranch")("eu/casa", "outra"))
        self.assertIn("PR #10", f("abrirPR")("eu/casa", "T", "nova", texto="corpo"))
        self.assertIn("Da branch: nova\nPara: main", self.perguntas[-1])
        self.assertEqual(self.api.escritas, [("POST", f"{R}/issues", {"title": "Bug", "body": longo}), ("POST", f"{R}/issues/3/comments", {"body": "certo"}),
                                             ("POST", f"{R}/git/refs", {"ref": "refs/heads/outra", "sha": PONTA}),
                                             ("POST", f"{R}/pulls", {"title": "T", "body": "corpo", "head": "nova", "base": "main"})])
        self.api.trocas[("POST", f"{R}/issues")] = TimeoutError()
        self.assertRegex(f("criarIssue")("eu/casa", "Bug", "x"), "^Erro.*não dá para saber.*Não tente de novo")

    def test_merge_com_o_sha_mostrado(self):
        self.ligar()
        self.confirmar(True)
        self.assertEqual(f("fazerMerge")("eu/casa", 3), "Merge do PR #3 feito em eu/casa.")
        self.assertEqual(self.api.escritas, [("PUT", f"{R}/pulls/3/merge", {"sha": PONTA})])
        for parte in ("Conserta", "Da branch: eu:nova", "Para: main", "Arquivos mudados: 4"):
            self.assertIn(parte, self.perguntas[-1])

        def trocar(_):
            self.api.trocas[("GET", f"{R}/pulls/3")] = (200, {"state": "open", "merged": False, "title": "Conserta", "changed_files": 4,
                                                              "head": {"label": "eu:nova", "sha": PONTA}, "base": {"ref": "producao"}})
            return True
        controle.definirConfirmador(trocar)
        self.assertIn("mudou enquanto", f("fazerMerge")("eu/casa", 3))
        self.assertEqual(len(self.api.escritas), 1)

    def test_segredo_nao_vai(self):
        self.ligar()
        self.confirmar(True)
        chave = "gsk_" + "a1B2c3D4" * 5
        for nome, args in (("criarIssue", ("eu/casa", "T", f"uso {chave}")), ("criarIssue", ("eu/casa", chave)), ("comentarIssue", ("eu/casa", 3, "a senha é Abc@12345")),
                           ("salvarNoGithub", ("eu/casa", "a.txt", f"um\nCHAVE={chave}\n", "m")), ("salvarNoGithub", ("eu/casa", "a.txt", "x", f"usa {chave}")),
                           ("salvarNoGithub", ("eu/casa", "a.txt", "um\n[segredo que ficou neste PC]\n", "m")), ("abrirPR", ("eu/casa", "T", "nova", "", f"x {chave}"))):
            r = f(nome)(*args)
            self.assertIn("parece ter uma senha", r)
            self.assertNotIn(chave, r)
        self.assertEqual((self.api.escritas, self.perguntas), ([], []))
        self.api.arquivos["c.py"] = f'K = "{chave}"\nx = 1\n'        # o que já estava lá não impede mudar outra linha
        self.assertIn("Commit feito", f("salvarNoGithub")("eu/casa", "c.py", f'K = "{chave}"\nx = 2\n', "m"))

    def test_abrir_o_app(self):
        self.assertIn("não está aberto", f("abrirGithub")())
        abriu = []
        self.trocar(contexto_agente, "github", lambda: abriu.append(1))
        self.assertIn("aberto na tela", f("abrirGithub")())
        self.assertEqual(abriu, [1])


class TestApp(ComGithub):
    def setUp(self):
        super().setUp()
        self.ponte = PonteFalsa()
        self.caixa = CaixaGithub(self.ponte, lambda: None, self.g)

    def test_do_clique_a_resposta(self):
        self.assertTrue({*CaixaGithub.PEDIDOS, *CaixaGithub.PERMISSOES} <= ACOES_DOS_APPS)
        self.caixa.receber("GITHUB_LIGAR", {"tipo": "repos", "token": CLASSICO})
        self.assertIn("github_pat_", self.ponte.esperar("GITHUB_AVISO")["texto"])
        self.assertEqual(self.ponte.esperar("GITHUB_FALHOU"), {"acao": "GITHUB_LIGAR"})
        for tipo, token in (("repos", FINO), ("notificacoes", CLASSICO)):
            self.caixa.receber("GITHUB_LIGAR", {"tipo": tipo, "token": token})
            self.assertEqual(self.ponte.esperar("GITHUB_LIGADO"), {"tipo": tipo})
            self.assertEqual(self.ponte.esperar("GITHUB_ESTADO")["contas"][tipo], "eu")
            aviso = self.ponte.esperar("GITHUB_AVISO")["texto"]
            self.assertNotIn(token, aviso)
        self.caixa.receber("GITHUB_REPOS", {})
        self.assertEqual(len(self.ponte.esperar("GITHUB_REPOS")["lista"]), 101)
        self.caixa.receber("GITHUB_NOTIFICACOES", {"soNovas": True, "numero": 1, "pedido": 5})
        self.assertEqual(self.ponte.esperar("GITHUB_NOTIFICACOES")["pedido"], 5)
        self.caixa.receber("GITHUB_LIDA", {"id": "7"})
        self.assertEqual(self.ponte.esperar("GITHUB_LIDA"), {"id": "7"})
        for acesso in ("ver", "mexer", "fechado", "ver"):
            self.caixa.receber("GITHUB_ACESSO", {"repo": "eu/casa", "acesso": acesso})
        self.assertEqual(self.g.estado()["acessos"], {"eu/casa": "ver"})
        self.caixa.receber("GITHUB_ACESSO", {"repo": "eu/casa", "acesso": "tudo"})
        self.caixa.receber("GITHUB_PERMITIR", {"chave": "nuvem", "sim": True})
        self.caixa.receber("GITHUB_PERMITIR", {"chave": "tokens", "sim": True})
        self.assertEqual((self.g.estado()["acessos"], self.g.estado()["nuvem"], self.g.estado()["contas"]["repos"]), ({"eu/casa": "ver"}, True, "eu"))
        self.caixa.receber("GITHUB_REMOVER", {"tipo": "repos"})
        self.assertEqual((self.g.estado()["acessos"], self.g.estado()["contas"]["repos"]), ({}, ""))

    def test_ligado_no_agente(self):
        """A janela, a ponte e o controlador de verdade."""
        import test_ilha as ti
        from controller.painel import APPS
        config = {"servidor": {"host": "127.0.0.1", "porta": 1, "nome": "agente", "apiKey": ""}, "ilha": {"ativa": True, "usuario": "", "conectarServidor": False}}
        c = ti.ControladorIlha(ti.Agente(cerebro=ti.Cerebro()), config, arquivo=self.pasta / "ponte_local.json")
        abertos = []
        c._abrirApp = lambda app, quem: abertos.append(app)
        c.iniciar()
        try:
            app = ti.IlhaFalsa(self.pasta / "ponte_local.json", papel="app", app="github")
            self.addCleanup(app.fechar)
            self.assertEqual(app.esperar("GITHUB_ESTADO")["acessos"], {})
            app.enviar("GITHUB_ACESSO", {"repo": "eu/casa", "acesso": "ver"})
            self.assertEqual(app.esperar("GITHUB_ESTADO", lambda d: d["acessos"])["acessos"], {"eu/casa": "ver"})
            contexto_agente.github()
            APPS["github"]["abrir"](c)
            self.assertEqual(abertos, ["github", "github"])
        finally:
            c.parar()
        self.assertIsNone(contexto_agente.github)

    def test_a_janela(self):
        import PySide6.QtQuick  # noqa: F401
        from PySide6.QtCore import QMetaObject, QObject, qInstallMessageHandler
        from PySide6.QtWidgets import QApplication
        import app_janela
        problemas = []
        antigo = qInstallMessageHandler(lambda tipo, onde, texto: problemas.append(texto))
        self.addCleanup(qInstallMessageHandler, antigo)
        app = QApplication.instance() or QApplication([])
        self.motor, ponte, janela = app_janela.criar(self.pasta / "ponte.json", "github")
        self.addCleanup(delattr, self, "motor")
        enviados = []
        ponte.enviar = lambda acao, dados: enviados.append((acao, dados.toVariant()))
        janela.show()

        def achar(nome, onde=None):                            # os itens das listas são filhos na tela, e não no objeto
            onde = onde or janela.contentItem()
            if onde.objectName() == nome:
                return onde
            return next((x for x in (achar(nome, i) for i in onde.childItems()) if x), None)
        clicar = lambda nome: QMetaObject.invokeMethod(achar(nome), "acionado")       # noqa: E731
        vazio = {"contas": {"repos": "", "notificacoes": ""}, "acessos": {}, "notificacoes": False, "nuvem": False}
        ponte.recebido.emit("GITHUB_ESTADO", vazio)
        self.assertEqual((janela.property("aba"), enviados), ("ajustes", []))
        achar("token_repos").setProperty("texto", " tok ")
        clicar("ligar_repos")
        self.assertEqual(enviados.pop(), ("GITHUB_LIGAR", {"tipo": "repos", "token": "tok"}))
        self.assertEqual(achar("token_repos").property("texto"), "")
        ponte.recebido.emit("GITHUB_FALHOU", {"acao": "GITHUB_LIGAR"})
        self.assertEqual(achar("ajustes").property("ocupado"), "")
        cheio = {**vazio, "contas": {"repos": "eu", "notificacoes": "eu"}, "acessos": {"eu/casa": "ver"}}
        ponte.recebido.emit("GITHUB_ESTADO", cheio)
        self.assertEqual({a for a, _ in enviados}, {"GITHUB_NOTIFICACOES", "GITHUB_REPOS"})
        pedido = next(d["pedido"] for a, d in enviados if a == "GITHUB_NOTIFICACOES")
        itens = self.notificacoes()
        ponte.recebido.emit("GITHUB_NOTIFICACOES", {"itens": itens * 2, "mais": False, "numero": 1, "pedido": pedido - 1})
        ponte.recebido.emit("GITHUB_NOTIFICACOES", {"itens": itens, "mais": True, "numero": 1, "pedido": pedido})
        clicar("aba_notificacoes")
        app.processEvents()
        self.assertEqual(achar("listaDeAvisos").property("count"), 2)      # a resposta de um pedido antigo não entra
        clicar("lida_7")
        self.assertEqual(enviados[-1], ("GITHUB_LIDA", {"id": "7"}))
        ponte.recebido.emit("GITHUB_LIDA", {"id": "7"})
        self.assertFalse(janela.property("avisos").toVariant()[0]["nova"])
        ponte.recebido.emit("GITHUB_REPOS", {"lista": [{"nome": "Eu/Casa", "privado": True, "descricao": "<b>x</b>", "data": "2026-12-20T10:00:00Z", "pagina": "https://github.com/Eu/Casa"}], "cortado": False})
        clicar("aba_repos")
        app.processEvents()
        self.assertEqual([achar(f"{n}_Eu/Casa").property("tipo") for n in ("fechado", "ver", "mexer")], ["normal", "principal", "normal"])
        clicar("mexer_Eu/Casa")
        self.assertEqual(enviados[-1], ("GITHUB_ACESSO", {"repo": "Eu/Casa", "acesso": "mexer"}))
        clicar("aba_ajustes")
        clicar("remover_repos")
        self.assertNotEqual(enviados[-1][0], "GITHUB_REMOVER")             # pede certeza antes
        clicar("remover_repos")
        self.assertEqual(enviados[-1], ("GITHUB_REMOVER", {"tipo": "repos"}))
        ponte.recebido.emit("GITHUB_ESTADO", vazio)
        app.processEvents()
        self.assertEqual((janela.property("repos").toVariant(), janela.property("avisos").toVariant()), ([], []))
        janela.close()
        app.processEvents()
        self.assertEqual([p for p in problemas if ".qml" in p], [])

    def notificacoes(self):
        self.g.ligar("notificacoes", CLASSICO)
        return self.g.notificacoes()["itens"]


if __name__ == "__main__":
    unittest.main()
