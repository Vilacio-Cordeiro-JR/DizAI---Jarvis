"""Testes da conversa por voz e do Claude na ilha. Não usam microfone, alto-falante, internet nem conta do Claude.
Rode na pasta do projeto:  python testes/test_voz.py -v
O teste com áudio de verdade só roda se os arquivos de voz já estiverem baixados (aba Voz da ilha)."""
import hashlib
import io
import os
import json
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from unittest import mock
from pathlib import Path
from types import SimpleNamespace as NS

AGENTE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENTE))
sys.path.insert(0, str(AGENTE / "testes"))
for var in ("API_KEY", "API_URL", "MODELO"):
    os.environ[var] = ""

import contexto_agente  # noqa: E402
from model.ia.cerebro import Cerebro  # noqa: E402
from model.ia.claude_local import ClaudeLocal, lerLimites  # noqa: E402
from controller.nucleo import CHAT_LOCAL, Agente  # noqa: E402
from controller.ponte_local import CHAVE_DA_JANELA, PonteLocal  # noqa: E402
from voz import aparelhos, escuta, fala, identidade, modelos, sentinela, turnos  # noqa: E402
from voz.controlador import ControladorVoz  # noqa: E402
from voz.despedida import RESPOSTA_TCHAU, RESPOSTA_VALEU, despedida  # noqa: E402
from voz.filtro import comUltron  # noqa: E402
from voz.nome import chamou  # noqa: E402


def ate(condicao, espera=5):
    fim = time.monotonic() + espera
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.02)
    return False


class TesteNome(unittest.TestCase):
    def test_chamou(self):
        for texto, nome, esperado in [
            ("Jarvis, que horas são?", "Jarvis", "que horas são"),
            ("Ei, Jarvis!", "jarvis", ""), ("Jarvis.", "Jarvis", ""), ("Bom dia Jarvis, tudo bem?", "Jarvis", "tudo bem"),
            ("Jarves abre o navegador", "Jarvis", "abre o navegador"),          # erro comum da transcrição
            ("Agente, me ajuda", "agente", "me ajuda"), ("A gente, que horas são?", "agente", "que horas são"),
            ("A gente vai sair hoje", "agente", None), ("Ontem o Jarvis travou", "Jarvis", None),
            ("Que horas são?", "Jarvis", None), ("", "Jarvis", None), ("oi", "", None),
            ("Ana, oi", "Ana", "oi"), ("Uma coisa", "Ana", None), ("José, para", "Jose", "para"),
            ("Ejarvis, abre o navegador", "Jarvis", "abre o navegador"), ("Eijarvis", "Jarvis", ""),
        ]:
            self.assertEqual(chamou(texto, nome), esperado, texto)

    def test_apelidos_aprendidos(self):
        ap = ["servis", "there is"]
        self.assertEqual(chamou("Servis, que horas são?", "Jarvis", ap), "que horas são")
        self.assertEqual(chamou("Ei, there is. Abre a porta", "Jarvis", ap), "Abre a porta")
        self.assertEqual(chamou("Servise, que horas são?", "Jarvis", ap), "que horas são")
        self.assertIsNone(chamou("Preciso de ajuda", "Jarvis", ap))


class TesteFalaTexto(unittest.TestCase):
    def test_limpar(self):
        self.assertEqual(fala.limpar("**Oi!** Veja [o site](https://a.b) 😀\n- um\n- dois"), "Oi! Veja o site. um. dois")
        self.assertEqual(fala.limpar("Use:\n```py\nx=1\n```"), "Use: O código está na ilha.")
        self.assertEqual(fala.limpar("Bom café! #Cafe #CafeLovers"), "Bom café!")
        longo = fala.limpar("Uma frase qualquer. " * 100)
        self.assertLess(len(longo), 760)
        self.assertTrue(longo.endswith("O resto está escrito na ilha."))

    def test_calar_para_no_meio_e_avisa_o_fim(self):
        tocadas, fim = [], threading.Event()

        def tocar(amostras, taxa, parar):
            tocadas.append(amostras)
            ate(parar, 2)
        f = fala.Fala(carregar=lambda: lambda t: (t, 1), tocar=tocar)
        self.addCleanup(f.fechar)
        f.falar("Primeira. Segunda.", fim.set)
        self.assertTrue(ate(f.falando))
        f.calar()
        self.assertTrue(fim.wait(2))
        self.assertEqual(tocadas, ["Primeira."])


class DetectorFalso:
    """Considera fala qualquer bloco com som e fecha o trecho no primeiro bloco quieto."""

    def __init__(self):
        self.atual, self.prontos = [], []

    def accept_waveform(self, b):
        if abs(b).max() > 0.1:
            self.atual.extend(b)
        elif self.atual:
            self.prontos.append(NS(samples=self.atual))
            self.atual = []

    def is_speech_detected(self):
        return bool(self.atual)

    def empty(self):
        return not self.prontos

    @property
    def front(self):
        return self.prontos[0]

    def pop(self):
        self.prontos.pop(0)


@unittest.skipIf(ControladorVoz.faltaInstalar(), "faltam sherpa-onnx, sounddevice ou numpy")
class TesteEscuta(unittest.TestCase):
    def test_junta_pausa_curta_e_separa_pausa_longa(self):
        import numpy as np
        ouvidos, vozes = [], []
        e = escuta.Escuta(lambda t, s: ouvidos.append((t, s)), vozes.append, falando=lambda: len(ouvidos) == 1,
                          carregar=lambda: (DetectorFalso(), lambda som: f"{len(som) / escuta.TAXA:.1f}"))
        e.iniciar(comMicrofone=False)
        self.addCleanup(e.parar)
        som = lambda s, v: np.full(int(s * escuta.TAXA), v, dtype="float32")  # noqa: E731
        e.entregar(np.concatenate([som(1, .5), som(.3, 0), som(1, .5), som(.8, 0)]))
        self.assertTrue(ate(lambda: len(ouvidos) == 1))
        e.entregar(np.concatenate([som(.5, .5), som(1, 0)]))
        self.assertTrue(ate(lambda: len(ouvidos) == 2))
        self.assertEqual(ouvidos, [("2.0", False), ("0.5", True)])
        self.assertEqual(vozes, [True, False, True, False])


