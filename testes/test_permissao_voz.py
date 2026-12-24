"""Responder por voz a um pedido de permissão: só "sim" ou só "não", e só o pedido que está esperando."""
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills")]
from controller import controlador_ilha  # noqa: E402
from controller.controlador_ilha import ControladorIlha  # noqa: E402


class PonteFalsa:
    def __init__(self):
        self.pedidos, self.respostas = {}, {}

    def temIlha(self):
        return True

    def pedir(self, dados, espera, id, cancelado):
        ev = self.pedidos[id] = threading.Event()
        ev.wait(espera)
        return self.respostas.get(id, "expirou")

    def responder(self, id, resposta):
        if id not in self.pedidos or id in self.respostas:
            return False
        self.respostas[id] = resposta
        self.pedidos[id].set()
        return True


class TestPermissaoPorVoz(unittest.TestCase):
    def novo(self, conversando=True, local=True):
        ditos = []
        c = SimpleNamespace(ponte=PonteFalsa(), voz=SimpleNamespace(conversando=conversando, vozLocal=lambda: local, dizer=lambda t, **k: ditos.append(t)), _pedidoPorVoz=None)
        for nome in ("_perguntar", "_respostaPorVoz"):
            setattr(c, nome, getattr(ControladorIlha, nome).__get__(c))
        c._lerPedido, c.SIM, c.NAO = ControladorIlha._lerPedido, ControladorIlha.SIM, ControladorIlha.NAO
        c.ponte.avisar = lambda *a: None
        return c, ditos

    def perguntar(self, c, falas):
        pedido = {"titulo": "O agente quer enviar uma mensagem", "descricao": "Para: Claude, o chat do projeto\n\nPode seguir."}
        resultado = []
        t = threading.Thread(target=lambda: resultado.append(c._perguntar(pedido, 3)))
        t.start()
        while not c._pedidoPorVoz:
            time.sleep(0.01)
        usadas = [c._respostaPorVoz(f) for f in falas]
        t.join()
        return resultado[0], usadas

    def test_sim_e_nao(self):
        c, ditos = self.novo()
        self.assertEqual(self.perguntar(c, ["pode mandar"]), (True, [True]))
        self.assertEqual(ditos[0], "Posso mandar para Claude, o chat do projeto: Pode seguir.? Responda sim ou não.")
        c, ditos = self.novo()
        self.assertEqual(self.perguntar(c, ["não, espera"]), (False, [True]))

    def test_com_a_voz_do_edge_so_diz_do_que_se_trata(self):
        c, ditos = self.novo(local=False)
        self.assertEqual(self.perguntar(c, ["sim"]), (True, [True]))
        self.assertEqual(ditos[0], "Preciso da sua permissão para mandar uma mensagem. O texto está na ilha. Responda sim ou não.")
        envio, uso = "O agente quer enviar uma mensagem", "O agente quer usar o PC"
        for titulo, descricao, motivo, trecho in (
                (envio, "Para: bia@exemplo.com\nDe: ana@exemplo.com\nAssunto: Segredo\n\nSegredo", "envia uma mensagem", "mandar um e-mail"),
                (envio, "digitar e apertar Enter:\nSegredo", "o Enter pode enviar a mensagem em 'Bia Segredo'", "mandar uma mensagem"),
                (uso, "Arquivar 1 e-mail(s):\n• Bia: Segredo", "muda a sua caixa de e-mail", "mexer no seu e-mail"),
                (uso, "digitar:\nSegredo", "o texto pode virar um comando", "permissão para digitar. O resto está na ilha")):
            dito = ControladorIlha._lerPedido({"titulo": titulo, "descricao": descricao, "motivo": motivo}, False)
            self.assertIn(trecho, dito)
            self.assertNotIn("Segredo", dito)
            self.assertNotIn("bia@", dito)
            self.assertIn("ilha", dito)
        self.assertEqual(ControladorIlha._lerPedido({"titulo": uso, "descricao": "atalho alt+f4"}, False), "Preciso da sua permissão para atalho alt+f4.")

    def test_eco_e_frase_confusa_nao_valem(self):
        c, ditos = self.novo()
        ok, usadas = self.perguntar(c, ["responda sim ou não", "e aí, tudo bem?", "sim"])
        self.assertTrue(ok)
        self.assertEqual(usadas, [True, True, True])
        self.assertEqual(ditos.count("Não entendi. Responda sim ou não, ou use a ilha."), 2)

    def test_sem_pedido_a_fala_segue_para_o_agente(self):
        c, _ = self.novo()
        self.assertFalse(c._respostaPorVoz("sim"))

    def test_fora_da_conversa_so_pela_ilha(self):
        c, ditos = self.novo(conversando=False)
        pedido = {"titulo": "x", "descricao": "abrir o Spotify"}
        threading.Thread(target=lambda: c._perguntar(pedido, 0.3)).start()
        time.sleep(0.1)
        self.assertFalse(c._respostaPorVoz("sim"))
        self.assertEqual(ditos, ["Preciso da sua permissão, na ilha."])
        time.sleep(0.3)


if __name__ == "__main__":
    unittest.main()
