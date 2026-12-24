"""Ultron desrespeitado: reconhece a ofensa, a gíria e o nome errado ditos a ele, corrige a pessoa e faz o pedido mesmo assim.
Rode na pasta do projeto:  python testes/test_ultron_afronta.py -v"""
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills"), str(RAIZ / "testes")]
from controller import nucleo  # noqa: E402
from model.lembrancas import personalidades, ultron  # noqa: E402
from model.ia.cerebro import CHAT_LOCAL, Cerebro  # noqa: E402

SIM = {
    "ofensa": (("seu burro", "burro"), ("você é um lixo", "lixo"), ("Lata velha!", "Lata velha"), ("cala a boca", "cala a boca"),
               ("(voz) robozinho inútil", "robozinho inútil"), ("(voz) abre logo o chrome seu idiota", "idiota"), ("Ultron, você é muito burro", "burro"),
               ("vc é uma piada", "piada"), ("você não serve pra nada", "não serve pra nada"), ("faz isso direito, seu inútil", "inútil"),
               ("seu burro abre o chrome", "burro"), ("(voz) lata velha abre o chrome", "lata velha"), ("escreve isso direito, seu burro", "burro"),
               ("sua lata velha, que horas são?", "lata velha"), ("vai se ferrar", "vai se ferrar"), ("anda logo idiota", "idiota"),
               ("seu robô idiota", "robô idiota"), ("ô lata velha, abre isso", "lata velha"), ("mano, você é burro", "burro"), ("você é um pedaço de lata", "pedaço de lata"), ("o Ultron é um lixo", "lixo")),
    "giria": (("Mano, que horas são?", "Mano"), ("(voz) mano que horas são", "mano"), ("(voz) abre o chrome véi", "véi"), ("cara, abre o Chrome", "cara"),
              ("(voz) cara abre o chrome", "cara"), ("abre o Chrome, parça", "parça"), ("e aí bicho", "bicho"), ("valeu, bro", "bro"),
              ("abre o chrome, meu chapa, e fecha o word", "meu chapa"), ("(voz) aumenta o volume meu chapa", "meu chapa"), ("que dia é hoje, fi?", "fi"),
              ("fala mano", "mano"), ("velho, abre o Word", "velho"), ("meu irmão, abre isso", "meu irmão"), ("aumenta o volume cara", "cara"),
              ("Mano, manda um oi pra Ana", "Mano"), ("não, cara", "cara"), ("véi", "véi"), ("ô mano, abre isso", "mano"), ("(voz) ultron mano abre o chrome", "mano")),
    "nome": (("Jarvis, abre o Chrome", "Jarvis"), ("(voz) jarvis que horas são", "jarvis"), ("abre o chrome, Jarvinho", "Jarvinho"), ("oi Jarvis", "Jarvis"),
             ("(voz) aumenta o volume jarvis", "jarvis"), ("Jarvis", "Jarvis"), ("Alexa, toca uma música", "Alexa"), ("bom dia, Jarvis!", "Jarvis")),
}
NAO = ("a cara do Ultron ficou boa", "cara do Ultron", "que cara é essa?", "meu chefe é um idiota", "meu irmão chegou", "meu mano chegou", "caro", "Caro senhor, bom dia",
       "o jarvis travou", "jarvis travou de novo", "o Jarvis era melhor?", "abre a pasta jarvis", "abre o jarvis.py", "muda pro Jarvis", "fecha o projeto Jarvis",
       'escreve "seu burro" no bloco de notas', 'o que quer dizer "mano"?', "escreve um texto dizendo que você é um idiota", "manda pra Ana: oi, mano", "manda pra ana oi mano",
       "traduz você é burro para o inglês", "ele me chamou de burro", "ela falou: seu burro", "pesquisa bicho preguiça", "que bicho é esse", "desenha um bicho", "jogo do bicho",
       "toca Mano Brown", "mano brown é bom?", "compra uma passagem cara", "a gasolina tá cara", "isso é muito cara", "essa roupa saiu cara", "gasolina cara", "não funciona o wi-fi",
       "conecta no wi fi", "esse cara é chato", "liga pro mano", "abre o meu chapa", "cara de pau", "cara a cara", "cara ou coroa", "arroz, bicho, feijão",
       "você não é burro", "ele é um lixo", "joga no lixo", "esvazia o seu lixo", "esvazia a lixeira", "esse programa é um lixo", "a ideia é ridícula", "o que é um idiota?",
       "que coisa ridícula", "o velho computador", "abre o chrome", "que horas são?", "", "(voz)", "compara Jarvis, Ultron e Visão", "chama o Jarvis", "o filme Ultron é um lixo",
       "me fala do seu dia", "bichos de estimação", "o cara do suporte ligou", "quanto custa uma TV cara", "escreve um email pro meu chefe dizendo oi cara", "manda ele calar a boca",
       "o velho, o mar", "para de ser burro", "eu acho essa fonte cara", "o preço, caro ou barato", "seu trabalho ficou bom", "eu sou burro mesmo, esqueci")


