"""Os ícones: os arquivos de recursos/marca, quem usa cada um e o que acontece quando faltam. Não abre janela na tela.
Rode na pasta do projeto:  python testes/test_icones.py -v"""
import ast
import os
import re
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
AGENTE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(AGENTE), str(AGENTE / "ilha"), str(AGENTE / "ferramentas")]

import PySide6.QtQuick  # noqa: E402, F401
from PySide6.QtSvg import QSvgRenderer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import gerar_icones  # noqa: E402
import painel_janela  # noqa: E402
from view import bandeja, marca  # noqa: E402

APLICATIVO = QApplication.instance() or QApplication([])
TAMANHOS = [16, 20, 24, 32, 40, 48, 64, 256]


def quadros(arquivo):
    """[(lado, dados)] de um .ico, lido byte a byte."""
    dados = arquivo.read_bytes()
    zero, tipo, quantos = struct.unpack_from("<HHH", dados)
    assert (zero, tipo) == (0, 1), arquivo
    saida = []
    for i in range(quantos):
        largura, altura, _, _, _, bits, tamanho, onde = struct.unpack_from("<BBBBHHII", dados, 6 + 16 * i)
        assert largura == altura and bits == 32 and onde + tamanho <= len(dados), arquivo
        saida.append((largura or 256, dados[onde:onde + tamanho]))
    return saida


