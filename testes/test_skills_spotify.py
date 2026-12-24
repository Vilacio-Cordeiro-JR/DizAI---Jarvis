"""Testes da skill spotify com uma janela FALSA, copiada da de verdade: nada abre nem toca.
Rode na pasta do projeto:  python testes/test_skills_spotify.py -v"""
import unittest
from unittest import mock

from test_skills_pc import SKILLS, Base, contexto_agente, controle, f
from _comum import janelas
from _comum.janelas import Controle, Janela
from controller import instantaneo
from model.texto import semAcento


def c(tipo, nome, **k):
    return Controle(nome, tipo, (0, 0, 9, 9), **k)


def linha(nome, detalhe, botao=None):
    autor = detalhe.partition(" • ")[2]
    return ([] if botao else [c("botão", f"Tocar {nome}")]) + [c("item", nome), c("link", nome), c("item", detalhe)] \
        + ([c("link", autor)] if autor else []) + ([c("botão", botao)] if botao else []) + [c("botão", f"Mais opções para {nome}")]


BUSCAS = {
    "legião urbana tempo perdido": linha("Tempo Perdido", "Música • Legião Urbana", "Play") + linha("Tempo Perdido - Ao Vivo", "Explícito Música • Legião Urbana")
    + linha("Dois", "Álbum • Legião Urbana") + linha("Legião Urbana", "Artista") + linha("As melhores da Legião", "Playlist • Ana"),
    "zxqw kkjj": linha("XDDDD", "Playlist • Rafael", "Play"),
    "nirvana": linha("Nirvana", "Artista", "Play"),
}


class SpotifyFalso:
    """A janela: a busca muda o campo, e a lista só muda uma leitura depois. Acionar um botão de tocar muda a barra do player."""

    def __init__(self):
        self.aberto, self.titulo, self.campo, self.lista = True, "Spotify Premium", "", []
        self.musica, self.artista, self.tocando = "Sarah Smiles", "Panic! At The Disco", False
        self.acionados, self.buscas, self.esperando, self.responde, self.entrar = [], [], 0, True, False
        self.toca = {"Tocar Metalzão": ("Walk", "Pantera"), "Play": ("Tempo Perdido", "Legião Urbana"), "Tocar Dois": ("Índios", "Legião Urbana")}

    def abrir(self, endereco):
        from urllib.parse import unquote
        self.aberto, self.esperando = True, 2
        self.buscas.append(unquote(endereco.removeprefix("spotify:search:")))
        self.campo = self.buscas[-1].replace(" ", "+")

    def janelas(self):
        return [Janela(7, self.titulo, 70, "spotify")] if self.aberto else []

    def controles(self, _):
        if self.entrar:
            return [c("botão", "Inscrever-se"), c("botão", "Entrar")]
        if self.esperando:
            self.esperando -= 1
            if self.esperando == 0:
                self.lista = BUSCAS.get(self.campo.replace("+", " ").lower(), [])
        return [c("lista", "O que você quer ouvir?", escreve=True, valor=self.campo),
                c("botão", "Metalzão Playlist • Ana"), c("botão", "Tocar Metalzão"),
                c("texto", "Redimensionar navegação principal"), c("botão", "Tela Tocando agora"), c("link", self.musica), c("link", self.artista),
                c("botão", "Ordem aleatória"), c("botão", "Voltar"), c("botão", "Pausar" if self.tocando else "Play"), c("botão", "Avançar"),
                c("caixa", "Não repetir"), c("texto", "Controlar o progresso da reprodução"), c("caixa", "Tudo"), *self.lista]

    def acionar(self, botao):
        self.acionados.append(botao)
        if self.responde:
            (self.musica, self.artista), self.tocando = self.toca[botao.nome], True
        return True


