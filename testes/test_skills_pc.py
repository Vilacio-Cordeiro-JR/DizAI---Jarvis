"""Testes das skills de controle do PC (teclado, mouse, tela) com um pyautogui FALSO:
nada é digitado nem clicado de verdade. Rode na pasta do projeto:  python testes/test_skills_pc.py -v"""
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENTE))

import contexto_agente  # noqa: E402
from model.ia import skills  # noqa: E402

SKILLS = {s.nome: s for s in skills.carregarSkills(AGENTE / "skills")}
from _comum import controle  # noqa: E402
controle.ARQUIVO_LOG = Path(tempfile.mkdtemp()) / "controle_pc.log"      # o vigia do mouse escreve até depois do teste: nunca no registro de verdade


def f(nome):
    for s in SKILLS.values():
        if nome in s.funcoes:
            return s.funcoes[nome]
    raise KeyError(nome)


class FailSafeException(Exception):
    pass


class GuiFalso:
    """Imita o pyautogui e anota tudo o que seria feito."""
    KEYBOARD_KEYS = ["enter", "tab", "escape", "backspace", "delete", "up", "down", "left", "right", "space",
                     "ctrl", "alt", "shift", "win", "f4", "c", "v", "d", "r", "l", "w", "q", "a", "volumeup",
                     "volumedown", "volumemute", "playpause", "nexttrack", "prevtrack"]

    def __init__(self, janela="Bloco de Notas"):
        self.acoes, self.janela, self.pos = [], janela, (500, 400)
        self.explodir = None

    def _anotar(self, *a):
        if self.explodir:
            raise self.explodir
        self.acoes.append(a)

    def size(self): return (1920, 1080)
    def position(self): return self.pos
    def write(self, texto, interval=0): self._anotar("write", texto)
    def press(self, tecla, presses=1, interval=0): self._anotar("press", tecla, presses)
    def hotkey(self, *teclas): self._anotar("hotkey", *teclas)
    def moveTo(self, x, y, duration=0): self._anotar("moveTo", x, y)
    def click(self, x, y, clicks=1, interval=0, button="left"): self._anotar("click", x, y, clicks, button)
    def dragTo(self, x, y, duration=0, button="left"): self._anotar("dragTo", x, y, button)
    def scroll(self, n, x=None, y=None): self._anotar("scroll", n, x, y)
    def pixel(self, x, y): return (255, 128, 0)
    def screenshot(self, caminho): Path(caminho).write_bytes(b"png"); self._anotar("screenshot", caminho)
    def getActiveWindow(self): return types.SimpleNamespace(title=self.janela)
    def getAllTitles(self): return [self.janela, "", "Calculadora", self.janela]

    def getWindowsWithTitle(self, t):
        if t.lower() in "calculadora":
            j = types.SimpleNamespace(title="Calculadora", isMinimized=True)
            j.restore = lambda: self._anotar("restore")
            j.activate = lambda: self._anotar("activate", "Calculadora")
            return [j]
        return []


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        dados = Path(self.tmp.name)
        self.patches = [mock.patch.object(controle, "ARQUIVO_CONFIG", dados / "controle_pc.json"),
                        mock.patch.object(controle, "ARQUIVO_LOG", dados / "controle_pc.log"),
                        mock.patch.object(controle.cidades, "PASTA_DADOS", dados),
                        # um mouse parado: quem usar o PC durante os testes não pode derrubá-los
                        mock.patch.object(controle, "vigia", controle.Vigia(cursor=lambda: (500, 400), esc=lambda: False)),
                        mock.patch.dict(f("capturarTela").__globals__, {"PASTA_CAPTURAS": dados / "capturas"})]
        for p in self.patches:
            p.start()
        self.gui = GuiFalso()
        controle.usarGui(self.gui)
        self.perguntas = []
        controle.definirConfirmador(None)
        controle.salvarConfig({"ativo": True, "usuariosPermitidos": ["Ana"], "confirmarPerigosas": True})
        self.token = contexto_agente.autor.set("ana")

    def tearDown(self):
        contexto_agente.autor.reset(self.token)
        controle.usarGui(None)
        controle.definirConfirmador(None)
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def confirmar(self, resposta):
        def confirmador(texto):
            self.perguntas.append(texto)
            return resposta
        controle.definirConfirmador(confirmador)


