"""Testes da skill visao com um modelo de visão FALSO e uma tela falsa (nada sai do PC).
Precisa de Pillow; os testes de vídeo, PDF, Word e Excel são pulados se faltar a biblioteca.
Rode na pasta do projeto:  python testes/test_skills_visao.py -v"""
import base64
import io
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENTE))

import contexto_agente  # noqa: E402
from model.ia import skills  # noqa: E402

SKILLS = {s.nome: s for s in skills.carregarSkills(AGENTE / "skills")}
from _comum import controle  # noqa: E402
controle.ARQUIVO_LOG = Path(tempfile.mkdtemp()) / "controle_pc.log"      # o vigia do mouse escreve até depois do teste: nunca no registro de verdade
from PIL import Image  # noqa: E402

NS = types.SimpleNamespace


def f(nome):
    for s in SKILLS.values():
        if nome in s.funcoes:
            return s.funcoes[nome]
    raise KeyError(nome)


def temModulo(nome):
    try:
        __import__(nome)
        return True
    except ImportError:
        return False


class VisaoFalsa:
    """Cliente OpenAI falso: guarda os pedidos e devolve a resposta escolhida pelo teste."""

    def __init__(self, resposta="Vejo uma janela do Bloco de Notas."):
        self.resposta, self.pedidos = resposta, []
        self.chat = NS(completions=self)

    def create(self, **kw):
        self.pedidos.append(kw)
        if isinstance(self.resposta, Exception):
            raise self.resposta
        return NS(choices=[NS(message=NS(content=self.resposta, tool_calls=None))])

    def imagens(self, n=-1):
        partes = self.pedidos[n]["messages"][0]["content"]
        return [Image.open(io.BytesIO(base64.b64decode(p["image_url"]["url"].split(",", 1)[1])))
                for p in partes if p["type"] == "image_url"]

    def texto(self, n=-1):
        return self.pedidos[n]["messages"][0]["content"][0]["text"]


class TelaFalsa:
    def __init__(self, tamanho=(2560, 1440)):
        self.tamanho, self.capturas = tamanho, 0

    def screenshot(self, caminho=None):
        self.capturas += 1
        img = Image.new("RGB", self.tamanho, "white")
        if caminho:
            img.save(caminho)
        return img

    def size(self):
        return self.tamanho


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.dados = self.base / "dados"
        self.liberada = self.base / "fotos"
        self.liberada.mkdir()
        (self.base / "segredos").mkdir()
        self.patches = [mock.patch.object(controle, "ARQUIVO_CONFIG", self.dados / "controle_pc.json"),
                        mock.patch.object(controle, "ARQUIVO_LOG", self.dados / "controle_pc.log"),
                        mock.patch.object(controle.cidades, "PASTA_DADOS", self.dados),
                        mock.patch.dict(f("baixarMidia").__globals__, {"PASTA_MIDIAS": self.dados / "midias"})]
        for p in self.patches:
            p.start()
        self.tela = TelaFalsa()
        controle.usarGui(self.tela)
        controle.definirConfirmador(None)
        controle.salvarConfig({"visaoAtiva": True, "usuariosPermitidos": ["Ana"],
                               "pastasPermitidas": [str(self.liberada)]})
        self.modelo = VisaoFalsa()
        self.visaoAntes = dict(contexto_agente.visao)
        contexto_agente.definirVisao(self.modelo, "visao-falsa", "simulado")
        self.token = contexto_agente.autor.set("Ana")
        self.perguntas = []

    def tearDown(self):
        contexto_agente.autor.reset(self.token)
        contexto_agente.visao.update(self.visaoAntes)
        controle.usarGui(None)
        controle.definirConfirmador(None)
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def confirmar(self, resposta):
        controle.definirConfirmador(lambda texto: self.perguntas.append(texto) or resposta)

    def imagem(self, nome="foto.png", tamanho=(800, 600), pasta=None):
        caminho = (pasta or self.liberada) / nome
        Image.new("RGB", tamanho, "red").save(caminho)
        return caminho