class TesteArquivos(unittest.TestCase):
    def test_todo_ico_tem_os_tamanhos(self):
        for app in marca.APPS:
            with self.subTest(app):
                lidos = quadros(marca.caminho(app))
                self.assertEqual([lado for lado, _ in lidos], TAMANHOS)
                for lado, dados in lidos:
                    if lado == 256:
                        self.assertTrue(dados.startswith(b"\x89PNG"))
                    else:                            # o BMP de um .ico diz o dobro da altura: a imagem e a máscara
                        self.assertEqual(struct.unpack_from("<Iii", dados), (40, lado, lado * 2))
                        self.assertEqual(len(dados), 40 + lado * lado * 4 + (lado + 31) // 32 * 4 * lado)

    def test_o_qt_e_o_pillow_abrem(self):
        from PIL import Image
        for app in marca.APPS:
            with self.subTest(app):
                self.assertEqual(sorted(t.width() for t in marca.icone(app).availableSizes()), TAMANHOS)
                with Image.open(marca.caminho(app)) as img:
                    self.assertEqual(sorted(t[0] for t in img.info["sizes"]), TAMANHOS)
                    self.assertGreater(img.convert("RGBA").getbbox()[2], 200)          # não está vazio

    def test_a_marca_esta_completa(self):
        self.assertEqual(marca.faltando(bandeja.CORES), [])
        for nome in ("logo.svg", "logo_nome.svg", "logo_nome_escuro.svg"):
            texto = (marca.PASTA / nome).read_text(encoding="utf-8")
            self.assertTrue(QSvgRenderer(str(marca.PASTA / nome)).isValid())
            self.assertNotIn("<text", texto)         # o letreiro é em curvas
        for nome, tamanho in (("logo.png", (1024, 1024)), ("banner.png", (1280, 640))):
            self.assertEqual(struct.unpack_from(">II", (marca.PASTA / nome).read_bytes(), 16), tamanho)

    def test_o_gerador_faz_os_mesmos_arquivos(self):
        """Os .svg iguais; nas imagens, só confere que saem todas: a borda suavizada pode mudar de um Qt para outro."""
        with tempfile.TemporaryDirectory() as pasta:
            gerar_icones.gerar(Path(pasta))
            self.assertEqual({a.name for a in Path(pasta).iterdir()}, {a.name for a in marca.PASTA.iterdir()})
            for novo in Path(pasta).glob("*.svg"):
                self.assertEqual(novo.read_text(encoding="utf-8"), (marca.PASTA / novo.name).read_text(encoding="utf-8"))


class TesteUso(unittest.TestCase):
    def test_cada_app_tem_o_seu(self):
        telas = {a.stem[3:].lower() for a in (AGENTE / "ilha" / "telas").glob("App*.qml")}
        self.assertGreaterEqual(len(telas), 6)
        self.assertLessEqual(telas, set(marca.APPS))
        self.assertEqual(marca.caminho("Email").name, "email.ico")
        self.assertEqual(marca.caminho("um-app-novo").name, "jarvis.ico")
        self.assertEqual(len({marca.caminho(a).read_bytes() for a in marca.APPS}), len(marca.APPS))

    def test_toda_janela_se_apresenta_ao_windows_antes_do_qt(self):
        """Um AppUserModelID por janela, e antes do QApplication: sem isso a barra de tarefas mostra o ícone do Python."""
        nomes = []
        for arquivo in ("ilha.py", "painel_janela.py", "janela_whatsapp.py", "overlay_monitor.py", "overlay_relogio.py"):
            texto = (AGENTE / "ilha" / arquivo).read_text(encoding="utf-8")
            id_ = re.search(r'SetCurrentProcessExplicitAppUserModelID\(f?"([^"]+)"\)', texto)
            app = re.search(r"= Q(?:Gui)?Application\(", texto)
            self.assertLess(id_.start(), app.start(), arquivo)
            nomes.append(id_[1])
            if arquivo != "overlay_relogio.py":      # o relógio nunca aparece na barra de tarefas
                self.assertIn("app.setWindowIcon(", texto, arquivo)
        self.assertEqual(len(set(nomes)), 4)         # o painel e os apps dividem o mesmo jeito, cada um com o seu {nome}
        ast.parse((AGENTE / "ilha" / "ilha.py").read_text(encoding="utf-8"))

    def test_a_bandeja_muda_com_o_estado(self):
        imagens = {e: bandeja._imagem(e) for e in bandeja.CORES}
        self.assertEqual({(i.mode, i.size) for i in imagens.values()}, {("RGBA", (64, 64))})
        for estado, cor in bandeja.CORES.items():    # o núcleo está na cor do estado
            self.assertEqual("#%02x%02x%02x" % imagens[estado].getpixel((33, 30))[:3], cor)
        b = bandeja.Bandeja(None)
        b.icone = mock.Mock()
        with mock.patch.object(bandeja, "_imagem", side_effect=lambda e: e) as feita:
            for estado in ("conectado", "conectado", "pensando", "nunca-vi"):
                b.estado(estado, "x")
        self.assertEqual([c.args[0] for c in feita.call_args_list], ["conectado", "pensando", "desconectado"])

    def test_sem_os_arquivos_nada_cai(self):
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(marca, "PASTA", Path(pasta)):
            self.assertEqual(len(marca.faltando(bandeja.CORES)), len(marca.APPS) + len(bandeja.CORES))
            self.assertTrue(marca.icone("email").isNull())
            self.assertFalse(painel_janela._icone("Email").isNull())                  # o desenho de reserva
            self.assertEqual(bandeja._imagem("conectado").size, (64, 64))
            (Path(pasta) / "email.ico").write_bytes(b"nada")                          # veio pela metade
            (Path(pasta) / "bandeja_conectado.png").write_bytes(b"nada")
            self.assertTrue(marca.icone("email").isNull())
            self.assertEqual(bandeja._imagem("conectado").size, (64, 64))

    def test_o_atalho(self):
        bat = (AGENTE / "CRIAR_ATALHO.bat").read_bytes()
        bat.decode("ascii")
        ps = (AGENTE / "ferramentas" / "criar_atalho.ps1").read_bytes()
        self.assertTrue(ps.startswith(b"\xef\xbb\xbf"))              # sem o BOM, o PowerShell 5.1 lê os acentos errado
        for texto in (bat, ps):
            self.assertEqual(texto.count(b"\n"), texto.count(b"\r\n"))
        for caminho in ("ABRIR_AGENTE.bat", "recursos/marca/jarvis.ico"):
            self.assertIn(caminho.replace("/", "\\").encode(), ps)
            self.assertTrue((AGENTE / caminho).is_file())


if __name__ == "__main__":
    unittest.main()