class TestSeguranca(Base):
    def test_desligado_por_padrao(self):
        controle.ARQUIVO_CONFIG.unlink()
        self.assertFalse(controle.config()["ativo"])
        self.assertIn("desligado", f("digitarTexto")("oi"))
        self.assertEqual(self.gui.acoes, [])

    def test_lista_vazia_ninguem_pode(self):
        controle.salvarConfig({"usuariosPermitidos": []})
        self.assertIn("Nenhum usuário", f("clicar")(10, 10))
        self.assertEqual(self.gui.acoes, [])

    def test_usuario_sem_permissao(self):
        contexto_agente.autor.set("intruso")
        r = f("digitarTexto")("rm -rf")
        self.assertIn("'intruso' não tem permissão", r)
        self.assertEqual(self.gui.acoes, [])
        self.assertIn("RECUSADO (sem permissão)", controle.ARQUIVO_LOG.read_text(encoding="utf-8"))

    def test_sem_autor_conhecido(self):
        contexto_agente.autor.set(None)
        self.assertIn("desconhecido", f("pressionarTecla")("enter"))

    def test_nome_sem_diferenciar_maiusculas_e_log(self):
        self.assertIn("Digitei 3", f("digitarTexto")("olá"[:2] + "!"))
        log = controle.ARQUIVO_LOG.read_text(encoding="utf-8")
        self.assertIn("[ana] digitar 3 letra(s)", log)
        self.assertNotIn("ol!", log)

    def test_atalho_perigoso_sem_hud_e_recusado(self):
        r = f("atalho")(["alt", "f4"])
        self.assertIn("painel do agente não está aberto", r)
        self.assertEqual(self.gui.acoes, [])

    def test_atalho_perigoso_recusado_no_pc(self):
        self.confirmar(False)
        self.assertIn("recusada", f("atalho")("ctrl+alt+del"))
        self.assertIn("tela de segurança", self.perguntas[0])
        self.assertEqual(self.gui.acoes, [])

    def test_atalho_perigoso_permitido_no_pc(self):
        self.confirmar(True)
        self.assertEqual(f("atalho")(["Alt", "F4"]), "Atalho alt+f4 enviado.")
        self.assertEqual(self.gui.acoes, [("hotkey", "alt", "f4")])

    def test_confirmacao_desligada_nao_pergunta(self):
        controle.salvarConfig({"confirmarPerigosas": False})
        self.assertIn("enviado", f("atalho")(["win", "r"]))
        self.assertEqual(self.perguntas, [])

    def test_digitar_em_terminal_pede_confirmacao(self):
        self.gui.janela = "Windows PowerShell"
        self.confirmar(False)
        self.assertIn("recusada", f("digitarTexto")("del *.*", True))
        self.assertIn("terminal", self.perguntas[0])
        self.assertEqual(self.gui.acoes, [])
        self.gui.janela = "Prompt de Comando"
        self.assertIn("recusada", f("pressionarTecla")("enter"))

    def test_failsafe(self):
        self.gui.explodir = FailSafeException("canto")
        self.assertIn("failsafe", f("clicar")(100, 100))
        self.assertIn("INTERROMPIDO", controle.ARQUIVO_LOG.read_text(encoding="utf-8"))

    def test_sem_pyautogui(self):
        controle.usarGui(None)
        with mock.patch.dict(sys.modules, {"pyautogui": None}):
            self.assertIn("pip install pyautogui", f("posicaoDoMouse")())

    def test_o_registro_nao_cresce_sem_limite(self):
        with mock.patch.object(controle, "LIMITE_LOG", 300):
            for n in range(40):
                controle.registrar(f"linha {n:02}")
        antigo = controle.ARQUIVO_LOG.with_suffix(".1.log")
        self.assertEqual(antigo.name, "controle_pc.1.log")
        self.assertLess(max(antigo.stat().st_size, controle.ARQUIVO_LOG.stat().st_size), 400)
        self.assertIn("linha 39", controle.ARQUIVO_LOG.read_text(encoding="utf-8"))
        self.assertEqual(len(list(controle.ARQUIVO_LOG.parent.glob("*.log"))), 2)


