"""Dispensa: no modo Ultron, o que perguntava só por gasto começa sem perguntar, e o resto continua perguntando.
Sem internet e sem mexer na tela. Rode na pasta do projeto:  python testes/test_dispensa.py -v"""
import inspect
import json
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

import test_claude_app as doApp
import test_escritorio as doEscritorio
import test_midia as daMidia
import contexto_agente
from controller import escritorio as modEscritorio
from controller.router import Router
from model.ia import dispensa, skills
from model.criacao import midia_externa
from model.lembrancas import ultron
from model.ia.cerebro import Cerebro
from model.tarefas import Pilha, SemDestino
from test_codar import codar
from _comum import app_claude, controle

RAIZ = Path(__file__).resolve().parents[1]
_spec = skills.importlib.util.spec_from_file_location("agent_router_teste", RAIZ / "skills" / "agent_router" / "skill.py")
rotear = skills.importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rotear)


class Pedido:
    """Um pedido feito na ilha, na thread do teste, com o modo Ultron ligado."""

    def dizer(self, frase="monta uma equipe para isso", usadas=(), local=True, modo=True):
        for var, valor in ((contexto_agente.pedido, frase), (contexto_agente.local, local), (contexto_agente.nuvem, True),
                           (contexto_agente.turno, {"pedido": frase.lower(), "usadas": set(usadas)})):
            self.addCleanup(var.reset, var.set(valor))
        self.trocar(ultron, "ligado", lambda: modo)

    def trocar(self, *alvo):
        p = mock.patch.object(*alvo)
        p.start()
        self.addCleanup(p.stop)

    # cada motivo para o cartão continuar aparecendo
    GUARDAS = ({"modo": False}, {"local": False}, {"usadas": ["email"]}, {"usadas": ["pesquisa"]}, {"usadas": ["skill_importada"]}, {"frase": ""},
               {"frase": "monta uma equipe, mas me mostra antes"}, {"frase": "(voz) Pode seguir com o que eu tinha pedido: monta uma equipe"})


class TesteGuardas(Pedido, unittest.TestCase):
    def test_cada_guarda(self):
        self.dizer()
        self.assertTrue(dispensa.vale())
        self.dizer(usadas=["calculadora", "agent_router"])
        self.assertTrue(dispensa.vale())
        for caso in self.GUARDAS:
            self.dizer(**caso)
            self.assertFalse(dispensa.vale(), caso)
        self.dizer()
        contexto_agente.turno.set({"cancelado": lambda: False})              # sem saber o que foi usado
        self.assertFalse(dispensa.vale())

    def test_texto_de_fora_numa_fala_anterior(self):
        for frase, vale in (("beleza, obrigado", False), ("agora monta uma equipe para isso", True), ("passa pro claude", True)):
            self.dizer(frase)
            contexto_agente.turno.get()["deAntes"] = {"email"}
            self.assertIs(dispensa.vale(), vale, frase)

    def test_outra_thread_nao_vale(self):
        self.dizer()
        visto = []
        t = threading.Thread(target=lambda: (contexto_agente.local.set(True), visto.append(dispensa.vale())))         # como a pilha roda uma tarefa
        t.start()
        t.join()
        self.assertEqual(visto, [False])

    def test_quer_ver_antes(self):
        for frase, sim in (("antes de começar me pergunta", True), ("confirma comigo", True), ("cria um gato e me mostra", False), ("faz como antes", False)):
            self.assertEqual(bool(dispensa.QUER_VER.search(frase)), sim, frase)

    def test_a_lista_so_tem_skills_sem_texto_de_fora(self):
        """Uma skill que ganhe uma ferramenta de DE_FORA não pode ficar em DAQUI."""
        c = Cerebro(cliente=object())
        self.assertEqual(dispensa.DAQUI - {s.nome for s in c.skills}, set())
        for s in c.skills:
            if set(s.funcoes) & contexto_agente.DE_FORA:
                self.assertNotIn(s.nome, dispensa.DAQUI)
        self.assertFalse(dispensa.DAQUI & {"email", "whatsapp", "github", "navegar", "pesquisa", "visao", "tela", "cli", "assistente", "memoria", "pilha_de_tarefas"})


