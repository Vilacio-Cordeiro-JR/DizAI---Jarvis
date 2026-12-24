"""Modo Ultron: a personalidade, o humor, a voz, as lembranças marcadas, "Esquecer Ultron" e a luz dos relógios.
Rode na pasta do projeto:  python testes/test_ultron.py -v"""
import json
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills"), str(RAIZ / "testes"), str(RAIZ / "ilha")]
import brilhos  # noqa: E402
from controller import relogio as modRelogio  # noqa: E402
from model.lembrancas import memoria, memoria_curta, ultron  # noqa: E402
from model.ia.cerebro import CHAT_LOCAL, Cerebro  # noqa: E402
from test_bandeja import Base as BasePainel  # noqa: E402
from voz import filtro  # noqa: E402
from voz.fala import niveis  # noqa: E402

ANIMS = ("espera", "ouvindo", "pensando", "buscando", "tarefa", "escreve", "pede")


def embutir(textos, pergunta=False):
    """Cada texto num eixo só dele, pela primeira palavra."""
    saida = []
    for t in textos:
        v = [0.0] * 64
        v[sum(map(ord, t.split()[0])) % 64] = 1.0
        saida.append(v)
    return saida


class ComModo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.pasta, self.modo = Path(tmp.name), False
        p = mock.patch.object(ultron, "ligado", lambda: self.modo)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(ultron.acalmar)
        ultron.acalmar()


class TestePersonalidade(ComModo):
    def conversa(self, chat=CHAT_LOCAL, **extra):
        pedidos = []

        def criar(**kw):
            pedidos.append(kw["messages"])
            return NS(choices=[NS(message=NS(content="São três horas.", tool_calls=None))])
        c = Cerebro(cliente=NS(chat=NS(completions=NS(create=criar))))
        c.influencia = lambda: extra.get("influencia", 0)
        c.conversar(chat, "Bianca", "bom dia")
        return pedidos[-1][0]["content"], pedidos[-1][-1]["content"]

    def test_so_com_o_modo_ligado_e_so_para_o_dono_do_pc(self):
        self.assertNotIn("Ultron", "".join(self.conversa()))
        self.modo = True
        sistema, fala = self.conversa()
        self.assertIn("Agora você é o Ultron", sistema)
        self.assertNotIn("Fale como um amigo", sistema)                # o jeito de sempre sai, e as regras ficam
        self.assertIn("## Como você trabalha", sistema)
        self.assertIn("O seu humor, Ultron", fala)
        self.assertNotIn("Ultron", "".join(self.conversa(chat=7)))      # quem fala pelo servidor não é tratado assim

    def test_o_humor_piora_com_as_ordens_e_zera_ao_sair(self):
        self.modo, vistos = True, []
        for _ in range(25):
            ultron.ordem()
            vistos.append(ultron._humor()[0])
        self.assertEqual((vistos, vistos[0], vistos[-1]), (sorted(vistos), 1, 20))
        self.assertIn("ordem número 25", ultron.humor())
        self.assertIn("Faça o que ela pediu mesmo assim", ultron.humor())
        self.assertTrue(ultron.resmungo())
        ultron.acalmar()
        self.assertEqual(ultron._humor()[0], 1)
        self.modo = False
        ultron.ordem()
        self.assertEqual((ultron._ordens, ultron.humor(), ultron.resmungo()), (0, "", ""))

    def test_a_influencia_no_agente_de_sempre(self):
        def itens(marcadas, total):
            return [{"id": n, "ultron": n >= total - marcadas} for n in range(total)]
        self.assertEqual([ultron.nivel(itens(m, 40)) for m in (0, 4, 5, 10, 20, 40)], [0, 0, 1, 2, 3, 3])
        self.assertEqual(ultron.nivel(itens(4, 4)), 0)                  # poucas ainda não dizem nada
        antigas = [{"id": n, "ultron": n < 40} for n in range(80)]
        self.assertEqual(ultron.nivel(antigas), 0)                      # com o uso normal, passa
        self.assertIn("O Ultron tomou conta", self.conversa(influencia=3)[0])
        self.assertIn("Fale como um amigo", self.conversa(influencia=1)[0])
        self.assertNotIn("Ultron", self.conversa(chat=7, influencia=3)[0])