class TestTeclado(Base):
    def test_digitar_ascii_e_enter(self):
        self.assertIn("Digitei 5 caractere(s) na janela 'Bloco de Notas' e apertei Enter",
                      f("digitarTexto")("hello", True))
        self.assertEqual(self.gui.acoes, [("write", "hello"), ("press", "enter", 1)])

    def test_digitar_com_acentos_usa_area_de_transferencia(self):
        area = {"v": "antigo"}
        falso = types.SimpleNamespace(paste=lambda: area["v"], copy=lambda t: area.update(v=t))
        with mock.patch.dict(sys.modules, {"pyperclip": falso}):
            f("digitarTexto")("ação")
        self.assertEqual(self.gui.acoes, [("hotkey", "ctrl", "v")])
        self.assertEqual(area["v"], "antigo")

    def test_limites(self):
        self.assertIn("longo demais", f("digitarTexto")("x" * 5000))
        self.assertIn("1 a 50", f("pressionarTecla")("tab", 99))
        self.assertIn("desconhecida", f("pressionarTecla")("teclaxyz"))
        self.assertIn("1 a 4", f("atalho")([]))

    def test_apelidos_e_atalho_comum(self):
        self.assertEqual(f("pressionarTecla")("Esc"), "Apertei escape.")
        self.assertEqual(f("atalho")("control+c"), "Atalho ctrl+c enviado.")
        self.assertEqual(self.perguntas, [])


class TestMouse(Base):
    def test_mover_clicar_arrastar_rolar(self):
        self.assertEqual(f("moverMouse")(100, 200), "Mouse movido para (100, 200).")
        self.assertIn("Clique duplo com o botão direito em (10, 20)", f("clicar")(10, 20, "direito", 2))
        self.assertIn("(500, 400)", f("clicar")())
        self.assertIn("Arrastei", f("arrastar")(1, 1, 300, 300))
        self.assertIn("para baixo (3)", f("rolar")(-3))
        self.assertIn(("click", 10, 20, 2, "right"), self.gui.acoes)
        self.assertIn(("scroll", -300, None, None), self.gui.acoes)

    def test_cantos_nao_disparam_failsafe_e_fora_da_tela(self):
        f("moverMouse")(0, 0)
        self.assertEqual(self.gui.acoes[-1], ("moveTo", 1, 1))
        self.assertIn("fora da tela", f("clicar")(5000, 10))
        self.assertIn("x e y juntos", f("clicar")(10))
        self.assertIn("botão", f("clicar")(1, 1, "lateral"))

    def test_posicao(self):
        self.assertIn("(500, 400). Tela de 1920x1080", f("posicaoDoMouse")())


class TestTela(Base):
    def test_tela(self):
        self.assertIn("1920x1080", f("tamanhoDaTela")())
        self.assertIn("#ff8000", f("corDoPixel")(5, 5))
        self.assertIn("painel do agente não está aberto", f("capturarTela")())
        self.confirmar(True)
        self.assertIn("Captura salva", f("capturarTela")())
        self.assertIn("salva uma imagem", self.perguntas[0])
        janelas = f("listarJanelas")()
        self.assertIn("* Bloco de Notas", janelas)
        self.assertEqual(janelas.count("Bloco de Notas"), 1)
        self.assertIn("Janela em foco: 'Calculadora'", f("focarJanela")("calc"))
        self.assertIn(("restore",), self.gui.acoes)
        self.assertIn("Não encontrei", f("focarJanela")("Photoshop"))


class TestCerebro(Base):
    def test_cerebro_passa_o_autor_para_a_ferramenta(self):
        import json
        from model.ia.cerebro import Cerebro
        NS = types.SimpleNamespace

        class Falso:
            def __init__(self):
                self.chat, self.n = NS(completions=self), 0

            def create(self, **kw):
                self.n += 1
                if self.n == 1:
                    tc = NS(id="1", function=NS(name="digitarTexto", arguments=json.dumps({"texto": "oi"})))
                    return NS(choices=[NS(message=NS(content=None, tool_calls=[tc]))])
                return NS(choices=[NS(message=NS(content=kw["messages"][-1]["content"], tool_calls=None))])

        c = Cerebro(cliente=Falso())
        self.assertIn("'bruno' não tem permissão", c.conversar(1, "bruno", "digita oi"))
        c.clienteDaAPI = Falso()
        self.assertIn("Digitei 2", c.conversar(1, "Ana", "digita oi"))