class TesteRouter(Pedido, unittest.TestCase):
    def setUp(self):
        self.sim, self.perguntas, self.avisos, self.registro, self.passados = True, [], [], [], []
        agente = NS(nome="jarvis", agentesVistos=["bob"], log=lambda t, n="info": self.registro.append(t), cerebro=NS(modoEco=False, modelo="q"), conectado=lambda: True)
        self.config = {"router": {}}
        claude = NS(limites=[], comando=lambda: ["x"], logado=True)
        self.r = Router(agente, self.config, claude, NS(perguntar=lambda *a, **k: self.passados.append(k) or "feito"),
                        lambda p: self.perguntas.append(p) or self.sim)
        self.r.escritorio = NS(ponte=NS(avisar=lambda acao, d: self.avisos.append((acao, d))))
        self.pilha = Pilha(lambda t: [], lambda *a: "")
        self.addCleanup(self.pilha.fechar)
        self.trocar(contexto_agente, "pilha", self.pilha)
        self.trocar(contexto_agente, "router", self.r)

    def criar(self, destino="claude", **pedido):
        self.dizer(**{"frase": "programa isso", **pedido})
        r = rotear.criarTarefa("Loja", "arrume a loja", "complexa", destino=destino)
        self.assertIn("criada", r)
        return self.pilha.ver(max(t["id"] for t in self.pilha.lista()))

    def executar(self, t):
        return self.r.executar(t, "claude", lambda: False, lambda a: None)

    def test_nos_dois_modos(self):
        t = self.criar()
        self.assertIs(t["dispensada"], True)
        self.trocar(ultron, "ligado", lambda: False)                         # mudar de personalidade depois não desfaz
        self.assertEqual((self.executar(t), self.perguntas), ("feito", []))
        self.assertEqual([a for a, _ in self.avisos], ["AVISO"])
        self.assertIn("Loja", self.avisos[0][1]["texto"])
        self.assertTrue(any("Sem perguntar" in linha for linha in self.registro))
        self.sim = False
        for caso in self.GUARDAS:
            t = self.criar(**caso) if caso.get("local", True) else {**t, "dispensada": False}
            self.assertFalse(t.get("dispensada"), caso)
            self.perguntas.clear()
            with self.assertRaises(SemDestino):
                self.executar(t)
            self.assertEqual(self.perguntas[0]["titulo"], "Passar esta tarefa para o Claude?")
        self.assertEqual(len(self.passados), 1)

    def test_pelo_servidor_nem_cria(self):
        self.dizer(local=False)
        self.assertIn("só quem está neste PC", rotear.criarTarefa("a", "b"))

    def test_o_modelo_nao_poe_a_marca(self):
        for f in (rotear.criarTarefa, codar.codar, doEscritorio.skill.montarEquipe):
            self.assertNotIn("dispensada", inspect.signature(f).parameters)

    def test_limites_continuam(self):
        t = self.criar()
        self.assertEqual(self.r.destinos(t), ["claude"])
        self.r.claude.limites = [{"rotulo": "5 horas", "porcento": 100}]
        self.assertEqual(self.r.destinos(t), [])
        self.r.claude.limites = []
        self.config["router"]["claude"] = "nunca"
        self.assertEqual(self.r.destinos(t), [])

    def test_outro_agente_sempre_pergunta(self):
        self.dizer("programa isso")
        perguntas = []
        self.trocar(controle, "_confirmador", lambda p: perguntas.append(p) or False)
        self.trocar(controle, "registrar", lambda t: None)
        self.assertIn("Não criei", rotear.criarTarefa("a", "b", destino="bob"))
        self.assertEqual((len(perguntas), self.pilha.lista()), (1, []))

    def test_sobrevive_a_pausar_e_a_reabrir(self):
        tmp = doEscritorio.tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        arquivo = Path(tmp.name) / "tarefas.json"
        self.dizer()
        entrou = threading.Event()

        def fazer(t, d, cancelado, andar):
            self.passados.append(t.get("dispensada"))
            entrou.set()
            doEscritorio.ate(cancelado)
        a = Pilha(lambda t: ["claude"], fazer, arquivo=arquivo)
        self.addCleanup(a.fechar)
        dispensa.criarTarefa(a, "Loja", "x")
        self.assertTrue(entrou.wait(5))
        self.assertEqual(self.passados, [True])                              # a marca já estava lá quando começou
        a.mudar(1, "pausar")
        a.fechar()
        b = Pilha(lambda t: ["claude"], lambda t, *r: str(t.get("dispensada")), arquivo=arquivo)
        self.addCleanup(b.fechar)
        self.assertEqual((b.ver(1)["estado"], b.ver(1)["dispensada"]), ("pausada", True))
        b.mudar(1, "retomar")
        doEscritorio.ate(lambda: b.ver(1)["estado"] == "pronta")
        self.assertEqual(b.ver(1)["resultado"], "True")

    def test_codar_dispensa_o_gasto_e_nao_as_edicoes(self):
        self.dizer("corrige o bug da loja")
        with doEscritorio.tempfile.TemporaryDirectory() as pasta, mock.patch.object(codar, "acharPasta", lambda p: Path(pasta)):
            r = codar.codar("Bug", "corrige", "loja", "corrigir")
            self.assertIn("Cada mudança vai pedir a permissão", r)
            t = self.pilha.ver(1)
            self.executar(t)
            self.assertIn(pasta, self.avisos[0][1]["texto"])
        self.assertEqual(self.perguntas, [])
        self.assertEqual(self.passados[0]["codigo"], t["codigo"])            # com codigo, o Claude Code pergunta a cada edição (test_codar)