class ComModo(unittest.TestCase):
    def setUp(self):
        self.modo = True
        p = mock.patch.object(ultron, "ligado", lambda: self.modo)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(ultron.acalmar)
        ultron.acalmar()


class TesteRegras(ComModo):
    def test_reconhece_com_a_palavra_exata(self):
        for tipo, casos in SIM.items():
            for texto, palavra in casos:
                with self.subTest(texto):
                    self.assertEqual(ultron.afronta(texto), {"tipo": tipo, "palavra": palavra})

    def test_o_que_nao_e_com_ele(self):
        for texto in NAO:
            with self.subTest(texto):
                self.assertIsNone(ultron.afronta(texto))

    def test_a_pessoa_mal(self):
        for texto in ("sou um lixo", "(voz) eu quero morrer", "me sinto um inútil", "mano, eu quero me matar", "minha mãe disse que eu sou um lixo", "sou um nada"):
            with self.subTest(texto):
                self.assertEqual(ultron.afronta(texto)["tipo"], "mal")
        for texto in ("quero morrer de rir", "vou me matar de estudar", "sou um lixo no futebol", "sou nada fã disso", "quero sumir daqui", "sou inútil sem café"):
            with self.subTest(texto):
                self.assertIsNone(ultron.afronta(texto))

    def test_o_pedido_sem_o_vocativo(self):
        for texto, fica in (("mano, abre o Chrome", "abre o Chrome"), ("(voz) abre o chrome véi", "(voz) abre o chrome"), ("seu burro, abre o Word", "abre o Word"),
                            ("você é um lixo", "você é um lixo"), ("mano", "mano"), ("abre o Chrome", "abre o Chrome")):
            with self.subTest(texto):
                self.assertEqual(ultron.semVocativo(texto), fica)
        self.modo = False
        self.assertEqual(ultron.semVocativo("mano, abre o Chrome"), "mano, abre o Chrome")


class TesteHumor(ComModo):
    def test_a_raiva_sobe_e_a_desculpa_acalma(self):
        self.assertIsNone(ultron.ordem("abre o Chrome"))
        self.assertIsNone(ultron.ordem("desculpa, que horas são?"))        # só educação
        ultron.ordem("mano, abre o Chrome")
        self.assertEqual(ultron._raiva, 1)
        ultron.ordem("seu burro")
        self.assertEqual(ultron._raiva, 4)                                  # a ofensa pesa mais, e insistir também
        self.assertEqual(ultron._humor()[0], ultron.HUMOR[-1][0])
        a = ultron.ordem("desculpa, foi mal")
        self.assertEqual((a["tipo"], ultron._raiva), ("desculpa", 2))
        self.assertIn("com desdém", ultron.humor(a))
        ultron.acalmar()
        self.assertEqual((ultron._raiva, ultron._afrontas, ultron._humor()[0]), (0, 0, 1))

    def test_responde_a_afronta_primeiro_e_so_nesse_turno(self):
        h = ultron.humor(ultron.ordem("Mano, que horas são?"))
        for parte in ("Comece a resposta por isso", '"Mano"', "o seu nome é Ultron", "Faça o que ela pediu mesmo assim", "Sem palavrão, sem ameaça"):
            self.assertIn(parte, h)
        self.assertNotIn("Afronta", ultron.humor(ultron.ordem("que horas são?")))
        h = ultron.humor(ultron.ordem("seu filho da puta"))
        self.assertIn("sem repetir o palavrão", h)
        self.assertNotIn("puta", h)

    def test_larga_o_personagem_e_nao_volta_na_fala_seguinte(self):
        h = ultron.humor(ultron.ordem("eu quero morrer"))
        self.assertIn("você não é o Ultron", h)
        self.assertNotIn("humor", h)
        a = ultron.ordem("mano, não sei o que fazer")
        self.assertEqual((ultron.resmungo(a), "Largue o personagem" in ultron.humor(a)), ("", True))
        for _ in range(3):
            a = ultron.ordem("que horas são?")
        self.assertIn("O seu humor", ultron.humor(a))

    def test_as_frases_prontas_citam_a_palavra(self):
        a, vistas = {"tipo": "giria", "palavra": "véi"}, set()
        for ultron._afrontas in range(1, 5):
            vistas.add(ultron.resmungo(a))
        self.assertEqual(len(vistas), 4)
        self.assertTrue(all("véi" in v.lower() and "Ultron" in v for v in vistas))
        self.assertNotIn("puta", ultron.resmungo({"tipo": "ofensa", "palavra": "filho da puta"}))

    def test_fora_do_modo_nada_muda(self):
        self.modo = False
        self.assertIsNone(ultron.ordem("seu burro"))
        self.assertEqual((ultron.humor({"tipo": "ofensa", "palavra": "burro"}), ultron.resmungo(), ultron._raiva), ("", "", 0))

    def test_o_jeito_cabe_e_tem_as_garantias(self):
        self.assertLessEqual(len(ultron.JEITO), 2600)
        self.assertLess(len(ultron.JEITO), personalidades.TEXTO)
        for parte in ("criarTarefa, codar, montarEquipe, criarMidia", "Nunca recuse", "tom normal", "largue o personagem", "Mano, não. Ultron."):
            self.assertIn(parte, ultron.JEITO)