class TestVigia(Base):
    """Esc duas vezes ou a pessoa mexer no mouse param o controle do PC no pedido em andamento."""
    def setUp(self):
        super().setUp()
        self.agora, self.mouse, self.esc = [100.0], [(500, 400)], [False]
        self.vigia = controle.Vigia(cursor=lambda: self.mouse[0], esc=lambda: self.esc[0], relogio=lambda: self.agora[0])
        self.p = mock.patch.object(controle, "vigia", self.vigia)
        self.p.start()
        self.turno = contexto_agente.turno.set({"pedido": "clica em tudo"})

    def tearDown(self):
        contexto_agente.turno.reset(self.turno)
        self.p.stop()
        super().tearDown()

    def passar(self, segundos=0.05):
        self.agora[0] += segundos
        self.vigia.olhar()

    def apertarEsc(self):
        self.esc[0] = True
        self.passar()
        self.esc[0] = False
        self.passar()

    def test_mexer_no_mouse_para_o_pedido(self):
        self.assertIn("Mouse movido", f("moverMouse")(500, 400))
        self.mouse[0] = (520, 410)           # tremidinha: não conta
        self.passar()
        self.assertEqual(self.vigia.motivo, "")
        self.mouse[0] = (700, 600)
        self.passar()
        r = f("clicar")(10, 10)
        self.assertIn("mexeu no mouse", r)
        self.assertIn("não tente de novo", r)
        self.assertNotIn(("click", 10, 10, 1, "left"), self.gui.acoes)
        self.assertIn("INTERROMPIDO pela pessoa", controle.ARQUIVO_LOG.read_text(encoding="utf-8"))

    def test_esc_duas_vezes(self):
        f("pressionarTecla")("tab")
        self.passar(0.5)
        self.apertarEsc()
        self.assertEqual(self.vigia.motivo, "")
        self.apertarEsc()
        self.assertIn("Esc duas vezes", f("pressionarTecla")("tab"))

    def test_esc_espacado_nao_para(self):
        f("pressionarTecla")("tab")
        self.passar(0.5)
        self.apertarEsc()
        self.passar(1.5)
        self.apertarEsc()
        self.assertIn("Apertei tab", f("pressionarTecla")("tab"))

    def test_esc_do_proprio_agente_nao_conta(self):
        self.vigia.comecou()
        self.apertarEsc()
        self.apertarEsc()
        self.vigia.terminou()
        self.assertEqual(self.vigia.motivo, "")

    def test_fora_do_tempo_nao_vigia(self):
        f("pressionarTecla")("tab")
        self.passar(controle.Vigia.ATIVO + 1)
        self.mouse[0] = (1500, 900)
        self.passar()
        self.assertEqual(self.vigia.motivo, "")

    def test_pedido_novo_pode_de_novo(self):
        f("moverMouse")(500, 400)
        self.mouse[0] = (900, 900)
        self.passar()
        self.assertIn("Não fiz", f("pressionarTecla")("tab"))
        contexto_agente.turno.set({"pedido": "agora clica no ok"})
        self.passar(1)
        self.assertIn("Apertei tab", f("pressionarTecla")("tab"))

    def test_depois_de_parar_o_mouse_andando_nao_barra_o_pedido_seguinte(self):
        self.vigia.ganchos = True
        f("pressionarTecla")("tab")
        for x in range(0, 600, 50):                             # um movimento só, com muitos eventos
            self.vigia.evento("mouse", False, x, 400)
        self.assertEqual(controle.ARQUIVO_LOG.read_text(encoding="utf-8").count("INTERROMPIDO"), 1)
        self.assertIn("Não fiz", f("pressionarTecla")("tab"))   # o pedido interrompido continua parado
        contexto_agente.turno.set({"pedido": "outro"})
        self.passar(0.1)
        self.vigia.evento("mouse", False, 900, 400)
        self.vigia.evento("mouse", False, 1200, 400)
        self.assertIn("Apertei tab", f("pressionarTecla")("tab"))

    def test_ganchos_ignoram_o_proprio_agente(self):
        self.vigia.ganchos = True
        f("pressionarTecla")("tab")
        self.vigia.evento("tecla", True)                       # injetado: foi o agente
        self.vigia.evento("mouse", True, 10, 10)
        self.vigia.evento("mouse", False, 500, 400)
        self.vigia.evento("mouse", False, 520, 410)            # tremidinha
        self.assertEqual(self.vigia.motivo, "")
        self.vigia.evento("mouse", False, 560, 450)
        self.assertEqual(self.vigia.motivo, "mexeu no mouse")

    def test_ganchos_tecla_ou_clique_da_pessoa_param(self):
        for tipo, motivo in (("tecla", "usou o teclado"), ("clique", "clicou com o mouse"), ("roda", "rolou o mouse")):
            self.vigia.motivo = ""
            f("pressionarTecla")("tab")
            self.vigia.evento(tipo, False)
            self.assertEqual(self.vigia.motivo, motivo)
            self.assertIn(motivo, f("pressionarTecla")("tab"))
            contexto_agente.turno.set({"pedido": f"outro {tipo}"})
            self.passar(0.1)

    def test_ganchos_fora_do_tempo_nao_contam(self):
        f("pressionarTecla")("tab")
        self.passar(controle.Vigia.ATIVO + 1)
        self.vigia.evento("clique", False)
        self.assertEqual(self.vigia.motivo, "")

    def test_responder_a_permissao_com_o_mouse_nao_para(self):
        def confirmador(texto):
            self.vigia.evento("clique", False)                  # a pessoa clica em Permitir na ilha
            self.mouse[0] = (1800, 50)
            self.passar()
            return True
        controle.definirConfirmador(confirmador)
        f("pressionarTecla")("tab")
        self.assertEqual(f("atalho")(["alt", "f4"]), "Atalho alt+f4 enviado.")
        self.assertEqual(self.vigia.motivo, "")
        self.passar()
        self.assertEqual(self.vigia.motivo, "")                 # o mouse ficou na ilha, e isso não conta

    def test_sem_pedido_espera_um_pouco(self):
        contexto_agente.turno.set({})
        f("moverMouse")(500, 400)
        self.mouse[0] = (900, 900)
        self.passar()
        self.assertIn("Não fiz", f("pressionarTecla")("tab"))
        self.passar(controle.ESPERA_SEM_PEDIDO + 1)
        self.assertIn("Apertei tab", f("pressionarTecla")("tab"))