class TesteInterromper(unittest.TestCase):
    def test_depois_do_corte_so_o_som_da_pessoa(self):
        import numpy as np
        ouvidos, parciais = [], []
        falando = threading.Event()
        falando.set()
        e = escuta.Escuta(lambda t, s: ouvidos.append((t, s)), falando=falando.is_set,
                          carregar=lambda: (DetectorFalso(), lambda som: f"{len(som) / escuta.TAXA:.1f}"))

        def parcial(t):
            parciais.append(t)
            if float(t) >= 2.5 and falando.is_set():          # a pessoa já falou o bastante: o agente se cala
                falando.clear()
                e.cortar()
        e.aoParcial = parcial
        e.iniciar(comMicrofone=False)
        self.addCleanup(e.parar)
        som = lambda s, v: np.full(int(s * escuta.TAXA), v, dtype="float32")  # noqa: E731
        e.entregar(np.concatenate([som(4, .5), som(1, 0)]))   # 4 s de fala direto (eco + pessoa), depois silêncio
        self.assertTrue(ate(lambda: ouvidos))
        self.assertTrue(parciais)
        texto, sobreposto = ouvidos[0]
        self.assertFalse(sobreposto)
        self.assertLess(float(texto), 4.0)                        # o começo (o eco) ficou de fora


class TesteEco(unittest.TestCase):
    def test_tira_a_voz_do_agente_e_deixa_a_da_pessoa(self):
        import numpy as np
        from voz import eco
        try:
            c = eco.Cancelador()
        except ImportError:
            self.skipTest("pywebrtc-audio não instalado")
        rng = np.random.default_rng(1)
        t = np.arange(16000 * 4) / 16000
        agente = (0.3 * np.sin(2 * np.pi * 220 * t) * (1 + np.sin(2 * np.pi * 3 * t)) / 2 + rng.normal(0, 0.05, len(t))).astype("float32")
        pessoa = np.zeros_like(agente)
        pessoa[16000 * 3:] = (0.2 * np.sin(2 * np.pi * 330 * t[16000 * 3:])).astype("float32")
        perto = np.concatenate([np.zeros(1600, "float32"), agente])[:len(agente)] * 0.6 + pessoa
        saida = []
        for i in range(0, len(perto), 512):                     # como o microfone entrega: 32 ms por vez
            c.tocou(agente[i:i + 512], 16000)
            saida.append(c.limpar(perto[i:i + 512]))
        saida = np.concatenate(saida)
        energia = lambda x: float(np.mean(x ** 2))  # noqa: E731
        self.assertLess(energia(saida[16000 * 2:16000 * 3]), energia(perto[16000 * 2:16000 * 3]) / 30)   # eco: -15 dB ou mais
        self.assertGreater(energia(saida[16000 * 3 + 4000:]), energia(pessoa[16000 * 3:]) / 10)         # a pessoa fica


class TesteFalaAdiantada(unittest.TestCase):
    def test_gera_a_proxima_enquanto_toca(self):
        import threading
        from voz.fala import Fala
        eventos, fim = [], threading.Event()

        def sintetizar(frase):
            eventos.append(("gera", frase))
            time.sleep(0.05)
            return [0.0], 16000

        def tocar(amostras, taxa, parar):
            eventos.append(("toca", None))
            time.sleep(0.15)
        f = Fala(carregar=lambda: sintetizar, tocar=tocar)
        f.falar("Primeira frase. Segunda frase. Terceira frase.", aoFim=fim.set)
        self.assertTrue(fim.wait(5))
        tipos = [e[0] for e in eventos]
        self.assertEqual(tipos.count("toca"), 3)
        segundaGerada = [i for i, x in enumerate(tipos) if x == "gera"][1]
        primeiraFimToca = [i for i, x in enumerate(tipos) if x == "toca"][1]
        self.assertLess(segundaGerada, primeiraFimToca)             # a segunda já estava pronta antes de tocar
        f.fechar()

    def test_calar_para_a_geracao(self):
        import threading
        from voz.fala import Fala
        geradas, fim = [], threading.Event()

        def sintetizar(frase):
            geradas.append(frase)
            time.sleep(0.05)
            return [0.0], 16000
        f = Fala(carregar=lambda: sintetizar, tocar=lambda a, t, parar: time.sleep(0.1))
        f.falar("Uma. Duas. Três. Quatro. Cinco. Seis. Sete.", aoFim=fim.set)
        time.sleep(0.12)
        f.calar()
        self.assertTrue(fim.wait(5))
        self.assertLess(len(geradas), 7)
        f.fechar()

    def test_vozes_e_reserva(self):
        from voz import fala
        self.assertEqual(fala.motor("antonio"), "edge")
        self.assertEqual(fala.motor("faber"), "piper")
        self.assertEqual([v for v in fala.VOZES if fala.motor(v) == "piper"], ["faber"])     # só a Faber é local

    def test_sem_internet_fala_com_a_faber(self):
        from unittest import mock
        from voz import fala
        pedidos, falhas = [], []

        def edgeCaiu(frase, voz):
            pedidos.append(voz)
            raise OSError("sem internet")
        with mock.patch.object(fala, "_faber", lambda pasta, *ritmo: lambda frase: (["faber:" + frase], 22050)):
            s = fala.carregar(voz="antonio", pedirEdge=edgeCaiu, aoFalhar=falhas.append)
            self.assertEqual(s("Oi."), (["faber:Oi."], 22050))
            self.assertEqual(s("Tudo bem?"), (["faber:Tudo bem?"], 22050))
        self.assertEqual(pedidos, ["pt-BR-AntonioNeural"])          # depois da queda não fica tentando a cada frase
        self.assertEqual(len(falhas), 1)

    def test_com_internet_usa_o_edge(self):
        from voz import fala
        s = fala.carregar(voz="francisca", pedirEdge=lambda frase, voz: ([voz], 24000))
        self.assertEqual(s("Oi."), (["pt-BR-FranciscaNeural"], 24000))

    def test_padrao_e_a_faber_ja_aquecida(self):
        from unittest import mock
        from voz import fala
        criadas = []
        with mock.patch.object(fala, "_faber", lambda pasta, *ritmo: criadas.append(ritmo) or (lambda frase: ([frase], 22050))):
            s = fala.carregar(velocidade=1.3)
            self.assertEqual(len(criadas), 1)                       # criada já, não na primeira fala
            self.assertEqual(criadas[0][0], 1.3)
            self.assertEqual(s("Oi."), (["Oi."], 22050))
        self.assertEqual(fala.PADRAO, "faber")

    def test_aparar_silencio_e_pausa(self):
        import numpy as np
        from voz import fala
        som = np.concatenate([np.zeros(1000), np.full(500, 0.5), np.zeros(4000)])
        saida = fala.aparar(som, 10000, 0.15, margem=0.01)
        self.assertEqual(len(saida), 100 + 500 + 100 + 1500)        # margem, voz, margem, pausa
        self.assertTrue(np.all(saida[-1600:] == 0))

    def test_primeira_frase_longa_quebra_na_virgula(self):
        from voz import fala
        longa = "Bom, então vamos ver como fica o tempo amanhã, segundo a previsão, vai ficar nublado o dia inteiro."
        self.assertEqual(fala.comecoCurto([longa, "Outra."]),
                         ["Bom, então vamos ver como fica o tempo amanhã,", "segundo a previsão, vai ficar nublado o dia inteiro.", "Outra."])
        self.assertEqual(fala.comecoCurto(["Curta, mesmo."]), ["Curta, mesmo."])

    def test_frase_quebrada_conta_uma_vez(self):
        from voz.fala import Fala
        fim, tocadas = threading.Event(), []

        def tocar(amostras, taxa, parar):
            tocadas.append(amostras)
            if len(tocadas) == 2:
                ate(parar, 2)              # corta no meio da segunda metade da frase quebrada
        f = Fala(carregar=lambda: lambda t: (t, 1), tocar=tocar)
        self.addCleanup(f.fechar)
        longa = "Bom, então vamos ver como fica o tempo amanhã, segundo a previsão, vai ficar nublado o dia inteiro."
        f.falar(longa + " Fim.", fim.set, retomavel=True)
        self.assertTrue(ate(lambda: len(tocadas) == 2))
        self.assertEqual(f.calar(), ([], [longa, "Fim."]))
        self.assertTrue(fim.wait(5))


