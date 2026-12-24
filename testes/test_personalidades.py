"""As personalidades: guardar, editar, apagar, e qual vale agora.
Rode na pasta do projeto:  python testes/test_personalidades.py -v"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from controller.relogio import Relogio  # noqa: E402
from model.lembrancas import personalidades as P  # noqa: E402
from model.lembrancas import ultron  # noqa: E402
from model.ia.claude_local import ClaudeLocal  # noqa: E402
from voz.despedida import despedida  # noqa: E402


class Teste(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.arquivo = Path(tmp.name) / "personalidades.json"
        self.p = P.Personalidades(self.arquivo)
        for alvo, valor in (("atual", self.p), ("ativa", lambda: self.vale)):
            t = mock.patch.object(P, alvo, valor)
            t.start()
            self.addCleanup(t.stop)
        self.vale = P.JARVIS

    def test_criar_editar_apagar_e_continuar_no_disco(self):
        id = self.p.adicionar("  Tia  Benta ", "Fale como avó.", "Benta")
        self.assertEqual(id, "tia_benta")
        self.p.editar(id, texto="Fale como avó do sítio.")
        outra = P.Personalidades(self.arquivo)
        self.assertEqual(outra.ver(id), {"id": id, "nome": "Tia Benta", "texto": "Fale como avó do sítio.", "chamada": "Benta"})
        self.assertEqual([p["id"] for p in outra.lista()], ["jarvis", "ultron", id])
        outra.apagar(id)
        self.assertEqual(P.Personalidades(self.arquivo).ver(id)["id"], P.JARVIS)

    def test_ultron_se_edita_e_se_restaura_mas_nao_se_apaga(self):
        self.p.editar("ultron", nome="Outro", texto="Seja frio.")
        self.assertEqual((self.p.ver("ultron")["nome"], self.p.ver("ultron")["texto"]), ("Ultron", "Seja frio."))
        self.assertEqual([p["padrao"] for p in self.p.lista()], [True, False])
        self.p.restaurar("ultron")
        self.assertEqual(self.p.ver("ultron")["texto"], ultron.JEITO)
        self.p.editar("ultron", chamada="Robô")
        self.p.editar("ultron", texto=ultron.JEITO, chamada="Ultron")          # desfeito à mão: é a padrão de novo
        self.assertTrue(self.p.lista()[1]["padrao"])
        for id in ("jarvis", "ultron"):
            with self.assertRaises(ValueError):
                self.p.apagar(id)
        with self.assertRaises(ValueError):
            self.p.editar("jarvis", texto="x")

    def test_o_que_nao_entra(self):
        for dados in (("", "x"), ("Ana", " "), ("ULTRON", "x"), ("Ana", "x" * (P.TEXTO + 1)), ("Ana", "x", "oi")):
            with self.assertRaises(ValueError, msg=dados):
                self.p.adicionar(*dados)
        self.assertFalse(self.arquivo.exists())

    def test_o_jeito_que_vale(self):
        id = self.p.adicionar("Ana", "Fale como a Ana.")
        self.assertEqual(P.jeito("de sempre"), "de sempre")
        self.vale = id
        self.assertEqual((P.jeito("de sempre"), P.chamada()), ("Fale como a Ana.", ""))
        self.vale = "ultron"
        self.assertEqual((P.jeito("de sempre", 3), P.chamada()), (ultron.JEITO, "Ultron"))
        self.vale = "sumiu"
        self.assertEqual(P.jeito("de sempre"), "de sempre")

    def test_arquivo_travado_nao_atrapalha_a_conversa_nem_e_apagado(self):
        self.p.adicionar("Ana", "x")
        nova = P.Personalidades(self.arquivo)
        with mock.patch.object(P.disco, "ler", side_effect=PermissionError("OneDrive")):
            self.assertEqual(nova.ver("ana")["id"], P.JARVIS)
            with self.assertRaises(OSError):
                nova.adicionar("Bia", "y")
        self.assertEqual(nova.ver("ana")["nome"], "Ana")

    def test_a_conversa_com_o_claude_tambem_muda(self):
        c = ClaudeLocal(lambda a, d: None, self.arquivo.parent, self.arquivo.parent / "ponte.json", comando=["claude"])
        c.jeito, c._sessao, abertos = P.noClaude, "sessao-1", []

        def abrir():
            abertos.append(c._argumentos())
            c._processo = mock.Mock(poll=lambda: None)
        with mock.patch.object(c, "_abrir", abrir):
            for self.vale in ("jarvis", "jarvis", "ultron", "ultron", "jarvis"):
                self.assertIsNone(c.enviar("oi"))
                c.ocupado = False
        self.assertEqual(["Agora você é o Ultron" in a[a.index("--append-system-prompt") + 1] for a in abertos], [False, True, False])
        self.assertTrue(all("--resume" in a for a in abertos))              # é a mesma conversa

    def test_frases_fixas(self):
        with mock.patch.object(ultron, "ligado", lambda: True):
            self.assertEqual((ultron.dita("Oi! Pode falar."), despedida("valeu"), ultron.dita("Outra.")), ("Fale.", "Não estamos. Mas de nada.", "Outra."))
        self.assertEqual((ultron.dita("Oi! Pode falar."), despedida("valeu")), ("Oi! Pode falar.", "Tamo junto!"))

    def test_cada_relogio_tem_a_sua(self):
        ponte = mock.Mock()
        r = Relogio({"relogio": {"estilo": "ultron"}}, ponte)
        self.assertTrue(r.ultron())
        r.c["estilo"] = "reator"
        self.assertEqual((r.personalidade(), r.ultron()), ("jarvis", False))
        r.c["personalidades"]["reator"] = "ultron"
        self.assertTrue(r.ultron())
        r.c["personalidades"]["ultron"] = "sumiu"
        self.assertEqual(r.personalidadeDe("ultron"), "ultron")
        r.c["ativo"] = False
        self.assertEqual(r.personalidade(), "jarvis")
        self.assertEqual(Relogio({}, ponte).c["personalidades"], {})


if __name__ == "__main__":
    unittest.main()