class TestInstantaneo(unittest.TestCase):
    """Comandos curtos que rodam sem o modelo (instantaneo.py, ideia do freefall)."""
    def setUp(self):
        from controller import instantaneo
        self.i = instantaneo
        instantaneo._ultima.update(em=-1e9, quantidade=0)

    def test_frases(self):
        casos = {
            "(voz) Rola pra baixo.": ("rolar", {"quantidade": -3}),
            "desce a página": ("rolar", {"quantidade": -3}),
            "sobe": ("rolar", {"quantidade": 3}),
            "rola pra cima 2 vezes": ("rolar", {"quantidade": 6}),
            "rola pra baixo três vezes por favor": ("rolar", {"quantidade": -9}),
            "próxima aba": ("atalho", {"teclas": ["ctrl", "tab"]}),
            "aumenta o zoom": ("atalho", {"teclas": ["ctrl", "="]}),
            "aperta enter": ("pressionarTecla", {"tecla": "enter"}),
            "aperta ctrl c": ("atalho", {"teclas": ["ctrl", "c"]}),
            "pressiona alt+tab": ("atalho", {"teclas": ["alt", "tab"]}),
            "clique duplo": ("clicar", {"cliques": 2}),
            "clica com o botão direito": ("clicar", {"botao": "direito"}),
            "abre o bloco de notas": ("abrirApp", {"nome": "bloco de notas"}),
        }
        for frase, esperado in casos.items():
            self.assertEqual(self.i.interpretar(frase), esperado, frase)

    def test_o_resto_vai_para_o_modelo(self):
        for frase in ("abre o word e escreve uma carta", "abre o youtube.com", "rola até achar o botão de enviar",
                      "aperta o botão azul", "clica no ok", "que horas são em Tóquio?", "mais", "volta",
                      "pausa a reunião de amanhã", "aumenta o volume do texto", "aumenta o volume para trinta e cinco mil", "continua", "próxima", "toca no assunto",
                      "bloqueia o número da Ana", "música", "abaixa o preço", "que horas é a reunião?", "muta a Ana no grupo",
                      "rola pra baixo mil vezes", "aperta ctrl alt shift delete"):
            self.assertIsNone(self.i.interpretar(frase), frase)

    def test_navegador_e_repetir(self):
        self.assertEqual(self.i.interpretar("volta", noNavegador=lambda: True), ("atalho", {"teclas": ["alt", "left"]}))
        feitos = []
        funcoes = {"rolar": lambda quantidade: feitos.append(quantidade) or "Rolei para baixo (3)."}
        self.assertEqual(self.i.executar("desce", funcoes), "Pronto.")
        self.assertEqual(self.i.executar("de novo", funcoes), "Pronto.")
        self.assertEqual(self.i.executar("mais um pouco", funcoes), "Pronto.")
        self.assertEqual(feitos, [-3, -3, -1])
        self.i._ultima["em"] -= self.i.REPETIR + 1
        self.assertIsNone(self.i.executar("de novo", funcoes))

    def test_erros_e_app_que_nao_existe(self):
        funcoes = {"abrirApp": lambda nome: "Não há app chamado 'youtube' instalado neste PC.",
                   "pressionarTecla": lambda tecla: "Não fiz: O controle do PC está desligado."}
        self.assertIsNone(self.i.executar("abre o youtube", funcoes))
        self.assertIn("desligado", self.i.executar("aperta enter", funcoes))

    def test_no_agente_nao_chama_o_modelo(self):
        from model.ia.cerebro import Cerebro
        from controller.nucleo import Agente
        c = Cerebro()
        chamadas, feitos = [], []
        c.conversar = lambda *a, **k: chamadas.append(a) or "resposta do modelo"
        c.funcoesDasSkills["rolar"] = lambda quantidade: feitos.append(quantidade) or "Rolei para baixo (3)."
        agente = Agente(cerebro=c)
        falas = []
        agente.ouvintes.append(lambda ev: ev[0] == "fala" and ev[1] == "agente" and falas.append(ev[4]))
        agente.conversarLocal("rola pra baixo")
        agente.conversarLocal("que dia é hoje?")
        fim = __import__("time").monotonic() + 5
        while len(falas) < 2 and __import__("time").monotonic() < fim:
            __import__("time").sleep(0.02)
        self.assertEqual((falas, feitos, len(chamadas)), (["Pronto.", "resposta do modelo"], [-3], 1))