class TesteAuditoriaDaFala(unittest.TestCase):
    """Cada teste daqui falhava antes da correção que ele guarda."""

    def linhas(self):
        return {t for t in threading.enumerate() if "gerar" in t.name}

    def test_caixa_de_som_que_some_nao_deixa_linha_presa(self):
        antes, erros = self.linhas(), []

        def tocar(amostras, taxa, parar):
            raise OSError("sem caixa de som")
        for juntas in (1, 3):
            sintetizar = lambda t, **k: (t, 1)  # noqa: E731
            sintetizar.paralelo = juntas
            f = fala.Fala(carregar=lambda s=sintetizar: s, tocar=tocar, aoErro=erros.append)
            self.addCleanup(f.fechar)
            f.falar("Uma. " * 12)
        self.assertTrue(ate(lambda: len(erros) == 2))
        self.assertTrue(ate(lambda: not self.linhas() - antes, 3), self.linhas())

    def test_calar_nao_espera_o_edge(self):
        tocadas = []

        def sintetizar(frase, **k):
            time.sleep(3 if "lenta" in frase else 0)
            return frase, 1
        sintetizar.paralelo = 3
        f = fala.Fala(carregar=lambda: sintetizar, tocar=lambda a, t, p: tocadas.append(a))
        self.addCleanup(f.fechar)
        f.falar("Uma lenta. Outra lenta.")
        time.sleep(0.2)
        f.calar()
        f.falar("Nova.")
        self.assertTrue(ate(lambda: tocadas == ["Nova."], 1.5), tocadas)

    def test_erro_de_quem_escuta_nao_cala_para_sempre(self):
        tocadas, erros = [], []

        def quebra(*a):
            raise RuntimeError("a ilha fechou")
        f = fala.Fala(aoMudar=quebra, aoErro=erros.append, carregar=lambda: lambda t: (t, 1), tocar=lambda a, t, p: tocadas.append(a))
        self.addCleanup(f.fechar)
        f.falar("Uma.", aoFim=quebra)
        f.falar("Duas.")
        self.assertTrue(ate(lambda: tocadas == ["Uma.", "Duas."]), tocadas)
        self.assertTrue(erros)

    def test_senha_nao_vai_para_a_voz_da_internet(self):
        pedidas, tocadas, fim = [], [], threading.Event()
        with mock.patch.object(fala, "_faber", lambda pasta, *ritmo: lambda frase: ("faber: " + frase, 22050)):
            s = comUltron(fala.carregar(voz="antonio", pedirEdge=lambda frase, voz: pedidas.append(frase) or (frase, 24000)))
            f = fala.Fala(carregar=lambda: s, tocar=lambda a, t, p: tocadas.append(a))
            self.addCleanup(f.fechar)
            f.falar("Achei. A senha do wifi é: Abc@12345. Quer mais algo?", fim.set)
            self.assertTrue(fim.wait(5))
        self.assertNotIn("Abc@12345", " ".join(pedidas))
        self.assertIn("faber: Abc@12345.", tocadas)
        self.assertEqual((tocadas[0], tocadas[-1]), ("Achei.", "Quer mais algo?"))

    def test_ocupada_desde_que_sai_da_fila(self):
        entrou, solta = threading.Event(), threading.Event()
        limpar = fala.frases

        def devagar(texto):                       # logo depois de sair da fila, antes de "_agora"
            entrou.set()
            solta.wait(3)
            return limpar(texto)
        f = fala.Fala(carregar=lambda: lambda t: (t, 1), tocar=lambda a, t, p: None)
        self.addCleanup(f.fechar)
        with mock.patch.object(fala, "frases", devagar):
            f.falar("Uma.")
            self.assertTrue(entrou.wait(3))
            ocupada = f.ocupada()
            solta.set()
            self.assertTrue(ate(lambda: not f.ocupada()))
        self.assertTrue(ocupada)

    def test_frase_longa_repetida_nao_trava(self):
        inicio = time.monotonic()
        self.assertFalse(turnos.reconhece("é verdade " * 40 + "Ana"))
        self.assertIsNone(despedida("é só isso " * 40 + "Ana", "Jarvis"))
        self.assertEqual(sentinela.respostaSim("sim preciso " * 40 + "Ana", "Jarvis")[0], True)
        self.assertLess(time.monotonic() - inicio, 1)


class SomFalso(type(sys)):
    """O sounddevice: a lista de aparelhos é a de quando ele começou, como no PortAudio."""

    def __init__(self, *ligados):
        super().__init__("sounddevice")
        self.ligados, self.abertos, self.refeitas = list(ligados), 0, 0
        self._initialize()

    def _terminate(self):
        assert not self.abertos, "refez a lista com som aberto"

    def _initialize(self):
        self.lista, self.refeitas = list(self.ligados), self.refeitas + 1

    def query_devices(self, device=None, kind=None):
        todos = [{"name": n, "hostapi": 0, "max_input_channels": 1} for n in self.lista]
        if kind and not todos:
            raise OSError("sem microfone")
        return todos[device or 0] if kind else todos

    def InputStream(self, callback, **k):  # noqa: N802
        som = self

        class Fluxo:
            def start(self):
                som.abertos += 1
                import numpy as np
                callback(np.zeros((escuta.BLOCO, 1), "float32"))

            def close(self):
                som.abertos -= 1
        return Fluxo()


