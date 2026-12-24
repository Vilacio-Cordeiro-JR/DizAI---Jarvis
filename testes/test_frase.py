"""Testes das respostas naturais: a frase do modelo em uso, as prontas quando ele não pode, e o cartão do que ficou pronto.
Modelo falso: não usa a internet, a placa de vídeo nem a voz.   Rode na pasta do projeto:  python testes/test_frase.py -v"""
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
sys.path[:0] = [str(AGENTE), str(AGENTE / "skills")]
for var in ("API_KEY", "API_URL", "MODELO"):
    os.environ[var] = ""

from controller import cartoes  # noqa: E402
from controller.controlador_ilha import ControladorIlha  # noqa: E402
from controller.nucleo import CHAT_LOCAL, Agente  # noqa: E402
from model.ia import frase  # noqa: E402
from model.lembrancas import memoria_base, ultron  # noqa: E402
from model.ia.cerebro import Cerebro  # noqa: E402


def ate(condicao, espera=5):
    fim = time.monotonic() + espera
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.01)
    return False


class Modelo:
    """Responde o que o teste mandar: texto, erro ou função()."""
    def __init__(self, *respostas):
        self.respostas, self.pedidos = list(respostas), []
        self.chat = NS(completions=NS(create=self._criar))

    def _criar(self, model, messages, **k):
        self.pedidos.append(messages[-1]["content"])
        r = self.respostas.pop(0) if self.respostas else "Certo."
        r = r() if callable(r) else r
        if isinstance(r, Exception):
            raise r
        return NS(choices=[NS(message=NS(content=r, tool_calls=None))])


class TesteConfere(unittest.TestCase):
    def test_limpa_o_que_nao_e_fala(self):
        self.assertEqual(frase.limpar('<think>hm</think>\n"**Zap** aberto."'), "Zap aberto.")
        self.assertEqual(frase.limpar("Jarvis: Aí está."), "Aí está.")
        self.assertEqual(frase.limpar("Uma frase. " + "b" * 200), "Uma frase.")
        self.assertEqual(frase.limpar("c" * 500), "")

    def test_so_passa_o_que_bate_com_o_que_aconteceu(self):
        for dita, fato, extra, certo in (
                ("Agora são 14h05.", "São 14:05.", {"exato": True}, True), ("São duas e cinco.", "São 14:05.", {"exato": True}, False),
                ("São 14:06.", "São 14:05.", {"exato": True}, False), ("Terminei em 3 minutos.", "Terminei.", {}, False),
                ("Não consigo abrir o WhatsApp.", "feito", {}, False), ("Desculpe, sou só uma IA.", "feito", {}, False),
                ("Vou abrir o zap.", "feito", {}, False), ("Zap aberto.", "feito", {"pedido": "abre o zap"}, True), ("...", "feito", {}, False),
                ("Não consegui o relatório.", "Falhou: relatório.", {"negativo": True}, True), ("Vou te contar, ouvir é bom.", "Quer ouvir?", {"pergunta": True}, False),
                ("Agora é o Gemini.", "o Gemini", {"exige": ["Gemini"]}, True), ("Troquei, o gemido.", "o Gemini", {"exige": ["Gemini"]}, False)):
            self.assertEqual(frase.confere(dita, fato, **extra), certo, dita)

    def test_as_prontas_nao_repetem_seguidas(self):
        for f in ("abrirWhatsapp", "abrirApp", "outra"):
            ditas = [frase.pronta(f) for _ in range(20)]
            self.assertTrue(all(a != b for a, b in zip(ditas, ditas[1:])))