class TestInstantaneoDeSom(Base):
    def setUp(self):
        super().setUp()
        from controller import instantaneo
        self.i = instantaneo
        instantaneo._midia["em"] = instantaneo._ultima["em"] = -1e9

    def test_som_musica_bloqueio_e_hora(self):
        tecla = lambda t, v=1: ("pressionarTecla", {"tecla": t, "vezes": v})  # noqa: E731
        for frases, esperado in (
                (("aumenta o volume", "Jarvis, aumenta um pouco o som, por favor", "sobe o volume do PC", "mais volume"), tecla("volumeup", 5)),
                (("abaixa o som", "(voz) diminui o volume", "baixa o volume um pouco", "menos som"), tecla("volumedown", 5)),
                (("muta", "tira do mudo", "coloca no mudo", "ei Jarvis, muta o PC", "tira o som do mudo"), tecla("volumemute")),
                (("pausa", "Pausa a música", "toca", "continua a música", "dá play", "pausa o vídeo, Jarvis"), tecla("playpause")),
                (("próxima música", "pula essa música"), tecla("nexttrack")),
                (("música anterior", "volta a música"), tecla("prevtrack")),
                (("bloqueia a tela", "Bloqueia o computador, por favor"), ("bloquearTela", {})),
                (("que horas são?", "Jarvis, que horas são agora?", "me diz as horas"), ("obterHoraAtual", {}))):
            for frase in frases:
                self.assertEqual(self.i.interpretar(frase), esperado, frase)
        funcoes = {"pressionarTecla": f("pressionarTecla")}
        self.assertEqual([self.i.executar(x, funcoes) for x in ("aumenta o volume", "pausa", "muta")],
                         ["Pronto.", "Feito.", "Feito."])
        self.assertEqual(self.gui.acoes, [("press", "volumeup", 5), ("press", "playpause", 1), ("press", "volumemute", 1)])
        self.assertEqual(self.i.interpretar("continua"), tecla("playpause"))        # logo depois de pausar, é a música
        self.i._midia["em"] = -1e9
        self.assertIsNone(self.i.interpretar("continua"))
        self.assertRegex(self.i.executar("que horas são?", {}), r"^São \d\d:\d\d\.$")
        controle.salvarConfig({"ativo": False})
        self.assertIn("Não fiz", self.i.executar("pausa", funcoes))

    def test_bloquear_a_tela(self):
        bloqueios = []
        windll = types.SimpleNamespace(user32=types.SimpleNamespace(LockWorkStation=lambda: bloqueios.append(1) or 1))
        with mock.patch.object(f("bloquearTela").__globals__["ctypes"], "windll", windll, create=True):
            self.confirmar(False)
            self.assertIn("recusada", f("bloquearTela")())           # de fora, pergunta
            ficha = contexto_agente.local.set(True)
            self.addCleanup(contexto_agente.local.reset, ficha)
            self.assertEqual((f("bloquearTela")(), bloqueios), ("Bloqueei a tela.", [1]))
            controle.salvarConfig({"ativo": False})
            self.assertIn("Não fiz", f("bloquearTela")())
        self.assertEqual(bloqueios, [1])