class TesteMicrofoneQueVolta(unittest.TestCase):
    def escutar(self, som, microfone="", **k):
        erros, cargas = [], []
        e = escuta.Escuta(lambda *a: None, aoErro=erros.append, microfone=microfone, carregar=lambda: cargas.append(1) or (DetectorFalso(), lambda s: ""))
        p = mock.patch.dict(sys.modules, sounddevice=som)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(e.parar)
        e.iniciar()
        return e, erros, cargas

    def test_ligado_de_novo_aparece_na_lista(self):
        som = SomFalso()
        e, erros, cargas = self.escutar(som, "Fone")
        self.assertTrue(ate(lambda: erros))
        self.assertEqual(cargas, [])                           # sem microfone, não carrega o modelo de 465 MB a cada tentativa
        self.assertFalse(e.pronta.is_set())
        som.ligados.append("Fone")
        e, erros, cargas = self.escutar(som, "Fone")
        self.assertTrue(e.pronta.wait(3), erros)
        antes = som.refeitas
        self.assertEqual((aparelhos.renovar(), som.refeitas), (False, antes))          # com o microfone aberto, não mexe na lista
        e.parar()
        self.assertEqual((som.abertos, aparelhos.renovar()), (0, True))

    def test_barulho_nao_e_transcrito_duas_vezes(self):
        import numpy as np
        vezes, vozes = [], []
        e = escuta.Escuta(lambda *a: None, aoVoz=vozes.append, carregar=lambda: (DetectorFalso(), lambda s: vezes.append(1) or ""))
        e.esperaPor = lambda t: 1.0
        e.iniciar(comMicrofone=False)
        self.addCleanup(e.parar)
        e.entregar(np.concatenate([np.full(escuta.TAXA, .5, "float32"), np.zeros(2 * escuta.TAXA, "float32")]))
        self.assertTrue(ate(lambda: vozes == [True, False]))
        self.assertEqual(len(vezes), 1)


class EscutaFalsa:
    def __init__(self, aoOuvir, **kw):
        self.dizer = aoOuvir

    def iniciar(self):
        pass

    parar = iniciar


class CerebroFalso(Cerebro):
    """Responde na hora. A palavra "tchau" faz o que o LLM faria: chama a skill fim_de_conversa."""
    def __init__(self):
        super().__init__()
        self.recebidas, self.soltar = [], threading.Event()
        self.soltar.set()

    def conversar(self, chatId, autor, pergunta, **kw):
        self.recebidas.append(pergunta)
        self.soltar.wait(5)
        if "novela" in pergunta:
            return "[SILENCIO]"
        if "tchau" in pergunta:
            self.funcoesDasSkills["encerrarConversa"]()
            return "Até mais!"
        return "Certo."