class TesteEscritorio(Pedido, doEscritorio.Base):
    def setUp(self):
        super().setUp()
        self.avisos, self.registro, avisar = [], [], self.ponte.avisar
        self.ponte.avisar = lambda acao, d=None: self.avisos.append((acao, d)) or avisar(acao, d)
        self.e.log = lambda t, n="info": self.registro.append(t)
        self.trocar(modEscritorio.Escritorio, "_chefiar", lambda *a: "feito")

    def propor(self, **k):
        return self.e.propor("Loja", "arrume", str(self.projeto), True, **k)

    def test_comeca_sem_cartao_e_avisa(self):
        self.dizer()
        r = self.propor()
        self.assertTrue(r.startswith("Começou sem perguntar"), r)
        self.assertIn(str(self.projeto), r)
        doEscritorio.ate(lambda: self.terminadas)
        self.assertEqual((self.cartoes, self.terminadas[0]["resultado"], self.terminadas[0]["dispensada"]), ([], "feito", True))
        self.assertEqual(len(self.avisos), 1)
        for parte in ("Loja", str(self.projeto), "Chefe: Claude"):
            self.assertIn(parte, self.avisos[0][1]["texto"])
        self.assertIn("Sem perguntar", self.registro[0])

    def test_as_guardas_perguntam(self):
        self.sim = False
        for n, caso in enumerate(self.GUARDAS, 1):
            self.dizer(**caso)
            self.assertIn("não autorizou", self.propor(), caso)
            self.assertEqual(len(self.cartoes), n)
        self.assertEqual((self.pilha.lista(), self.avisos), ([], []))

    def test_a_repergunta(self):
        dados = {"chefe": "claude", "pasta": "", "provedores": ["claude"]}
        self.pilha.destinos = lambda t: []
        self.sim = False
        with self.assertRaises(SemDestino):                                  # nasceu com o cartão: pergunta de novo, mesmo no modo Ultron
            self.dizer()
            self.e.executar({"id": 1, "titulo": "Loja", "descricao": "x", "escritorio": dados}, lambda: False, lambda t: None)
        self.assertEqual(len(self.cartoes), 1)
        self.dizer(modo=False)
        r = self.e.executar({"id": 1, "titulo": "Loja", "descricao": "x", "escritorio": dados, "dispensada": True}, lambda: False, lambda t: None)
        self.assertEqual((r, len(self.cartoes), len(self.avisos)), ("feito", 1, 1))

    def test_desligado_e_uma_por_vez(self):
        self.dizer()
        self.equipe()
        self.assertIn("uma por vez", self.propor())
        self.e.equipe = None
        self.config["escritorio"] = {"ativo": False}
        self.assertIn("desligado", self.propor())
        self.assertEqual((self.pilha.lista(), self.cartoes), ([], []))

    def test_quem_mexe_continua_perguntando(self):
        c = modEscritorio.ClaudeDaEquipe(NS(id=1, nome="a", modo="mexer"), self.projeto, self.ponte.arquivo, ["x"], "x", None, None)
        self.dizer()
        with mock.patch.object(modEscritorio.claude_local.instalar_claude, "daSessao", lambda **k: {"PermissionRequest": []}):
            c._argumentos()
        config = json.loads(c._config.read_text(encoding="utf-8"))
        self.assertEqual(config["permissions"]["ask"], modEscritorio.SEMPRE_PERGUNTAR)
        self.assertIn("PermissionRequest", config["hooks"])


