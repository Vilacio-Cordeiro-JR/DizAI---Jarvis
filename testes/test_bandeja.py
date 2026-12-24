"""Painel, ícone ao lado do relógio e um agente só. Cria o ícone de verdade por alguns segundos; a janela é de mentira.
Rode na pasta do projeto:  python testes/test_bandeja.py -v"""
import copy
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(AGENTE), str(AGENTE / "testes"), str(AGENTE / "skills")]
for var in ("API_KEY", "API_URL", "MODELO"):
    os.environ[var] = ""

from view import bandeja  # noqa: E402
from model.apps import agenda  # noqa: E402
from model import configuracao  # noqa: E402
import contexto_agente  # noqa: E402
from controller import controlador_ilha  # noqa: E402
from controller import painel  # noqa: E402
from _comum import controle  # noqa: E402
controle.ARQUIVO_LOG = Path(tempfile.mkdtemp()) / "controle_pc.log"      # o vigia do mouse escreve até depois do teste: nunca no registro de verdade
from controller.nucleo import Agente  # noqa: E402
from test_ilha import IlhaFalsa  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.config = copy.deepcopy(configuracao.PADRAO)
        self.config["ilha"]["ativa"] = self.config["relogio"]["ativo"] = False
        self.config["llm"]["modo"] = "nuvem"
        self.config["llm"]["nuvem"].update(url="http://127.0.0.1:9/v1", chave="chave-secreta", modelo="grande", modeloVisao="olho")
        self.salvas = []
        self.trocar(painel, "configuracao", mock.Mock(carregar=lambda: self.config, salvar=lambda c: self.salvas.append(copy.deepcopy(c))))
        # nada dos arquivos de verdade em dados/: a ponte, as tarefas e as permissões ficam na pasta temporária
        self.trocar(painel, "ControladorIlha", lambda *a, **k: controlador_ilha.ControladorIlha(*a, arquivo=self.pasta / "ponte.json", **k))
        self.trocar(controle, "ARQUIVO_CONFIG", self.pasta / "pc.json")
        self.aberturas = []
        janela = mock.Mock(poll=lambda: None, wait=lambda *a: 0, stderr=mock.Mock(read=lambda: b""))
        self.trocar(painel, "subprocess", mock.Mock(Popen=lambda *a, **k: self.aberturas.append(a) or janela))

    def trocar(self, alvo, nome, valor):
        p = mock.patch.object(alvo, nome, valor)
        p.start()
        self.addCleanup(p.stop)

    def abrir(self, instancia=None, icone=False):
        if not icone:
            self.trocar(bandeja.Bandeja, "abrir", lambda b: setattr(b, "icone", mock.Mock()))
        self.agente = Agente()
        self.p = painel.Painel(self.agente, instancia)
        self.addCleanup(self.p.fechar)
        return self.p

    def girar(self, segundos=0.6):
        fim = time.time() + segundos
        while time.time() < fim and not self.p.fim:
            self.p.passo(0.02)


@unittest.skipUnless(sys.platform == "win32", "só no Windows")
class TesteBandeja(Base):
    def test_abre_escondido_e_so_o_menu_desliga(self):
        p = self.abrir(icone=True)
        self.girar()
        self.assertIsNotNone(p.bandeja.icone)
        self.assertEqual(self.aberturas, [])
        p.bandeja.pedir("mostrar")
        self.girar(0.2)
        self.assertEqual(len(self.aberturas), 1)
        with mock.patch.object(p.bandeja, "avisar") as avisar:
            for _ in range(2):                       # fechar a janela não desliga, e só explica na primeira vez
                self.agente.eventos.put(("hud", "fechou"))
            self.girar(0.2)
            avisar.assert_called_once()
        self.assertFalse(p.fim)
        p.bandeja.pedir("sair")
        self.girar()
        self.assertTrue(p.fim)
        self.assertIsNone(p.bandeja.icone)

    def test_abrir_de_novo_mostra_o_que_ja_esta_aberto(self):
        nome = f"Local\\DizAI_teste_{os.getpid()}"
        primeira = bandeja.InstanciaUnica(nome)
        p = self.abrir(primeira)
        segunda = bandeja.InstanciaUnica(nome)
        self.assertEqual((primeira.primeira, segunda.primeira), (True, False))
        self.girar(0.2)
        self.assertEqual(len(self.aberturas), 1)
        segunda.fechar()
        p.fechar()
        terceira = bandeja.InstanciaUnica(nome)      # depois de desligar, dá para abrir de novo
        self.assertTrue(terceira.primeira)
        terceira.fechar()

    def test_sem_pystray_o_painel_aparece_e_fechar_desliga(self):
        with mock.patch.dict(sys.modules, pystray=None):
            p = self.abrir(icone=True)
        self.assertEqual(len(self.aberturas), 1)
        self.agente.eventos.put(("hud", "fechou"))
        self.girar(0.2)
        self.assertTrue(p.fim)


