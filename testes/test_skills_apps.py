"""Testes das skills aplicativos e navegar com janelas e pyautogui FALSOS: nada abre, fecha nem é clicado de verdade.
Rode na pasta do projeto:  python testes/test_skills_apps.py -v"""
import types
import unittest
from unittest import mock

from test_skills_pc import Base, GuiFalso, contexto_agente, controle, f
from _comum import janelas
from _comum.janelas import Controle, Janela

CALC = Janela(1, "Calculadora", 10, "applicationframehost")
NOTAS = Janela(2, "lista.txt - Bloco de notas", 20, "notepad")
ZAP = Janela(3, "WhatsApp", 30, "whatsapp")
CMD = Janela(4, "Prompt de Comando", 40, "cmd")
APPS = ["Calculadora", "Bloco de notas", "Brave", "WhatsApp", "Prompt de Comando", "Visual Studio Code", "Visual Studio 2022",
        "Adobe Photoshop 2021", "Uninstall Brave"]


def c(nome, tipo="botão", x=100, y=100, **k):
    return Controle(nome, tipo, (x, y, x + 20, y + 20), **k)


class BaseApps(Base):
    def setUp(self):
        super().setUp()
        self.g = GuiFalso()
        controle.usarGui(self.g)
        controle.salvarConfig({"ativo": True, "visaoAtiva": True, "confirmarPerigosas": True})
        t = contexto_agente.local.set(True)
        self.addCleanup(contexto_agente.local.reset, t)
        self.perguntas, self.deixar = [], True
        controle.definirConfirmador(lambda p: self.perguntas.append(p.motivo) or self.deixar)
        self.addCleanup(controle.definirConfirmador, None)
        self.abertas, self.controles, self.feitos = [CALC, NOTAS], {}, []
        self.coberto = False
        falsos = {"janelas": lambda: list(self.abertas), "apps": lambda: APPS, "minimizada": lambda j: False,
                  "_dialogoDe": lambda j: j.hwnd, "focar": lambda j: self.feitos.append(("focar", j.titulo)) or True,
                  "controles": lambda j: self.controles.get(j.hwnd, []), "livreEm": lambda j, x, y: not self.coberto,
                  "acionar": lambda k: self.feitos.append(("acionar", k.nome)) or True,
                  "porCursor": lambda k: self.feitos.append(("cursor", k.nome)) or True,
                  "mostrar": lambda k: k._replace(fora=False), "iniciar": self.iniciar, "pedirParaFechar": self.fechar,
                  "navegadorPadrao": lambda: "brave"}
        for nome, falso in falsos.items():
            p = mock.patch.object(janelas, nome, falso)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch("time.sleep")
        p.start()
        self.addCleanup(p.stop)

    def iniciar(self, nome):
        self.feitos.append(("iniciar", nome))
        self.abertas.insert(0, Janela(99, nome, 99, "x"))

    def fechar(self, j):
        self.feitos.append(("fechar", j.titulo))
        self.abertas.remove(j)


