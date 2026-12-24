"""O que não pode impedir o agente de abrir, e o que a pessoa vê quando ele não abre. Nenhuma janela de verdade.
Rode na pasta do projeto:  python testes/test_abertura.py -v"""
import copy
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
import agente  # noqa: E402
from model import configuracao  # noqa: E402


class TestePorta(unittest.TestCase):
    def porta(self, valor):
        r = subprocess.run([sys.executable, "-c", "from model import configuracao as c; print(c.PADRAO['servidor']['porta'], bool(c.portaRuim))"],
                           cwd=RAIZ, env={**os.environ, "SERVIDOR_PORTA": valor, "PYTHONUTF8": "1"}, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        return r.stdout.strip()

    def test_porta_vazia_ou_errada_nao_impede_de_abrir(self):
        for valor, esperado in (("", "9060 False"), (" 9100 ", "9100 False"), ("abc", "9060 True"), ("0", "9060 True"), ("70000", "9060 True"), ("²", "9060 True")):
            self.assertEqual(self.porta(valor), esperado, valor)


class TesteNome(unittest.TestCase):
    def test_uma_instalacao_nova_se_chama_jarvis(self):
        codigo = "import sys; from model import configuracao as c; print(c.carregar(sys.argv[1])['servidor']['nome'])"
        for valor, esperado in (("", "Jarvis"), ("agente", "agente")):          # quem já tem o nome no .env continua com ele
            r = subprocess.run([sys.executable, "-c", codigo, str(RAIZ / "nao_existe.json")], cwd=RAIZ, capture_output=True, text=True, encoding="utf-8",
                               env={**os.environ, "AGENTE_NOME": valor, "PYTHONUTF8": "1"})
            self.assertEqual(r.stdout.strip(), esperado, r.stderr[-400:])
        self.assertIn("AGENTE_NOME=Jarvis", (RAIZ / "env_exemplo.txt").read_text(encoding="utf-8"))

    def test_fora_do_servidor_ele_assina_com_o_nome_salvo(self):
        from controller.nucleo import Agente
        a = Agente(cerebro=mock.Mock())
        self.assertEqual(a.comoSeChama(), "agente")
        a.nomeSalvo = lambda: "Jarvis"
        self.assertEqual(a.comoSeChama(), "Jarvis")
        a.nome = "Sexta"                 # o nome com que entrou no servidor
        self.assertEqual(a.comoSeChama(), "Sexta")


class TesteChavesDaVoz(unittest.TestCase):
    def test_desligar_o_sempre_ouvindo_vale_ao_abrir(self):
        salvo = {"voz": {"semNome": False, "perguntarSeEraComigo": False, "verJanela": False}}
        voz = configuracao._mesclar(copy.deepcopy(configuracao.PADRAO), salvo)["voz"]
        self.assertEqual([voz[c] for c in salvo["voz"]], [False] * 3)


class TesteErroAoAbrir(unittest.TestCase):
    CHAVE = "chave-de-exemplo-123"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)

    def erro(self, texto):
        try:
            raise ValueError(texto)
        except ValueError as erro:
            return erro

    def test_o_registro_tem_o_motivo_e_nenhum_segredo(self):
        with mock.patch.dict(os.environ, API_KEY=self.CHAVE):
            caminho = agente.registrar(self.erro(f"não li {self.CHAVE} nem {'gsk_' + 'abcdefghijklmnop1234'} no arquivo"), [self.pasta / "dados"])
        texto = caminho.read_text(encoding="utf-8")
        self.assertIn("ValueError: não li", texto)
        self.assertIn("test_abertura.py", texto)
        self.assertNotIn(self.CHAVE, texto)
        self.assertNotIn("gsk_abc", texto)

    def test_sem_como_limpar_so_vai_o_tipo(self):
        with mock.patch.dict(sys.modules, {"model.segredos": None}):
            texto = agente.descrever(self.erro("a senha é x9y8z7"))
        self.assertIn("ValueError", texto)
        self.assertNotIn("x9y8z7", texto)

    def test_pasta_que_nao_aceita_usa_a_outra(self):
        (self.pasta / "arquivo").write_text("x")
        self.assertEqual(agente.registrar(self.erro("x"), [self.pasta / "arquivo", self.pasta]), self.pasta / agente.REGISTRO)
        self.assertIsNone(agente.registrar(self.erro("x"), [self.pasta / "arquivo"]))

    def test_o_registro_fica_fora_do_git(self):
        r = subprocess.run(["git", "check-ignore", f"dados/{agente.REGISTRO}"], cwd=RAIZ, capture_output=True)
        if r.returncode == 128:
            self.skipTest("sem repositório")
        self.assertEqual(r.returncode, 0)

    def test_mostra_a_janela_com_o_caminho_mesmo_sem_console(self):
        janela = mock.Mock()
        import ctypes
        with mock.patch.object(ctypes, "windll", NS(user32=janela), create=True), mock.patch.object(sys, "platform", "win32"), \
                mock.patch.object(sys, "stderr", None), mock.patch.object(agente, "abrir", side_effect=ImportError("PySide6")), \
                mock.patch.object(agente, "registrar", lambda erro: self.pasta / "x.log"), mock.patch.object(agente.os, "_exit") as sair:
            agente.main()
        self.assertIn(str(self.pasta / "x.log"), janela.MessageBoxW.call_args[0][1])
        sair.assert_called_once_with(1)

    def test_um_erro_no_painel_solta_a_vez_para_abrir_de_novo(self):
        instancia, painel = mock.Mock(primeira=True), mock.Mock(Painel=mock.Mock(side_effect=OSError("x")))
        with mock.patch("view.bandeja.InstanciaUnica", return_value=instancia), \
                mock.patch.dict(sys.modules, {"controller.painel": painel, "controller.nucleo": mock.Mock()}), \
                mock.patch.object(agente, "registrar", return_value=None) as registrar, mock.patch.object(sys, "stderr", io.StringIO()) as saida, \
                mock.patch.object(sys, "platform", "linux"), mock.patch.object(agente.os, "_exit"):
            agente.main()
        instancia.fechar.assert_called_once()
        self.assertIsInstance(registrar.call_args[0][0], OSError)
        self.assertIn("OSError", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