class TesteConversa(unittest.TestCase):
    def setUp(self):
        self.faladas = []
        self.cerebro = CerebroFalso()
        self.agente = Agente(cerebro=self.cerebro)
        self.config = {"servidor": {"nome": "Jarvis"}, "ilha": {"usuario": "ana"}, "voz": {}}
        self.v = ControladorVoz(self.agente, self.config, criarEscuta=EscutaFalsa, criarFala=lambda **kw: fala.Fala(
            carregar=lambda: lambda t: (t, 1), tocar=lambda a, t, p: self.faladas.append(a), **kw))
        contexto_agente.voz = self.v
        self.addCleanup(setattr, contexto_agente, "voz", None)
        self.addCleanup(self.v.fechar)
        self.v.ligar()
        self.ouvir = self.v.escuta.dizer

    def test_dormindo_descarta_e_o_nome_acorda(self):
        self.ouvir("conversa particular da sala", False)
        self.assertFalse(self.v.conversando)
        self.ouvir("Ei Jarvis", False)
        self.assertEqual((self.v.conversando, self.v.resumo()["conversando"]), (True, True))
        self.assertTrue(ate(lambda: self.faladas == ["Oi!", "Pode falar."]))
        self.assertEqual(self.cerebro.recebidas, [])
        self.assertFalse(any("particular" in str(e) for e in list(self.agente.eventos.queue)))

    def test_conversa_inteira_e_despedida(self):
        self.ouvir("Jarvis, que dia é hoje?", False)
        self.assertTrue(ate(lambda: self.faladas == ["Certo."]))
        self.ouvir("e amanhã?", False)                         # na conversa não precisa repetir o nome
        self.assertTrue(ate(lambda: len(self.faladas) == 2))
        self.assertTrue(self.v.conversando)
        self.ouvir("valeu, tchau", False)
        self.assertTrue(ate(lambda: not self.v.conversando))
        self.assertEqual(self.faladas[-1], "Até mais!")        # despediu-se antes de fechar
        self.assertEqual(self.cerebro.recebidas, ["(voz) que dia é hoje", "(voz) e amanhã?"])       # a despedida não chama o modelo

    def test_tchau_por_cima_ainda_responde(self):
        """O "tchau" corta a resposta de antes, e o fim dela não pode calar o "Até mais!"."""
        self.ouvir("Jarvis", False)
        self.assertTrue(ate(lambda: not self.v.fala.ocupada()))
        self.faladas.clear()
        tocar, comecou = self.v.fala._tocar, threading.Event()

        def devagar(amostras, taxa, parar):                       # como a caixa de som: percebe o corte uns milésimos depois
            tocar(amostras, taxa, parar)
            if amostras == "Longa.":
                comecou.set()
                ate(parar)
                time.sleep(0.1)
        self.v.fala._tocar = devagar
        self.v.responder("Longa. Resto.", True)
        self.assertTrue(comecou.wait(3))
        self.ouvir("valeu, tchau", True)
        self.assertTrue(ate(lambda: not self.v.conversando))
        self.assertEqual(self.faladas, ["Longa.", "Até mais!"])

    def test_valeu_seco_dorme_mas_com_pedido_nao(self):
        self.ouvir("Jarvis, que dia é hoje?", False)
        self.assertTrue(ate(lambda: self.faladas == ["Certo."]))
        self.ouvir("valeu, agora abre o Chrome", False)
        self.assertTrue(ate(lambda: len(self.faladas) == 2))
        self.assertTrue(self.v.conversando)
        self.assertEqual(self.cerebro.recebidas[-1], "(voz) valeu, agora abre o Chrome")
        self.ouvir("Valeu!", False)
        self.assertTrue(ate(lambda: not self.v.conversando))
        self.assertEqual((self.faladas[-1], len(self.cerebro.recebidas)), ("Tamo junto!", 2))
        self.ouvir("valeu, Jarvis", False)                     # já dormindo: responde e não abre conversa
        self.assertTrue(ate(lambda: self.faladas[-2:] == ["Tamo junto!"] * 2))
        self.assertFalse(self.v.conversando)
        self.ouvir("Jarvis", False)                            # o nome acorda de novo
        self.assertTrue(self.v.conversando)

    def test_o_que_e_despedida(self):
        for frase in ("tchau", "Tchau, Jarvis!", "até mais", "valeu, falou", "beleza, até amanhã", "obrigado, boa noite, até amanhã", "vou dormir",
                      "por hoje é só, tchau", "a gente se fala"):
            self.assertEqual(despedida(frase, "Jarvis"), RESPOSTA_TCHAU, frase)
        for frase in ("valeu", "Valeu!", "valeu, Jarvis", "beleza, valeu", "valeu mesmo, cara", "obrigado, valeu"):
            self.assertEqual(despedida(frase, "Jarvis"), RESPOSTA_VALEU, frase)
        for frase in ("valeu, agora abre o Chrome", "valeu a pena?", "obrigado", "boa noite", "fala tchau pra Ana", "tchau em inglês", "era só isso",
                      "ele falou comigo", "valeu, e amanhã chove?", ""):
            self.assertIsNone(despedida(frase, "Jarvis"), frase)
        self.assertIsNone(despedida("até amanhã", "Jarvis", perguntou=True))        # "Até quando?"
        self.assertEqual(despedida("tchau", "Jarvis", perguntou=True), RESPOSTA_TCHAU)

    def test_conversando_e_pensando_sao_independentes(self):
        self.cerebro.soltar.clear()
        self.ouvir("Jarvis, trabalha aí", False)
        self.assertTrue(ate(self.agente.ocupado))
        self.assertTrue(self.v.conversando)
        self.v.encerrarConversa()                              # para de conversar, continua trabalhando
        self.assertEqual((self.v.conversando, self.agente.ocupado()), (False, True))
        self.cerebro.soltar.set()
        self.assertTrue(ate(lambda: not self.agente.ocupado()))
        self.assertTrue(ate(lambda: self.faladas == ["Certo."]))     # pediu por voz: ouve a resposta mesmo assim
        self.assertFalse(self.v.conversando)

    def test_escrita_so_e_lida_com_a_chave_ligada(self):
        responder = lambda t: (self.agente.conversarLocal(t, "ana"),  # noqa: E731
                               self.assertTrue(ate(lambda: self.cerebro.recebidas[-1:] == [t] and not self.agente.ocupado())))
        responder("um")
        self.v.responder("do Claude")
        time.sleep(0.1)
        self.assertEqual(self.faladas, [])
        self.v.lerEscritas(True)
        self.assertTrue(self.config["voz"]["lerEscritas"])
        responder("dois")
        self.v.responder("do Claude")
        self.assertTrue(ate(lambda: self.faladas == ["Certo.", "do Claude"]))
        self.assertFalse(self.v.conversando)                   # falar não abre o microfone
        self.v.desligar()                                      # e funciona com o microfone desligado
        responder("três")
        self.assertTrue(ate(lambda: len(self.faladas) == 3))

    def test_resultado_de_tarefa_pedida_por_voz_e_falado(self):
        self.agente.recado("escrita pronta")
        self.agente.recado("falada pronta", porVoz=True)
        self.assertTrue(ate(lambda: self.faladas == ["falada pronta"]))

    def test_dormindo_nao_acorda_com_a_propria_voz(self):
        self.v._dito = "jarvis e o meu nome"
        self.ouvir("Jarvis é o meu nome", True)
        self.assertFalse(self.v.conversando)
        self.v._dito = "sao dez horas"
        self.ouvir("Jarvis, espera", True)
        self.assertTrue(self.v.conversando)

    def test_fala_que_nao_era_com_ele(self):
        self.ouvir("Jarvis", False)
        self.ouvir("na novela de ontem", False)
        self.assertTrue(ate(lambda: self.cerebro.recebidas and not self.agente.ocupado()))
        time.sleep(0.1)
        self.assertNotIn("SILENCIO", " ".join(self.faladas))

    def test_eco_da_propria_voz_e_ignorado(self):
        self.ouvir("Jarvis", False)
        self.v._dito = "sao dez horas da manha"
        self.ouvir("são dez horas da manhã", True)
        self.ouvir("Jarvis, e o tempo?", True)
        self.assertTrue(ate(lambda: self.cerebro.recebidas))
        self.assertEqual(self.cerebro.recebidas, ["(voz) e o tempo"])

    def test_interromper_falando_por_cima(self):
        self.ouvir("Jarvis", False)
        self.assertTrue(ate(lambda: self.faladas))
        self.v._dito = "sao dez horas da manha e o tempo esta bom"
        caladas, cortes = [], []
        self.v.escuta.cortar = lambda: cortes.append(1)
        with mock.patch.object(self.v.fala, "falando", lambda: True), \
             mock.patch.object(self.v.fala, "calar", lambda: caladas.append(1)):
            self.v._parcial("dez horas da manhã")               # eco: continua falando
            self.assertEqual((caladas, cortes), ([], []))
            self.v._parcial("espera, me fala do trânsito")      # a pessoa: para de falar e escuta
            self.assertEqual((caladas, cortes), ([1], [1]))
        self.ouvir("espera, me fala do trânsito", False)        # a frase dela chega inteira, depois do corte
        self.assertTrue(ate(lambda: self.cerebro.recebidas))
        self.assertEqual(self.cerebro.recebidas, ["(voz) espera, me fala do trânsito"])

    def test_fala_por_cima_que_nao_e_eco_vale(self):
        self.ouvir("Jarvis", False)
        self.v._dito = "sao dez horas"
        self.ouvir("qual a previsão pra amanhã", True)
        self.assertTrue(ate(lambda: self.cerebro.recebidas))
        self.assertEqual(self.cerebro.recebidas, ["(voz) qual a previsão pra amanhã"])

    def test_microfone_repetido_e_escolhido_pelo_numero(self):
        lista = [{"name": n, "hostapi": a, "max_input_channels": c} for n, a, c in
                 (("Fone", 1, 1), ("Fone", 0, 0), ("Fone", 0, 1), ("Outro", 2, 1))]
        falso = type(sys)("sounddevice")
        falso.query_devices = lambda kind=None: {"hostapi": 0} if kind else lista
        with mock.patch.dict(sys.modules, sounddevice=falso):
            self.assertEqual([escuta.indiceDoMicrofone(n) for n in ("Fone", "Outro", "")], [2, 3, None])
            with self.assertRaises(OSError):
                escuta.indiceDoMicrofone("Sumiu")

    def test_ensinar_o_nome(self):
        self.v.ensinarNome()
        self.assertEqual(self.v.resumo()["ensinando"], 0)
        for dito in ("Servis.", "Jarvis!", "There is"):
            self.ouvir(dito, False)
        self.assertEqual((self.config["voz"]["apelidos"], self.v.resumo()["ensinando"]), (["servis", "there is"], -1))
        self.assertFalse(self.v.conversando)
        self.ouvir("Servis, que dia é hoje?", False)
        self.assertTrue(ate(lambda: self.cerebro.recebidas == ["(voz) que dia é hoje"]))

    def test_silencio_longo_fecha(self):
        self.v.SILENCIO = 0.3
        self.ouvir("Jarvis", False)
        self.assertTrue(ate(lambda: not self.v.conversando))

    def test_quem_esta_fora_nao_abre_o_microfone(self):
        f = self.cerebro.funcoesDasSkills
        self.assertIn("só quem está neste PC", f["iniciarConversa"]())
        self.assertIn("só quem está neste PC", f["criarTarefa"]("a", "b", "simples"))
        self.assertFalse(self.v.conversando)