class TesteAplicativos(BaseApps):
    def test_abre_pelo_nome_apelido_ou_nome_com_erro(self):
        for dito, app in (("o navegador", "Brave"), ("zap", "WhatsApp"), ("photoshop", "Adobe Photoshop 2021"), ("vscode", "Visual Studio Code")):
            self.assertIn(f"Abri {app}", f("abrirApp")(dito))
        self.abertas = []
        self.assertIn("Abri Calculadora", f("abrirApp")("calculadra"))
        self.assertEqual(self.perguntas, [])

    def test_ja_aberto_so_vai_para_a_frente(self):
        self.assertIn("já estava aberto", f("abrirApp")("bloco de notas"))
        self.assertEqual(self.feitos, [("focar", NOTAS.titulo)])

    def test_duvida_nao_abre_nada(self):
        self.assertIn("Visual Studio Code, Visual Studio 2022", f("abrirApp")("visual studio"))
        self.assertIn("Não há app", f("abrirApp")("banana"))
        self.assertEqual(self.feitos, [])

    def test_terminal_e_fechar_pedem_confirmacao(self):
        self.deixar = False
        self.assertTrue(f("abrirApp")("cmd").startswith("Não fiz"))
        self.assertTrue(f("fecharApp")("bloco de notas").startswith("Não fiz"))
        self.assertEqual((self.feitos, len(self.perguntas)), ([], 2))
        self.deixar = True
        self.assertEqual(f("fecharApp")("bloco de notas"), "Fechei bloco de notas.")
        self.assertEqual(self.abertas, [CALC])
        self.assertIn("não está aberto", f("fecharApp")("brave"))

    def test_controle_desligado_ou_usuario_de_fora(self):
        controle.salvarConfig({"ativo": False})
        self.assertIn("desligado", f("abrirApp")("calculadora"))
        controle.salvarConfig({"ativo": True})
        contexto_agente.local.set(False)
        contexto_agente.autor.set("outro")
        self.assertIn("não tem permissão", f("abrirApp")("calculadora"))
        self.assertEqual(self.feitos, [])

    def test_site_abre_em_aba_nova(self):
        with mock.patch("webbrowser.open") as abrir:
            self.assertIn("Abri https://youtube.com", f("abrirSite")("youtube.com"))
            for ruim in ("file:///C:/x.exe", "javascript:alert(1)", "C:/Windows/regedit.exe", "ms-settings:", "banana"):
                self.assertTrue(f("abrirSite")(ruim).startswith("Não fiz"), ruim)
        abrir.assert_called_once_with("https://youtube.com", new=2)

    def test_janela_do_app(self):
        for titulo, exe, app, esperado in (("Artista - Música", "spotify", "Spotify", True), ("Claude - Brave", "brave", "Claude", False),
                                           ("foto @ 100%", "photoshop", "Adobe Photoshop 2021", True), ("a - Visual Studio Code", "code", "Visual Studio 2022", False),
                                           ("Nova guia e mais 2 - Microsoft\u200b Edge", "msedge", "Microsoft Edge", True)):
            self.assertEqual(janelas.ehDoApp(Janela(1, titulo, 1, exe), app), esperado, (titulo, app))


