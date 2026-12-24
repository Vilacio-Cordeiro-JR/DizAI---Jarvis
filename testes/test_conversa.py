"""Testes da conversa por turnos: quanto esperar, "uhum", continuar, corrigir, retomar e falar enquanto o modelo escreve.
Não usam microfone, alto-falante, internet nem modelo: o som, o detector de fala e o modelo são falsos, e o tempo da escuta é o do som.
Rode na pasta do projeto:  python testes/test_conversa.py -v"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(AGENTE), str(AGENTE / "testes")]
for var in ("API_KEY", "API_URL", "MODELO"):
    os.environ[var] = ""

import numpy as np  # noqa: E402

import contexto_agente  # noqa: E402
from controller import instantaneo  # noqa: E402
from controller.nucleo import CHAT_LOCAL, Agente  # noqa: E402
from model.ia import aovivo  # noqa: E402
from model import configuracao  # noqa: E402
from model.ia.cerebro import NAO_FEZ, Cerebro  # noqa: E402
from model.lembrancas.memoria_curta import MemoriaCurta  # noqa: E402
from voz import escuta, fala, turnos  # noqa: E402
from voz.controlador import ControladorVoz  # noqa: E402

BLOCO = escuta.BLOCO / escuta.TAXA         # segundos de som por passo


def ate(condicao, espera=6):
    fim = time.monotonic() + espera
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.005)
    return bool(condicao())


# ---------- o som falso ----------
class DetectorFalso:
    """Como o Silero: só diz que a fala parou depois de PAUSA segundos quietos, e só nota que voltou depois de VOLTA segundos."""
    PAUSA, VOLTA = escuta.PRIMEIRA_PAUSA, 0.2

    def __init__(self):
        self.falando, self.quieto, self.som, self.atual, self.prontos, self.blocos = False, 0.0, 0.0, [], [], 0

    def accept_waveform(self, b):
        self.blocos += 1
        alto = abs(b).max() > 0.01
        self.som, self.quieto = (self.som + BLOCO, 0.0) if alto else (0.0, self.quieto + BLOCO)
        if alto:
            self.atual.append(b)
        if not self.falando and self.som >= self.VOLTA - 1e-9:
            self.falando = True
        elif self.falando and self.quieto >= self.PAUSA - 1e-9:
            self.falando = False
            self.prontos.append(NS(samples=np.concatenate(self.atual)))
            self.atual = []

    def is_speech_detected(self):
        return self.falando

    def empty(self):
        return not self.prontos

    @property
    def front(self):
        return self.prontos[0]

    def pop(self):
        self.prontos.pop(0)


PEDACOS = {}               # altura do som -> o que foi dito nele


def dizer(texto, segundos=1.0):
    """O som de um pedaço de frase: cada um tem a sua altura, e o transcritor falso a reconhece."""
    altura = 0.1 + 0.01 * (len(PEDACOS) + 1)
    PEDACOS[round(altura, 3)] = texto
    return np.full(int(segundos * escuta.TAXA), altura, dtype="float32")


def quieto(segundos):
    return np.zeros(int(segundos * escuta.TAXA), dtype="float32")


def transcrever(som):
    vistos = []
    for v in som[::64]:
        texto = PEDACOS.get(round(float(v), 3))
        if texto and texto not in vistos:
            vistos.append(texto)
    return " ".join(vistos)


class ComEscuta:
    def montarEscuta(self, aoOuvir, esperaPor):
        self.detector, self.transcritas = DetectorFalso(), []

        def ouvir(texto, sobreposto):
            self.quando.append(self.detector.blocos * BLOCO)
            aoOuvir(texto, sobreposto)
        self.quando = []
        e = escuta.Escuta(ouvir, carregar=lambda: (self.detector, lambda s: self.transcritas.append(1) or transcrever(s)))
        e.esperaPor = esperaPor
        e.iniciar(comMicrofone=False)
        self.addCleanup(e.parar)
        return e


class TesteEsperaDaEscuta(ComEscuta, unittest.TestCase):
    """O tempo aqui é o do som, e não o do relógio: a medida é exata, e não depende da velocidade do PC."""

    def ouvir(self, *som, ligado=True, voz=None):
        PEDACOS.clear()
        ouvidas = []
        e = self.montarEscuta(lambda t, s: ouvidas.append(t), (lambda t: turnos.esperaPara(t, voz)) if ligado else None)
        if not ligado:                                     # como era: o detector esperava 0,4 s
            self.detector.PAUSA = escuta.SILENCIO
        som = np.concatenate([s() if callable(s) else s for s in som])
        e.entregar(som)
        self.assertTrue(ate(lambda: self.detector.blocos >= len(som) // escuta.BLOCO))
        time.sleep(0.02)
        return ouvidas

    def espera(self, frase, **k):
        self.assertEqual(self.ouvir(lambda: dizer(frase, 1.0), quieto(4), **k), [frase])
        return self.quando[0] - 1.0

    def test_frase_completa_cai_de_1_1_para_0_5(self):
        antes, agora = self.espera("Que horas são?", ligado=False), self.espera("Que horas são?")
        print(f"\n  espera depois de uma frase completa: antes {antes:.2f} s, agora {agora:.2f} s")
        self.assertAlmostEqual(antes, 1.1, delta=0.07)
        self.assertAlmostEqual(agora, 0.5, delta=0.07)
        self.assertEqual(len(self.transcritas), 1)          # a da pausa é a que vale: não transcreve duas vezes

    def test_mexer_no_pc_espera_1_1_e_no_meio_2(self):
        self.assertAlmostEqual(self.espera("Abre o Chrome."), 1.1, delta=0.07)
        self.assertAlmostEqual(self.espera("Sim."), 1.1, delta=0.07)            # pode autorizar um envio
        self.assertAlmostEqual(self.espera("Me lembra de ligar para"), 2.2, delta=0.07)

    def test_os_tempos_vem_da_configuracao(self):
        self.assertAlmostEqual(self.espera("Que horas são?", voz={"esperaFrase": 0.8}), 0.8, delta=0.07)
        self.assertAlmostEqual(self.espera("Que horas são?", voz={"esperaFrase": "torto"}), 0.5, delta=0.07)

    def test_pausa_de_2_s_no_meio_e_uma_fala_so(self):
        ouvidas = self.ouvir(lambda: dizer("Me lembra de ligar para"), quieto(2), lambda: dizer("a Ana amanhã às nove."), quieto(3))
        self.assertEqual(ouvidas, ["Me lembra de ligar para a Ana amanhã às nove."])

    def test_voltou_a_falar_descarta_a_tentativa(self):
        ouvidas = self.ouvir(lambda: dizer("Que horas são"), quieto(0.35), lambda: dizer("em Tóquio?"), quieto(2))
        self.assertEqual(ouvidas, ["Que horas são em Tóquio?"])
        self.assertEqual(len(self.transcritas), 2)

    def test_regra_com_erro_nao_deixa_surdo(self):
        PEDACOS.clear()
        ouvidas = []
        e = self.montarEscuta(lambda t, s: ouvidas.append(t), lambda t: 1 / 0)
        e.entregar(np.concatenate([dizer("Oi, tudo bem?"), quieto(2)]))
        self.assertTrue(ate(lambda: ouvidas == ["Oi, tudo bem?"]))

    def test_voice_id_barra_antes_de_transcrever(self):
        PEDACOS.clear()
        ouvidas = []
        e = self.montarEscuta(lambda t, s: ouvidas.append(t), turnos.esperaPara)
        e.porta = lambda som, parcial: False
        e.entregar(np.concatenate([dizer("Que horas são?"), quieto(3)]))
        self.assertTrue(ate(lambda: self.detector.blocos * BLOCO > 3.9))
        time.sleep(0.05)
        self.assertEqual((ouvidas, self.transcritas), ([], []))


class TesteRegras(unittest.TestCase):
    def test_em_aberto(self):
        for f in ("Abre o...", "Abre o.", "me lembra de ligar para", "Hum...", "amanhã às", "quero que você", "Abre o Chrome e", "fala com a"):
            self.assertTrue(turnos.emAberto(f) or f == "quero que você", f)
        for f in ("Que horas são?", "Não dá.", "O que é?", "Abre o Chrome.", "Para.", "espera", "Você vai quando?", "Como você está?", "Ele não está."):
            self.assertFalse(turnos.emAberto(f), f)

    def test_correcao(self):
        for f, novo in (("Não, eu quis dizer domingo.", "domingo"), ("Eu quis dizer o Edge", "o Edge"), ("Não, eu falei Titãs.", "Titãs"),
                        ("Na verdade é às dez.", "às dez"), ("Não, terça.", "terça"), ("Não, eu quis dizer", "")):
            self.assertEqual(turnos.correcao(f, False), novo, f)
        for f in ("Não, obrigado.", "Não falei com ela.", "Não, deixa.", "Não.", "Eu falei com a Ana.", "Não, para.", "Não precisa."):
            self.assertIsNone(turnos.correcao(f, False), f)
        self.assertIsNone(turnos.correcao("Não, domingo.", True))                  # resposta a "É no sábado?"
        self.assertEqual(turnos.correcao("Não, eu quis dizer domingo.", True), "domingo")

    def test_o_pedido_corrigido(self):
        for antes, f, novo, esperado in (
                ("Me lembra de ligar para a Ana no sábado.", "Não, eu quis dizer domingo.", "domingo", ("Me lembra de ligar para a Ana no domingo.", True)),
                ("Marca dentista no sábado às nove", "Não, terça-feira", "terça-feira", ("Marca dentista na terça-feira às nove", True)),
                ("Abre o Chrome", "Não, eu quis dizer o Edge", "o Edge", ("Abre o Edge", True)),
                ("Manda oi pra Ana", "Não, eu quis dizer pra Bia", "pra Bia", ("Manda oi pra Ana. Não, eu quis dizer pra Bia", False)),
                ("Troca de sábado para domingo", "Não, eu quis dizer segunda", "segunda", ("Troca de sábado para domingo. Não, eu quis dizer segunda", False))):
            self.assertEqual(turnos.corrigir(antes, f, novo), esperado)

    def test_continuacao(self):
        c = lambda f, antes="Abre o Chrome.", **k: turnos.classificar(f, antes, **{"desde": 1, **k})[:2]  # noqa: E731
        self.assertEqual(c("E o Spotify."), (turnos.SEGUIDA, "Abre o Spotify"))
        self.assertEqual(c("E aumenta o volume."), (turnos.SEGUIDA, "aumenta o volume"))
        self.assertEqual(c("E escreve uma carta."), (turnos.CONTINUA, "Abre o Chrome e escreve uma carta."))
        self.assertEqual(c("A Ana.", "Liga para", incompleta=True), (turnos.CONTINUA, "Liga para a Ana."))
        self.assertEqual(c("E o Spotify.", desde=4)[0], turnos.NORMAL)
        self.assertEqual(c("E aí, tudo bem?")[0], turnos.NORMAL)
        self.assertEqual(c("E o trânsito?", "Como está o tempo?", respondeu=True, sobrepos=True)[0], turnos.NORMAL)
        self.assertEqual(c("E o trânsito?", "Como está o tempo?"), (turnos.CONTINUA, "Como está o tempo e o trânsito?"))
        self.assertEqual(c("com certeza", perguntou=True)[0], turnos.NORMAL)
        for chave, frase in (("juntarContinuacao", "E escreve uma carta."), ("entenderCorrecao", "Não, eu quis dizer o Edge.")):
            self.assertEqual(c(frase, voz={chave: False})[0], turnos.NORMAL, chave)

    def test_configuracao_igual_aos_padroes(self):
        voz = configuracao.PADRAO["voz"]
        self.assertEqual({k: voz[k] for k in turnos.PADRAO}, turnos.PADRAO)


# ---------- a conversa inteira, com o modelo falso ----------
def chama(ferramenta, **dados):
    return NS(content=None, tool_calls=[NS(id=f"c{time.monotonic_ns()}", function=NS(name=ferramenta, arguments=json.dumps(dados)))])


class ModeloAoVivo:
    """Escreve a resposta palavra por palavra, se pedirem stream. O roteiro tem textos, chamadas (chama) e funções(pedido) -> um dos dois."""

    def __init__(self, passo=0.0):
        self.roteiro, self.pedidos, self.passo = [], [], passo
        self.fechados = 0                 # streams que alguém fechou antes do fim
        self.escritas = 0                 # palavras que chegou a escrever
        self.terminou = None
        self.cair = None                  # função(palavra n) -> True: a conexão cai aqui
        self.chat = NS(completions=self)

    def create(self, stream=False, **k):
        self.pedidos.append((stream, json.loads(json.dumps(k["messages"]))))
        r = self.roteiro.pop(0) if self.roteiro else "Certo."
        r = r(self.pedidos[-1][1]) if callable(r) else r
        if isinstance(r, Exception):
            raise r
        mensagem = NS(content=r, tool_calls=None) if isinstance(r, str) else r
        return self._escrever(mensagem) if stream else NS(choices=[NS(message=mensagem)])

    def _escrever(self, m):
        def pedaco(conteudo=None, chamadas=None, fim=None):
            return NS(choices=[NS(delta=NS(content=conteudo, tool_calls=chamadas), finish_reason=fim)])
        fim = False
        try:
            for n, palavra in enumerate((m.content or "").split(" ")):
                if self.cair and self.cair(n):
                    raise ConnectionError("caiu no meio")
                time.sleep(self.passo)
                self.escritas += 1
                yield pedaco((" " if n else "") + palavra)
            for n, c in enumerate(m.tool_calls or ()):
                yield pedaco(chamadas=[NS(index=n, id=c.id, function=NS(name=c.function.name, arguments=c.function.arguments[:4]))])
                yield pedaco(chamadas=[NS(index=n, id=None, function=NS(name=None, arguments=c.function.arguments[4:]))])
            self.terminou = time.monotonic()
            fim = True
            yield pedaco(fim="stop")
        finally:
            self.fechados += not fim

    def ultima(self, n=-1):
        return self.pedidos[n][1][-1]["content"]


class EscutaFalsa:
    def __init__(self, aoOuvir, aoVoz=lambda s: None, **kw):
        self.aoOuvir, self.aoVoz = aoOuvir, aoVoz

    def iniciar(self):
        pass

    parar = cortar = iniciar


class Base(unittest.TestCase):
    PASSO = 0.0

    def setUp(self):
        instantaneo.esquecer()
        self.faladas, self.hora, self.feitas = [], [], []
        self.tocar = lambda frase, parar: None
        self.modelo = ModeloAoVivo(self.PASSO)
        self.cerebro = Cerebro(cliente=self.modelo)
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        chats = (CHAT_LOCAL, f"{CHAT_LOCAL} (nuvem)")
        self.cerebro.curta = MemoriaCurta(Path(pasta.name) / "curta.json", self.cerebro, chats, None, lambda t: "", aprender=lambda: False)
        for nome in ("abrirApp", "criarLembrete", "tocarNoSpotify", "enviarMensagem"):
            self.cerebro.funcoesDasSkills[nome] = lambda _n=nome, **d: self.feitas.append((_n, d)) or f"Pronto: {_n} {' '.join(map(str, d.values()))}."
        self.agente = Agente(cerebro=self.cerebro)
        self.mostradas = []
        self.agente.ouvintes.append(lambda ev: ev[0] == "fala" and ev[1] == "agente" and self.mostradas.append(ev[4]))
        self.config = {"servidor": {"nome": "Jarvis"}, "ilha": {"usuario": "ana"}, "voz": {}}
        self.v = ControladorVoz(self.agente, self.config, criarEscuta=EscutaFalsa, criarFala=lambda **kw: fala.Fala(
            carregar=lambda: lambda t: (t, 1), tocar=self._tocar, **kw))
        self.v.noNavegador = lambda: False
        contexto_agente.voz = self.v
        self.addCleanup(setattr, contexto_agente, "voz", None)
        self.addCleanup(self.v.fechar)
        self.v.ligar()
        self.v.iniciarConversa(None)

    def _tocar(self, frase, taxa, parar):
        if parar():                          # como a caixa de som de verdade: calada antes de começar, não sai nada
            return
        self.faladas.append(frase)
        self.hora.append(time.monotonic())
        self.tocar(frase, parar)

    def segurar(self, *frases):
        """Estas frases tocam até alguém calar o agente (ou soltar)."""
        solta = threading.Event()
        self.tocar = lambda frase, parar: ate(lambda: parar() or solta.is_set()) if frase in frases else None
        return solta

    def ouvir(self, texto, sobreposto=None):
        """Uma frase inteira, como a escuta entrega: avisa que começaram a falar, olha o que já foi dito e manda o texto."""
        sobre = self.v.fala.falando() if sobreposto is None else sobreposto
        self.v._vozMudou(True)
        if sobre:
            self.v._parcial(texto)
        cortou = time.monotonic() - self.v._cortado < 0.5
        self.v._vozMudou(False)
        self.v.escuta.aoOuvir(texto, sobre and not cortou)

    def quieto(self):
        # "acabou" além de ocupado(): entre sair da fila e começar a pensar, o núcleo diz por um instante que está livre
        def tudo():
            p = self.v._pedido
            return (not p or p["turno"]["acabou"]) and not self.agente.ocupado() and not self.v.ocupada()
        self.assertTrue(ate(tudo), (self.faladas, self.agente.ocupado()))


class TesteAoVivo(Base):
    PASSO = 0.02
    TEXTO = "Hoje faz sol em Santos. A máxima é de trinta graus. " + "Amanhã chove um pouco de manhã, e depois abre. " * 5

    def test_a_primeira_frase_sai_antes_de_o_modelo_terminar(self):
        self.modelo.roteiro = [self.TEXTO]
        inicio = time.monotonic()
        self.ouvir("como está o tempo lá fora?")
        self.quieto()
        primeira, fim = self.hora[0] - inicio, self.modelo.terminou - inicio
        print(f"\n  modelo falso: primeira frase falada em {primeira:.2f} s; o modelo terminou em {fim:.2f} s (antes, a voz só começava aí)")
        self.assertLess(primeira, fim / 2)
        self.assertEqual(self.faladas, fala.frases(fala.limpar(self.TEXTO)))         # tudo uma vez só, na ordem
        self.assertEqual(self.mostradas, [self.TEXTO])                                # a ilha mostra a resposta inteira

    def test_desligado_na_configuracao(self):
        self.config["voz"]["falarPorFrase"] = False
        self.modelo.roteiro = [self.TEXTO]
        self.ouvir("como está o tempo?")
        self.quieto()
        self.assertEqual([p[0] for p in self.modelo.pedidos], [False])
        self.assertEqual(self.faladas, fala.frases(fala.limpar(self.TEXTO)))

    def test_escrito_nao_usa_stream(self):
        self.agente.conversarLocal("como está o tempo?", "ana")
        self.quieto()
        self.assertEqual([p[0] for p in self.modelo.pedidos], [False])

    def test_silencio_ferramenta_escrita_e_promessa_nao_saem(self):
        self.modelo.roteiro = ["[SILENCIO] A fala era da TV. Não era comigo."[:10]]
        self.ouvir("na novela de ontem")
        self.quieto()
        self.assertEqual((self.faladas, self.mostradas), ([], []))
        self.modelo.roteiro = ["Vou abrir o bloco agora. Um instante por favor.", ]
        self.ouvir("você consegue abrir coisas?")
        self.quieto()
        self.assertGreaterEqual(self.hora[0], self.modelo.terminou)                  # esperou até ter certeza de que não vinha ferramenta
        t = aovivo.Trechos(lambda f: self.fail(f))
        for texto in ('encerrarConversa("Até mais! Boa noite.") ', '{"name": "x"}. Oi. Oi', "<think>Hum. Vou pensar. ", "[SILENCIO]. Oi", "SILENCIO. Oi"):
            t.__init__(lambda f: self.fail(f))
            t.escreveu(texto)

    def test_diz_que_fez_sem_fazer_nao_sai_em_voz_alta(self):
        self.modelo.roteiro = ["Claro. Pronto, abri a calculadora. Quer mais alguma coisa hoje?", "Claro. Já abri a calculadora para você agora."]
        self.ouvir("eu preciso da calculadora aberta")
        self.quieto()
        self.assertNotIn("abri", " ".join(self.faladas).replace("abrir", ""))
        self.assertEqual(self.mostradas, [NAO_FEZ])
        self.assertEqual(self.faladas[0], "Claro.")
        self.assertEqual(" ".join(self.faladas[1:]), " ".join(fala.frases(NAO_FEZ)))

    def test_com_ferramenta_fala_so_a_resposta(self):
        self.modelo.roteiro = [chama("abrirApp", nome="calc"), "Abri a calculadora. Ela está na frente. Pode usar."]
        self.ouvir("preciso da calculadora aberta")
        self.quieto()
        self.assertEqual(self.feitas, [("abrirApp", {"nome": "calc"})])               # os pedaços da chamada se juntaram
        self.assertEqual(self.faladas, ["Abri a calculadora.", "Ela está na frente.", "Pode usar."])

    def test_resposta_quebrada_para_de_sair(self):
        self.modelo.roteiro = ["Hoje faz sol. ...\n...\n...\n... fim", "Hoje faz sol e calor."]
        self.ouvir("como está o tempo?")
        self.quieto()
        self.assertEqual(self.faladas[0], "Hoje faz sol.")
        self.assertEqual(self.mostradas, ["Hoje faz sol e calor."])
        self.assertNotIn("...", self.faladas)

    def test_servico_sem_stream(self):
        class SemStream(Exception):
            status_code = 400
        recusas = []
        original = self.modelo.create

        def create(stream=False, **k):
            if stream:
                recusas.append(1)
                raise SemStream("stream is not supported")
            return original(**k)
        self.modelo.create = create
        self.modelo.roteiro = [self.TEXTO, "Oi. Tudo bem."]
        self.ouvir("como está o tempo?")
        self.quieto()
        self.ouvir("me conta uma novidade")
        self.quieto()
        self.assertEqual(self.faladas, fala.frases(fala.limpar(self.TEXTO)) + ["Oi.", "Tudo bem."])
        self.assertEqual(len(recusas), 1)                                             # não tenta de novo a cada fala

    def test_caiu_no_meio_diz_so_o_que_falta(self):
        for resto in ("Quarta. Quinta.", "Primeira. Segunda. Terceira. Quarta. Quinta."):     # um continua, o outro repete tudo
            self.faladas.clear()
            self.mostradas.clear()
            self.modelo.cair = lambda n: n == 4
            self.modelo.roteiro = ["Primeira. Segunda. Terceira. Quarta. Quinta.", resto]
            self.ouvir("me conta uma lista")
            self.quieto()
            self.assertEqual(self.faladas, ["Primeira.", "Segunda.", "Terceira.", "Quarta.", "Quinta."])
            self.assertEqual(self.mostradas, ["Primeira. Segunda. Terceira. Quarta. Quinta."])
        self.assertIn("só o que falta", self.modelo.ultima())

    def test_caiu_antes_da_primeira_frase(self):
        self.modelo.cair = lambda n: n == 1
        self.modelo.roteiro = ["Primeira parte. Segunda.", "Outra resposta. Inteira."]
        self.ouvir("me conta uma lista")
        self.quieto()
        self.assertEqual(self.faladas, ["Outra resposta.", "Inteira."])

    def test_resposta_longa_para_no_limite_da_fala(self):
        self.modelo.passo = 0
        self.modelo.roteiro = ["Esta é uma frase de tamanho comum. " * 60]
        self.ouvir("me conta tudo")
        self.quieto()
        self.assertEqual(self.faladas[-1], "O resto está escrito na ilha.")
        self.assertEqual(self.faladas.count("O resto está escrito na ilha."), 1)
        self.assertLess(len(" ".join(self.faladas)), 760)

    def test_permissao_perguntada_pela_ferramenta_nao_trava(self):
        """A ferramenta pergunta em voz alta depois de uma frase já dita: a pergunta não pode ficar presa atrás dela."""
        perguntou = threading.Event()

        def enviar(**d):
            self.v.dizer("Posso mandar? Responda sim ou não.", aoFim=perguntou.set, urgente=True)
            return "Mensagem enviada." if perguntou.wait(3) else "Não fiz: ninguém ouviu a pergunta."
        self.cerebro.funcoesDasSkills["enviarMensagem"] = enviar
        self.modelo.roteiro = [NS(content="A Ana está na lista. É a segunda. Certo", tool_calls=chama("enviarMensagem", para="Ana").tool_calls), "Mandei para a Ana."]
        self.ouvir("diz oi pra ela")
        self.quieto()
        self.assertTrue(perguntou.is_set())
        self.assertEqual(self.faladas[-1], "Mandei para a Ana.")


class TesteInterrupcoes(Base):
    PASSO = 0.01
    TEXTO = "Primeira parte. Segunda parte. Terceira parte. Quarta parte."

    def comecar(self, segura="Segunda parte.", texto=None):
        self.modelo.roteiro = [texto or self.TEXTO]
        solta = self.segurar(segura)
        self.ouvir("me explica isso")
        self.assertTrue(ate(lambda: segura in self.faladas), self.faladas)
        return solta

    def test_uhum_nao_corta(self):
        solta = self.comecar()
        for f in ("Uhum.", "sei", "Entendi, legal."):
            self.ouvir(f, True)
        self.assertTrue(self.v.fala.falando())
        solta.set()
        self.quieto()
        self.assertEqual(self.faladas, fala.frases(self.TEXTO))
        self.assertEqual(len(self.modelo.pedidos), 1)

    def test_uhum_depois_de_uma_pergunta_e_resposta(self):
        solta = self.comecar("Quer que eu mande?", "O texto está pronto. Quer que eu mande?")
        self.modelo.roteiro = ["Certo."]
        self.ouvir("Uhum.", True)
        solta.set()
        self.quieto()
        self.assertIn("(voz) Uhum.", self.modelo.ultima())

    def test_uhum_desligado_corta_como_antes(self):
        self.config["voz"]["ignorarUhum"] = False
        self.comecar()
        self.ouvir("Entendi.", True)
        self.quieto()
        self.assertNotIn("Terceira parte.", self.faladas)

    def test_espera_e_continua_retomam_da_frase_certa(self):
        self.comecar()
        self.assertTrue(ate(lambda: not self.agente.ocupado()))          # o modelo já tinha escrito tudo
        self.ouvir("Espera.", True)
        self.quieto()
        self.assertEqual(self.faladas, ["Primeira parte.", "Segunda parte."])
        antes = len(self.modelo.pedidos)
        self.tocar = lambda frase, parar: None
        self.ouvir("Continua.")
        self.quieto()
        self.assertEqual(self.faladas[2:], ["Segunda parte.", "Terceira parte.", "Quarta parte."])
        self.assertEqual(len(self.modelo.pedidos), antes)                 # sem modelo

    def test_espera_com_o_modelo_escrevendo_cancela_e_continua_do_ponto(self):
        self.modelo.passo = 0.03
        longa = "Primeira parte. Segunda parte. Terceira parte. " + "Mais uma frase qualquer aqui. " * 30
        self.comecar(texto=longa)
        self.assertTrue(self.agente.ocupado())
        self.ouvir("Espera.", True)
        self.quieto()
        self.assertLess(self.modelo.escritas, len(longa.split()) / 2)     # parou de gerar
        self.assertEqual(self.modelo.fechados, 1)
        self.assertEqual(self.mostradas, ["Primeira parte. …"])            # a ilha mostra só o que ela ouviu
        self.assertIn("me interrompeu", self.cerebro.historicos[CHAT_LOCAL][-1]["content"])
        self.tocar = lambda frase, parar: None
        self.faladas.clear()
        self.modelo.roteiro = ["E esta é a última. Acabou aqui."]
        self.ouvir("Continua.")
        self.quieto()
        self.assertEqual(self.faladas[0], "Segunda parte.")                # a cortada no meio é dita de novo
        self.assertNotIn("Primeira parte.", self.faladas)
        self.assertEqual(self.faladas[-2:], ["E esta é a última.", "Acabou aqui."])
        self.assertEqual(len(self.faladas), len(set(self.faladas)) + max(0, self.faladas.count("Mais uma frase qualquer aqui.") - 1))
        self.assertIn("me explica isso", self.modelo.ultima())             # o modelo sabe que pedido estava respondendo
        self.assertTrue(self.mostradas[-1].startswith("Segunda parte.") and self.mostradas[-1].endswith("Acabou aqui."))

    def test_assunto_novo_por_cima(self):
        self.modelo.passo = 0.03
        self.comecar(texto=self.TEXTO + " Mais uma frase aqui." * 20)
        self.modelo.roteiro = ["O trânsito está livre."]
        self.ouvir("E o trânsito?", True)
        self.quieto()
        self.assertEqual(self.faladas[-1], "O trânsito está livre.")
        self.assertIn("(voz) E o trânsito?", self.modelo.ultima())         # não foi juntado com o anterior
        self.assertIn('já tinha dito: "Primeira parte."', self.modelo.ultima())
        self.assertIn("Segunda parte.", self.modelo.ultima())              # e sabe o que ficou por dizer

    def test_eco_da_propria_voz_nao_interrompe(self):
        solta = self.comecar()
        self.ouvir("Primeira parte, segunda parte.", True)
        self.assertTrue(self.v.fala.falando())
        solta.set()
        self.quieto()
        self.assertEqual(len(self.modelo.pedidos), 1)

    def test_fechar_a_conversa_cala_e_a_ilha_mostra_tudo(self):
        self.modelo.passo = 0.02
        self.comecar()
        self.v.encerrarConversa()
        self.quieto()
        self.assertEqual(self.faladas, ["Primeira parte.", "Segunda parte."])
        self.assertEqual(self.mostradas, [self.TEXTO])


class TestePedidos(Base):
    def test_um_lembrete_so_com_pausa_de_2_s(self):
        """A pausa passou da espera: as duas partes chegam separadas, e o pedido continua sendo um só."""
        self.modelo.passo = 0.03
        self.modelo.roteiro = ["Ligar para quem? Me diz o nome."]
        self.ouvir("Me lembra de ligar para")
        self.assertTrue(ate(lambda: self.modelo.pedidos))
        self.assertIn("Não faça nada ainda", self.modelo.ultima())
        self.modelo.roteiro = [chama("criarLembrete", texto="ligar para a Ana", quando="amanhã 9h"), "Lembrete criado para amanhã às nove."]
        self.ouvir("A Ana amanhã às nove.")
        self.quieto()
        self.assertEqual(self.feitas, [("criarLembrete", {"texto": "ligar para a Ana", "quando": "amanhã 9h"})])
        self.assertIn("(voz) Me lembra de ligar para a Ana amanhã às nove.", self.modelo.ultima(-2))
        self.assertEqual(self.mostradas[-1], "Lembrete criado para amanhã às nove.")
        self.assertNotIn("Me diz o nome.", self.faladas)                     # a resposta à metade não saiu inteira

    def test_nao_eu_quis_dizer_domingo(self):
        self.modelo.passo = 0.03
        self.modelo.roteiro = ["Vou marcar no sábado então. " * 10]
        self.ouvir("Me lembra de ligar para a Ana no sábado.")
        self.assertTrue(ate(lambda: self.modelo.escritas > 2))
        self.modelo.roteiro = [chama("criarLembrete", texto="ligar para a Ana", quando="domingo"), "Marquei para domingo."]
        self.ouvir("Não, eu quis dizer domingo.")
        self.quieto()
        self.assertEqual(self.feitas, [("criarLembrete", {"texto": "ligar para a Ana", "quando": "domingo"})])
        self.assertIn("(voz) Me lembra de ligar para a Ana no domingo.", self.modelo.ultima(-2))
        self.assertIn("corrigiu você", self.modelo.ultima(-2))
        self.assertEqual((self.faladas, self.mostradas), (["Marquei para domingo."], ["Marquei para domingo."]))

    def test_correcao_de_algo_ja_feito_conta_o_que_foi_feito(self):
        self.modelo.roteiro = [chama("criarLembrete", texto="Ana", quando="sábado"), "Marquei para sábado."]
        self.ouvir("Me lembra de ligar para a Ana no sábado.")
        self.quieto()
        self.modelo.roteiro = ["Troquei para domingo."]
        self.ouvir("Não, eu quis dizer domingo.")
        self.quieto()
        self.assertIn("criarLembrete Ana sábado", self.modelo.ultima())
        self.assertIn("desfaça ou mude", self.modelo.ultima())

    def test_abre_o_chrome_e_o_spotify_uma_vez_cada(self):
        self.ouvir("Abre o Chrome.")
        self.ouvir("E o Spotify.")
        self.quieto()
        self.assertEqual(self.feitas, [("abrirApp", {"nome": "chrome"}), ("abrirApp", {"nome": "spotify"})])
        self.assertEqual(self.modelo.pedidos, [])

    def test_dormindo_tambem(self):
        self.v.encerrarConversa()
        self.ouvir("Jarvis, abre o Chrome.")
        self.ouvir("E o Spotify.")
        self.quieto()
        self.assertEqual(self.feitas, [("abrirApp", {"nome": "chrome"}), ("abrirApp", {"nome": "spotify"})])
        self.assertFalse(self.v.conversando)
        self.v._pedido["entrega"] -= 5
        self.ouvir("E o Word.")                                              # tarde demais, e sem o nome: não é com ele
        self.quieto()
        self.assertEqual(len(self.feitas), 2)

    def test_dormindo_completa_por_cima_da_resposta(self):
        """A resposta curta ("Pronto") ainda soa quando ela completa o pedido: vale, e o eco da resposta não."""
        self.v.encerrarConversa()
        self.ouvir("Jarvis, abre o Chrome.")
        self.quieto()
        self.v._dito = "abri o chrome"
        self.v.escuta.aoOuvir("E o Chrome.", True)                           # o microfone ouviu a caixa de som
        self.v.escuta.aoOuvir("Aumenta o volume.", True)                     # não completa nada: sem o nome, por cima, não vale
        self.quieto()
        self.assertEqual(len(self.feitas), 1)
        self.v.escuta.aoOuvir("E o Spotify.", True)
        self.quieto()
        self.assertEqual(self.feitas, [("abrirApp", {"nome": "chrome"}), ("abrirApp", {"nome": "spotify"})])
        self.assertFalse(self.v.conversando)

    def test_o_modelo_que_teima_nao_abre_de_novo(self):
        """A segunda parte precisa do modelo, e ele tenta refazer a primeira: a ação já feita não se repete."""
        self.ouvir("Abre o Chrome.")
        self.assertTrue(ate(lambda: self.feitas))
        self.modelo.roteiro = [chama("abrirApp", nome="Google Chrome"), chama("enviarMensagem", para="Ana"), "Pronto, mandei para a Ana."]
        self.ouvir("E manda oi pra Ana.")
        self.quieto()
        self.assertEqual(self.feitas, [("abrirApp", {"nome": "chrome"}), ("enviarMensagem", {"para": "Ana"})])
        self.assertIn("Não repeti", str(self.modelo.pedidos[1][1]))
        self.assertIn("Já foi feito", self.modelo.pedidos[0][1][-1]["content"])

    def test_completar_enquanto_a_ferramenta_roda(self):
        """A primeira parte está no meio de um envio: ele termina, conta como feito, e só o resto é refeito."""
        rodando, solta = threading.Event(), threading.Event()

        def enviar(para):
            self.feitas.append(para)
            rodando.set()
            solta.wait(5)
            return f"Mensagem enviada para {para}."
        self.cerebro.funcoesDasSkills["enviarMensagem"] = enviar
        self.modelo.roteiro = [chama("enviarMensagem", para="Ana"), lambda p: chama("enviarMensagem", para="Ana"), chama("enviarMensagem", para="Bia"), "Mandei para as duas."]
        self.ouvir("Diz oi pra Ana.")
        self.assertTrue(rodando.wait(5))
        self.ouvir("E pra Bia também.")
        solta.set()
        self.quieto()
        self.assertEqual(self.feitas, ["Ana", "Bia"])
        self.assertEqual(self.mostradas, ["Mandei para as duas."])           # uma resposta só

    def test_correcao_do_app_vai_direto(self):
        self.ouvir("Abre o Chrome.")
        self.assertTrue(ate(lambda: self.feitas))
        self.ouvir("Não, eu quis dizer o Edge.")
        self.quieto()
        self.assertEqual(self.feitas, [("abrirApp", {"nome": "chrome"}), ("abrirApp", {"nome": "edge"})])

    def test_corrigido_antes_da_vez_nem_comeca(self):
        solta = threading.Event()
        self.modelo.roteiro = [lambda p: solta.wait(5) and "Pronto."]
        self.ouvir("Me conta uma coisa.")                                     # ocupa a fila
        self.ouvir("Abre o Chrome.")
        self.ouvir("Não, eu quis dizer o Edge.")
        solta.set()
        self.quieto()
        self.assertEqual(self.feitas, [("abrirApp", {"nome": "edge"})])

    def test_resposta_do_pedido_velho_nunca_sai_depois(self):
        """A troca chega em qualquer momento da resposta velha: só a nova é dita."""
        for atraso in (0, .001, .003, .006, .01, .015, .02, .03):
            self.faladas.clear()
            self.modelo.passo, nova = 0.002, f"Nova resposta {atraso}."
            responde = lambda p, n=nova: n if "Santos" in p[-1]["content"] else "Velha um. Velha dois. Velha três. Velha quatro."  # noqa: E731
            self.modelo.roteiro = [responde, responde]
            self.ouvir("Me conta a previsão do tempo para")
            time.sleep(atraso)
            self.ouvir("Santos no domingo.")
            depois = len(self.faladas)
            self.quieto()
            self.assertEqual([f for f in self.faladas[depois:] if "Velha" in f], [], atraso)
            self.assertEqual((self.faladas.count(nova), self.faladas[-1], self.mostradas[-1]), (1, nova, nova))

    def test_ok_enquanto_ele_pensa_nao_e_outro_pedido(self):
        solta = threading.Event()
        self.modelo.roteiro = [lambda p: solta.wait(5) and "Pronto."]
        self.ouvir("Me conta uma coisa.")
        self.assertTrue(ate(lambda: self.modelo.pedidos))
        self.ouvir("Tá.")
        solta.set()
        self.quieto()
        self.assertEqual(len(self.modelo.pedidos), 1)

    def test_nao_junta_no_claude(self):
        recebidas = []
        self.agente.modeloDaConversa = "claude"
        self.agente.desvio = lambda texto, porVoz: recebidas.append(texto) or True
        self.ouvir("Escreve o começo.")
        self.ouvir("E o fim.")
        self.assertEqual(recebidas, ["Escreve o começo.", "E o fim."])


class TesteDoSomAoLembrete(ComEscuta, Base):
    """O caminho todo: som com uma pausa de 2 s no meio -> escuta -> regras -> modelo -> um lembrete."""

    def test_pausa_de_2_s(self):
        PEDACOS.clear()
        e = self.montarEscuta(self.v._ouvido, self.v._esperaPor)
        e.aoVoz = self.v._vozMudou
        self.modelo.roteiro = [chama("criarLembrete", texto="ligar para a Ana"), "Lembrete criado."]
        e.entregar(np.concatenate([dizer("Me lembra de ligar para"), quieto(2), dizer("a Ana amanhã às nove."), quieto(3)]))
        self.assertTrue(ate(lambda: self.mostradas))
        self.quieto()
        self.assertEqual((len(self.feitas), len(self.modelo.pedidos)), (1, 2))
        self.assertIn("(voz) Me lembra de ligar para a Ana amanhã às nove.", self.modelo.ultima(0))


class TesteFalaAberta(unittest.TestCase):
    def test_vozes_que_pedem_varias_frases_juntas(self):
        """O Edge pede até 3 frases ao mesmo tempo: com a resposta ainda sendo escrita, saem na ordem, e calar devolve o ponto certo."""
        tocadas, fim = [], threading.Event()

        def sintetizar(frase):
            time.sleep(0.03 if frase.startswith("A") else 0.001)
            return frase, 1
        sintetizar.paralelo = 3
        f = fala.Fala(carregar=lambda: sintetizar, tocar=lambda a, t, p: tocadas.append(a))
        self.addCleanup(f.fechar)
        a = f.abrir()
        a.por("Agora um. Dois.")
        self.assertTrue(ate(lambda: len(tocadas) == 2))
        self.assertTrue(f.ocupada())
        a.por("Agora três.")
        a.fechar(fim.set)
        self.assertTrue(fim.wait(5))
        self.assertEqual(tocadas, ["Agora um.", "Dois.", "Agora três."])

    def test_calar_com_a_fala_aberta(self):
        solta = threading.Event()
        f = fala.Fala(carregar=lambda: lambda t: (t, 1), tocar=lambda a, t, p: a == "Dois." and ate(p))
        self.addCleanup(f.fechar)
        a = f.abrir()
        a.por("Um. Dois. Três.")
        self.assertTrue(ate(lambda: f.dizendo == "Dois."))
        self.assertEqual(f.calar(), (["Um."], ["Dois.", "Três."]))
        self.assertTrue(ate(lambda: not f._ativo and f._agora is None))       # não fica preso esperando mais frases
        f.falar("Outra.", solta.set)
        self.assertTrue(solta.wait(3))

    def test_abandonada_solta_a_voz(self):
        fim, f = threading.Event(), fala.Fala(carregar=lambda: lambda t: (t, 1), tocar=lambda a, t, p: None)
        self.addCleanup(f.fechar)
        from voz.aovivo import FalaAoVivo
        v = FalaAoVivo(f)
        v.trecho("Oi. ")
        v.abandonar()
        f.falar("Outra.", fim.set)
        self.assertTrue(fim.wait(3))


if __name__ == "__main__":
    unittest.main()