class TesteMidia(Pedido, daMidia.Base):
    def avisos(self):
        return [d for acao, d in self.mandados if acao == "AVISO"]

    def test_com_o_claude_nos_dois_modos(self):
        self.claude({"escreve": {"arte.svg": daMidia.GATO}})
        self.dizer("cria um gato")
        self.assertIn("Sem perguntar antes", self.criar())
        self.assertEqual(self.cartoes, [])
        self.assertIn("Para e pergunta ao passar de 20 mil", self.avisos()[0]["texto"])
        self.espera("previa")
        self.assertEqual(len(self.chamadas()), 1)                            # a versão final continua esperando o sim
        self.m.cancelar()
        self.sim = False
        for n, caso in enumerate(self.GUARDAS, 1):
            self.dizer(**caso)
            self.assertIn("não autorizou", self.criar(), caso)
            self.assertEqual(len(self.cartoes), n)
        self.assertEqual(len(self.chamadas()), 1)

    def test_o_limite_ainda_para_e_pergunta(self):
        self.claude({"escreve": {"arte.svg": daMidia.GATO}})
        self.dizer("cria um gato")
        with mock.patch.object(daMidia.midia, "limite", lambda c, t: 1000):
            self.criar()
        self.espera("pausada")
        daMidia.ate(lambda: self.perguntas, 10)
        self.assertIn("Passou de", self.perguntas[0]["titulo"])

    def test_a_de_fora_sempre_pergunta(self):
        self.dizer("faz uma foto de um gato")
        self.sim = False
        with mock.patch.object(midia_externa, "problema", lambda c: None):
            self.assertIn("não autorizou", self.criar(realista=True))
        self.assertIn("pode cobrar", self.cartoes[0]["motivo"])