def vozFalsa(tom, segundos=2.0):
    """Uma "fala" cujo tom (0 a 1) o extrator falso devolve como a marca da voz."""
    import numpy as np
    return np.full(int(segundos * escuta.TAXA), tom, dtype="float32")


def extratorFalso(amostras):
    import math
    t = float(amostras[0])
    return [math.cos(t * math.pi / 2), math.sin(t * math.pi / 2)]      # tons próximos = vozes parecidas


class TesteIdentidade(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        self.q = identidade.Identidade(self.pasta, extrator=extratorFalso)

    def test_sem_marca_todo_mundo_passa(self):
        self.assertFalse(self.q.cadastrada())
        self.assertTrue(self.q.ehDono(vozFalsa(0.9)))

    def test_aprende_guarda_e_reconhece(self):
        self.q.aprender([vozFalsa(0.1), vozFalsa(0.12), vozFalsa(0.08)])
        self.assertTrue((self.pasta / identidade.MARCA).exists())
        outra = identidade.Identidade(self.pasta, extrator=extratorFalso)      # lida do disco ao abrir de novo
        self.assertTrue(outra.cadastrada())
        self.assertTrue(outra.ehDono(vozFalsa(0.15)))
        self.assertFalse(outra.ehDono(vozFalsa(0.95)))
        self.assertTrue(outra.ehDono(vozFalsa(0.95, 0.5)))                       # curta demais para julgar: passa
        outra.esquecer()
        self.assertTrue(outra.ehDono(vozFalsa(0.95)))
        self.assertFalse((self.pasta / identidade.MARCA).exists())

    def test_erro_no_modelo_nao_deixa_surdo(self):
        self.q.aprender([vozFalsa(0.1)] * 3)
        self.q._extrator = lambda a: 1 / 0
        self.assertTrue(self.q.ehDono(vozFalsa(0.9)))

    def test_marca_vazia_nao_impede_de_abrir(self):
        (self.pasta / identidade.MARCA).write_bytes(b"")          # o PC desligou no meio da gravação
        self.assertFalse(identidade.Identidade(self.pasta, extrator=extratorFalso).cadastrada())

    def test_gravacao_que_falha_guarda_a_marca_de_antes(self):
        import numpy as np
        self.q.aprender([vozFalsa(0.1)] * 3)

        def cheio(arquivo, *a):
            if hasattr(arquivo, "write"):
                arquivo.write(b"x")
            else:
                Path(arquivo).write_bytes(b"x")
            raise OSError("disco cheio")
        with mock.patch.object(np, "save", cheio), self.assertRaises(OSError):
            self.q.aprender([vozFalsa(0.9)] * 3)
        self.assertTrue(identidade.Identidade(self.pasta, extrator=extratorFalso).cadastrada())

    def test_sem_o_modelo_baixado(self):
        q = identidade.Identidade(self.pasta)
        self.assertFalse(q.modeloPronto())
        self.assertEqual(identidade.ARQUIVOS[0][3], identidade.MODELO)


class TesteEscutaComPorta(unittest.TestCase):
    def test_fala_barrada_nao_e_transcrita(self):
        import numpy as np
        ouvidos, transcritos, portas = [], [], []
        e = escuta.Escuta(lambda t, s: ouvidos.append(t),
                          carregar=lambda: (DetectorFalso(), lambda som: transcritos.append(len(som)) or "oi"))
        e.porta = lambda som, parcial: portas.append(round(float(som.max()), 1)) or float(som.max()) < 0.7
        e.iniciar(comMicrofone=False)
        self.addCleanup(e.parar)
        som = lambda s, v: np.full(int(s * escuta.TAXA), v, dtype="float32")  # noqa: E731
        e.entregar(np.concatenate([som(1, .9), som(.8, 0), som(1, .5), som(.8, 0)]))
        self.assertTrue(ate(lambda: len(portas) == 2))
        self.assertTrue(ate(lambda: ouvidos == ["oi"]))
        self.assertEqual((portas, len(transcritos)), ([0.9, 0.5], 1))


class EscutaQueCai(EscutaFalsa):
    """A primeira escuta perde o microfone logo depois de ligar; as outras funcionam."""
    criadas = 0

    def __init__(self, aoOuvir, aoErro=lambda t: None, **kw):
        super().__init__(aoOuvir)
        EscutaQueCai.criadas += 1
        self.cai, self.aoErro = EscutaQueCai.criadas == 1, aoErro

    def iniciar(self):
        if self.cai:
            threading.Timer(0.05, self.aoErro, ["o microfone parou de mandar som (foi desconectado?)"]).start()


class TesteVoiceIdNaConversa(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.faladas = []
        self.cerebro = CerebroFalso()
        self.agente = Agente(cerebro=self.cerebro)
        self.config = {"servidor": {"nome": "Jarvis"}, "ilha": {"usuario": "ana"}, "voz": {}}
        self.q = identidade.Identidade(tmp.name, extrator=extratorFalso)

    def criar(self, criarEscuta=EscutaFalsa):
        v = ControladorVoz(self.agente, self.config, criarEscuta=criarEscuta, identidade=self.q,
                           criarFala=lambda **kw: fala.Fala(carregar=lambda: lambda t: (t, 1),
                                                            tocar=lambda a, t, p: self.faladas.append(a), **kw))
        self.addCleanup(v.fechar)
        return v

    def test_ensinar_a_voz_e_so_atender_a_pessoa(self):
        v = self.criar()
        v.ligar()
        self.assertTrue(v.escuta.porta(vozFalsa(0.9), False))            # sem marca, todo mundo passa
        v.ensinarVoz()
        r = v.resumo()
        self.assertEqual((r["ensinandoVoz"], r["vozCadastrada"]), (0, False))
        self.assertIn("Jarvis, como vai estar o tempo", r["frasesVoz"][0])
        self.assertFalse(v.escuta.porta(vozFalsa(0.1, 0.5), False))     # curta: não conta, e não é transcrita
        for tom in (0.1, 0.12, 0.08):
            self.assertFalse(v.escuta.porta(vozFalsa(tom), False))      # frases para aprender não viram pedido
        r = v.resumo()
        self.assertEqual((r["ensinandoVoz"], r["vozCadastrada"]), (-1, True))
        self.assertTrue(ate(lambda: self.faladas == ["Pronto, agora eu conheço a sua voz."]))
        self.assertTrue(v.escuta.porta(vozFalsa(0.14), False))
        self.assertFalse(v.escuta.porta(vozFalsa(0.9), False))          # a TV
        self.assertFalse(v.escuta.porta(vozFalsa(0.9), True))           # nem interrompe o agente
        self.config["voz"]["limiteDaVoz"] = 0.01
        self.assertTrue(v.escuta.porta(vozFalsa(0.9), False))
        v.esquecerVoz()
        self.assertFalse(v.resumo()["vozCadastrada"])

    def test_clicar_de_novo_desiste(self):
        v = self.criar()
        v.ligar()
        v.ensinarVoz()
        v.escuta.porta(vozFalsa(0.1), False)
        v.ensinarVoz()
        self.assertEqual(v.resumo()["ensinandoVoz"], -1)
        self.assertTrue(v.escuta.porta(vozFalsa(0.9), False))
        self.assertFalse(self.q.cadastrada())

    def test_sem_o_modelo_baixa_antes(self):
        v = self.criar()
        v.ligar()
        self.q._extrator = None
        with mock.patch.object(modelos, "baixar") as baixar:
            v.ensinarVoz()
            self.assertTrue(ate(lambda: baixar.called))
            self.assertEqual(baixar.call_args.kwargs["arquivos"], identidade.ARQUIVOS)

    def test_limite_torto_nao_abre_para_qualquer_voz(self):
        v = self.criar()
        self.q.aprender([vozFalsa(0.1)] * 3)
        for torto in ("0,4", "muito", [1]):
            self.config["voz"]["limiteDaVoz"] = torto
            self.assertFalse(v._porta(vozFalsa(0.9), False), torto)

    def test_trocar_de_voz_nao_perde_quem_fala(self):
        perguntas = []

        def criar(aoOuvir, falando, **k):
            perguntas.append(falando)
            return EscutaFalsa(aoOuvir)
        v = self.criar(criar)
        v.ligar()
        v.trocarVoz("antonio")
        v._prepararFala()._ativo = True
        self.assertTrue(perguntas[0]())                           # a escuta precisa saber da voz nova, para achar o eco e a interrupção

    def test_fechado_nao_cria_outra_voz(self):
        v = self.criar()
        v.fechar()
        self.assertIsNone(v._novaFalaAoVivo())

    def test_pergunta_sem_resposta_some_da_tela(self):
        v = self.criar()
        v.sentinela.perguntou("o Jarvis travou", time.monotonic() - 60)
        self.assertTrue(ate(lambda: not v.resumo()["perguntando"], 3))

    def test_so_diz_que_voltou_quando_chega_som(self):
        """Carregar os modelos passa da espera: antes ele dizia "voltou", e a espera entre tentativas nunca crescia."""
        criadas = []

        class Lenta(EscutaFalsa):
            def __init__(self, aoOuvir, aoErro=None, **k):
                super().__init__(aoOuvir)
                criadas.append(self)
                self.pronta, self.aoErro, self.n = threading.Event(), aoErro, len(criadas)

            def iniciar(self):
                threading.Timer(0.3, *((self.pronta.set,) if self.n == 3 else (self.aoErro, ["sem microfone"]))).start()

            def parar(self):
                pass
        v = self.criar(Lenta)
        v.RELIGAR = (0.05, 0.1)
        voltou = []
        self.agente.log = lambda t, *a: "voltou" in t and voltou.append(len(criadas))
        v.ligar()
        self.assertTrue(ate(lambda: voltou))
        self.assertEqual(voltou, [3])

    def test_microfone_que_cai_volta_sozinho(self):
        EscutaQueCai.criadas = 0
        v = self.criar(EscutaQueCai)
        v.RELIGAR = (0.05, 0.1)
        v.ligar()
        self.assertTrue(ate(lambda: EscutaQueCai.criadas >= 2 and v.escuta is not None and not v.erro, 5),
                        (EscutaQueCai.criadas, v.erro))
        self.assertTrue(self.config["voz"]["ligada"])

    def test_desligar_para_as_tentativas(self):
        EscutaQueCai.criadas = 0
        v = self.criar(EscutaQueCai)
        v.RELIGAR = (0.2, 0.2)
        v.ligar()
        self.assertTrue(ate(lambda: "tentar de novo" in v.erro))
        v.desligar()
        time.sleep(0.6)
        self.assertEqual((EscutaQueCai.criadas, v.escuta), (1, None))


class TesteModelos(unittest.TestCase):
    def test_baixa_confere_e_descarta_o_errado(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            pacote = tmp / "voz.tar.bz2"
            with tarfile.open(pacote, "w:bz2") as t:
                info = tarfile.TarInfo("voz/a.onnx")
                info.size = 3
                t.addfile(info, io.BytesIO(b"abc"))
            sha = hashlib.sha256(pacote.read_bytes()).hexdigest()
            destino, andou = tmp / "destino", []
            with self.assertRaises(ValueError):
                modelos.baixar(pasta=destino, arquivos=[(pacote.as_uri(), "0" * 64, 1, "voz/a.onnx")])
            self.assertEqual(list(destino.iterdir()), [])
            modelos.baixar(andou.append, pasta=destino, arquivos=[(pacote.as_uri(), sha, 1, "voz/a.onnx")])
            self.assertEqual((destino / "voz" / "a.onnx").read_bytes(), b"abc")
            self.assertEqual((andou[-1], len(list(destino.iterdir()))), (100, 1))


class TesteClaude(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        from model.ia import claude_local
        p = mock.patch.object(claude_local.instalar_claude, "ligado", lambda *a: False)       # não o ~/.claude deste PC
        p.start()
        self.addCleanup(p.stop)
        self.avisos, self.respostas = [], []
        self.ponte = PonteLocal(Path(tmp.name) / "ponte.json", aoEntrar=lambda c: None).iniciar()
        self.addCleanup(self.ponte.parar)
        self.c = ClaudeLocal(lambda a, d: self.avisos.append((a, d)), tmp.name, self.ponte.arquivo,
                             self.respostas.append, [sys.executable, str(AGENTE / "testes" / "claude_falso.py")])
        self.addCleanup(self.c.parar)

    def test_limites(self):
        self.c.atualizar()
        self.assertTrue(ate(lambda: self.c.limites, 15))
        self.assertEqual([(l["rotulo"], l["porcento"], l["nivel"]) for l in self.c.limites],
                         [("5 horas", 42, "normal"), ("Semana", 81, "warning"), ("Semana · Opus", 12, "normal")])
        self.assertEqual((lerLimites(None), lerLimites({"rate_limits": None})), ([], []))

    def test_conversa_parar_e_continuar(self):
        self.assertIsNone(self.c.enviar("olá"))
        self.assertTrue(ate(lambda: self.respostas == ["Você disse: olá"], 15))
        self.assertIsNone(self.c.enviar("demore"))
        self.assertIn("ainda está respondendo", self.c.enviar("outra"))
        self.c.parar()
        self.assertFalse(self.c.ocupado)
        self.assertIsNone(self.c.enviar("voltei"))             # retoma a mesma sessão
        self.assertTrue(ate(lambda: len(self.respostas) == 2, 15))
        self.assertEqual(self.respostas[1], "Você disse: voltei (continuando)")

    def test_recentes_e_continuar(self):
        from model.ia import claude_local
        raiz = Path(tempfile.mkdtemp())
        pasta = raiz / "meu_projeto"; pasta.mkdir()
        registro = raiz / "app" / "claude_x" / "claude-code-sessions" / "a" / "b"; registro.mkdir(parents=True)
        (registro / "local_1.json").write_text(json.dumps({"cliSessionId": "abc", "cwd": str(pasta), "title": "Criar a ilha",
                                                         "lastActivityAt": 2000}), encoding="utf-8")
        (registro / "local_2.json").write_text(json.dumps({"cliSessionId": "velha", "cwd": str(pasta), "title": "Arquivada",
                                                         "isArchived": True}), encoding="utf-8")
        proj = raiz / "projetos" / "x"; proj.mkdir(parents=True)
        (proj / "def.jsonl").write_text(json.dumps({"type": "user", "cwd": str(pasta), "message": {"content": "(voz) oi tudo bem"}}) + "\n",
                                        encoding="utf-8")
        (registro / "local_3.json").write_text("[1]", encoding="utf-8")          # fora do formato: ignora, sem derrubar a lista
        (proj / "ghi.jsonl").write_bytes(b"\xff\xfe{")
        (proj / "abc.jsonl").write_text("", encoding="utf-8")       # a do app não aparece duas vezes
        lista = claude_local.recentes(app=raiz / "app", projetos=raiz / "projetos")
        self.assertEqual([(c["id"], c["titulo"], c["app"]) for c in sorted(lista, key=lambda c: c["id"])],
                         [("abc", "Criar a ilha", True), ("def", "oi tudo bem", False)])
        self.assertIn("não achei", self.c.continuar("nenhuma", lista))
        self.assertIsNone(self.c.continuar("abc", lista))
        self.assertEqual(self.c.resumo()["conversa"], "Criar a ilha")
        self.assertIsNone(self.c.enviar("seguimos"))
        self.assertTrue(ate(lambda: self.respostas, 15))
        self.assertEqual(self.respostas[0], "Você disse: seguimos (continuando) (cópia de abc em meu_projeto)")
        self.c.parar()
        self.assertIsNone(self.c.enviar("e agora"))                  # depois da cópia, continua nela, sem copiar de novo
        self.assertTrue(ate(lambda: len(self.respostas) == 2, 15))
        self.assertEqual(self.respostas[1], "Você disse: e agora (continuando)")
        self.c.novaConversa()
        self.assertEqual(self.c.resumo()["conversa"], "")

    def test_senha_nao_vai_para_o_claude(self):
        self.assertIsNone(self.c.enviar("(voz) minha senha é Abc@12345, guarda"))
        self.assertTrue(ate(lambda: self.respostas))
        self.assertNotIn("Abc@12345", self.respostas[0])          # o claude falso repete o que recebeu
        self.assertIn("[segredo que ficou neste PC]", self.respostas[0])
        self.c._livre.wait(15)
        self.assertNotIn("Abc@12345", self.c.perguntar("a senha é Abc@12345"))

    def test_permissao_passa_pela_ilha(self):
        from test_ilha import IlhaFalsa
        ilha = IlhaFalsa(self.ponte.arquivo, chave=self.ponte.ambiente("ilha")[CHAVE_DA_JANELA])
        self.addCleanup(ilha.fechar)
        ilha.esperar("OK")
        for decisao, esperado in (("permitir", "Tem 3 arquivos."), ("negar", "Você negou, então não olhei.")):
            self.c.enviar("liste o arquivo")
            p = ilha.esperar("PEDIDO")
            self.assertEqual((p["titulo"], p["descricao"]), ("O Claude quer usar Bash", "dir"))
            ilha.enviar("RESPONDER", {"id": p["id"], "decisao": decisao})
            self.assertTrue(ate(lambda: self.respostas and self.respostas[-1] == esperado, 15))


@unittest.skipUnless(modelos.prontos() and not ControladorVoz.faltaInstalar(), "arquivos de voz não baixados")
class TesteAudioDeVerdade(unittest.TestCase):
    def test_a_voz_do_agente_e_entendida_pela_escuta(self):
        import numpy as np
        sintetizar = fala.carregar()
        ouvidos = []
        e = escuta.Escuta(lambda t, s: ouvidos.append(t))
        e.iniciar(comMicrofone=False)
        self.addCleanup(e.parar)
        for frase in ("Djárvis, que horas são agora?", "Obrigado, era só isso."):
            amostras, taxa = sintetizar(frase)
            x = np.arange(0, len(amostras), taxa / escuta.TAXA)
            som = np.interp(x, np.arange(len(amostras)), amostras).astype("float32")
            e.entregar(np.concatenate([np.zeros(8000, "float32"), som, np.zeros(24000, "float32")]))
        self.assertTrue(ate(lambda: len(ouvidos) == 2, 60), ouvidos)
        self.assertEqual(chamou(ouvidos[0], "Jarvis"), "que horas são agora")
        self.assertIn("era só isso", ouvidos[1].lower())


if __name__ == "__main__":
    unittest.main()
