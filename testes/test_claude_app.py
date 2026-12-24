"""Skill claude_app: escolher a caixa certa do app do Claude e não apagar o que a pessoa escreveu. Sem mexer na tela."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills")]
from _comum import app_claude  # noqa: E402
from _comum.janelas import Controle  # noqa: E402

spec = importlib.util.spec_from_file_location("skill_claude_app_t", RAIZ / "skills" / "claude_app" / "skill.py")
sk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sk)
app_claude.controle.ARQUIVO_LOG = Path(tempfile.mkdtemp()) / "controle_pc.log"      # o vigia do mouse escreve até depois do teste: nunca no registro de verdade


def campo(nome, x, valor=""):
    ler = valor if callable(valor) else lambda: valor
    el = SimpleNamespace(GetCurrentPropertyValue=lambda p: ler())
    return Controle(nome, "campo", (x, 690, x + 300, 715), escreve=True, valor=ler(), el=el)


class TestClaudeApp(unittest.TestCase):
    def test_escolhe_pelo_nome_e_pela_posicao(self):
        dois = [campo("Escreva sua resposta ao Claude", 987), campo("Escreva as instruções para o Claude", 350),
                Controle("Enviar", "botão", (0, 0, 1, 1))]
        with mock.patch.object(app_claude.janelas, "controles", lambda j: dois):
            self.assertEqual(app_claude._campo(None, "chat").ret[0], 350)
            self.assertEqual(app_claude._campo(None, "conversa").ret[0], 987)
        sem = [campo("", 900), campo("", 300)]                                # o app mudou os nomes
        with mock.patch.object(app_claude.janelas, "controles", lambda j: sem):
            self.assertEqual(app_claude._campo(None, "chat").ret[0], 300)
            self.assertEqual(app_claude._campo(None, "conversa").ret[0], 900)
        with mock.patch.object(app_claude.janelas, "controles", lambda j: [campo("Escreva as instruções para o Claude", 350)]):
            with self.assertRaisesRegex(app_claude.Bloqueado, "nenhuma conversa aberta"):
                app_claude._campo(None, "conversa")

    def test_nao_apaga_rascunho_nem_age_sem_app(self):
        g = mock.Mock()
        with mock.patch.object(app_claude.controle, "_permissao", lambda d, r="controle": {"confirmarPerigosas": False}), \
             mock.patch.object(app_claude.controle, "gui", lambda: g), \
             mock.patch.object(app_claude.controle, "registrar", lambda t: None):
            with mock.patch.object(app_claude.janelas, "janelas", lambda: []):
                self.assertIn("não está aberto", sk.escreverNoClaude("oi"))
            app = SimpleNamespace(exe="claude", hwnd=1, titulo="Claude")
            with mock.patch.object(app_claude.janelas, "janelas", lambda: [app]), \
                 mock.patch.object(app_claude.janelas, "controles", lambda j: [campo("Escreva as instruções para o Claude", 350, "meu rascunho")]):
                self.assertIn("já tem um texto", sk.escreverNoClaude("oi"))
        g.press.assert_not_called()
        self.assertEqual(sk.escreverNoClaude(""), "Nada para mandar.")


    def test_sempre_pergunta_antes_de_enviar(self):
        perguntas, g = [], mock.Mock()
        app = SimpleNamespace(exe="claude", hwnd=1, titulo="Claude")
        app_claude.controle.definirConfirmador(lambda p: (perguntas.append(p), False)[1])      # a pessoa nega
        self.addCleanup(app_claude.controle.definirConfirmador, None)
        with mock.patch.object(app_claude.controle, "_permissao", lambda d, r="controle": {"confirmarPerigosas": False}), \
             mock.patch.object(app_claude.controle, "gui", lambda: g), mock.patch.object(app_claude.controle, "registrar", lambda t: None), \
             mock.patch.object(app_claude.janelas, "janelas", lambda: [app]), \
             mock.patch.object(app_claude.janelas, "controles", lambda j: [campo("Escreva as instruções para o Claude", 350)]):
            r = sk.escreverNoClaude("Pode seguir.")
        self.assertIn("recusada", r)
        self.assertEqual(perguntas[0].titulo, "O agente quer enviar uma mensagem")
        self.assertIn("Para: Claude, o chat do projeto", perguntas[0].descricao)
        self.assertIn("Pode seguir.", perguntas[0].descricao)
        g.press.assert_not_called()
        g.hotkey.assert_not_called()

    def naConversa(self, tela, confirma=True, escrever=lambda t: None, texto="Pode seguir."):
        """tela(): o que o app mostra a cada leitura. Devolve (resultado, perguntas, teclado)."""
        perguntas, g = [], mock.Mock()
        self.escrito, self.registro = [], []
        app = SimpleNamespace(exe="claude", hwnd=1, titulo="Claude")
        app_claude.controle.definirConfirmador(lambda p: (perguntas.append(p), confirma)[1])
        self.addCleanup(app_claude.controle.definirConfirmador, None)
        self.acionados = []
        with mock.patch.object(app_claude.controle, "_permissao", lambda d, r="controle": {"confirmarPerigosas": False}), \
             mock.patch.object(app_claude.controle, "gui", lambda: g), mock.patch.object(app_claude.controle, "registrar", self.registro.append), \
             mock.patch.object(app_claude.controle, "naoMexerEmMim", lambda *a: None), mock.patch.object(app_claude.controle, "vigia", mock.Mock(interrompido=lambda d: "", relogio=lambda: 100.0)), \
             mock.patch.object(app_claude.controle, "escrever", lambda g, t: (self.escrito.append(t), escrever(t), "")[2]), \
             mock.patch.object(app_claude.janelas, "janelas", lambda: [app]), mock.patch.object(app_claude.janelas, "focar", lambda j: True), \
             mock.patch.object(app_claude.janelas, "_api", mock.Mock()), mock.patch.object(app_claude.janelas, "porCursor", lambda c: True), \
             mock.patch.object(app_claude.janelas, "acionar", lambda c: self.acionados.append(c.nome)), mock.patch.object(app_claude, "ESPERA_ABRIR", 0.4), \
             mock.patch.object(app_claude, "ESPERA_ENVIO", 0), \
             mock.patch.object(app_claude.janelas, "controles", lambda j: tela()):
            return app_claude.enviar(texto, titulo="Minha conversa"), perguntas, g

    def tela(self, aberta, lista=(), valor=""):
        """Como no app: o chat à esquerda e a conversa à direita, com o título dela num botão no alto da coluna."""
        return [Controle("Nova conversa", "botão", (10, 50, 200, 80)), Controle("Copiar", "botão", (400, -347, 430, -320)), *(Controle(n, "botão", (20, 200 + 30 * i, 220, 225 + 30 * i)) for i, n in enumerate(lista)),
                Controle(aberta, "botão", (992, 93, 1247, 121)), campo("Escreva as instruções para o Claude", 350), campo("Escreva sua resposta ao Claude", 987, valor)]

    def test_responde_so_na_conversa_certa(self):
        r, perguntas, g = self.naConversa(lambda: self.tela("Minha conversa"), confirma=False)
        self.assertIn("recusada", r)
        self.assertIn("12 letra(s)", str(self.registro))
        self.assertNotIn("Pode seguir", str(self.registro))
        self.assertEqual(perguntas[0].descricao, "Para: Claude, a conversa “Minha conversa”\n\nPode seguir.")
        self.assertEqual((perguntas[0].titulo, self.escrito), ("O agente quer enviar uma mensagem", []))
        r, perguntas, g = self.naConversa(lambda: self.tela("Outra conversa"))
        self.assertIn("Abra ela", r)
        self.assertEqual((perguntas, self.escrito), ([], []))
        # o título na lista não prova que ela está aberta: abre, confere, e desiste na dúvida
        r, perguntas, g = self.naConversa(lambda: self.tela("Outra conversa", lista=["Minha conversa"]))
        self.assertIn("não tive certeza", r)
        self.assertEqual((len(perguntas), self.acionados, self.escrito), (1, ["Minha conversa"], []))
        g.press.assert_not_called()
        self.assertIn("já tem um texto", self.naConversa(lambda: self.tela("Minha conversa", valor="rascunho"))[0])

    def test_titulo_citado_no_meio_do_chat_nao_prova_nada(self):
        citado = Controle("Minha conversa", "botão", (992, 250, 1247, 278))        # com uma mensagem rolada para y=-347
        r, perguntas, _ = self.naConversa(lambda: [*self.tela("Outra conversa"), citado])
        self.assertEqual((self.escrito, len(perguntas)), ([], 1))
        self.assertIn("não tive certeza", r)

    def test_abre_pela_lista_e_envia(self):
        valor = []
        r, _, g = self.naConversa(lambda: self.tela("Minha conversa" if self.acionados else "Outra", ["Minha conversa"], lambda: "".join(valor)), escrever=valor.append)
        self.assertEqual((self.acionados, self.escrito), (["Minha conversa"], ["Pode seguir."]))
        g.press.assert_called_once_with("enter")

    def test_trocaram_de_conversa_enquanto_escrevia(self):
        valor = []
        r, _, g = self.naConversa(lambda: self.tela("Outra" if valor else "Minha conversa", valor=lambda: "".join(valor)), escrever=valor.append)
        self.assertIn("mudou enquanto eu escrevia", r)
        g.press.assert_not_called()

    def test_varias_linhas_vao_numa_mensagem_so(self):
        """Digitada, cada quebra de linha é um Enter, e o app enviaria o primeiro pedaço sozinho."""
        colado, g = ["antes"], mock.Mock()
        area = SimpleNamespace(paste=lambda: colado[-1], copy=colado.append)
        with mock.patch.dict(sys.modules, {"pyperclip": area}):
            self.assertEqual(app_claude.controle.colar(g, "um\ndois"), "")
        g.write.assert_not_called()
        g.hotkey.assert_called_once_with("ctrl", "v")
        self.assertEqual(colado, ["antes", "um\ndois", "antes"])
        with mock.patch.dict(sys.modules, {"pyperclip": None}), self.assertRaisesRegex(app_claude.Bloqueado, "pyperclip"):
            app_claude.controle.colar(g, "um\ndois")
        g.write.assert_not_called()

    def test_enviar_cola_o_texto_de_varias_linhas(self):
        valor, colou = [], mock.Mock(side_effect=lambda g, t: valor.append(t) or "")
        with mock.patch.object(app_claude.controle, "colar", colou):
            r, _, g = self.naConversa(lambda: self.tela("Minha conversa", valor=lambda: "".join(valor)), escrever=valor.append, texto="um\ndois")
        self.assertEqual((colou.call_count, self.escrito), (1, []))
        g.press.assert_called_once_with("enter")

    def test_enter_em_app_de_mensagens_pergunta(self):
        spec2 = importlib.util.spec_from_file_location("skill_teclado_t", RAIZ / "skills" / "teclado" / "skill.py")
        tec = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(tec)
        perguntas, g = [], mock.Mock()
        app_claude.controle.definirConfirmador(lambda p: (perguntas.append(p), False)[1])
        self.addCleanup(app_claude.controle.definirConfirmador, None)
        with mock.patch.object(app_claude.controle, "_permissao", lambda d, r="controle": {"confirmarPerigosas": False}), \
             mock.patch.object(app_claude.controle, "gui", lambda: g), mock.patch.object(app_claude.controle, "registrar", lambda t: None), \
             mock.patch.object(app_claude.controle, "janelaAtiva", lambda g=None: "WhatsApp"):
            self.assertIn("recusada", tec.pressionarTecla("enter"))
            self.assertIn("recusada", tec.digitarTexto("oi", apertarEnter=True))
            self.assertIn("recusada", tec.atalho("ctrl+enter"))
        self.assertEqual(len(perguntas), 3)
        g.press.assert_not_called()


if __name__ == "__main__":
    unittest.main()