class TesteSpotify(Base):
    def setUp(self):
        super().setUp()
        self.s, self.hora = SpotifyFalso(), [0.0]
        t = contexto_agente.local.set(True)
        self.addCleanup(contexto_agente.local.reset, t)
        g = f("tocarNoSpotify").__globals__
        relogio = mock.Mock(monotonic=lambda: self.hora[0], sleep=lambda s: self.hora.__setitem__(0, self.hora[0] + s))
        for p in (mock.patch.object(janelas, "janelas", self.s.janelas), mock.patch.object(janelas, "controles", self.s.controles),
                  mock.patch.object(janelas, "acionar", self.s.acionar), mock.patch.object(janelas, "focar", lambda j: True),
                  mock.patch.object(g["os"], "startfile", self.s.abrir, create=True), mock.patch.dict(g, {"time": relogio})):
            p.start()
            self.addCleanup(p.stop)

    def test_toca_o_cartao_e_nao_o_botao_do_player(self):
        self.s.lista = BUSCAS["nirvana"]                 # a busca anterior ainda está na tela
        self.assertEqual(f("tocarNoSpotify")("Legião Urbana Tempo Perdido"), "Tocando Tempo Perdido, de Legião Urbana.")
        self.assertIs(self.s.acionados[0], BUSCAS["legião urbana tempo perdido"][4])
        self.assertEqual(self.gui.acoes, [])             # sem mouse nem teclado

    def test_tipo_e_biblioteca(self):
        r = f("tocarNoSpotify")("Legião Urbana Tempo Perdido", "Álbum")
        self.assertEqual((r, self.s.acionados[0].nome), ("Tocando Índios, de Legião Urbana. (álbum 'Dois')", "Tocar Dois"))
        self.assertEqual(f("tocarNoSpotify")("metalzao"), "Tocando Walk, de Pantera. (playlist 'Metalzão')")
        self.assertEqual(len(self.s.buscas), 1)          # o que é da biblioteca não precisa de busca
        self.assertIn("tipo deve ser", f("tocarNoSpotify")("x", "filme"))

    def test_so_afirma_o_que_conferiu(self):
        self.s.responde = False
        self.assertIn("não consegui confirmar que começou", f("tocarNoSpotify")("Legião Urbana Tempo Perdido"))
        self.s.tocando = True                            # já tocava outra coisa, que continuou
        r = f("tocarNoSpotify")("Metalzão")
        self.assertIn("não consegui confirmar: a barra do Spotify mostra Sarah Smiles", r)

    def test_o_que_ja_toca_nao_e_pausado(self):
        self.s.lista, self.s.campo, self.s.tocando = linha("Nirvana", "Artista", "Pausar"), "nirvana", True
        with mock.patch.dict(BUSCAS, {"nirvana": self.s.lista}):
            self.assertIn("Já estava tocando", f("tocarNoSpotify")("nirvana"))
        self.assertEqual(self.s.acionados, [])

    def test_nao_toca_qualquer_coisa(self):
        self.assertIn("Não achei nada", f("tocarNoSpotify")("zxqw kkjj"))
        self.assertIn("O mais perto foi artista 'Nirvana'", f("tocarNoSpotify")("nirvana", "playlist"))
        self.assertEqual(self.s.acionados, [])

    def test_sem_app_sem_conta_ou_sem_permissao(self):
        with mock.patch.object(f("tocarNoSpotify").__globals__["os"], "startfile", side_effect=OSError, create=True):
            self.assertIn("não está instalado", f("tocarNoSpotify")("nirvana"))
        self.s.entrar = True
        self.assertIn("sem conta", f("tocarNoSpotify")("nirvana"))
        controle.salvarConfig({"ativo": False})
        self.assertIn("desligado", f("tocarNoSpotify")("nirvana"))
        self.assertIn("desligado", f("tocandoAgora")())

    def test_tocando_agora(self):
        self.assertEqual(f("tocandoAgora")(), "O Spotify está pausado em Sarah Smiles, de Panic! At The Disco.")
        self.s.titulo = "Nirvana - Lithium"              # a lista está atrasada, o título não
        self.assertEqual(f("tocandoAgora")(), "Tocando Lithium, de Nirvana.")
        self.s.musica = "x" * 500
        self.s.titulo = "Spotify Premium"
        self.assertLess(len(f("tocandoAgora")()), 200)
        self.s.aberto = False
        self.assertIn("não está aberto", f("tocandoAgora")())

    def test_quando_entra(self):
        quando = SKILLS["spotify"].quando
        for frase in ("toca Legião Urbana", "põe Metallica", "coloca a playlist Metalzão", "abre o Spotify", "o que está tocando?", "que música é essa?",
                      "quero ouvir um samba"):
            self.assertTrue(quando.search(semAcento(frase)), frase)
            if frase not in ("toca Legião Urbana", "coloca a playlist Metalzão", "abre o Spotify"):
                self.assertIsNone(instantaneo.interpretar(frase), frase)
        # pedir uma música pelo nome não precisa do modelo (o agente pode estar dormindo)
        self.assertEqual(instantaneo.interpretar("toca Legião Urbana"), ("tocarNoSpotify", {"busca": "legiao urbana"}))
        self.assertEqual(instantaneo.interpretar("coloca a playlist Metalzão"), ("tocarNoSpotify", {"busca": "metalzao", "tipo": "playlist"}))
        for frase in ("põe na agenda", "coloca no mudo", "não toca no assunto", "bota uma nota", "cria um álbum de fotos", "vai chover?"):
            self.assertFalse(quando.search(semAcento(frase)), frase)
        for frase in ("toca a música", "pausa", "play"):
            self.assertEqual(instantaneo.interpretar(frase), ("pressionarTecla", {"tecla": "playpause", "vezes": 1}), frase)
        self.assertFalse({"tocarNoSpotify", "tocandoAgora"} & contexto_agente.DE_VISAO)        # vale com qualquer modelo


if __name__ == "__main__":
    unittest.main()