class TestPermissoes(Base):
    def test_desligada_por_padrao(self):
        controle.ARQUIVO_CONFIG.unlink()
        self.assertIn("visão do agente está desligada", f("verTela")())
        self.assertEqual(self.tela.capturas, 0)

    def test_independente_do_controle_do_pc(self):
        self.assertFalse(controle.config()["ativo"])
        self.assertIn("Bloco de Notas", f("verTela")())

    def test_usuario_sem_permissao(self):
        contexto_agente.autor.set("bruno")
        self.assertIn("'bruno' não tem permissão", f("lerArquivo")(str(self.imagem())))
        self.assertEqual(self.modelo.pedidos, [])

    def test_sem_modelo_de_visao(self):
        contexto_agente.definirVisao(None, None)
        self.assertIn("não há modelo de visão", f("verTela")())

    def test_erro_do_modelo_vira_texto(self):
        self.modelo.resposta = RuntimeError("model does not support images")
        self.assertIn("deu erro: model does not support images", f("verTela")())

    def test_fora_da_pasta_liberada(self):
        segredo = self.base / "segredos" / "senha.txt"
        segredo.write_text("123", encoding="utf-8")
        r = f("lerArquivo")(str(segredo))
        self.assertIn("não está numa pasta liberada", r)
        r = f("lerArquivo")(str(self.liberada / ".." / "segredos" / "senha.txt"))
        self.assertIn("não está numa pasta liberada", r)
        self.assertIn("não encontrei", f("lerArquivo")(str(self.liberada / "nada.txt")))

    def test_sem_pastas_liberadas(self):
        controle.salvarConfig({"pastasPermitidas": []})
        self.assertIn("Nenhuma pasta liberada", f("listarArquivos")())
        self.assertIn("não está numa pasta liberada", f("analisarImagem")(str(self.imagem())))


class TestTela(Base):
    def test_ver_tela_na_memoria(self):
        r = f("verTela")("Qual programa está aberto?")
        self.assertEqual(r, "Você olhou a tela agora e viu: Vejo uma janela do Bloco de Notas.")
        imagens = self.modelo.imagens()
        self.assertEqual(len(imagens), 1)
        self.assertEqual(imagens[0].size, (1280, 720))          # reduzida antes de enviar
        self.assertIn("Qual programa está aberto?", self.modelo.texto())
        self.assertEqual(self.modelo.pedidos[0]["model"], "visao-falsa")
        self.assertFalse((self.dados / "capturas").exists())   # nada foi gravado

    def test_localizar_converte_para_coordenadas_da_tela(self):
        self.modelo.resposta = '```json\n{"encontrado": true, "x": 100, "y": 50, "elemento": "botão Salvar"}\n```'
        r = f("localizarNaTela")("botão Salvar")
        self.assertIn("botão Salvar perto de (200, 100)", r)
        self.assertIn("1280x720", self.modelo.texto())

    def test_localizar_nao_encontrado_formato_ruim_e_fora(self):
        self.modelo.resposta = '{"encontrado": false}'
        self.assertIn("Não encontrei", f("localizarNaTela")("x"))
        self.modelo.resposta = "não sei"
        self.assertIn("formato esperado", f("localizarNaTela")("x"))
        self.modelo.resposta = '{"encontrado": true, "x": 9000, "y": 10}'
        self.assertIn("fora da tela", f("localizarNaTela")("x"))


