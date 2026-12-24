"""O verificador acha o que não pode ser publicado, não mostra o segredo inteiro e não reclama do que é exemplo.
As chaves daqui são inventadas e montadas em pedaços: escritas inteiras, o próprio verificador as acharia."""
import contextlib
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas"))
import verificar_segredos as v  # noqa: E402

A = "a1B2c3D4" * 5
CHAVES = {
    "chave da Groq": "gsk" + "_" + A, "chave do Google": "AI" + "za" + A[:35], "token do GitHub": "gh" + "p_" + A,
    "chave da Anthropic": "sk-" + "ant-api03-" + A, "chave da OpenAI": "sk-" + "proj-" + A, "token do Slack": "xox" + "b-123456789012-" + A,
    "chave da AWS": "AK" + "IA" + "ABCDEFGH12345678", "JWT": "ey" + "JhbGciOiJI.ey" + "JzdWIiOiIx." + A, "chave privada": "-----BEGIN " + "RSA PRIVATE KEY-----",
}
USUARIOS = "C:" + "\\Users\\"
CASA = "ge.silva" + "@gmail.com"


class TesteVerificar(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name) / "meu projeto é"
        self.pasta.mkdir()

    def por(self, nome, texto):
        alvo = self.pasta / nome
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_bytes(texto if isinstance(texto, bytes) else texto.encode("utf-8"))

    def git(self, *a):
        subprocess.run(["git", "-C", str(self.pasta), *a], check=True, capture_output=True)

    def tipos(self, texto, nome="a.py"):
        return [t for _, t, _ in v.noTexto(nome, texto)]

    def rodar(self, *a):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            return v.main([str(self.pasta), *a]), saida.getvalue()

    def test_acha_cada_tipo_de_chave_sem_mostrar_inteira(self):
        for tipo, chave in CHAVES.items():
            with self.subTest(tipo):
                self.por("a.txt", f"um\nx = '{chave}'\n")
                codigo, saida = self.rodar()
                self.assertEqual(codigo, 1)
                self.assertIn(f"a.txt:2  {tipo}", saida)
                self.assertNotIn(chave, saida)
                self.assertNotIn(chave[4:], saida)

    def test_senhas_escritas_e_exemplos_a_preencher(self):
        p = "cavalo" + "77"
        for texto in (f'senha = "{p}"', f"'password': '{p}'", f"MINHA_API_KEY={p}", f"postgres://ana:{p}@casa.com/db", f'api_key: "{p}"', f'senha = "Ab$1{p}"'):
            self.assertEqual(self.tipos(texto), ["senha ou chave escrita no arquivo"], texto)
        for texto in ("API_KEY=SUA_CHAVE_PESSOAL", "SERVIDOR_API_KEY=", 'senha = os.getenv("SENHA1")', 'token = "github"', 'chave = f"{nome}1"', "senha == 'abc123x'",
                      'const apiKey = "sk-proj-xxxxx"', "SENHA=${SENHA_1}"):
            self.assertEqual(self.tipos(texto), [], texto)
        self.assertNotIn(p, v.esconder(p))
        self.assertEqual(v.esconder("a" * 15), "(15 letras)")

    def test_emails_e_caminhos(self):
        self.assertEqual(self.tipos(CASA), ["e-mail"])
        self.assertEqual(self.tipos(CASA, "testes/test_x.py"), ["e-mail"])               # conta de pessoa: nem em teste
        self.assertEqual(self.tipos("oi@empresa-real.com.br", "README.md"), ["e-mail"])
        for livre in ("ana@exemplo.com", "a@example.org", "git@github.com:x/y"):
            self.assertEqual(self.tipos(livre), [], livre)
        self.assertEqual(self.tipos("ana@gmail.com a@nubank.com.br", "testes/test_x.py"), [])
        self.assertEqual(self.tipos(USUARIOS + "Joana\\x"), ["caminho com o nome do usuário do PC"])
        self.assertEqual(self.tipos((USUARIOS + "Joana Lima\\x").replace("\\", "\\\\")), ["caminho com o nome do usuário do PC"])
        self.assertEqual(self.tipos((USUARIOS + "Joana/x").replace("\\", "/")), ["caminho com o nome do usuário do PC"])
        for livre in ("<nome>", "%USERNAME%", "Public", "ana"):
            self.assertEqual(self.tipos(USUARIOS + livre + "\\x"), [], livre)

    def test_arquivos_que_nunca_vao(self):
        for nome in (".env", ".env.txt", ".ENV", "config_agente.json", "config_agente.bak", "config_agente.json.12-3.tmp", "dados/x.txt", "a/Dados/memoria.json",
                     "memoria.json", "b/contas_email.json", "x.db", "x.pfx", "servidor.key", "a.quebrado2", "minha_voz.npy", ".claude/settings.local.json", "id_rsa"):
            self.assertIsNotNone(v.proibido(nome), nome)
        for nome in ("env_exemplo.txt", "model/lembrancas/memoria.py", "skills/catalogo_ecc/catalogo.json", "model/lembrancas/personalidades.py", "ilha/telas/dados.qml", "chave.py"):
            self.assertIsNone(v.proibido(nome), nome)

    @unittest.skipUnless(shutil.which("git"), "sem git")
    def test_com_git_so_o_que_seria_publicado(self):
        self.git("init", "-q")
        self.por(".gitignore", "dados/\n")
        self.por("dados/memoria.json", CASA)
        self.por("é um.py", "x = 1")
        self.assertEqual(self.rodar()[0], 0)
        self.por("novo.py", CHAVES["chave da Groq"])               # ainda sem git add: o próximo "git add ." leva
        self.assertEqual(self.rodar()[0], 1)
        self.por("novo.py", "")
        self.git("add", "-f", "dados/memoria.json")                # guardado à força, apesar do .gitignore
        self.assertIn("dados/memoria.json  arquivo que não pode ir", self.rodar()[1])

    def test_sem_git_olha_a_pasta_toda(self):
        self.por("dados/memoria.json", "{}")
        self.por("a.py", "x = 1")
        with mock.patch.object(v.subprocess, "run", side_effect=FileNotFoundError("git")):
            codigo, saida = self.rodar()
        self.assertEqual((codigo, "dados/memoria.json" in saida, "o git não respondeu" in saida), (1, True, True))

    def test_utf16_zip_e_o_que_nao_abre(self):
        self.por("a.txt", CHAVES["chave da Groq"].encode("utf-16"))
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("dentro/b.md", "oi\n" + CHAVES["token do GitHub"])
            z.writestr("dados/x.json", "{}")
        self.por("c.zip", b.getvalue())
        self.por("d.bin", b"0123456789")
        with mock.patch.object(v, "MAXIMO", 9000), mock.patch.object(v, "ARQUIVOS", v.re.compile("nada")):
            saida = self.rodar()[1]
            self.assertIn("a.txt:1  chave da Groq", saida)
            self.assertIn("c.zip!dentro/b.md:2  token do GitHub", saida)
            self.assertIn("c.zip!dados/x.json  arquivo que não pode ir", saida)
            self.assertNotIn("d.bin", saida)
        with mock.patch.object(v, "MAXIMO", 9):
            self.assertIn("d.bin  não consegui conferir", self.rodar()[1])

    def test_excecao_vale_so_para_a_chave_falsa_conhecida(self):
        arquivo, tipo, comeco, tamanho = next(f for f in v.FALSAS if f[1] == "chave do Google")
        falsa = comeco + "x" * (tamanho - len(comeco))
        self.assertEqual(self.tipos(falsa, arquivo), [])
        self.assertEqual(self.tipos(falsa, "testes/outro.py"), [tipo])
        self.assertEqual(self.tipos(CHAVES[tipo], arquivo), [tipo])
        guia = "skills/codar/guias/ecc/x.md"
        self.assertEqual(self.tipos(CASA + " " + CHAVES["chave da Groq"], guia), ["chave da Groq"])

    def test_nome_procurado_e_pasta_vazia(self):
        self.assertEqual(self.rodar()[0], 2)
        self.por("a.py", "# feito pela Joana\n# joanete\n")
        self.assertEqual(self.rodar()[0], 0)
        codigo, saida = self.rodar("--nome", "joana")
        self.assertEqual((codigo, saida.count("nome procurado")), (1, 1))

    @unittest.skipUnless(shutil.which("git"), "sem git")
    def test_o_gitignore_segura_tudo_o_que_o_agente_grava(self):
        """Os nomes de dados/ e da configuração, com as cópias que model/arquivo.py faz."""
        nomes = [f"dados/{n}" for n in v.DOS_DADOS] + ["dados/controle_pc.log", "dados/capturas/a.png", "dados/midias/a.png", "dados/guias_codigo/a.md",
                 "dados/escritorio/a.txt", "dados/claude_ilha.json", ".env", ".env.txt", "config_agente.json", "config_agente.bak", "config_agente.quebrado2",
                 "config_agente.json.12-34.tmp", "ferramentas/PresentMon-2.3.1-x64.exe", "skills/.nova_x/skill.py"]
        self.git("init", "-q")
        self.por(".gitignore", (RAIZ / ".gitignore").read_bytes())
        for n in nomes:
            self.por(n, "x")
        self.assertEqual(v.listar(self.pasta), ([".gitignore"], True))

    def test_o_verificador_e_o_teste_dele_passam_neles_mesmos(self):
        for nome in ("ferramentas/verificar_segredos.py", "testes/test_verificar_segredos.py", "env_exemplo.txt", ".gitignore"):
            self.assertEqual(v.noTexto(nome, (RAIZ / nome).read_text(encoding="utf-8")), [], nome)


if __name__ == "__main__":
    unittest.main()
