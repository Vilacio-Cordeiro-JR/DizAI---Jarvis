"""requirements.txt é a lista única: o que falta é instalado, e só um essencial impede o agente de abrir."""
import re
import subprocess
import sys
import unittest
from importlib import metadata
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
import dependencias  # noqa: E402
from voz.controlador import ControladorVoz  # noqa: E402


class TesteDependencias(unittest.TestCase):
    def rodar(self, faltando, instalaveis=()):
        faltando, pedidos = set(faltando), []

        def version(nome):
            if nome in faltando:
                raise metadata.PackageNotFoundError(nome)
            return "1.13.9" if nome == "sherpa-onnx" else "99"

        def pip(comando):
            self.assertEqual(comando[1:7], ["-m", "pip", "install", "--retries", "1", "--prefer-binary"])
            nomes = {c.partition(">")[0] for c in comando[7:]}
            pedidos.append(sorted(nomes))
            if not nomes <= set(instalaveis):
                return 1
            faltando.difference_update(nomes)
            return 0
        with mock.patch.object(dependencias.metadata, "version", version), mock.patch.object(dependencias.subprocess, "call", pip), mock.patch("builtins.print"):
            return dependencias.main(), pedidos

    def test_so_um_essencial_impede(self):
        self.assertEqual(self.rodar([]), (0, []))
        self.assertEqual(self.rodar(["openai"]), (1, [["openai"]]))
        self.assertEqual(self.rodar(["edge-tts"]), (0, [["edge-tts"]]))
        self.assertEqual(self.rodar(["pypdf"])[0], 0)          # ler PDF não pode impedir o agente de abrir
        # a voz falha junto com um essencial: o essencial entra sozinho
        self.assertEqual(self.rodar(["openai", "edge-tts"], ["openai"])[0], 0)

    def test_versao_errada_conta_como_falta(self):
        with mock.patch.object(dependencias.metadata, "version", lambda nome: "2.0" if nome == "sherpa-onnx" else "99"):
            self.assertEqual([r.name for r, _ in dependencias.faltam()], ["sherpa-onnx"])

    def test_so_o_que_o_agente_precisa_para_abrir_e_essencial(self):
        por = {r.name: o for r, o in dependencias.lista()}
        self.assertEqual({n for n, o in por.items() if not o}, {"openai", "python-dotenv", "tzdata", "Pillow", "pystray", "numpy"})
        self.assertLessEqual({"PySide6-Essentials", "PySide6-WebEngine", "sherpa-onnx", "sounddevice", "pywebrtc-audio", "edge-tts", "miniaudio", "pypdf"}, set(por))

    def test_o_agente_abre_sem_os_opcionais(self):
        """Num processo à parte, onde nenhum opcional pode ser importado."""
        codigo = ("import sys\nclass Sem:\n    def find_spec(self, nome, *_):\n        if nome.split('.')[0] in %r: raise ModuleNotFoundError(nome)\n"
                  "sys.meta_path.insert(0, Sem())\nsys.path.insert(0, %r)\n"
                  "import view.bandeja, controller.nucleo, controller.painel\nfrom model.ia.skills import carregarSkills\n"
                  "ruins = [s.nome for s in carregarSkills() if s.erro]\nassert not ruins, ruins\n")
        modulos = {"pyautogui", "comtypes", "pyperclip", "cv2", "pypdf", "docx", "openpyxl", "PySide6", "sherpa_onnx", "sounddevice",
                   "pywebrtc_audio", "edge_tts", "miniaudio"}
        r = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", codigo % (modulos, str(RAIZ))], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr[-800:])

    def test_todo_import_de_fora_esta_na_lista(self):
        """Quem clona do GitHub só tem o requirements.txt."""
        import ast
        nomes = {"PIL": "Pillow", "cv2": "opencv-python", "docx": "python-docx", "dotenv": "python-dotenv", "PySide6": "PySide6-Essentials",
                 "shiboken6": "PySide6-Essentials", "edge_tts": "edge-tts", "pywebrtc_audio": "pywebrtc-audio", "sherpa_onnx": "sherpa-onnx"}
        na = {linha.partition("#")[0].partition(";")[0].strip().partition(">")[0]
              for linha in dependencias.LISTA.read_text(encoding="utf-8").splitlines()} - {""}
        fontes = [p for p in RAIZ.rglob("*.py") if not {"testes", "dados", "venv", ".venv"} & set(p.relative_to(RAIZ).parts)]
        daqui = {p.stem for p in fontes} | {p.parent.name for p in fontes}
        usados = set()
        for p in fontes:
            for no in ast.walk(ast.parse(p.read_text(encoding="utf-8-sig"))):
                modulos = [a.name for a in no.names] if isinstance(no, ast.Import) else [no.module] if isinstance(no, ast.ImportFrom) and not no.level else []
                usados |= {m.split(".")[0] for m in modulos} - daqui - set(sys.stdlib_module_names) - {"pip"}
        self.assertLessEqual({nomes.get(m, m) for m in usados}, na)
        self.assertEqual(na - {nomes.get(m, m) for m in usados} - {"tzdata", "PySide6-WebEngine"}, set())      # estes dois não têm import próprio

    def test_bat_em_ascii_e_crlf(self):
        for bat in (RAIZ / "ABRIR_AGENTE.bat", RAIZ / "CONECTAR_CLAUDE.bat", RAIZ.parent / "_Testes" / "RODAR_TESTES.bat"):
            if bat.exists():
                texto = bat.read_bytes()
                self.assertTrue(texto.isascii())
                self.assertEqual(texto.count(b"\n"), texto.count(b"\r\n"))

    def test_bat_so_vai_para_onde_existe_e_poe_aspas_nos_caminhos(self):
        for nome in ("ABRIR_AGENTE.bat", "CONECTAR_CLAUDE.bat"):
            texto = (RAIZ / nome).read_text(encoding="ascii")
            linhas = [linha for linha in texto.splitlines() if not linha.startswith("rem ")]
            existem = {linha[1:].lower() for linha in linhas if linha.startswith(":")}
            self.assertLessEqual({d.lower() for d in re.findall(r"(?:goto |call :)(\w+)", "\n".join(linhas))}, existem)
            for linha in linhas:         # a pasta do usuário pode ter espaço
                self.assertNotRegex(re.sub(r'"[^"]*"', "", linha), r"%(?:PY|AMBIENTE|USERPROFILE)%|%~dp0", linha)

    def test_bat_so_aceita_python_que_tem_os_pacotes(self):
        serve = re.search(r'set "SERVE=(.+)"', (RAIZ / "ABRIR_AGENTE.bat").read_text(encoding="ascii"))[1]
        for versao, aceita in (((3, 10, 9), False), ((3, 11, 0), True), ((3, 14, 2), True), ((3, 15, 0), False)):
            falso = mock.Mock(version_info=versao, maxsize=2**63 - 1, exit=mock.Mock())
            exec(serve.replace("import sys; ", ""), {"sys": falso})
            falso.exit.assert_called_once_with(not aceita)

    def test_extra_da_voz_que_falta_avisa_sem_impedir(self):
        with mock.patch("importlib.util.find_spec", lambda n: None if n in ("edge_tts", "miniaudio", "pywebrtc_audio") else object()):
            self.assertEqual((ControladorVoz.faltaInstalar(), ControladorVoz.faltaExtra()), ([], ["edge_tts", "miniaudio", "pywebrtc_audio"]))


if __name__ == "__main__":
    unittest.main()