class TesteTexto(unittest.TestCase):
    def test_o_texto_muda_mesmo_com_a_mesma_cor(self):
        b = bandeja.Bandeja(None)
        b.icone = mock.Mock()
        with mock.patch.object(bandeja, "_imagem", side_effect=lambda e: e) as imagem:
            b.estado("pensando", "Pensando ilha")
            b.estado("pensando", "Pensando chat 3")
            self.assertEqual(b.icone.title, "Agente DizAI: Pensando chat 3")
            imagem.assert_called_once_with("pensando")


class TestePainel(Base):
    def entrar(self, papel="painel"):
        self.abrir()
        janela = IlhaFalsa(self.pasta / "ponte.json", papel=papel)
        self.addCleanup(janela.fechar)
        return janela

    def test_estado_sem_chaves(self):
        self.config["servidor"]["apiKey"] = "outra-secreta"
        j = self.entrar()
        recebido = {}
        while "LOG" not in recebido:
            env = json.loads(j.leitor.readline())
            recebido[env["action"]] = env["data"]
        self.assertNotIn("secreta", json.dumps(recebido))
        self.assertTrue(recebido["GERAL"]["temChave"])
        self.assertTrue(recebido["MODELOS"]["nuvem"]["temChave"])
        skills = {s["nome"]: s for s in recebido["SKILLS"]["lista"]}
        self.assertGreaterEqual(len(skills), 20)
        for s in skills.values():
            self.assertFalse(s["erro"], s)
            self.assertTrue(s["descricao"], s["nome"])
        self.assertIn("abrirApp", [f["nome"] for f in skills["aplicativos"]["ferramentas"]])

    def test_salvar_conexoes_mantem_a_chave(self):
        j = self.entrar()
        j.enviar("LLM_SALVAR", {"nuvem": {"url": "http://127.0.0.1:9/v1", "modelo": "novo", "chave": None}})
        self.girar(0.4)
        self.assertEqual(self.salvas[-1]["llm"]["nuvem"]["chave"], "chave-secreta")
        self.assertEqual(self.agente.cerebro.modelo, "novo")
        j.enviar("LLM_SALVAR", {"nuvem": {"chave": ""}})
        self.girar(0.4)
        self.assertEqual(self.salvas[-1]["llm"]["nuvem"]["chave"], "")
        self.assertTrue(self.agente.cerebro.modoEco)

    def test_desligar_uma_skill(self):
        j = self.entrar()
        j.enviar("SKILL_LIGAR", {"nome": "mouse", "ligar": False})
        lista = j.esperar_girando(self, "SKILLS", lambda d: not all(s["ligada"] for s in d["lista"]))["lista"]
        self.assertEqual([s["nome"] for s in lista if not s["ligada"]], ["mouse"])
        self.assertEqual(self.salvas[-1]["skillsDesligadas"], ["mouse"])
        nomes = [f["function"]["name"] for f in self.agente.cerebro.ferramentas()]
        self.assertNotIn("moverMouse", nomes)
        self.assertNotIn("mouse", json.dumps(self.agente.cerebro._abrirSkill(set())))
        j.enviar("SKILL_LIGAR", {"nome": "mouse", "ligar": True})
        self.girar(0.4)
        self.assertEqual(self.salvas[-1]["skillsDesligadas"], [])

    def test_memoria(self):
        from test_memoria import embutir
        self.trocar(controlador_ilha.modMemoria, "Embutidor", lambda *a, **k: embutir)
        j = self.entrar()
        self.assertEqual(self.p.ilha.memoria.arquivo.parent, self.pasta)          # nada no dados/ de verdade
        j.enviar("MEMORIA_ADICIONAR", {"texto": "Ana é alérgica a camarão", "tipo": "pessoa"})
        j.enviar("MEMORIA_ADICIONAR", {"texto": "Ana gosta de pizza de calabresa", "tipo": "preferencia"})
        itens = j.esperar_girando(self, "MEMORIA", lambda d: len(d["itens"]) == 2)["itens"]
        j.enviar("MEMORIA_BUSCAR", {"texto": "alérgica a camarão"})
        self.assertEqual(j.esperar_girando(self, "MEMORIA_ACHADOS")["ids"][0][0], itens[0]["id"])
        j.enviar("MEMORIA_EDITAR", {"id": itens[1]["id"], "texto": "Ana gosta de pizza de abacaxi"})
        j.esperar_girando(self, "MEMORIA", lambda d: "abacaxi" in json.dumps(d))
        self.assertEqual([i["particular"] for i in itens], [True, False])
        j.enviar("MEMORIA_EDITAR", {"id": itens[0]["id"], "particular": False})
        j.esperar_girando(self, "MEMORIA", lambda d: not d["itens"][0]["particular"])
        j.enviar("MEMORIA_ADICIONAR", {"texto": "Senha do cofre azul", "tipo": "fato", "particular": True})
        j.esperar_girando(self, "MEMORIA", lambda d: len(d["itens"]) == 3 and d["itens"][2]["particular"])
        j.enviar("MEMORIA_APAGAR", {"id": 3})
        j.esperar_girando(self, "MEMORIA", lambda d: len(d["itens"]) == 2)
        j.enviar("MEMORIA_APAGAR", {"id": itens[0]["id"]})
        j.esperar_girando(self, "MEMORIA", lambda d: len(d["itens"]) == 1)
        j.enviar("MEMORIA_APRENDER", {"ligar": False})
        self.assertFalse(j.esperar_girando(self, "MEMORIA", lambda d: not d["aprender"])["aprender"])
        self.assertFalse(self.salvas[-1]["memoria"]["aprender"])
        self.assertFalse(self.p.ilha.curta.aprender())

    def test_escolher_modelos(self):
        j = self.entrar()
        j.enviar("MODELO", {"papel": "visao", "escolha": "nuvem"})
        j.enviar("MODELO", {"papel": "conversa", "escolha": "nuvem:outro"})
        j.enviar("MODELO", {"papel": "conversa", "escolha": "auto"})        # não existe para a conversa
        j.enviar("MODELO", {"papel": "xxx", "escolha": "local"})
        self.girar(0.5)
        m = self.salvas[-1]["modelos"]
        self.assertEqual((m["conversa"], m["visao"], "xxx" in m), ("nuvem:outro", "nuvem", False))
        self.assertEqual(self.agente.modeloDaConversa, "groq")
        self.assertEqual(self.agente.cerebro.reserva()[1], "outro")
        self.assertEqual(contexto_agente.visao["modelo"], "olho")

    def test_tempo_na_memoria(self):
        j = self.entrar()
        j.enviar("REPOUSO", {"minutos": "30"})
        j.enviar("REPOUSO", {"minutos": "-5"})
        self.girar(0.3)
        self.assertEqual((self.salvas[-1]["repouso"], self.agente.cerebro.repouso.ESPERA), ({"minutos": 30}, 1800))

    def test_permissoes(self):
        j = self.entrar()
        j.enviar("PERMISSOES", {"ativo": True, "usuariosPermitidos": ["ana"], "inventada": 1})
        self.girar(0.3)
        c = controle.config()
        self.assertEqual((c["ativo"], c["usuariosPermitidos"], c["confirmarPerigosas"]), (True, ["ana"], True))
        self.assertNotIn("inventada", c)

    def test_so_o_painel_configura(self):
        for papel in ("gancho", "ilha"):
            with self.subTest(papel):
                j = self.entrar(papel)
                j.enviar("PERMISSOES", {"ativo": True})
                self.girar(0.3)
                self.assertFalse(controle.config()["ativo"])
                self.p.fechar()

    def test_o_painel_nao_conta_como_ilha(self):
        """Sem a ilha, a pergunta vai para a caixa do Windows, e o agente não mexe no PC enquanto isso."""
        self.entrar()
        self.assertFalse(self.p.ilha.ponte.temIlha())
        pausado = []
        self.trocar(painel, "perguntarNaTela", lambda texto, espera: pausado.append(controle._pausa()) or True)
        self.assertTrue(self.p._confirmarNoPc("fechar?"))
        self.assertEqual((pausado, controle._pausa()), ([True], False))

    def prepararApps(self):
        """Agenda na pasta temporária e janelas de mentira. Devolve a lista das janelas abertas."""
        self.trocar(agenda, "ARQUIVO", self.pasta / "agenda.json")
        self.trocar(agenda, "ANOTACOES", self.pasta / "anotacoes.json")
        abertas = []
        processo = mock.Mock(poll=lambda: None, wait=lambda *a: 0, stderr=mock.Mock(read=lambda: b""))

        def abrir(comando, **k):
            time.sleep(0.05)                                  # dá tempo de duas chamadas se cruzarem
            abertas.append(comando)
            return processo
        self.trocar(controlador_ilha, "subprocess", mock.Mock(Popen=abrir))
        return abertas

    def test_o_calendario_abre_uma_janela_so(self):
        j, abertas = self.entrar(), self.prepararApps()
        agenda.criar("Dentista", date(2026, 12, 18))
        juntas = [threading.Thread(target=self.p.ilha.mostrarCalendario, args=(date(2026, 12, 18), 1)) for _ in range(2)]
        for t in juntas:
            t.start()
        for t in juntas:
            t.join()
        self.assertEqual(len(abertas), 1)
        self.assertEqual((Path(abertas[0][1]).name, abertas[0][3]), ("app_janela.py", "calendario"))
        app = IlhaFalsa(self.pasta / "ponte.json", papel="app", app="calendario")       # entra depois e recebe o que já foi mostrado
        self.addCleanup(app.fechar)
        d = app.esperar("CALENDARIO")
        self.assertEqual((d["dia"], d["destaque"], d["eventos"][0]["titulo"]), ("2026-12-18", 1, "Dentista"))
        for invalido in ({"app": "calculadora"}, {"app": ["calendario"]}, {}):
            j.enviar("APP_ABRIR", invalido)
        self.girar(0.3)
        j.enviar("APP_ABRIR", {"app": "calendario"})
        self.girar(0.3)
        self.assertEqual(app.esperar("CALENDARIO")["dia"], date.today().isoformat())     # os inválidos não mandaram nada antes
        app.esperar("FRENTE")
        self.assertEqual(len(abertas), 1)
        app.enviar("CALENDARIO_APAGAR", {})                            # sem id: ignora, sem derrubar a janela
        app.enviar("CALENDARIO_APAGAR", {"id": 1})
        self.assertEqual(app.esperar("CALENDARIO")["eventos"], [])

    def test_agenda_travada_avisa_onde_a_pessoa_esta(self):
        j, abertas = self.entrar(), self.prepararApps()
        app = IlhaFalsa(self.pasta / "ponte.json", papel="app", app="calendario")
        self.addCleanup(app.fechar)
        app.esperar("OK")
        self.trocar(agenda, "_ler", mock.Mock(side_effect=PermissionError("travado")))
        app.enviar("CALENDARIO_APAGAR", {"id": 1})
        self.assertIn("Não apaguei", app.esperar("AVISO")["texto"])
        j.enviar("APP_ABRIR", {"app": "calendario"})
        self.assertIn("travado", j.esperar_girando(self, "AVISO")["texto"])
        self.assertEqual(abertas, [])

    def test_importar_pergunta_antes(self):
        j = self.entrar()
        self.agente.cerebro.pastaSkills = self.pasta / "skills"
        (self.pasta / "skills" / "nova").mkdir(parents=True)
        (self.pasta / "skills" / "nova" / "SKILL.md").write_text("antiga", encoding="utf-8")
        with zipfile.ZipFile(self.pasta / "baixado.zip", "w") as z:
            z.writestr("nova/SKILL.md", "Faz uma coisa nova.")
        j.enviar("SKILL_IMPORTAR", {"caminho": str(self.pasta / "baixado.zip")})
        for trecho in ("código Python", "Já existe a skill nova"):
            pergunta = j.esperar_girando(self, "PERGUNTA")
            self.assertIn(trecho, pergunta["texto"])
            self.assertEqual((self.pasta / "skills" / "nova" / "SKILL.md").read_text(encoding="utf-8"), "antiga")
            j.enviar(pergunta["acao"], pergunta["dados"])
        j.esperar_girando(self, "AVISO", lambda d: "importada" in d["texto"])
        self.assertEqual(self.agente.cerebro.skills[0].descricao, "Faz uma coisa nova.")

    @unittest.skipUnless(sys.platform == "win32", "só no Windows")
    def test_o_agente_nao_clica_em_si_mesmo(self):
        import tkinter as tk
        janela = tk.Tk()
        self.addCleanup(janela.destroy)
        janela.geometry("120x60+300+300")
        janela.attributes("-topmost", True)
        janela.update()
        ponto = (janela.winfo_rootx() + 40, janela.winfo_rooty() + 20)
        with self.assertRaises(controle.Bloqueado):
            controle.naoMexerEmMim(ponto)                 # esta janela é do processo do "agente"
        with mock.patch.object(contexto_agente, "processos", set()):
            controle.naoMexerEmMim(ponto)


def _esperarGirando(self, teste, acao, filtro=lambda d: True):
    """esperar(), com o laço principal do painel andando."""
    saida = []
    t = threading.Thread(target=lambda: saida.append(self.esperar(acao, filtro)), daemon=True)
    t.start()
    fim = time.time() + 8
    while t.is_alive() and time.time() < fim:
        teste.p.passo(0.02)
    if not saida:
        teste.fail(f"não chegou {acao}")
    return saida[0]


IlhaFalsa.esperar_girando = _esperarGirando

if __name__ == "__main__":
    unittest.main()