class TestImagensEArquivos(Base):
    def test_analisar_imagem(self):
        r = f("analisarImagem")(str(self.imagem(tamanho=(3000, 1000))), "Que cor é?")
        self.assertTrue(r.startswith("Imagem foto.png (3000x1000)."))
        self.assertEqual(self.modelo.imagens()[0].size, (1280, 427))
        self.assertIn("não parece uma imagem", f("analisarImagem")(str(self._texto("a.txt", "oi"))))

    def _texto(self, nome, conteudo):
        p = self.liberada / nome
        p.write_text(conteudo, encoding="utf-8")
        return p

    def test_os_dados_do_agente_nao_se_leem_como_arquivo(self):
        """Contas, chaves, memória e e-mails têm as suas regras de quem pode ver. Nem liberando a pasta de cima."""
        controle.salvarConfig({"pastasPermitidas": [str(self.base)]})
        for nome in ("dados/memoria.json", "config_agente.json", "config_agente.bak", ".env"):
            (self.base / nome).write_text('{"chave": "abc"}', encoding="utf-8")
            r = f("lerArquivo")(str(self.base / nome))
            self.assertTrue(r.startswith("Não fiz: ali o agente guarda"), r)
        self.assertTrue(f("listarArquivos")(str(self.dados)).startswith("Não fiz"))
        self.assertTrue(f("lerArquivo")(str(self.base / "fotos" / ".." / "dados" / "memoria.json")).startswith("Não fiz"))
        (self.dados / "midias").mkdir()
        (self.dados / "midias" / "nota.txt").write_text("oi", encoding="utf-8")
        self.assertIn("oi", f("lerArquivo")(str(self.dados / "midias" / "nota.txt")))

    def test_texto_do_windows_que_nao_e_utf8(self):
        for codigo in ("cp1252", "utf-16", "utf-8-sig"):
            (self.liberada / "a.txt").write_bytes("ação às três".encode(codigo))
            self.assertEqual(f("lerArquivo")(str(self.liberada / "a.txt")), "Conteúdo de a.txt:\nação às três", codigo)

    def test_ler_texto_e_corte(self):
        self.assertIn("olá mundo", f("lerArquivo")(str(self._texto("nota.md", "# olá mundo"))))
        r = f("lerArquivo")(str(self._texto("grande.csv", "a,b\n" * 5000)), 600)
        self.assertIn("[cortado: mostrando 600 de 20000 caracteres]", r)
        self.assertIn("Não sei ler", f("lerArquivo")(str(self._texto("x.bin", "?"))))
        self.assertIn("use analisarImagem", f("lerArquivo")(str(self.imagem())))

    @unittest.skipUnless(temModulo("docx"), "python-docx não instalado")
    def test_word(self):
        import docx
        d = docx.Document()
        d.add_paragraph("Relatório do agente")
        t = d.add_table(rows=1, cols=2)
        t.cell(0, 0).text, t.cell(0, 1).text = "nome", "valor"
        d.save(self.liberada / "rel.docx")
        r = f("lerArquivo")(str(self.liberada / "rel.docx"))
        self.assertIn("Relatório do agente", r)
        self.assertIn("nome | valor", r)

    @unittest.skipUnless(temModulo("openpyxl"), "openpyxl não instalado")
    def test_excel(self):
        import openpyxl
        livro = openpyxl.Workbook()
        livro.active.title = "Gastos"
        livro.active.append(["item", "valor"])
        livro.active.append(["café", 12.5])
        livro.save(self.liberada / "g.xlsx")
        r = f("lerArquivo")(str(self.liberada / "g.xlsx"))
        self.assertIn("--- aba Gastos ---", r)
        self.assertIn("café\t12.5", r)

    @unittest.skipUnless(temModulo("pypdf") and temModulo("reportlab"), "pypdf/reportlab não instalados")
    def test_pdf(self):
        from reportlab.pdfgen import canvas
        c = canvas.Canvas(str(self.liberada / "doc.pdf"))
        c.drawString(100, 750, "Contrato de teste")
        c.showPage()
        c.drawString(100, 750, "Segunda pagina")
        c.save()
        r = f("lerArquivo")(str(self.liberada / "doc.pdf"))
        self.assertIn("PDF com 2 página(s)", r)
        self.assertIn("Contrato de teste", r)
        self.assertIn("--- página 2 ---", r)

    def test_listar(self):
        self.imagem()
        (self.liberada / "sub").mkdir()
        self.assertIn(str(self.liberada), f("listarArquivos")())
        r = f("listarArquivos")(str(self.liberada))
        self.assertIn("[pasta] sub", r)
        self.assertIn("foto.png", r)


@unittest.skipUnless(temModulo("cv2"), "opencv não instalado")
class TestVideo(Base):
    def _video(self, segundos=4, fps=10):
        import cv2
        import numpy as np
        caminho = self.liberada / "clip.mp4"
        escritor = cv2.VideoWriter(str(caminho), cv2.VideoWriter_fourcc(*"mp4v"), fps, (320, 240))
        for i in range(segundos * fps):
            quadro = np.full((240, 320, 3), (i * 6) % 255, dtype=np.uint8)
            escritor.write(quadro)
        escritor.release()
        return caminho

    def test_video_vira_um_mosaico(self):
        r = f("analisarVideo")(str(self._video()), "O que muda?", 6)
        self.assertIn("Vídeo clip.mp4: 0min04s, 320x240, 10 quadros/s. Analisei 6 quadros", r)
        imagens = self.modelo.imagens()
        self.assertEqual(len(imagens), 1)                   # um pedido, uma imagem
        self.assertEqual(imagens[0].size, (1280, 640))      # 3x2 quadros de 480x360, reduzido para 1280
        self.assertIn("junta 6 quadros", self.modelo.texto())

    def test_nao_e_video(self):
        self.assertIn("não parece um vídeo", f("analisarVideo")(str(self.imagem())))


