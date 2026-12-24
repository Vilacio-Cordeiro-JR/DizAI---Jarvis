"""Testes da skill cli com subprocess e PATH FALSOS: nenhum comando roda de verdade.
Rode na pasta do projeto:  python testes/test_skill_cli.py -v"""
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(AGENTE), str(AGENTE / "skills")]

import contexto_agente  # noqa: E402
from model.ia import skills  # noqa: E402
from _comum import controle  # noqa: E402

SKILL = skills._carregarUma(AGENTE / "skills" / "cli")
rodarComando = SKILL.funcoes.get("rodarComando")
verComandosCli = SKILL.funcoes.get("verComandosCli")
M = rodarComando.__globals__ if rodarComando else {}
EXECUTAR = M.get("_executar")           # o de verdade: os testes trocam por um falso


class TestSkillCli(unittest.TestCase):
    def setUp(self):
        self.assertIsNone(SKILL.erro)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.dados, self.repo = base / "dados", base / "repo"
        self.repo.mkdir()
        self.bin = base / "bin"
        self.bin.mkdir()
        for p in [mock.patch.object(controle, "ARQUIVO_CONFIG", self.dados / "controle_pc.json"),
                  mock.patch.object(controle, "ARQUIVO_LOG", self.dados / "controle_pc.log"),
                  mock.patch.object(controle.cidades, "PASTA_DADOS", self.dados),
                  mock.patch.dict(M, {"ARQUIVO_CONFIG": self.dados / "cli.json", "_executar": lambda cmd, tempo, **k: self._run(cmd, **k)}),
                  mock.patch.object(M["shutil"], "which", self._which)]:
            p.start()
            self.addCleanup(p.stop)
        controle.salvarConfig({"ativo": True, "confirmarPerigosas": False, "pastasPermitidas": [str(self.repo)]})
        t = contexto_agente.local.set(True)
        self.addCleanup(contexto_agente.local.reset, t)
        n = contexto_agente.nuvem.set(False)
        self.addCleanup(contexto_agente.nuvem.reset, n)
        self.perguntas, self.deixar, self.rodados = [], True, []
        controle.definirConfirmador(lambda p: self.perguntas.append(str(p)) or self.deixar)
        self.addCleanup(controle.definirConfirmador, None)
        self.exts = {"npm": ".cmd"}
        self.resultado = SimpleNamespace(returncode=0, stdout=b"tudo certo\n", stderr=b"")

    def _which(self, nome):
        if nome == "naoinstalado":
            return None
        return str(self.bin / (nome + self.exts.get(nome, ".exe")))

    def _run(self, cmd, **k):
        self.rodados.append((cmd, k))
        if isinstance(self.resultado, Exception):
            raise self.resultado
        return self.resultado

    def rodar(self, *a, **k):
        r = rodarComando(*a, **k)
        try:
            return json.loads(r)
        except ValueError:
            return r

    def test_leitura_roda_sem_perguntar_e_devolve_json(self):
        r = self.rodar("git", ["status", "--short"])
        self.assertEqual(r["saida"], "tudo certo")
        self.assertTrue(r["ok"])
        self.assertEqual(r["codigo"], 0)
        self.assertEqual(self.perguntas, [])
        cmd, k = self.rodados[0]
        self.assertEqual(cmd[1:], ["status", "--short"])
        self.assertFalse(k["shell"])
        self.assertEqual(k["cwd"], str(self.repo.resolve()))

    def test_nuvem_pede_permissao_ate_para_ler(self):
        t = contexto_agente.nuvem.set(True)
        self.addCleanup(contexto_agente.nuvem.reset, t)
        self.assertTrue(self.rodar("git", ["status"])["ok"])
        self.assertEqual(len(self.perguntas), 1)
        self.assertIn("nuvem", self.perguntas[0])
        self.deixar = False
        self.assertTrue(self.rodar("git", ["log"]).startswith("Não fiz"))
        self.assertEqual(len(self.rodados), 1)

    def test_mudanca_pede_confirmacao_mesmo_com_perigosas_desligado(self):
        r = self.rodar("git", ["commit", "-m", "Corrige o login"])
        self.assertTrue(r["ok"])
        self.assertEqual(len(self.perguntas), 1)
        self.assertIn('git commit -m "Corrige o login"', self.perguntas[0])

    def test_negado_nao_roda(self):
        self.deixar = False
        r = self.rodar("dotnet", ["build"])
        self.assertTrue(r.startswith("Não fiz"))
        self.assertEqual(self.rodados, [])

    def test_leitura_exata_e_saida_para_arquivo(self):
        self.rodar("git", ["branch"])
        self.assertEqual(self.perguntas, [])
        self.rodar("git", ["branch", "nova"])
        self.rodar("git", ["log", "--output=x.txt"])
        self.assertEqual(len(self.perguntas), 2)

    def test_proibidos(self):
        for prog, args in [("git", ["push", "origin", "main", "--force"]), ("git", ["-c", "core.sshCommand=calc", "fetch"]),
                           ("git", ["reset", "--hard", "HEAD~1"]), ("git", ["clean", "-fdx"]), ("npm", ["install", "-g", "x"]),
                           ("gh", ["auth", "token"]), ("wrangler", ["r2", "bucket", "delete", "b"]),
                           ("python", ["-m", "pip", "uninstall", "requests"])]:
            r = self.rodar(prog, args)
            self.assertIn("proibido", r, (prog, args))
        self.assertEqual(self.rodados, [])
        self.assertEqual(self.perguntas, [])

    def test_leitura_que_muda_algo_ou_sai_da_pasta_pergunta(self):
        """Cada um destes começa como um comando de leitura."""
        for n, (prog, args) in enumerate([
                ("git", ["branch", "-v", "nova"]), ("git", ["branch", "-v", "-m", "a", "b"]), ("git", ["branch", "-a", "--unset-upstream"]),
                ("git", ["remote", "-v", "remove", "origin"]), ("git", ["diff", "--no-index", "NUL", "x"]), ("git", ["diff", "a", "../fora.txt"]),
                ("git", ["blame", "--contents", "x", "a"]), ("git", ["diff", "NUL", "C:\\Users\\ana\\.ssh\\id_rsa"]),
                ("git", ["config", "--list", "-fC:/x"]), ("git", ["config", "--get", "--file=~/x", "a.b"]), ("git", ["show", "\\\\pc\\c$\\x"]),
                ("npm", ["audit", "fix"]), ("python", ["-m", "pip", "list", "--log", "x"]), ("python", ["-m", "pip", "list", "--lo=x"]),
                ("py", ["-m", "pip", "list", "--python", "x.exe"])], 1):
            self.rodar(prog, args)
            self.assertEqual(len(self.perguntas), n, (prog, args))

    def test_leitura_de_verdade_continua_sem_perguntar(self):
        for prog, args in [("git", ["branch", "-a"]), ("git", ["branch", "-v", "--sort=refname"]), ("git", ["branch", "--list", "a*"]), ("git", ["remote", "-v"]),
                           ("git", ["branch", "-r", "--contains", "abc123"]), ("git", ["remote", "show", "origin"]), ("git", ["log", "main..dev", "--oneline"]),
                           ("git", ["diff", "HEAD~1", "--", "src/a.py"]), ("git", ["log", "origin/main...HEAD"]), ("npm", ["audit"]),
                           ("npm", ["view", "@exemplo/pacote"]), ("gh", ["run", "view", "12", "--log"]), ("python", ["-m", "pip", "list", "--local"])]:
            self.assertTrue(self.rodar(prog, args)["ok"], args)
        self.assertEqual(self.perguntas, [])

    def test_proibidos_escritos_de_outro_jeito(self):
        for prog, args in [("git", ["push", "--forc"]), ("git", ["push", "-uf", "origin", "main"]), ("git", ["push", "origin", "+main"]),
                           ("git", ["push", "origin", ":main"]), ("git", ["push", "--dele", "origin", "main"]), ("gh", ["auth", "status", "-t"]),
                           ("gh", ["auth", "status", "-at"]), ("npm", ["i", "-Dg", "x"]), ("npm", ["i", "x", "--location=global"])]:
            self.assertIn("proibido", self.rodar(prog, args), (prog, args))
        self.assertEqual(self.rodados, [])
        for args in (["push", "-u", "origin", "main"], ["push", "--follow-tags"], ["push", "origin", "a:b"], ["commit", "-am", "muda"]):
            self.assertTrue(self.rodar("git", args)["ok"], args)

    def test_no_fim_do_tempo_para_tambem_os_filhos(self):
        marca = self.repo / "vivo.txt"
        filho = f"import time, pathlib; time.sleep(2); pathlib.Path({str(marca)!r}).write_text('x')"
        pai = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {filho!r}])"
        antes = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            EXECUTAR([sys.executable, "-c", pai], 0.7, cwd=str(self.repo), env=None, shell=False)
        time.sleep(max(0, 3 - (time.monotonic() - antes)))
        self.assertFalse(marca.exists())

    def test_ler_com_python_nao_roda_o_pip_que_esta_na_pasta(self):
        (self.repo / "pip.py").write_text("print('da pasta')", encoding="utf-8")
        with mock.patch.dict(M, {"_executar": EXECUTAR}), mock.patch.object(M["shutil"], "which", lambda n: sys.executable):
            r = self.rodar("python", ["-m", "pip", "--version"])
        self.assertNotIn("da pasta", r["saida"])

    def test_programa_fora_da_lista_caminho_e_texto(self):
        self.assertIn("não está na lista", self.rodar("powershell", ["-c", "dir"]))
        self.assertIn("só o nome", self.rodar("C:\\Windows\\cmd.exe", []))
        self.assertIn("só o nome", self.rodar("git status", []))
        self.assertIn("numa lista", self.rodar("git", "status && del *"))
        self.assertEqual(self.rodados, [])

    def test_nao_instalado(self):
        cfg = {"programas": {"naoinstalado": {"leitura": ["--version"]}}}
        self.dados.mkdir(exist_ok=True)
        (self.dados / "cli.json").write_text(json.dumps(cfg), encoding="utf-8")
        self.assertIn("não está instalado", self.rodar("naoinstalado", ["--version"]))

    def test_cmd_nao_aceita_metacaracteres(self):
        self.assertIn("cmd.exe", self.rodar("npm", ["view", "a&calc"]))
        self.assertTrue(self.rodar("npm", ["view", "react"])["ok"])

    def test_pasta_tem_que_estar_liberada(self):
        fora = Path(tempfile.mkdtemp())
        self.addCleanup(fora.rmdir)
        self.assertIn("pasta liberada", self.rodar("git", ["status"], str(fora)))
        controle.salvarConfig({"pastasPermitidas": []})
        self.assertIn("nenhuma pasta", self.rodar("git", ["status"]))
        self.assertEqual(self.rodados, [])

    def test_programa_dentro_da_pasta_nao_vale(self):
        with mock.patch.object(M["shutil"], "which", lambda n: str(self.repo / "git.exe")):
            self.assertIn("dentro da própria pasta", self.rodar("git", ["status"]))

    def test_desligado_no_painel(self):
        controle.salvarConfig({"ativo": False})
        self.assertIn("desligado", self.rodar("git", ["status"]))
        self.assertEqual(self.rodados, [])

    def test_segredos_fora_do_ambiente_e_dos_argumentos(self):
        with mock.patch.dict("os.environ", {"GROQ_API_KEY": "x", "GITHUB_TOKEN": "y", "PATH": "/bin"}):
            self.rodar("git", ["status"])
        env = self.rodados[0][1]["env"]
        self.assertNotIn("GROQ_API_KEY", env)
        self.assertNotIn("GITHUB_TOKEN", env)
        self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")
        self.assertIn("chave ou senha", self.rodar("git", ["remote", "add", "o", "https://token=ghp_abcdefghijklmnop@x"]))

    def test_tempo_erro_e_saida_longa(self):
        self.resultado = subprocess.TimeoutExpired("git", 120)
        r = self.rodar("git", ["status"])
        self.assertFalse(r["ok"])
        self.assertIn("passou de", r["erro"])
        self.resultado = SimpleNamespace(returncode=1, stdout=b"a" * 20000, stderr="falhou: ação".encode())
        r = self.rodar("git", ["status"])
        self.assertFalse(r["ok"])
        self.assertTrue(r["cortado"])
        self.assertLess(len(r["saida"]), 7000)
        self.assertEqual(r["erro"], "falhou: ação")

    def test_ver_comandos_e_config_editavel(self):
        r = json.loads(verComandosCli())
        self.assertIn("git", r["programas"])
        self.assertTrue((self.dados / "cli.json").exists())
        cfg = json.loads((self.dados / "cli.json").read_text(encoding="utf-8"))
        cfg["programas"]["cargo"] = {"leitura": ["--version"]}
        (self.dados / "cli.json").write_text(json.dumps(cfg), encoding="utf-8")
        self.assertTrue(self.rodar("cargo", ["--version"])["ok"])
        self.assertEqual(self.perguntas, [])


if __name__ == "__main__":
    unittest.main()