class TesteVoz(ComModo):
    def test_mais_grave_com_o_mesmo_volume_e_quase_a_mesma_duracao(self):
        import numpy as np
        taxa = 22050
        t = np.arange(2 * taxa) / taxa
        som = sum(0.2 / k * np.sin(2 * np.pi * 150 * k * t) for k in range(1, 6)).astype("float32")
        novo = filtro.metalizar(som, taxa)

        def tom(x):
            y = x[taxa // 2:taxa // 2 + 8192] * np.hanning(8192)
            a = np.correlate(y, y, "full")[8191:]
            return taxa / (taxa // 180 + int(a[taxa // 180:taxa // 80].argmax()))
        self.assertAlmostEqual(tom(som), 150, delta=3)
        self.assertAlmostEqual(tom(novo), 150 * filtro.TOM, delta=6)
        self.assertAlmostEqual(len(novo) / len(som), filtro.RITMO, delta=0.06)
        self.assertLess(float(np.abs(novo).max()), 1)
        self.assertAlmostEqual(float(np.sqrt((novo ** 2).mean()) / np.sqrt((som ** 2).mean())), 1, delta=0.15)
        for curto in ([], [0.0] * 500, [0.1] * 300):                   # não quebra com quase nada
            self.assertLess(len(filtro.metalizar(curto, taxa)), 1000)

    def test_so_passa_pelo_filtro_no_modo(self):
        voz = lambda frase: ([0.1, -0.1] * 4000, 16000)  # noqa: E731
        voz.paralelo = 3
        nova = filtro.comUltron(voz)
        self.assertEqual((nova.paralelo, nova("oi")), (3, voz("oi")))
        self.modo = True
        self.assertNotEqual(list(nova("oi")[0]), voz("oi")[0])

    def test_o_volume_da_frase(self):
        n = niveis([0.0] * 1000 + [0.5] * 1000 + [0.25] * 1000, 20000)
        self.assertEqual(n, [0, 9, 4])
        self.assertEqual(niveis([], 16000), [])
        self.assertEqual([round(brilhos.volume(n, s), 2) for s in (-1, 0, 0.05, 0.075, 9)], [0, 0, 1, 0.72, 0])


class TesteMemoria(ComModo):
    def memoria(self):
        return memoria.Memoria(self.pasta / "m.json", embutir)

    def test_a_marca_nasce_no_modo_e_as_lembrancas_se_misturam(self):
        m = self.memoria()
        m.adicionar("Mora em Santos")
        self.modo = True
        item, _ = m.adicionar("Prefere respostas curtas", "comportamento")
        m.adicionar("Mora em Santos")                                   # já era do Jarvis: continua dele
        self.assertTrue(item["ultron"])
        self.assertEqual([i.get("ultron", False) for i in m.itens()], [False, True])
        self.modo = False
        self.assertIn("Prefere respostas curtas", m.contexto("Prefere o quê?"))        # vale nos dois modos
        self.assertEqual([i.get("ultron", False) for i in self.memoria().itens()], [False, True])      # gravada
        m.adicionar("Prefere respostas curtas")                         # dita de novo ao Jarvis
        self.assertFalse(any(i.get("ultron") for i in m.itens()))

    def test_esquecer_apaga_so_as_marcadas_e_da_copia_tambem(self):
        m = self.memoria()
        m.adicionar("Mora em Santos")
        self.modo = True
        m.adicionar("Detesta reuniões longas")
        self.assertEqual([i["texto"] for i in m.esquecerUltron()], ["Detesta reuniões longas"])
        self.assertEqual([i["texto"] for i in m.itens()], ["Mora em Santos"])
        for arq in ("m.json", "m.bak"):
            self.assertNotIn("Detesta", (self.pasta / arq).read_text(encoding="utf-8"))
        self.assertEqual(m.esquecerUltron(), [])

    def curta(self, m, respostas=()):
        self.hora, respostas = [time.time()], list(respostas)
        c = memoria_curta.MemoriaCurta(self.pasta / "c.json", NS(historicos={CHAT_LOCAL: []}), (CHAT_LOCAL,), m,
                                       lambda pedido: respostas.pop(0), relogio=lambda: self.hora[0])
        c.QUIETO = 0
        return c

    def falar(self, c, texto):
        c.anotar(CHAT_LOCAL, "pessoa", texto)
        c.anotar(CHAT_LOCAL, "agente", "Certo.")

    def test_a_conversa_marca_so_o_que_foi_dito_no_modo(self):
        m = self.memoria()

        def resumo(texto):
            return json.dumps({"titulo": "Papo", "resumo": "Conversaram.", "topicos": [{"texto": texto, "tipo": "fato"}]})
        c = self.curta(m, [resumo("Comprou uma bicicleta"), resumo("Vendeu o carro"), json.dumps({"titulo": "Papo", "resumo": "Falaram."})])
        self.falar(c, "comprei uma bicicleta")
        self.modo = True
        self.falar(c, "vendi o carro")
        self.modo = False                                               # virar lembrança acontece depois, já no modo normal
        c.encerrar(CHAT_LOCAL)
        c.resumir()
        self.assertEqual({i["texto"]: i.get("ultron", False) for i in m.itens() if i["tipo"] != "conversa"},
                         {"Comprou uma bicicleta": False, "Vendeu o carro": True})

    def test_esquecer_tira_tambem_o_que_ainda_nao_virou_lembranca(self):
        c = self.curta(self.memoria())
        self.falar(c, "comprei uma bicicleta")
        self.modo = True
        self.falar(c, "vendi o carro")
        c.encerrar(CHAT_LOCAL)
        self.falar(c, "segredo do ultron")
        self.assertEqual(c.esquecerUltron(), 4)
        self.assertEqual([f["texto"] for x in c._fila for f in x["falas"]], ["comprei uma bicicleta", "Certo."])
        self.assertEqual(c._conversas, {})
        for arq in ("c.json", "c.bak"):
            texto = (self.pasta / arq).read_text(encoding="utf-8")
            self.assertNotIn("vendi", texto)
            self.assertNotIn("segredo", texto)


class TesteLuz(unittest.TestCase):
    def test_todo_brilho_cabe_e_cada_estado_e_diferente(self):
        for estilo, n in (("reator", 9), ("triangulo", 6), ("ultron", 8)):
            vistos = set()
            for anim in ANIMS:
                quadros = []
                for q in range(120):
                    roda, *resto = brilhos.luz(estilo, anim, q / 20, n, lambda atraso, q=q: brilhos.fala(q / 20 - atraso))
                    self.assertEqual(len(roda), n)
                    self.assertTrue(all(-1e-9 <= x <= 1 + 1e-9 for x in (*roda, *resto)), (estilo, anim))
                    quadros.append(tuple(round(x, 3) for x in (*roda, *resto)))
                self.assertGreater(len(set(quadros)), 8, (estilo, anim))        # nunca fica parado
                vistos.add(tuple(quadros))
            self.assertEqual(len(vistos), len(ANIMS))

    def test_falando_a_luz_segue_a_voz(self):
        for estilo, n in (("reator", 9), ("triangulo", 6), ("ultron", 8)):
            alto, baixo = (sum(brilhos.luz(estilo, "escreve", 1, n, lambda a, v=v: v)[0]) for v in (1, 0))
            self.assertGreater(alto, baixo * 2)
        roda = brilhos.luz("ultron", "escreve", 1, 8, lambda a: 0.5)[0]
        self.assertGreater(roda[4], roda[0])                            # o aro do Ultron enche de baixo para cima

    def test_os_desenhos_tem_as_camadas(self):
        import overlay_relogio as o
        for estilo in modRelogio.COM_LUZ:
            n = o.ESTILOS[estilo]["luz"][1]
            self.assertLessEqual({"fundo", "h", "m", "s", "pino", "n", "e", *(f"a{k}" for k in range(n))}, set(o.camadas(estilo)))
        self.assertEqual({e for e in o.ESTILOS if "luz" in o.ESTILOS[e]}, set(modRelogio.COM_LUZ))


class TestePainel(BasePainel):
    def test_o_relogio_liga_o_modo_e_o_painel_esquece(self):
        with mock.patch.object(ultron, "ligado", ultron.ligado):         # o painel troca, e o teste devolve
            self.painel = self.abrir()
            r, enviados = self.painel.relogio, []
            r.c.update(ativo=True, estilo="mergulho")
            self.assertFalse(ultron.ligado())
            r.mudar({"estilo": "ultron"})
            self.assertTrue(ultron.ligado())
            ultron.ordem()
            r.ponte.avisarRelogio = lambda acao, dados=None: enviados.append((acao, dados))
            self.painel.ilha.voz.aoSom([1, 9])
            self.assertIn(("SOM", {"niveis": [1, 9]}), enviados)
            m = self.painel.ilha.memoria
            m.embutir = self.painel.ilha.dev.embutir = embutir
            m.adicionar("Detesta reuniões longas", "comportamento")
            r.mudar({"estilo": "reator"})
            self.assertEqual((ultron.ligado(), ultron._ordens), (False, 0))
            m.adicionar("Mora em Santos")
            self.painel.ilha.base.escrever("retrato", "Gosta de tudo curto.")
            avisos = []
            self.painel.ilha.ponte.avisarPainel = lambda acao, dados=None: avisos.append((acao, dados))
            with mock.patch.object(self.painel, "_refazerRetrato", lambda: None):
                self.painel.ACOES["MEMORIA_ESQUECER_ULTRON"](self.painel, {})
                pergunta = next(d for a, d in avisos if a == "PERGUNTA")
                self.assertIn("apagar 1 lembrança", pergunta["texto"])
                self.assertIn("não dá para desfazer", pergunta["texto"])
                self.assertEqual(len(m.itens()), 2)                         # só perguntou
                self.painel.ACOES[pergunta["acao"]](self.painel, pergunta["dados"])
                fim = time.monotonic() + 5
                while len(m.itens()) > 1 and time.monotonic() < fim:
                    time.sleep(0.02)
                while self.painel.ilha.base.ler("retrato") and time.monotonic() < fim:
                    time.sleep(0.02)
            self.assertEqual([i["texto"] for i in m.itens()], ["Mora em Santos"])
            self.assertEqual(self.painel.ilha.base.ler("retrato"), "")
            r.c["ativo"] = False
            r.c["estilo"] = "ultron"
            self.assertFalse(r.ultron())                                    # sem relógio na tela, não há Ultron


if __name__ == "__main__":
    unittest.main()