class TestBaixar(Base):
    def _resposta(self, tipo, corpo):
        r = io.BytesIO(corpo)
        r.headers = {"Content-Type": tipo}
        r.__enter__ = lambda *a: r
        return mock.MagicMock(__enter__=lambda s: r, __exit__=lambda *a: False)

    def test_baixar_sempre_pede_permissao(self):
        controle.salvarConfig({"confirmarPerigosas": False})
        with mock.patch("urllib.request.urlopen") as abrir:
            r = f("baixarMidia")("https://exemplo.org/gato.png")
        self.assertIn("painel do agente não está aberto", r)
        abrir.assert_not_called()
        self.confirmar(False)
        self.assertIn("recusada", f("baixarMidia")("https://exemplo.org/gato.png"))

    def test_baixar_com_permissao(self):
        self.confirmar(True)
        with mock.patch("urllib.request.urlopen", return_value=self._resposta("image/png", b"x" * 2048)):
            r = f("baixarMidia")("https://exemplo.org/fotos/gato.png")
        self.assertIn("Baixei gato.png", r)
        self.assertEqual((self.dados / "midias" / "gato.png").read_bytes(), b"x" * 2048)
        self.assertIn("guarda no PC", self.perguntas[0])
        with mock.patch("urllib.request.urlopen", return_value=self._resposta("image/png", b"y")):
            self.assertIn("gato_1.png", f("baixarMidia")("https://exemplo.org/fotos/gato.png"))

    def test_o_nome_nao_escolhe_o_tipo_do_arquivo(self):
        """O endereço e o tipo são do site: um programa não entra no PC com nome de programa só por se dizer foto."""
        self.confirmar(True)
        for url, nome, tipo, esperado in (
                ("https://exemplo.org/instalar.exe", "", "image/png", "instalar.exe.png"), ("https://exemplo.org/a", "foto.bat", "image/jpeg", "foto.bat.jpg"),
                ("https://exemplo.org/praia%20azul.jpg", "", "image/jpeg", "praia azul.jpg"), ("https://exemplo.org/a%3Ab%3F.png", "", "image/png", "a b .png"),
                ("https://exemplo.org/", "..\\..\\con.png", "image/png", "midia con.png"), ("https://exemplo.org/", "", "video/quicktime", "midia.mov")):
            with mock.patch("urllib.request.urlopen", return_value=self._resposta(tipo, b"x")):
                self.assertIn(f"Baixei {esperado} ", f("baixarMidia")(url, nome))
        with mock.patch("urllib.request.urlopen", return_value=self._resposta("image/exe", b"x")):
            self.assertIn("não conheço este formato", f("baixarMidia")("https://exemplo.org/a"))

    def test_queda_no_meio_nao_deixa_meio_arquivo(self):
        self.confirmar(True)
        resposta = self._resposta("image/png", b"")
        partes = [b"meio", OSError("caiu")]

        def ler(_):
            p = partes.pop(0)
            if isinstance(p, Exception):
                raise p
            return p
        with resposta as corpo:
            corpo.read = ler
        with mock.patch("urllib.request.urlopen", return_value=resposta):
            self.assertIn("caiu", f("baixarMidia")("https://exemplo.org/gato.png"))
        self.assertEqual(list((self.dados / "midias").iterdir()), [])

    def test_so_foto_ou_video(self):
        self.confirmar(True)
        with mock.patch("urllib.request.urlopen", return_value=self._resposta("text/html", b"<html>")):
            self.assertIn("não é uma foto nem um vídeo", f("baixarMidia")("https://exemplo.org/"))
        self.assertIn("http:// ou https://", f("baixarMidia")("file:///C:/Windows/win.ini"))
        self.assertFalse((self.dados / "midias").exists() and any((self.dados / "midias").iterdir()))


class TestCerebroVisao(unittest.TestCase):
    def test_configurar_publica_modelo_de_visao(self):
        from model.ia.cerebro import Cerebro
        antes = dict(contexto_agente.visao)
        try:
            c = Cerebro(cliente=VisaoFalsa())
            if c.configurar("local", "http://127.0.0.1:11434/v1", "", "llama3.2", "qwen2.5vl").startswith("MODO ECO"):
                self.skipTest("biblioteca openai não instalada")
            self.assertEqual(contexto_agente.visao["modelo"], "qwen2.5vl")
            self.assertIn("visão qwen2.5vl", c.descricao())
            c.configurar("local", "http://127.0.0.1:11434/v1", "", "llama3.2", "")
            self.assertIsNone(contexto_agente.visao["cliente"])
        finally:
            contexto_agente.visao.update(antes)


if __name__ == "__main__":
    unittest.main()
