"""A palavra que acorda o agente muda com a personalidade: com a Ultron valendo é "Ultron", e "Jarvis" sozinho não acorda.
Não usam microfone, alto-falante nem internet.
Rode na pasta do projeto:  python testes/test_palavra_que_acorda.py -v"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENTE))
sys.path.insert(0, str(AGENTE / "testes"))
for var in ("API_KEY", "API_URL", "MODELO"):
    os.environ[var] = ""

import test_sempre_ouvindo as so  # noqa: E402
import test_voz as tv  # noqa: E402
from controller import conversa, instantaneo  # noqa: E402
from model import configuracao  # noqa: E402
from model.lembrancas import personalidades, ultron  # noqa: E402
from voz import sentinela  # noqa: E402
from voz.despedida import RESPOSTA_VALEU, despedida  # noqa: E402
from voz.nome import chamou  # noqa: E402

# como o Whisper base escreveu a voz Faber dizendo "Ultron": (o que saiu, o que sobra depois do nome)
OUVIDAS = (
    ("Ultron, que horas são?", "que horas são"), ("Ultrão, como vai estar o tempo amanhã?", "como vai estar o tempo amanhã"),
    ("Ok Ultron, manda uma mensagem para Ana.", "manda uma mensagem para Ana"), ("Ultrong, fecha o calendário.", "fecha o calendário"),
    ("Ultrongo, você está aí.", "você está aí"), ("Ultrôm para.", "para"), ("Ultrum aumenta o volume.", "aumenta o volume"),
    ("Ultram, preciso de ajuda.", "preciso de ajuda"), ("Ultro, me lembra de beber água.", "me lembra de beber água"), ("UTRO.", ""),
    ("O tron, qual é a previsão para hoje?", "qual é a previsão para hoje"), ("e o tron, abre o bloco de notas.", "abre o bloco de notas"),
    ("e o trom.", ""), ("Altron, desliga o som.", "desliga o som"), ("E aí, Altrum, abre o bloco de notas", "abre o bloco de notas"),
    ("Outron desliga o som.", "desliga o som"), ("Atron, você está aí.", "você está aí"), ("Otrão.", ""))
COMUNS = (
    "Outro dia eu fui lá.", "outro", "Outro.", "Outra vez.", "Outros vieram depois.", "E outro, tem mais?", "Oi, outro café, por favor.", "Ei, outra coisa.",
    "Ok, outro dia a gente vê.", "Ultrassom é na sexta.", "O ultrassom deu certo.", "Ultra rápido esse carro.", "Ultra.", "Ultra HD é melhor.", "Ultrapassa ele!",
    "Ultrapassado isso aí.", "Ultraje a Rigor é bom.", "O trono é do rei.", "O trono, que bonito!", "O tronco caiu.", "O tom, qual era?", "O trem atrasou.",
    "O troco, por favor.", "O trouxa caiu.", "Último dia de aula.", "Última vez que eu falo.", "Ultimamente chove muito.", "Autor do livro é ele.", "Alto demais!",
    "Altar da igreja.", "Altura boa.", "Atrás da porta.", "Atrito não ajuda.", "Entro às oito.", "Eletrônico novo.", "Trono de vidro.", "Outrora era assim.",
    "Um tronco grande.", "Então tá.", "O Tron é um filme bom.", "Jarvis, que horas são?", "Neutro, sem cheiro.", "Astro do rock.", "Monstro feio.", "Outono chegou.")


def valendo(caso, id=personalidades.ULTRON, dados=None):
    """Troca a personalidade que vale, como o painel faz com a do relógio."""
    p = personalidades.Personalidades(os.devnull)
    p._lidas = dados or {}
    for alvo, nome, valor in ((personalidades, "atual", p), (personalidades, "ativa", lambda: id), (ultron, "ligado", lambda: id == personalidades.ULTRON)):
        t = mock.patch.object(alvo, nome, valor)
        t.start()
        caso.addCleanup(t.stop)


BENTA = {"tia_benta": {"nome": "Tia Benta", "texto": "Fale como avó.", "chamada": "Tia Benta"}}


class TestePalavra(unittest.TestCase):
    def test_grafias_medidas_acordam(self):
        for texto, resto in OUVIDAS:
            self.assertEqual(chamou(texto, "Ultron"), resto, texto)

    def test_frases_comuns_nao_acordam(self):
        for texto in COMUNS:
            self.assertIsNone(chamou(texto, "Ultron"), texto)
            self.assertIsNone(sentinela.chamouNoFim(texto, "Ultron"), texto)
            self.assertLess(sentinela.pontos(texto, "Ultron", desdeConversa=5)[0], sentinela.PONTOS, texto)

    def test_grafias_sao_so_da_palavra_delas(self):
        for texto, _ in OUVIDAS:
            self.assertIsNone(chamou(texto, "Jarvis"), texto)

    def test_no_fim_e_no_meio(self):
        self.assertEqual(sentinela.chamouNoFim("abre o navegador, Altron.", "Ultron"), "abre o navegador")
        self.assertIsNone(sentinela.chamouNoFim("fala do outro", "Ultron"))
        self.assertTrue(sentinela.pontos("Acho que o Altron travou", "Ultron")[2])

    def test_duas_palavras(self):
        for texto, resto in (("Tia Benta, que horas são?", "que horas são"), ("Ei Tia Benta que horas são", "que horas são"), ("tia benta", ""),
                             ("Tiabenta, abre o Chrome", "abre o Chrome"), ("Tia Venta, abre o Chrome", "abre o Chrome"), ("Tia Venta muito aqui", None),
                             ("Tia Ana, que horas são?", None), ("Benta, oi", None), ("Tia", None), ("Minha tia Benta chegou", None)):
            self.assertEqual(chamou(texto, "Tia Benta"), resto, texto)
        self.assertEqual(sentinela.chamouNoFim("abre o Spotify, tia Benta", "Tia Benta"), "abre o Spotify")
        self.assertIsNone(sentinela.chamouNoFim("Tia Benta", "Tia Benta"))
        self.assertEqual(sentinela.pontos("a tia Benta travou", "Tia Benta")[0], 2)
        self.assertEqual(chamou("Dona Maria Clara abre o Chrome", "Dona Maria Clara"), "abre o Chrome")

    def test_listas_de_frases_aceitam_a_palavra_que_vale(self):
        self.assertFalse(sentinela.respostaSim("sim, Ultron")[1] == "" and sentinela.respostaSim("sim, Ultron")[0])      # com a Jarvis, sobra um pedido
        self.assertEqual(instantaneo.limpo("aumenta o volume, Ultron"), "aumenta o volume ultron")
        valendo(self)
        for nome in ("Ultron", "Jarvis", "Altron"):
            self.assertEqual(sentinela.respostaSim(f"sim, {nome}", "Ultron"), (True, ""), nome)
            self.assertEqual(despedida(f"valeu, {nome}", "Ultron"), ultron.dita(RESPOSTA_VALEU), nome)
            self.assertEqual(conversa.modeloPedido(f"{nome}, fala com o Claude"), "claude", nome)
            self.assertEqual(conversa.modeloPedido(f"ok {nome}, fala com o Claude"), "claude", nome)
            self.assertEqual(instantaneo.limpo(f"ei {nome}, aumenta o volume, {nome}"), "aumenta o volume", nome)
            self.assertEqual(instantaneo.interpretar(f"não, o {nome}, pode iniciar o cronômetro"), ("cronometro", {"acao": "iniciar"}), nome)

    def test_listas_com_nome_de_duas_palavras(self):
        valendo(self, "tia_benta", BENTA)
        self.assertEqual(sentinela.respostaSim("sim, tia Benta", "Tia Benta"), (True, ""))
        self.assertEqual(despedida("valeu, tia Benta", "Tia Benta"), RESPOSTA_VALEU)
        self.assertEqual(instantaneo.limpo("aumenta o volume, tia Benta"), "aumenta o volume")


class TesteControlador(so.Base):
    def ensinar(self, *ditas):
        self.v.ensinarNome()
        for d in ditas:
            self.ouvir(d)

    def test_troca_na_hora_sem_reiniciar_a_voz(self):
        escuta = self.v.escuta
        with mock.patch.object(ultron, "ligado", lambda: True):
            self.ouvir("Jarvis")
            self.assertFalse(self.v.conversando)
            r = self.v.resumo()
            self.assertEqual((r["nome"], r["nomeDeSempre"], r["personalidade"]), ("Ultron", "Jarvis", "Ultron"))
            self.assertTrue(r["frasesVoz"][0].startswith("Ultron, "))
            self.ouvir("Ei, Ultron")
            self.assertTrue(self.v.conversando)
            self.v.encerrarConversa()
        self.ouvir("Ultron")
        self.assertFalse(self.v.conversando)
        self.assertEqual((self.v.resumo()["nome"], self.v.resumo()["personalidade"]), ("Jarvis", ""))
        self.ouvir("Jarvis")
        self.assertTrue(self.v.conversando)
        self.assertIs(self.v.escuta, escuta)

    def test_personalidade_sem_palavra_usa_o_nome_de_sempre(self):
        self.config["voz"]["nome"] = "Sexta"
        valendo(self, "calma", {"calma": {"nome": "Calma", "texto": "Fale baixo.", "chamada": ""}})
        self.assertEqual(self.v.nome, "Sexta")

    def test_cada_palavra_tem_os_seus_apelidos(self):
        self.config["voz"]["apelidos"] = ["servis"]
        with mock.patch.object(ultron, "ligado", lambda: True):
            self.assertIsNone(self.v.resumo()["aprendido"])
            self.ensinar("Vultron.", "Ultron!", "Bultron")
            self.assertEqual(self.config["voz"]["apelidosDe"], {"ultron": ["bultron", "vultron"]})
            self.assertEqual(self.v.resumo()["aprendido"], ["bultron", "vultron"])
            self.ouvir("Servis")
            self.assertFalse(self.v.conversando)
            self.ouvir("Vultron")
            self.assertTrue(self.v.conversando)
            self.v.encerrarConversa()
        self.assertEqual(self.config["voz"]["apelidos"], ["servis"])
        self.ouvir("Vultron")
        self.assertFalse(self.v.conversando)
        self.ouvir("Servis")
        self.assertTrue(self.v.conversando)

    def test_trocar_o_nome_so_muda_o_de_sempre(self):
        self.config["voz"]["apelidosDe"] = {"ultron": ["vultron"]}
        with mock.patch.object(ultron, "ligado", lambda: True):
            self.v.trocarNome("Sexta")
            self.assertEqual((self.v.nome, self.v.nomeDeSempre), ("Ultron", "Sexta"))
        self.assertEqual((self.v.nome, self.config["voz"]["apelidosDe"]), ("Sexta", {"ultron": ["vultron"]}))

    def test_palavra_comum_nao_se_aprende(self):
        with mock.patch.object(ultron, "ligado", lambda: True), mock.patch.object(self.agente, "log") as log:
            self.ensinar("Outro.", "e outro", "O tom.")
            self.assertNotIn("apelidosDe", self.config["voz"])
            self.assertEqual([c.args[1] for c in log.call_args_list], ["aviso"])
            self.assertIn("outro", log.call_args.args[0])
            self.ouvir("Outro dia eu vi")
            self.assertFalse(self.v.conversando)

    def test_mudou_de_personalidade_no_meio_do_ensino(self):
        self.ensinar("Servis")
        with mock.patch.object(ultron, "ligado", lambda: True):
            self.ouvir("Vultron")
        self.assertEqual(self.v.resumo()["ensinando"], -1)
        self.assertIsNone(self.config["voz"].get("apelidos"))

    def test_sim_e_comando_com_a_palavra(self):
        with mock.patch.object(ultron, "ligado", lambda: True):
            self.ouvir("abre o Spotify, Ultron")
            self.assertTrue(tv.ate(lambda: self.feitas == [("abrirApp", {"nome": "spotify"})]))
            self.quieto()
            self.assertTrue(tv.ate(lambda: not self.v.fala.ocupada()))
            self.ouvir("Acho que o Ultron travou")
            self.assertIsNotNone(self.v.sentinela.pendente)
            self.ouvir("Sim, Ultron")            # o nome no fim já é chamar
            self.assertTrue(self.v.conversando)

    @unittest.skipUnless("apelidosDe" in configuracao.PADRAO["voz"], "falta \"apelidosDe\": None em model/configuracao.py")
    def test_apelidos_sobrevivem_a_reabrir(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            arquivo = Path(pasta) / "config.json"
            arquivo.write_text(json.dumps({"voz": {"apelidosDe": {"ultron": ["vultron"]}}}), encoding="utf-8")
            self.assertEqual(configuracao.carregar(arquivo)["voz"]["apelidosDe"], {"ultron": ["vultron"]})


class TesteAba(unittest.TestCase):
    def test_a_aba_diz_que_o_campo_nao_muda_a_do_ultron(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import PySide6.QtQuick  # noqa: F401  (no Python da Microsoft Store, o QML só acha as DLLs do QtQuick assim)
        from PySide6.QtCore import QObject, QUrl, Slot
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlComponent, QQmlEngine

        class Ponte(QObject):
            @Slot(str, "QVariant")
            def enviar(self, *_):
                pass
        app = QGuiApplication.instance() or QGuiApplication([])
        engine, ponte, avisos = QQmlEngine(), Ponte(), []
        engine.warnings.connect(lambda lista: avisos.extend(a.toString() for a in lista))
        engine.rootContext().setContextProperty("ponte", ponte)
        c = QQmlComponent(engine, QUrl.fromLocalFile(str(AGENTE / "ilha" / "telas" / "AbaVoz.qml")))
        voz = {"nome": "Ultron", "nomeDeSempre": "Jarvis", "personalidade": "Ultron", "ligada": True, "instalada": True, "faltam": [], "ensinando": -1,
               "erro": "", "microfone": "", "vozes": [], "conversando": False, "tamanho": 1}
        aba = c.createWithInitialProperties({"voz": voz, "width": 420})
        self.assertIsNotNone(aba, c.errorString())
        aviso = aba.findChild(QObject, "avisoPersonalidade")
        self.assertTrue(aviso.property("visible"))
        self.assertIn("Memória > Memória base", aviso.property("text"))
        aba.setProperty("voz", {**voz, "nome": "Jarvis", "personalidade": ""})
        app.processEvents()
        self.assertFalse(aviso.property("visible"))
        self.assertEqual(avisos, [])
        aba.deleteLater()


if __name__ == "__main__":
    unittest.main()
