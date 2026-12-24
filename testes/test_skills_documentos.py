"""Testes da skill documentos: o PDF é feito de verdade numa pasta temporária, e nada abre.
Rode na pasta do projeto:  python testes/test_skills_documentos.py -v"""
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest import mock

from test_skills_pc import SKILLS, Base, contexto_agente, controle, f
from model.ia import equipe
from model.texto import semAcento

TEXTO = """Olá, **coração**: ação, pão e ônibus.

| Mês | Receita |
|---|---:|
| Março | R$ 1.200,00 |

- item um
"""


class TesteDocumentos(Base):
    def setUp(self):
        super().setUp()
        t = contexto_agente.local.set(True)
        self.addCleanup(contexto_agente.local.reset, t)
        self.pasta, self.abertos = Path(self.tmp.name) / "Documentos" / "Jarvis", []
        self.g = f("criarDocumento").__globals__
        p = mock.patch.dict(self.g, {"_pasta": lambda: self.pasta, "_abrir": lambda c: self.abertos.append(c.name) or True})
        p.start()
        self.addCleanup(p.stop)

    def arquivos(self):
        return sorted(p.name for p in self.pasta.iterdir()) if self.pasta.exists() else []

    @unittest.skipUnless(find_spec("PySide6"), "sem PySide6")
    def test_pdf_de_verdade(self):
        import pypdf
        from PIL import Image
        foto = Path(self.tmp.name) / "foto.png"
        Image.new("RGB", (60, 60), "red").save(foto)
        r = f("criarDocumento")("Relatório de ações", f"{TEXTO}\n![legenda]({foto.as_posix()})\n\n![outra][ref]\n\n<img src='{foto.as_uri()}'>\n\n[ref]: {foto.as_uri()}")
        self.assertIn(f"Documento salvo em {self.pasta / 'Relatório de ações.pdf'}", r)
        pagina = pypdf.PdfReader(self.pasta / "Relatório de ações.pdf").pages[0]
        lido = pagina.extract_text()
        for parte in ("Relatório de ações", "coração", "ônibus", "Março", "R$ 1.200,00", "item um", "legenda"):
            self.assertIn(parte, lido)
        self.assertNotIn("**", lido)
        self.assertFalse(pagina["/Resources"].get("/XObject"))          # nenhuma imagem entrou
        self.assertEqual([round(float(x)) for x in pagina.mediabox[2:]], [595, 842])
        self.assertEqual((self.abertos, self.arquivos()), (["Relatório de ações.pdf"],) * 2)

    def test_nunca_por_cima(self):
        for _ in range(3):
            f("criarDocumento")("Carta", "oi **Ana**", "txt")
        self.assertEqual(self.arquivos(), ["Carta (2).txt", "Carta (3).txt", "Carta.txt"])
        self.assertEqual((self.pasta / "Carta.txt").read_text(encoding="utf-8"), "Carta\n\noi Ana\n")
        f("criarDocumento")("Nota", "# Meu título\n\noi", "md")
        self.assertEqual((self.pasta / "Nota.md").read_text(encoding="utf-8"), "# Meu título\n\noi\n")

    def test_nomes(self):
        for titulo, nome in (("..\\..\\fora/daqui", "fora daqui"), ('a<b>:"c|?*', "a b c"), ("CON", "Documento CON"), ("nul.txt", "Documento nul.txt"),
                             ("...", "Documento"), ("", "Documento"), ("fim. ", "fim"), ("a\u202eb\x00c\n", "a b c")):
            self.assertEqual(self.g["_nome"](titulo), nome)
        self.assertLessEqual(len(self.g["_nome"]("ã" * 500)), 80)

    def test_falhas_nao_deixam_arquivo(self):
        with mock.patch.object(self.g["subprocess"], "run", return_value=mock.Mock(returncode=1, stderr=b"quebrou")):
            self.assertIn("não consegui gerar", f("criarDocumento")("x", "y"))
        with mock.patch.dict(self.g, {"find_spec": lambda nome: None}):
            self.assertIn("txt", f("criarDocumento")("x", "y"))
        self.assertIn("Word", f("criarDocumento")("x", "y", "docx"))
        self.assertIn("faltou o texto", f("criarDocumento")("x", " "))
        self.assertIn("longo demais", f("criarDocumento")("x", "y" * 100_001))
        controle.salvarConfig({"ativo": False})
        self.assertIn("desligado", f("criarDocumento")("x", "y", "txt"))
        self.assertEqual((self.arquivos(), self.abertos), ([], []))

    def test_quem_pede_pelo_servidor_precisa_de_permissao(self):
        contexto_agente.local.set(False)
        for autor, esperado in (("ana", "Documento salvo"), ("estranho", "não tem permissão")):
            contexto_agente.autor.set(autor)
            self.assertIn(esperado, f("criarDocumento")("x", "y", "txt"))

    def test_quando_entra_e_equipe(self):
        quando = SKILLS["documentos"].quando
        for frase in ("faz um PDF sobre gatos", "cria um relatório", "escreve uma carta", "monta meu currículo", "escreve isso e salva", "faz no word"):
            self.assertTrue(quando.search(semAcento(frase)), frase)
        for frase in ("perdi meu cartão", "escreve um poema", "conta as letras desse texto", "que horas são?"):
            self.assertFalse(quando.search(semAcento(frase)), frase)
        com = [p for p, d in equipe.PAPEIS.items() if d["ferramentas"] is None or "criarDocumento" in d["ferramentas"]]
        self.assertEqual(com, ["operacao", "redacao"])


if __name__ == "__main__":
    unittest.main()