class TesteNavegar(BaseApps):
    def test_ve_e_clica_numa_sequencia(self):
        self.controles[1] = [c("Sete", x=100), c("Mais", x=200), c("Igual a", x=300), c("A exibição é 0", "texto", x=400), c("Memória", ativo=False)]
        visto = f("verJanela")()
        self.assertIn("Botões: Sete; Mais; Igual a; Memória (desligado)", visto)
        self.assertIn("Textos: A exibição é 0", visto)
        self.assertIn("Cliquei, na ordem, em '7', '+', '='", f("clicarEm")(["7", "+", "="]))
        self.assertEqual([a[1] for a in self.g.acoes], [110, 210, 310])
        r = f("clicarEm")(["sete", "raiz"])
        self.assertTrue(r.startswith("Parei no meio. Já cliquei em: 'sete'"), r)

    def test_nomes_repetidos_ou_parecidos(self):
        self.controles[1] = [c("Abrir pasta", x=1), c("Abrir arquivo", x=50), c("Ver", y=300), c("Ver", y=200), c("Ok"), c("Ok", "texto")]
        self.assertIn("mais de um parecido", f("clicarEm")("abrir"))
        self.assertIn("há 2 controles", f("clicarEm")("Ver"))
        self.assertEqual(self.g.acoes, [])
        f("clicarEm")("Ver", numero=1)
        f("clicarEm")("ok")
        self.assertEqual([a[2] for a in self.g.acoes], [210, 110])

    def test_clique_serio_pergunta_e_o_coberto_usa_outro_caminho(self):
        self.controles[1] = [c("Enviar"), c("Próxima", x=300)]
        self.deixar = False
        self.assertTrue(f("clicarEm")("Enviar").startswith("Não fiz"))
        self.assertIn("clica em 'Enviar'", self.perguntas[0])
        self.coberto = True                # a ilha está por cima do botão
        self.assertIn("Cliquei", f("clicarEm")("Próxima"))
        self.assertEqual((self.g.acoes, self.feitos[-1]), ([], ("acionar", "Próxima")))

    def test_escreve_no_campo_certo(self):
        self.controles[2] = [c("Localizar e pesquisar", "campo", escreve=True, valor="velho"), c("", "documento", x=500, escreve=True),
                             c("Senha", "campo", escreve=True, senha=True), c("Número do cartão", "campo", escreve=True, valor="4111")]
        self.controles[2][1] = self.controles[2][1]._replace(ret=(0, 200, 900, 900))
        self.assertIn("e apertei Enter", f("escreverEm")("oi", campo="pesquisa", app="bloco de notas", apertarEnter=True))
        self.assertIn("escrever 2 letra(s) em 'pesquisa' + Enter", controle.ARQUIVO_LOG.read_text(encoding="utf-8"))
        self.assertEqual(self.g.acoes[1:], [("hotkey", "ctrl", "a"), ("write", "oi"), ("press", "enter", 1)])
        self.g.acoes.clear()
        f("escreverEm")("fim", app="bloco de notas")
        self.assertEqual(self.g.acoes, [("click", 450, 550, 1, "left"), ("hotkey", "ctrl", "end"), ("write", "fim")])
        self.g.acoes.clear()
        for campo in ("senha", "Número do cartão"):
            self.assertIn("só a pessoa digita", f("escreverEm")("1234", campo=campo, app="bloco de notas"))
        self.assertEqual((self.g.acoes, self.perguntas), ([], []))
        visto = f("verJanela")("bloco de notas")
        self.assertIn('= "velho"', visto)
        self.assertNotIn("4111", visto)

    def test_mensagem_e_terminal_pedem_confirmacao(self):
        self.abertas = [ZAP, CMD]
        self.controles[3] = [c("Digite uma mensagem", "campo", escreve=True), c("Pesquisar", "campo", x=300, escreve=True)]
        self.deixar = False
        self.assertTrue(f("escreverEm")("oi", campo="Digite uma mensagem", apertarEnter=True).startswith("Não fiz"))
        self.assertTrue(f("escreverEm")("del *", app="prompt de comando").startswith("Não fiz"))
        self.assertEqual((len(self.perguntas), self.g.acoes), (2, []))
        self.assertIn("Escrevi", f("escreverEm")("ana", campo="pesquisar", apertarEnter=True))     # buscar não envia nada

    def test_terminal_com_outro_titulo_e_pelo_programa(self):
        self.abertas = [Janela(5, "ana@pc: ~", 50, "windowsterminal")]
        self.deixar = False
        self.assertTrue(f("escreverEm")("del *", apertarEnter=True).startswith("Não fiz"))
        self.assertIn("terminal", self.perguntas[0])
        controle.salvarConfig({"confirmarPerigosas": False})
        self.abertas = [Janela(6, "terminal (canal) - Slack", 60, "slack")]
        self.assertTrue(f("escreverEm")("oi", apertarEnter=True).startswith("Não fiz"))
        self.assertEqual((len(self.perguntas), self.g.acoes), (2, []))

    def test_confirmou_numa_janela_e_a_da_frente_e_outra(self):
        self.abertas = [ZAP, NOTAS]
        self.controles = {3: [c("Enviar")], 2: [c("Enviar")]}

        def confirmador(p):
            self.abertas.reverse()
            return True
        controle.definirConfirmador(confirmador)
        self.assertIn("a janela mudou", f("clicarEm")("Enviar"))
        self.assertEqual(self.g.acoes, [])

    def test_sem_visao_nao_le_a_janela(self):
        controle.salvarConfig({"visaoAtiva": False})
        self.controles[1] = [c("Sete"), c("segredo", "texto")]
        self.assertIn("desligada", f("verJanela")())
        self.assertNotIn("segredo", f("clicarEm")("sete"))

    def test_janela_sem_nomes_ou_fechada(self):
        self.assertIn("localizarNaTela", f("verJanela")())
        self.assertIn("não há janela aberta de 'jogo'", f("clicarEm")("ok", app="jogo"))


class TesteModeloTorto(unittest.TestCase):
    def test_pensa_quando_a_chamada_sai_torta(self):
        from model.ia.cerebro import Cerebro
        usados = []

        class Torto(Exception):
            status_code = 500

        def create(**k):
            usados.append(k["reasoning_effort"])
            if len(usados) == 1:
                raise Torto("expected element type <function>")
            return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="ok", tool_calls=None))])
        cliente = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
        Cerebro(cliente=cliente)._criar(cliente, None, tools=[1], reasoning_effort="none")
        self.assertEqual(usados, ["none", "low"])


if __name__ == "__main__":
    unittest.main()