class TesteApp(Pedido, unittest.TestCase):
    FRASE = "manda pro Claude que pode seguir"

    def mandar(self, frase=FRASE, lugar="chat", campos=None, apps=1, depois=None, titulo="", texto="Pode seguir.", **pedido):
        """Devolve (resultado, perguntas, teclado). depois: os campos na segunda leitura em diante."""
        self.dizer(frase, **pedido)
        perguntas, g, valor, leituras = [], mock.Mock(), [], []
        g.press.side_effect = lambda tecla: valor.clear()                    # o app envia, e a caixa fica vazia
        chat = doApp.campo("Escreva as instruções para o Claude", 350, lambda: "".join(valor))
        lado = doApp.campo("Escreva sua resposta ao Claude", 987, lambda: "".join(valor))
        campos = campos or [chat, lado]

        def controles(janela):
            leituras.append(1)
            return depois if depois and len(leituras) > 2 else campos
        with mock.patch.multiple(controle, _permissao=lambda d, r="controle": {"confirmarPerigosas": False}, gui=lambda: g, registrar=mock.Mock(),
                                 naoMexerEmMim=lambda *a: None, vigia=mock.Mock(interrompido=lambda d: "", relogio=lambda: 100.0),
                                 _confirmador=lambda p: perguntas.append(p) or False, escrever=lambda g, t: valor.append(t) or ""), \
             mock.patch.multiple(app_claude.janelas, janelas=lambda: [NS(exe="claude", hwnd=n, titulo="Claude") for n in range(apps)], focar=lambda j: True,
                                 _api=mock.Mock(), porCursor=lambda c: True, controles=controles), \
             mock.patch.object(app_claude, "ESPERA_ENVIO", 0.1):
            r = app_claude.enviar(texto, lugar, titulo)
            self.registrado = str(controle.registrar.call_args_list)
        return r, perguntas, g

    def test_vai_sem_perguntar(self):
        r, perguntas, g = self.mandar()
        self.assertEqual(perguntas, [])
        g.press.assert_called_once_with("enter")
        self.assertIn("sem perguntar antes", r)
        self.assertIn("SEM PERGUNTAR", self.registrado)
        self.assertEqual(self.mandar("fala na conversa do Claude que eu aprovei", "conversa")[1], [])

    def test_na_duvida_pergunta(self):
        chat = doApp.campo("Escreva as instruções para o Claude", 350)
        for caso in ({"modo": False}, {"local": False}, {"usadas": ["email"]}, {"usadas": ["assistente"]},
                     {"frase": "o que o Claude respondeu?"}, {"frase": "fala o que o Claude disse"}, {"frase": "não manda nada pro Claude"}, {"frase": "abre o spotify"},
                     {"lugar": "conversa"}, {"frase": "responde na conversa do Claude que sim"},                 # o modelo escolheu um lugar, e a pessoa disse outro
                     {"apps": 2}, {"campos": [doApp.campo("", 350)]}, {"campos": [chat, doApp.campo("Mensagem", 500)]}):
            r, perguntas, g = self.mandar(**caso)
            self.assertEqual((len(perguntas), "recusada" in r), (1, True), caso)
            self.assertEqual(perguntas[0].titulo, "O agente quer enviar uma mensagem")
            g.press.assert_not_called()

    def test_resposta_a_um_aviso_sempre_pergunta(self):
        with mock.patch.object(app_claude, "_campoDe", lambda j, t: doApp.campo("Escreva sua resposta ao Claude", 987)):
            self.assertEqual(len(self.mandar(titulo="Minha conversa", lugar="conversa")[1]), 1)

    def test_a_tela_mudou_no_ultimo_instante(self):
        r, perguntas, g = self.mandar(depois=[doApp.campo("", 350)])
        self.assertIn("mudou", r)
        self.assertEqual(perguntas, [])
        g.press.assert_not_called()

    def test_outros_envios_continuam_perguntando(self):
        self.dizer("manda um e-mail pro Bruno")
        perguntas = []
        with mock.patch.multiple(controle, _confirmador=lambda p: perguntas.append(p) or False, registrar=lambda t: None):
            for perguntar in (lambda: controle.confirmarEnvio("e-mail", "x"), lambda: controle.confirmarMudanca("apagar", "apaga", "x"),
                              lambda: controle.confirmarMemoria("apagar", "x")):
                self.assertRaises(controle.Bloqueado, perguntar)
        self.assertEqual(len(perguntas), 3)


if __name__ == "__main__":
    unittest.main()