class TestQuebraDeLinha(Base):
    def test_texto_com_varias_linhas_num_mensageiro_pergunta(self):
        self.gui.janela = "WhatsApp"
        controle.salvarConfig({"confirmarPerigosas": False})       # mesmo assim: envio pergunta sempre
        self.confirmar(False)
        self.assertIn("recusada", f("digitarTexto")("oi\ntudo bem?"))
        self.assertIn("quebra de linha", self.perguntas[0])
        self.assertEqual(self.gui.acoes, [])
        self.assertIn("Digitei", f("digitarTexto")("oi, tudo bem?"))


class TestJanelaErrada(Base):
    def test_nome_com_run_nao_e_terminal(self):
        """"Bruno" tem "run": a janela passava por terminal, e com as confirmações desligadas a mensagem saía sem perguntar."""
        for titulo, eh in (("Bruno - WhatsApp", False), ("Brunch no domingo - Discord", False), ("Executar", True), ("Windows PowerShell", True),
                           ("C:\\Windows\\system32\\cmd.exe", True), ("MINGW64:/c/projeto", True), ("ana@pc: ~ windowsterminal", True), ("Bloco de Notas", False)):
            self.assertEqual(controle.janelaEhTerminal(titulo), eh, titulo)
        controle.salvarConfig({"confirmarPerigosas": False})
        self.confirmar(False)
        for janela in ("Bruno - WhatsApp", "terminal (canal) - Slack"):
            self.gui.janela = janela
            self.assertIn("recusada", f("digitarTexto")("oi", apertarEnter=True))
        self.assertEqual((len(self.perguntas), self.gui.acoes), (2, []))

    def test_a_janela_virou_um_mensageiro_enquanto_digitava(self):
        escrever = self.gui.write

        def trocar(texto, interval=0):
            escrever(texto)
            self.gui.janela = "Ana - WhatsApp"
        self.gui.write = trocar
        self.assertIn("mudou para 'Ana - WhatsApp'", f("digitarTexto")("oi", apertarEnter=True))
        self.assertEqual(self.gui.acoes, [("write", "oi")])           # nenhum Enter

    def test_a_conversa_mudou_enquanto_a_pessoa_confirmava(self):
        self.gui.janela = "Ana - Discord"

        def confirmador(p):
            self.gui.janela = "Bruno - Discord"
            return True
        controle.definirConfirmador(confirmador)
        self.assertIn("mudou", f("digitarTexto")("oi", apertarEnter=True))
        self.gui.janela = "Ana - Discord"
        self.assertIn("mudou", f("pressionarTecla")("enter"))
        self.assertEqual(self.gui.acoes, [])
        self.gui.janela = "(2) WhatsApp"

        def chegou(p):
            self.gui.janela = "(3) WhatsApp"
            return True
        controle.definirConfirmador(chegou)
        self.assertIn("Enter", f("digitarTexto")("oi", apertarEnter=True))

    def test_atalho_com_outro_nome_ou_enter_no_terminal_pergunta(self):
        self.confirmar(False)
        self.assertIn("recusada", f("atalho")(["winleft", "r"]))
        self.assertIn("recusada", f("atalho")(["altleft", "f4"]))
        self.gui.janela = "Prompt de Comando"
        self.assertIn("recusada", f("atalho")(["enter"]))
        self.assertEqual((len(self.perguntas), self.gui.acoes), (3, []))


if __name__ == "__main__":
    unittest.main()