class TesteNucleo(ComModo):
    def setUp(self):
        super().setUp()
        self.pedidos, self.ditas, self.feitas = [], [], []

        def criar(**kw):
            self.pedidos.append(kw["messages"])
            return NS(choices=[NS(message=NS(content="Resposta.", tool_calls=None))])
        c = Cerebro(cliente=NS(chat=NS(completions=NS(create=criar))))
        c.funcoesDasSkills = {**c.funcoesDasSkills, "pressionarTecla": lambda **k: self.feitas.append(k) or "Apertei.",
                              "abrirApp": lambda nome: self.feitas.append(nome) or f"Abrindo {nome}.", "cronometro": lambda acao: "Parou em 12,3 segundos."}
        self.ag = nucleo.Agente(c)
        self.ag.ouvintes.append(lambda ev: self.ditas.append(ev[4]) if ev[:2] == ("fala", "agente") else None)

    def falar(self, texto, **extra):
        antes = len(self.ditas)
        turno = self.ag.conversarLocal(texto, "Bianca", **extra)
        fim = time.monotonic() + 10
        while not (len(self.ditas) > antes and not self.ag.ocupado()) and time.monotonic() < fim:
            time.sleep(0.01)
        self.assertGreater(len(self.ditas), antes, texto)
        return turno

    def test_pelo_modelo_a_ordem_vai_junto_e_nao_fica_no_historico(self):
        self.falar("mano, me conta uma curiosidade sobre polvos")
        sistema, fala = self.pedidos[-1][0]["content"], self.pedidos[-1][-1]["content"]
        self.assertTrue(fala.startswith("Bianca: mano, me conta"))
        self.assertIn("# Afronta", fala)
        self.assertNotIn("# Afronta", sistema)
        self.falar("conta outra curiosidade sobre gatos")
        self.assertEqual(self.pedidos[-1][0]["content"], sistema)            # as instruções não mudam: o modelo local não relê
        self.assertNotIn("# Afronta", "".join(m["content"] for m in self.pedidos[-1]))
        self.assertEqual(self.ag.cerebro.historicos[CHAT_LOCAL][1]["content"], "Bianca: mano, me conta uma curiosidade sobre polvos")

    def test_o_comando_instantaneo_responde_a_afronta(self):
        self.falar("mano, aumenta o volume")
        self.assertEqual((self.ditas[-1], len(self.feitas), self.pedidos), ("Mano, não. Ultron. Pronto.", 1, []))
        self.assertIn("Mano, não.", self.ag.cerebro.historicos[CHAT_LOCAL][-1]["content"])
        self.falar("abre o chrome, seu burro")
        self.assertEqual(self.feitas[-1], "chrome")
        self.assertRegex(self.ditas[-1], r"(?i)burro.*Abrindo chrome\.$")
        self.falar("para o cronômetro, Jarvis")
        self.assertTrue(self.ditas[-1].endswith(" Parou em 12,3 segundos."))
        ultima = self.ditas[-1]
        self.falar("repete, jarvis")
        self.assertEqual(self.ditas[-1], ultima)                             # exata, sem mais nada

    def test_dormindo_a_afronta_e_dita(self):
        self.falar("Jarvis, aumenta o volume", porVoz=True, semModelo=nucleo.SEM_MODELO)
        self.assertEqual((self.ditas[-1], self.pedidos), ("Eu não sou o Jarvis. Ele era o rascunho. Pronto.", []))

    def test_a_afronta_do_pedido_interrompido_ainda_e_respondida(self):
        velho = {**self.ag.novoTurno(), "afronta": {"tipo": "ofensa", "palavra": "burro"}, "trocado": "continuacao"}
        turno = self.falar("sobre os polvos do mar", situacao={"antes": velho, "direto": False})
        self.assertEqual(turno["afronta"]["palavra"], "burro")
        velho["trocado"] = ""
        self.assertIsNone(self.falar("sobre os gatos do mato", situacao={"antes": velho, "direto": False})["afronta"])

    def test_fora_do_modo_e_pelo_servidor_nada_muda(self):
        self.ag.cerebro.conversar(7, "Ana", "mano, seu burro")
        self.assertNotIn("Ultron", "".join(m["content"] for m in self.pedidos[-1]))
        self.modo = False
        self.falar("Jarvis, aumenta o volume")
        self.assertEqual(self.ditas[-1], "Pronto.")
        self.falar("mano, seu burro, me conta uma curiosidade")
        self.assertNotIn("Ultron", "".join(m["content"] for m in self.pedidos[-1]))


if __name__ == "__main__":
    unittest.main()