class TesteFrase(unittest.TestCase):
    def nova(self, *respostas, nuvem=False):
        self.modelo = Modelo(*respostas)
        c = Cerebro(cliente=self.modelo)
        f = frase.Frase(c, lambda: nuvem)
        f.simular = True
        return f

    def test_uma_chamada_so_e_varia(self):
        f = self.nova("O zap está na tela.", "Zap aberto de novo.")
        self.assertEqual(f.fazer("O pedido foi atendido.", "abre o zap"), "O zap está na tela.")
        self.assertIn('"abre o zap"', self.modelo.pedidos[0])
        f.fazer("O pedido foi atendido.", "abre o zap")
        self.assertNotIn("na tela", self.modelo.pedidos[1])          # o modelo local copiava as frases de antes
        self.assertEqual(len(self.modelo.pedidos), 2)

    def test_frase_repetida_e_pedida_mais_uma_vez(self):
        f = self.nova("Zap aberto.", "Zap aberto!", "Aí está o zap.", "Zap aberto.", "Zap aberto.")
        self.assertEqual([f.fazer("feito", "abre o zap") for _ in range(3)], ["Zap aberto.", "Aí está o zap.", ""])
        self.assertEqual(len(self.modelo.pedidos), 5)

    def test_um_aviso_fala_do_assunto_dele(self):
        fato = "Terminei “Relatório de vendas”. Subiram 12%."
        self.assertFalse(frase.confere("Zap já abriu, tudo pronto pra você.", fato))
        self.assertTrue(frase.confere("O relatório está aí: alta de 12%.", fato))

    def test_sem_modelo_erro_ou_demora_devolve_vazio(self):
        self.assertEqual(self.nova(OSError("caiu")).fazer("x", "abre"), "")
        inicio = time.monotonic()
        self.assertEqual(self.nova(lambda: time.sleep(2) or "Tarde.").fazer("x", "abre", limite=0.2), "")
        self.assertLess(time.monotonic() - inicio, 1.5)
        self.assertEqual(self.nova(lambda: time.sleep(1) or "Tarde.").fazer("x", "abre", desistir=lambda: True), "")
        f = self.nova("Oi.")
        f.cerebro.modo = "local"
        for estado in ("pausado", "dormindo"):
            f.cerebro.repouso.estado = estado
            self.assertEqual(f.fazer("x", "abre", acordar=False), "", estado)
        self.assertEqual(self.modelo.pedidos, [])

    def test_a_nuvem_so_sabe_o_que_pode(self):
        f = self.nova("Ficou pronto.", "Ficou pronto.", nuvem=True)
        f.cerebro.reserva = lambda: (self.modelo, "nuvem")
        f.fazer("Terminei “Exame da Ana”. Deu positivo.")
        self.assertNotIn("Ana", self.modelo.pedidos[0])
        self.assertNotIn("positivo", self.modelo.pedidos[0])
        f.fazer("O Claude terminou: segredo.", naNuvem="O Claude terminou.")
        self.assertIn("O Claude terminou.", self.modelo.pedidos[1])
        self.assertNotIn("segredo", self.modelo.pedidos[1])
        f.cerebro.reserva = lambda: None
        self.assertEqual(f.fazer("x"), "")

    def test_senhor_ou_senhora_so_se_a_memoria_base_disser(self):
        f = self.nova("Zap aberto, senhora.", "Aí está o zap.", "Zap na tela, senhora.", "Abri, senhora.")
        self.assertEqual(f.fazer("feito", "abre o zap"), "Aí está o zap.")          # pede mais uma vez
        self.assertIn("Não chame a pessoa de senhor", self.modelo.pedidos[0])
        self.assertEqual(f.fazer("feito", "abre o zap"), "")                         # insistiu: a pronta
        base = f.cerebro.base = memoria_base.MemoriaBase(Path(tempfile.mkdtemp()) / "base.json", nome=lambda: "Ana")
        base.escrever("pessoa", "Ana gosta de café.\nAna quer ser chamada de senhora.")
        self.modelo.respostas = ["O zap está aí, senhora."]
        self.assertEqual(f.fazer("feito", "abre o zap"), "O zap está aí, senhora.")
        self.assertIn("Ana quer ser chamada de senhora.", self.modelo.pedidos[-1])
        self.assertNotIn("café", self.modelo.pedidos[-1])
        f.naNuvem, f.cerebro.reserva = (lambda: True), lambda: (self.modelo, "nuvem")
        f.fazer("feito", "abre o zap")
        self.assertNotIn("Ana", self.modelo.pedidos[-1])                             # o bloco dela não sai do PC

    def test_o_ultron_varia_o_exemplo(self):
        f = self.nova(*(f"Aberto {letra}." for letra in "abcdefghijkl"))
        with mock.patch.object(ultron, "ligado", lambda: True):
            for _ in range(12):
                f.fazer("feito", "abre o zap")
        exemplos = [[l for l in p.splitlines() if frase.EXEMPLO.match(l)] for p in self.modelo.pedidos]
        self.assertTrue(all(len(e) == 1 for e in exemplos), exemplos)
        self.assertEqual(len({e[0] for e in exemplos}), 4)
        self.assertLessEqual(sum("Não se acostume" in p for p in self.modelo.pedidos), 4)          # antes, em todos
        self.assertTrue(all("autoritário" in p and "No tom de" in p for p in self.modelo.pedidos))  # o tom é o mesmo

    def test_leva_a_personalidade(self):
        f = self.nova("Aberto. Patético.")
        with mock.patch.object(ultron, "ligado", lambda: True):
            f.fazer("feito", "abre o zap", afronta={"tipo": "giria", "palavra": "mano"})
        self.assertIn("Você é o Ultron", self.modelo.pedidos[0])
        self.assertIn("# Afronta", self.modelo.pedidos[0])


