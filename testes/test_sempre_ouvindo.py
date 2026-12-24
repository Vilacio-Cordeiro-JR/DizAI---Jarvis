"""Testes do agente sempre ouvindo: comandos sem modelo, "Precisa de mim?" e o que ele vê da tela.
Não usam microfone, alto-falante, internet nem o PC de verdade: as ferramentas que mexem no PC são trocadas por falsas.
Rode na pasta _AgenteIA:  python -m pytest testes/test_sempre_ouvindo.py -v"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

AGENTE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENTE))
sys.path.insert(0, str(AGENTE / "testes"))
for var in ("API_KEY", "API_URL", "MODELO"):
    os.environ[var] = ""

import contexto_agente  # noqa: E402
import test_voz as tv  # noqa: E402
from controller import instantaneo  # noqa: E402
from controller.nucleo import SEM_MODELO, Agente  # noqa: E402
from voz import fala, identidade, olhos, sentinela  # noqa: E402
from voz.controlador import ControladorVoz  # noqa: E402

NO_PC = ("pressionarTecla", "atalho", "rolar", "clicar", "abrirApp", "bloquearTela", "tocarNoSpotify")


class Base(unittest.TestCase):
    """Um agente com voz falsa. Dormindo, a não ser que o teste o chame."""
    vozEnsinada = False

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        instantaneo.esquecer()
        self.faladas, self.feitas = [], []
        self.cerebro = tv.CerebroFalso()
        self.cerebro.funcoesDasSkills = dict(self.cerebro.funcoesDasSkills, **{n: self._falsa(n) for n in NO_PC})
        self.agente = Agente(cerebro=self.cerebro)
        self.config = {"servidor": {"nome": "Jarvis"}, "ilha": {"usuario": "ana"}, "voz": {}}
        self.q = identidade.Identidade(tmp.name, extrator=tv.extratorFalso)
        if self.vozEnsinada:
            self.q.aprender([tv.vozFalsa(t) for t in (0.1, 0.12, 0.08)])
        self.v = ControladorVoz(self.agente, self.config, criarEscuta=tv.EscutaFalsa, identidade=self.q,
                                criarFala=lambda **kw: fala.Fala(carregar=lambda: lambda t: (t, 1),
                                                                 tocar=lambda a, t, p: self.faladas.append(a), **kw))
        self.janela = {"app": "Code", "titulo": "nucleo.py - _AgenteIA", "pid": 1}
        self.v.olhar = lambda: self.janela
        self.v.noNavegador = lambda: False
        contexto_agente.voz = self.v
        self.addCleanup(setattr, contexto_agente, "voz", None)
        self.addCleanup(self.v.fechar)
        self.v.ligar()

    def _falsa(self, nome):
        def funcao(**args):
            self.feitas.append((nome, args))
            return {"pressionarTecla": "Apertei.", "abrirApp": "Abri o app.", "tocarNoSpotify": "Tocando Tempo Perdido, de Legião Urbana"}.get(nome, "Pronto.")
        return funcao

    def ouvir(self, texto, tom=None, sobreposto=False):
        """tom: a voz (0.1 = a da pessoa; 0.9 = a TV). None = curta demais para o Voice ID julgar."""
        self.v._porta(tv.vozFalsa(tom if tom is not None else 0.1, 2.0 if tom is not None else 0.3), False)
        self.v.escuta.dizer(texto, sobreposto)

    def quieto(self):
        """Espera a fila do agente esvaziar."""
        self.assertTrue(tv.ate(lambda: not self.agente.ocupado()))
        time.sleep(0.15)


class TesteComandosSemModelo(Base):
    def test_com_o_nome_roda_sem_abrir_conversa(self):
        self.ouvir("Jarvis, aumenta o volume")
        self.assertTrue(tv.ate(lambda: self.feitas))
        self.quieto()
        self.assertEqual(self.feitas, [("pressionarTecla", {"tecla": "volumeup", "vezes": 5})])
        self.assertFalse(self.v.conversando)                     # continua dormindo
        self.assertEqual(self.cerebro.recebidas, [])             # nenhum modelo
        self.assertEqual(self.faladas, [])                       # e sem falar "pronto" por cima da música
        self.assertTrue(self.agente.ultimoSemModelo)

    def test_nome_no_fim_tambem_chama(self):
        self.ouvir("abre o Spotify, Jarvis")
        self.assertTrue(tv.ate(lambda: self.feitas == [("abrirApp", {"nome": "spotify"})]))
        self.assertFalse(self.v.conversando)

    def test_sem_o_voice_id_sem_o_nome_nao_faz_nada(self):
        self.ouvir("aumenta o volume", tom=0.1)
        self.quieto()
        self.assertEqual((self.feitas, self.cerebro.recebidas, self.faladas), ([], [], []))

    def test_o_nome_e_um_pedido_de_verdade_acorda_o_modelo(self):
        self.ouvir("Jarvis, escreve um email pro João")
        self.assertTrue(tv.ate(lambda: self.cerebro.recebidas == ["(voz) escreve um email pro João"]))
        self.assertTrue(self.v.conversando)
        self.assertEqual(self.feitas, [])


    def test_logo_depois_do_comando_so_o_seguimento_vale_sem_o_nome(self):
        self.ouvir("Jarvis, aumenta o volume")
        self.assertTrue(tv.ate(lambda: len(self.feitas) == 1))
        self.quieto()
        self.ouvir("abre o word", tom=0.9)                       # outra frase inteira, de qualquer voz: não
        self.ouvir("mais alto", tom=None)                        # o seguimento do volume: sim
        self.assertTrue(tv.ate(lambda: len(self.feitas) == 2))
        self.quieto()
        self.assertEqual(self.feitas[1], ("pressionarTecla", {"tecla": "volumeup", "vezes": 5}))


class TesteCronometro(Base):
    def test_ligado_obedece_sem_o_nome(self):
        self.cerebro.funcoesDasSkills["cronometro"] = lambda acao: self.feitas.append(acao) or "Cronômetro rodando."
        self.addCleanup(setattr, contexto_agente, "relogio", None)
        self.ouvir("dispara")
        self.quieto()
        self.assertEqual(self.feitas, [])                        # desligado: não é com ele
        self.ouvir("Jarvis, liga o cronômetro")
        self.quieto()
        contexto_agente.relogio = SimpleNamespace(crono={"estado": "rodando"})
        for frase in ("dispara", "registra", "para", "Jarvis, para"):
            self.ouvir(frase)
            self.quieto()
        self.assertEqual(self.feitas, ["ligar", "iniciar", "registrar", "parar", "parar"])
        self.assertEqual((self.cerebro.recebidas, self.v.conversando), ([], False))
        self.ouvir("Jarvis")                                     # e com a conversa aberta também
        self.ouvir("registra")
        self.quieto()
        self.ouvir("para")
        self.quieto()
        self.assertEqual((self.feitas[5:], self.cerebro.recebidas), (["registrar", "parar"], []))
        self.ouvir("para", sobreposto=True)                      # por cima da fala dele, ainda é o cronômetro
        self.quieto()
        self.v.encerrarConversa()
        self.ouvir("registra", sobreposto=True)
        self.quieto()
        self.assertEqual(self.feitas[7:], ["parar", "registrar"])


class TesteComVozEnsinada(Base):
    vozEnsinada = True

    def test_comando_sem_o_nome(self):
        self.ouvir("toca Legião Urbana", tom=0.1)
        self.assertTrue(tv.ate(lambda: self.feitas == [("tocarNoSpotify", {"busca": "legiao urbana"})]))
        self.quieto()
        self.assertEqual((self.cerebro.recebidas, self.faladas, self.v.conversando), ([], [], False))

    def test_volume_num_nivel(self):
        self.ouvir("volume em trinta", tom=0.1)
        self.assertTrue(tv.ate(lambda: len(self.feitas) == 2))
        self.assertEqual(self.feitas, [("pressionarTecla", {"tecla": "volumedown", "vezes": 50}),
                                       ("pressionarTecla", {"tecla": "volumeup", "vezes": 15})])

    def test_outra_voz_curta_ou_chamada_na_tela_nao(self):
        self.ouvir("aumenta o volume", tom=0.9)                  # a TV: o Voice ID barra antes
        self.ouvir("pausa a música", tom=None)                   # curta demais para saber de quem é
        self.janela = {"app": "Discord", "titulo": "#geral", "pid": 2}
        self.ouvir("aumenta o volume", tom=0.1)                  # numa chamada, fala com os outros
        self.quieto()
        self.assertEqual(self.feitas, [])

    def test_mais_alto_logo_depois_vale_sem_o_nome(self):
        self.ouvir("aumenta o volume", tom=0.1)
        self.assertTrue(tv.ate(lambda: len(self.feitas) == 1))
        self.quieto()
        self.ouvir("mais alto", tom=None)                        # curta, mas logo depois do comando
        self.assertTrue(tv.ate(lambda: len(self.feitas) == 2))
        self.v._ultimoComando -= 60
        self.ouvir("mais alto", tom=None)                        # um minuto depois já não é sobre o volume
        self.quieto()
        self.assertEqual(len(self.feitas), 2)

    def test_hora_e_dita_em_voz_alta(self):
        self.ouvir("que horas são", tom=0.1)
        self.assertTrue(tv.ate(lambda: any(f.startswith("São") for f in self.faladas)))
        self.assertEqual(self.cerebro.recebidas, [])

    def test_app_que_nao_existe_e_dito_sem_ir_ao_modelo(self):
        self.cerebro.funcoesDasSkills["abrirApp"] = lambda nome: "Não há app chamado xyz."
        self.ouvir("abre o xyz", tom=0.1)
        self.assertTrue(tv.ate(lambda: self.faladas))
        self.quieto()
        self.assertEqual(self.cerebro.recebidas, [])
        self.assertIn("Não há app", " ".join(self.faladas))


class TesteEraComigo(Base):
    vozEnsinada = True

    def perguntou(self):
        return tv.ate(lambda: "".join(self.faladas) == sentinela.PERGUNTA)

    def test_nome_no_meio_pergunta_e_o_sim_acorda(self):
        self.ouvir("acho que o Jarvis travou de novo", tom=0.1)
        self.assertTrue(self.perguntou())
        self.assertEqual((self.cerebro.recebidas, self.v.conversando), ([], False))
        self.assertTrue(self.v.resumo()["perguntando"])
        self.ouvir("sim", tom=None)
        self.assertTrue(tv.ate(lambda: self.cerebro.recebidas == ["(voz) acho que o Jarvis travou de novo"]))
        self.assertTrue(self.v.conversando)

    def test_sim_com_o_pedido_junto(self):
        self.ouvir("Jarbas me ajuda aqui", tom=0.1)               # a transcrição errou o nome (e não dá para ter certeza)
        self.assertTrue(self.perguntou())
        self.ouvir("sim, pesquisa o preço da RTX 5060", tom=0.1)
        self.assertTrue(tv.ate(lambda: self.cerebro.recebidas == ["(voz) pesquisa o preço da RTX 5060"]))

    def test_nao_volta_a_dormir_e_espera_antes_de_perguntar_de_novo(self):
        self.ouvir("o Jarvis é muito lento", tom=0.1)
        self.assertTrue(self.perguntou())
        self.ouvir("não, tava falando com a Ana", tom=0.1)
        self.quieto()
        self.assertEqual((self.cerebro.recebidas, self.v.conversando, self.v.resumo()["perguntando"]), ([], False, False))
        self.faladas.clear()
        self.ouvir("o Jarvis é muito lento mesmo", tom=0.1)       # logo depois: não pergunta de novo
        self.quieto()
        self.assertEqual(self.faladas, [])
        self.assertGreaterEqual(self.v.sentinela.proxima - time.monotonic(), sentinela.INTERVALO[0] - 5)

    def test_sem_resposta_conta_como_nao(self):
        self.ouvir("o Jarvis é muito lento", tom=0.1)
        self.assertTrue(self.perguntou())
        self.v.sentinela.pendente["ate"] = time.monotonic() - 1
        self.ouvir("sim", tom=None)                                # tarde demais
        self.quieto()
        self.assertEqual(self.cerebro.recebidas, [])

    def test_conversa_comum_nao_pergunta(self):
        for frase in ("conversa particular da sala", "a gente vai sair hoje", "me passa o sal"):
            self.ouvir(frase, tom=0.1)
        self.quieto()
        self.assertEqual((self.faladas, self.cerebro.recebidas), ([], []))
        self.assertFalse(any("particular" in str(e) or "sal" in str(e[2:]) for e in list(self.agente.eventos.queue)))

    def test_pedido_logo_depois_de_conversar_pergunta(self):
        self.ouvir("Jarvis")
        self.assertTrue(tv.ate(lambda: self.v.conversando and self.faladas == ["Oi!", "Pode falar."] and not self.v.fala.ocupada()))
        self.v.encerrarConversa()
        self.faladas.clear()
        self.ouvir("me lembra de ligar pro médico", tom=0.1)
        self.assertTrue(self.perguntou())


class TesteEraComigoSemVoiceId(Base):
    def test_so_o_nome_faz_perguntar(self):
        self.ouvir("Jarvis")
        self.assertTrue(tv.ate(lambda: self.v.conversando and self.faladas == ["Oi!", "Pode falar."] and not self.v.fala.ocupada()))
        self.v.encerrarConversa()
        self.faladas.clear()
        self.ouvir("me lembra de ligar pro médico", tom=0.1)     # pode ser a TV: sem o nome, não pergunta
        self.quieto()
        self.assertEqual(self.faladas, [])
        self.ouvir("o Jarvis travou", tom=0.1)
        self.assertTrue(tv.ate(lambda: "".join(self.faladas) == sentinela.PERGUNTA))

    def test_desligado_na_config(self):
        self.config["voz"]["perguntarSeEraComigo"] = False
        self.ouvir("o Jarvis travou", tom=0.1)
        self.quieto()
        self.assertEqual(self.faladas, [])


class TesteSentinela(unittest.TestCase):
    def test_pontos(self):
        for frase, esperado in (("o Jarvis travou", 2), ("Jarbas me ajuda aqui", 2), ("Jardim tá bonito", 1), ("abre o navegador", 1),
                                ("me passa o sal", 0), ("conversa particular da sala", 0), ("que horas são", 1)):
            self.assertEqual(sentinela.pontos(frase, "Jarvis")[0], esperado, frase)
        self.assertEqual(sentinela.pontos("abre o navegador", "Jarvis", desdeConversa=10)[0], 2)
        self.assertFalse(sentinela.pontos("abre o navegador", "Jarvis", desdeConversa=10)[2])

    def test_nome_no_fim(self):
        self.assertEqual(sentinela.chamouNoFim("abre o Spotify, Jarvis!", "Jarvis"), "abre o Spotify")
        self.assertEqual(sentinela.chamouNoFim("aumenta o volume jarves", "Jarvis"), "aumenta o volume")
        self.assertIsNone(sentinela.chamouNoFim("Jarvis", "Jarvis"))
        self.assertIsNone(sentinela.chamouNoFim("o Jarvis travou", "Jarvis"))

    def test_resposta(self):
        for texto, esperado in (("sim", (True, "")), ("Sim, preciso.", (True, "")), ("uhum", (True, "")), ("não", (False, "")),
                                ("sim, abre o navegador", (True, "abre o navegador")), ("isso é ridículo", (False, "")),
                                ("tava falando com a Ana", (False, ""))):
            self.assertEqual(sentinela.respostaSim(texto), esperado, texto)

    def test_espera_dobra_a_cada_nao(self):
        s = sentinela.Sentinela()
        s.perguntou("x", 0)
        s.recusou(10)
        self.assertEqual(s.proxima, 130)
        s.perguntou("x", 200)
        self.assertTrue(s.esperando(201))
        self.assertFalse(s.esperando(300))                        # venceu: conta como "não"
        self.assertEqual(s.proxima, 540)
        s.chamado()
        self.assertTrue(s.podePerguntar(541))


class TesteOlhos(unittest.TestCase):
    def test_contexto(self):
        j = {"app": "chrome", "titulo": "Gmail - senha: hunter2xyz99 - Caixa de entrada", "pid": 10}
        self.assertEqual(olhos.contexto(True, j), "\n# Na tela\nO app na frente agora é: chrome.")
        local = olhos.contexto(False, j)
        self.assertIn("chrome", local)
        self.assertIn("Gmail", local)
        self.assertNotIn("hunter2xyz99", local)                   # o filtro de senhas vale aqui também
        self.assertEqual(olhos.contexto(False, j, proprios={10}), "")
        self.assertEqual(olhos.contexto(False, {"app": "", "titulo": "", "pid": 0}), "")

    def test_chamada(self):
        for janela, esperado in (({"app": "Discord", "titulo": ""}, True), ({"app": "chrome", "titulo": "Meet - abc-defg-hij"}, True),
                                 ({"app": "Teams", "titulo": ""}, True), ({"app": "chrome", "titulo": "YouTube"}, False),
                                 ({"app": "Code", "titulo": "reunião.md"}, True), ({}, False)):
            self.assertEqual(olhos.emChamada(janela), esperado, janela)

    def test_fora_do_windows_nao_ve_nada(self):
        if sys.platform != "win32":
            self.assertEqual(olhos.janelaDaFrente()["app"], "")


class TesteTelaNaMensagem(unittest.TestCase):
    def test_vai_junto_e_falha_sem_atrapalhar(self):
        cerebro = tv.CerebroFalso()
        vistos = []
        original = cerebro.conversar

        def conversar(chatId, autor, pergunta, **kw):
            vistos.append((kw["lembrancas"](False), kw["lembrancas"](True)))
            return original(chatId, autor, pergunta, **kw)
        cerebro.conversar = conversar
        agente = Agente(cerebro=cerebro)
        agente.tela = lambda nuvem: olhos.contexto(nuvem, {"app": "chrome", "titulo": "Banco - extrato", "pid": 5})
        agente.conversarLocal("oi")
        self.assertTrue(tv.ate(lambda: vistos))
        local, nuvem = vistos[0]
        self.assertIn("Banco - extrato", local)
        self.assertNotIn("Banco", nuvem)
        agente.tela = lambda nuvem: 1 / 0
        agente.conversarLocal("de novo")
        self.assertTrue(tv.ate(lambda: len(vistos) == 2))


class TesteInstantaneoSemModelo(unittest.TestCase):
    def setUp(self):
        instantaneo.esquecer()

    def test_numeros(self):
        for texto, n in (("30", 30), ("trinta", 30), ("trinta e cinco", 35), ("cem", 100), ("maximo", 100), ("zero", 0), ("metade", 50),
                         ("quinze", 15), ("200", None), ("trinta e quinze", None), ("um pouco", None), ("vinte cinco", 25)):
            self.assertEqual(instantaneo._numero(texto), n, texto)

    def test_sem_modelo_diz_o_motivo(self):
        f = {"abrirApp": lambda nome: "Não há app chamado xyz."}
        self.assertIsNone(instantaneo.executar("abre o xyz", f))
        self.assertEqual(instantaneo.executar("abre o xyz", f, semModelo=True), "Não há app chamado xyz.")
        self.assertIn("Me chame pelo nome", instantaneo.executar("toca Legião Urbana", {}, semModelo=True))
        self.assertIsNone(instantaneo.executar("escreve um poema", f, semModelo=True))

    def test_estrito_ignora_de_novo(self):
        f = {"pressionarTecla": lambda tecla, vezes=1: "Apertei."}
        instantaneo.executar("aumenta o volume", f)
        self.assertIsNotNone(instantaneo.interpretar("mais alto"))
        self.assertIsNone(instantaneo.executar("mais alto", f, estrito=True))

    def test_volume_zero_so_desce(self):
        feitas = []
        f = {"pressionarTecla": lambda tecla, vezes=1: feitas.append((tecla, vezes)) or "Apertei."}
        self.assertEqual(instantaneo.executar("volume no mínimo", f), "Volume em 0%.")
        self.assertEqual(feitas, [("volumedown", 50)])

    def test_tocar_sem_modelo_e_calado(self):
        f = {"tocarNoSpotify": lambda busca, tipo="": "Tocando Tempo Perdido, de Legião Urbana"}
        self.assertEqual(instantaneo.executar("toca Legião Urbana", f), "Pronto.")
        f = {"tocarNoSpotify": lambda busca, tipo="": "Não achei nada com o nome 'xyz' no Spotify. Nada foi tocado."}
        self.assertIn("Não achei", instantaneo.executar("toca xyz", f))


if __name__ == "__main__":
    unittest.main()