class ComIlha(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        self.modelo = Modelo()
        self.ag = Agente(cerebro=Cerebro(cliente=self.modelo))
        self.ag.nome = "Jarvis"
        config = {"servidor": {"nome": "Jarvis", "host": "127.0.0.1", "porta": 1}, "ilha": {"ativa": False, "usuario": "Bianca"}, "voz": {},
                  "jogos": {"pausar": False}, "memoria": {"aprender": False}}
        self.c = ControladorIlha(self.ag, config, arquivo=self.pasta / "ponte.json")
        self.ag.frase.simular = True
        self.aberto = "Abrindo o WhatsApp na ilha."
        self.ag.cerebro.funcoesDasSkills = {"abrirWhatsapp": lambda: self.aberto, "pressionarTecla": lambda **k: "Apertei."}

    def falas(self):
        return [f for f in self.c.falas if f["quem"] == "agente"]

    def pedir(self, texto):
        antes = len(self.falas())
        self.ag.conversarLocal(texto, "Bianca")
        self.assertTrue(ate(lambda: len(self.falas()) > antes))
        return self.falas()[-1]["texto"]


class TesteConversa(ComIlha):
    def test_abre_o_zap_com_a_frase_do_modelo(self):
        self.modelo.respostas = ["Seu zap está na tela, Bianca.", "De novo o zap. Aí está."]
        self.assertEqual(self.pedir("abre o zap"), "Seu zap está na tela, Bianca.")
        self.assertEqual(self.pedir("abre o zap"), "De novo o zap. Aí está.")
        self.assertIn("Seu zap está na tela", str(self.ag.cerebro.historicos[CHAT_LOCAL]))

    def test_modelo_fora_varia_as_prontas(self):
        self.modelo.respostas = [OSError("caiu")] * 6
        ditas = [self.pedir("abre o zap") for _ in range(6)]
        self.assertGreater(len(set(ditas)), 1)
        self.assertTrue(set(ditas) <= set(frase.PRONTAS["abrirWhatsapp"]))

    def test_erro_do_whatsapp_sai_exato_e_nao_vai_ao_modelo(self):
        self.aberto = "O WhatsApp da ilha está desligado."
        self.assertEqual(self.pedir("abre o zap"), self.aberto)
        self.assertEqual(self.modelo.pedidos, [])

    def test_outro_pedido_nao_espera_a_frase(self):
        solta = threading.Event()
        self.addCleanup(solta.set)
        self.modelo.respostas = [lambda: solta.wait(20) and "Tarde."]
        inicio = time.monotonic()
        self.ag.conversarLocal("abre o zap", "Bianca")
        self.assertTrue(ate(lambda: self.modelo.pedidos))
        self.ag.conversarLocal("aumenta o volume", "Bianca")
        self.assertTrue(ate(lambda: len(self.falas()) == 2, 3))
        self.assertLess(time.monotonic() - inicio, 3)


class TesteCartao(ComIlha):
    TAREFA = {"id": 7, "titulo": "Relatório", "estado": "pronta", "destino": "claude", "resultado": "Vendas subiram 12%.\nTudo certo.", "pedido": "faz", "descricao": ""}

    def test_tarefa_chega_uma_vez_com_o_cartao(self):
        self.modelo.respostas = ["O relatório ficou pronto: vendas em alta de 12%."]
        self.c._tarefaAcabou(self.TAREFA)
        self.assertTrue(ate(self.falas))
        time.sleep(0.1)
        fala, = self.falas()
        self.assertEqual(fala["texto"], "O relatório ficou pronto: vendas em alta de 12%.")
        self.assertEqual((fala["cartao"]["estado"], fala["cartao"]["titulo"], fala["cartao"]["texto"]), ("pronto", "Relatório", self.TAREFA["resultado"]))
        self.assertIn("Vendas subiram 12%", str(self.ag.cerebro.historicos[CHAT_LOCAL]))         # a conversa sabe o resultado inteiro
        self.modelo.respostas = ["Certo."]
        self.pedir("abre o zap")
        self.assertNotIn("cartao", self.falas()[-1])                                            # o cartão não gruda na próxima

    def test_tarefa_que_falhou_e_sem_modelo(self):
        self.modelo.respostas = [OSError("caiu")]
        self.c._tarefaAcabou({**self.TAREFA, "estado": "falhou", "resultado": "Sem internet."})
        self.assertTrue(ate(self.falas))
        self.assertEqual((self.falas()[0]["texto"], self.falas()[0]["cartao"]["estado"]), ("Não consegui fazer “Relatório”.", "falhou"))

    def test_abrir_so_o_arquivo_do_cartao(self):
        alvo = self.pasta / "Lista. de compras.pdf"
        alvo.write_text("x")
        c = cartoes.doDocumento(f"Documento salvo em {alvo} e aberto na tela.")
        self.assertEqual([b["acao"] for b in c["botoes"]], ["CARTAO_ABRIR", "CARTAO_PASTA"])
        self.assertNotIn(str(alvo.parent), str(c["botoes"][0]["acao"]))
        abertos = []
        self.assertIsNone(cartoes.abrir(c["id"], abrirNoPc=abertos.append))
        self.assertIsNone(cartoes.abrir(c["id"], pasta=True, abrirNoPc=abertos.append))
        self.assertEqual(abertos, [alvo, alvo.parent])
        self.assertIn("antigo", cartoes.abrir("C:/Windows/system32/cmd.exe", abrirNoPc=abertos.append))
        alvo.unlink()
        self.assertIn("não está mais lá", cartoes.abrir(c["id"], abrirNoPc=abertos.append))
        self.assertIsNone(cartoes.doDocumento("Não fiz: faltou o texto."))


class TesteAvisoDoClaude(ComIlha):
    AVISO = {"origem": "claude", "conversa": "s1", "tipo": "Stop", "titulo": "O Claude terminou · site", "pasta": "site", "texto": "Terminei a página."}

    def setUp(self):
        super().setUp()
        self.a, self.agora = self.c.assistente, 1000.0
        self.a.relogio = self.a.avisos.relogio = lambda: self.agora
        self.a.recentes, self.a.presente = lambda n: [], lambda: False
        self.ag.cerebro.skills = [NS(nome="assistente", funcoes={}, erro=None, instrucoes="")]

    def test_uma_chegada_so_e_calada(self):
        self.assertTrue(self.a.chegou(self.AVISO))
        self.a.passo()
        self.assertEqual(self.falas(), [])                 # espera juntar
        self.agora += 7
        self.modelo.respostas = ["O Claude acabou a página do site."]
        self.a.passo()
        self.assertTrue(ate(self.falas))
        fala, = self.falas()
        self.assertEqual((fala["texto"], fala["cartao"]["texto"], self.ag.falaCalada), ("O Claude acabou a página do site.", "Terminei a página.", True))
        self.a.passo()
        self.assertEqual(self.a._lembrete(), "")           # já apareceu, e não pedia nada: não lembra de novo
        self.assertEqual(len(self.falas()), 1)

    def test_o_que_precisa_da_pessoa_ainda_e_lembrado(self):
        self.a.chegou({**self.AVISO, "texto": "Deu erro. Preciso de você."})
        self.agora += 7
        self.a.passo()
        self.assertTrue(ate(self.falas))
        self.assertIn("1 aviso", self.a._lembrete())

    def test_skill_desligada_aparece_como_antes(self):
        self.ag.cerebro.skills = []
        self.assertFalse(self.a.chegou(self.AVISO))
        self.assertFalse(self.a.chegou({**self.AVISO, "origem": "outro"}))


if __name__ == "__main__":
    unittest.main()
