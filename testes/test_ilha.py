"""Testes da ilha: ponte local, conversa local, permissões, gancho do Claude e instalador.
Não abre janela nem usa internet, servidor ou mouse. Rode na pasta do projeto:  python testes/test_ilha.py -v"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENTE))
sys.path.insert(0, str(AGENTE / "ilha"))
for var in ("API_KEY", "API_URL", "MODELO"):
    os.environ[var] = ""

import contexto_agente  # noqa: E402
import gancho_claude  # noqa: E402
import instalar_claude  # noqa: E402
from model.ia.cerebro import Cerebro  # noqa: E402
from controller.controlador_ilha import ControladorIlha  # noqa: E402
from controller.nucleo import Agente  # noqa: E402
from controller import usuario_servidor  # noqa: E402
from controller.ponte_local import ACOES_DA_ILHA, ACOES_POR_APP, CANCELADO, CHAVE_DA_JANELA, EXPIROU, SEM_ILHA, PonteLocal  # noqa: E402

sys.path.insert(0, str(AGENTE / "skills"))
from _comum import controle  # noqa: E402
controle.ARQUIVO_LOG = Path(tempfile.mkdtemp()) / "controle_pc.log"      # o vigia do mouse escreve até depois do teste: nunca no registro de verdade

GANCHO = AGENTE / "ilha" / "gancho_claude.py"


PONTES = {}                  # {arquivo: a ponte aberta nele}: a chave de uma janela só o agente dá, e aqui o agente é o próprio teste
_iniciar = PonteLocal.iniciar
PonteLocal.iniciar = lambda ponte: PONTES.__setitem__(str(ponte.arquivo), ponte) or _iniciar(ponte)


def chaveDe(arquivo, papel="ilha", app=""):
    return PONTES[str(arquivo)].ambiente(papel, app)[CHAVE_DA_JANELA]


class IlhaFalsa:
    """Faz o papel da janela: entra na ponte, guarda o que chega e responde."""

    def __init__(self, arquivo, chave=None, papel="ilha", app=""):
        p = json.loads(Path(arquivo).read_text(encoding="utf-8"))
        if papel != "gancho" and chave is None:
            chave = chaveDe(arquivo, papel, app)
        self.s = socket.create_connection(("127.0.0.1", p["porta"]), timeout=5)
        self.leitor = self.s.makefile("rb")
        self.enviar("ENTRAR", {"chave": chave or p["chave"], "papel": papel})

    def enviar(self, acao, dados):
        self.s.sendall((json.dumps({"action": acao, "data": dados}) + "\n").encode())

    def esperar(self, acao, filtro=lambda d: True):
        while True:
            linha = self.leitor.readline()
            if not linha:
                raise EOFError(f"a ponte fechou antes de {acao}")
            env = json.loads(linha)
            if env["action"] == acao and filtro(env["data"]):
                return env["data"]

    def fechar(self):
        self.leitor.close()
        self.s.close()


def emThread(funcao):
    saida = []
    t = threading.Thread(target=lambda: saida.append(funcao()), daemon=True)
    t.start()
    return lambda: (t.join(8), saida[0])[1]


class Base(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.arquivo = Path(self.pasta.name) / "ponte.json"


class TestePonte(Base):
    def setUp(self):
        super().setUp()
        self.ponte = PonteLocal(self.arquivo).iniciar()
        self.addCleanup(self.ponte.parar)

    def ilha(self, **kw):
        i = IlhaFalsa(self.arquivo, **kw)
        self.addCleanup(i.fechar)
        return i

    def test_chave_errada_e_recusada(self):
        i = self.ilha(chave="errada")
        with self.assertRaises((EOFError, ConnectionError)):
            i.esperar("OK")
        self.assertFalse(self.ponte.temIlha())

    def test_lixo_na_entrada_nao_derruba_a_ponte(self):
        for lixo in (b"GET / HTTP/1.1\r\n\r\n", b"[]\n", b"\xff\xfe\n", b'{"action":"ENTRAR","data":[1]}\n'):
            with socket.create_connection(("127.0.0.1", self.ponte.porta)) as s:
                s.sendall(lixo)
        self.ilha().esperar("OK")

    def test_pedido_respondido(self):
        i = self.ilha()
        i.esperar("OK")
        r = emThread(lambda: self.ponte.pedir({"titulo": "t"}, 5))
        p = i.esperar("PEDIDO")
        self.assertTrue(self.ponte.temPedido())
        i.enviar("RESPONDER", {"id": p["id"], "decisao": "permitir"})
        self.assertEqual(r(), {"decisao": "permitir"})
        self.assertFalse(self.ponte.temPedido())

    def test_sem_ilha_expirado_e_ilha_que_cai(self):
        self.assertEqual(self.ponte.pedir({}, 5), SEM_ILHA)
        i = self.ilha()
        i.esperar("OK")
        self.assertEqual(self.ponte.pedir({}, 0.2), EXPIROU)
        r = emThread(lambda: self.ponte.pedir({"titulo": "cai"}, 5))
        i.esperar("PEDIDO", lambda d: d.get("titulo") == "cai")
        i.fechar()
        self.assertEqual(r(), SEM_ILHA)

    def test_gancho_nao_responde_pedidos(self):
        i = self.ilha()
        i.esperar("OK")
        g = self.ilha(papel="gancho")
        g.esperar("OK")
        r = emThread(lambda: self.ponte.pedir({}, 1))
        p = i.esperar("PEDIDO")
        g.enviar("RESPONDER", {"id": p["id"], "decisao": "permitir"})
        self.assertEqual(r(), EXPIROU)

    def test_app_nao_e_ilha_e_so_manda_o_que_pode(self):
        recebidas, daIlha = [], []
        self.ponte.aoReceberApp = lambda acao, dados: recebidas.append(acao)
        self.ponte.aoReceber = lambda acao, dados: daIlha.append(acao)
        app = self.ilha(papel="app", app="calendario")
        app.esperar("OK")
        self.assertFalse(self.ponte.temIlha())
        self.assertEqual(self.ponte.pedir({}, 5), SEM_ILHA)
        i = self.ilha()
        i.esperar("OK")
        r = emThread(lambda: self.ponte.pedir({}, 1))
        p = i.esperar("PEDIDO")
        for acao in ("RESPONDER", "MENSAGEM", "PERMISSOES", "CALENDARIO_VER"):
            app.enviar(acao, {"id": p["id"], "decisao": "permitir", "texto": "oi"})
        self.assertEqual(r(), EXPIROU)
        self.assertEqual((recebidas, daIlha), (["CALENDARIO_VER"], []))
        self.ponte.avisarApps("FIM")
        self.assertEqual(json.loads(app.leitor.readline())["action"], "FIM")      # nem o pedido nem o fechamento dele chegaram ao app
        self.ponte.parar()
        self.assertEqual(app.leitor.readline(), b"")

    def recusada(self, **kw):
        i = self.ilha(**kw)
        with self.assertRaises((EOFError, ConnectionError)):
            i.esperar("OK")

    def test_a_chave_do_arquivo_e_so_a_dos_ganchos(self):
        """Quem lê dados/ponte_local.json não vira a ilha, nem um app: o papel é o da chave, e não o que o cliente diz."""
        for papel in ("ilha", "painel", "app", "relogio", "escritorio", None):
            self.recusada(chave=self.ponte.chave, papel=papel)
        self.assertFalse(self.ponte.temIlha())
        self.assertEqual(set(json.loads(self.arquivo.read_text(encoding="utf-8"))), {"porta", "chave", "pid"})
        recebidas = []
        self.ponte.aoReceberApp = lambda acao, dados: recebidas.append(acao)
        app = self.ilha(papel="ilha", chave=chaveDe(self.arquivo, "app", "navegador"))         # diz que é a ilha, e a chave diz que não
        app.esperar("OK")
        self.assertFalse(self.ponte.temIlha())

    def test_a_chave_da_janela_vale_uma_vez(self):
        chave = chaveDe(self.arquivo)
        self.ilha(chave=chave).esperar("OK")
        self.recusada(chave=chave)
        velha, nova = chaveDe(self.arquivo), chaveDe(self.arquivo)          # a janela que não chegou a entrar perde a dela
        self.recusada(chave=velha)
        self.ilha(chave=nova).esperar("OK")
        for errado in (("app", ""), ("app", "banco"), ("gancho", ""), ("ilha", "email")):
            with self.assertRaises(ValueError):
                self.ponte.ambiente(*errado)
        self.assertNotIn(CHAVE_DA_JANELA, os.environ)                       # nem o Claude nem outro programa que o agente abra a herda

    def test_cada_app_so_faz_e_so_ve_o_que_e_dele(self):
        recebidas, todas = [], sorted(set().union(ACOES_DA_ILHA, *ACOES_POR_APP.values()))
        self.ponte.aoReceberApp = lambda acao, dados: recebidas.append((acao, dados))
        for app, suas in ACOES_POR_APP.items():
            i = self.ilha(papel="app", app=app)
            i.esperar("OK")
            recebidas.clear()
            for acao in todas:
                i.enviar(acao, {})
            i.enviar("APP_PRONTO", {"app": "outro", "pid": 1})
            fim = time.monotonic() + 5
            while not any(a == "APP_PRONTO" for a, _ in recebidas) and time.monotonic() < fim:
                time.sleep(0.01)
            self.assertEqual({a for a, _ in recebidas}, suas | {"APP_PRONTO"}, app)
            self.assertEqual(recebidas[-1], ("APP_PRONTO", {"app": app, "pid": 1}))              # não fala por outro app
        i = self.ilha(papel="app", app="navegador")
        i.esperar("OK")
        self.ponte.avisarApps("EMAIL_LIDO", {"texto": "particular"})
        self.ponte.avisarApps("CALENDARIO", {})
        self.ponte.avisarApps("NAVEGADOR_ABRIR", {"url": "x"})
        self.assertEqual(json.loads(i.leitor.readline())["action"], "NAVEGADOR_ABRIR")

    def test_a_ilha_so_manda_o_que_esta_na_lista(self):
        recebidas = []
        self.ponte.aoReceber = lambda acao, dados: recebidas.append(acao)
        i = self.ilha()
        i.esperar("OK")
        for acao in ("EMAIL_ENVIAR", "GITHUB_PERMITIR", "LLM_SALVAR", "PERMISSOES", "INVENTADA", "MENSAGEM"):
            i.enviar(acao, {})
        fim = time.monotonic() + 5
        while not recebidas and time.monotonic() < fim:
            time.sleep(0.01)
        self.assertEqual(recebidas, ["MENSAGEM"])

    def test_as_listas_batem_com_as_telas(self):
        """Tudo o que a ilha e os apps mandam está na lista deles, e o que o agente trata também."""
        import re
        ler = lambda *nomes: "\n".join((AGENTE / n).read_text(encoding="utf-8") for n in nomes)
        qml = lambda *inicios: "\n".join(p.read_text(encoding="utf-8") for p in sorted((AGENTE / "ilha" / "telas").glob("*.qml")) if p.name.startswith(inicios))
        manda = lambda texto: set(re.findall(r'ponte\.enviar\((?:[^"()]*\? )?"([A-Z_]+[A-Z])"', texto))
        ilha = manda(ler("ilha/telas/Ilha.qml", "ilha/telas/AbaTarefas.qml", "ilha/telas/AbaVoz.qml"))
        self.assertGreater(len(ilha), 30)
        self.assertLessEqual(ilha, ACOES_DA_ILHA)
        trata = ler("controller/controlador_ilha.py").partition("def _aoReceber(")[2].partition("def _conectarUsuario")[0]
        self.assertLessEqual(set(re.findall(r'"([A-Z]+_[A-Z_]*[A-Z]|MENSAGEM)"', trata)) - {"HISTORICO", "AVISO"}, ACOES_DA_ILHA)
        for app, inicios in (("email", ("AppEmail", "Email")), ("github", ("AppGithub", "Github")), ("whatsapp", ("AppWhatsapp", "Whatsapp")),
                             ("navegador", ("AppNavegador", "Navegador")), ("calendario", ("AppCalendario", "AbaCalendario")), ("escritorio", ("AppEscritorio",))):
            self.assertTrue(manda(qml(*inicios)))
            self.assertLessEqual(manda(qml(*inicios)), ACOES_POR_APP[app])

    def test_o_gancho_nao_se_passa_por_outra_parte(self):
        i = self.ilha()
        i.esperar("OK")
        g = self.ilha(papel="gancho")
        g.esperar("OK")
        g.enviar("AVISAR", {"origem": "agente", "titulo": "t", "texto": "x", "cartao": {"botoes": [{"acao": "MENSAGEM"}]}, "botoes": [1]})
        self.assertEqual(i.esperar("AVISO"), {"origem": "claude", "titulo": "t", "texto": "x"})
        g.enviar("PEDIR", {"espera": 1, "pedido": {"origem": "agente", "id": "meu", "titulo": "t"}})
        p = i.esperar("PEDIDO")
        self.assertEqual((p["origem"], p["id"] != "meu"), ("claude", True))

    def test_gancho_que_sai_tira_o_pedido_da_ilha(self):
        i = self.ilha()
        i.esperar("OK")
        g = self.ilha(papel="gancho")
        g.esperar("OK")
        g.enviar("PEDIR", {"espera": 30, "pedido": {}})
        p = i.esperar("PEDIDO")
        g.fechar()
        self.assertEqual(i.esperar("PEDIDO_FECHADO")["id"], p["id"])
        self.assertNotEqual(CANCELADO, "permitir")

    def test_gancho_que_sai_antes_de_o_pedido_aparecer(self):
        i = self.ilha()
        i.esperar("OK")
        chegou, segue = threading.Event(), threading.Event()
        self.ponte.aoPedidoDoGancho = lambda p: (chegou.set(), segue.wait(5))
        g = self.ilha(papel="gancho")
        g.esperar("OK")
        g.enviar("PEDIR", {"espera": 30, "pedido": {}})
        self.assertTrue(chegou.wait(5))
        g.fechar()
        time.sleep(0.2)
        segue.set()
        i.esperar("PEDIDO")
        i.s.settimeout(3)
        i.esperar("PEDIDO_FECHADO")
        self.assertFalse(self.ponte.temPedido())

    def test_janela_que_entra_nao_trava_com_quem_avisa(self):
        """A pilha de tarefas avisa as janelas com a trava dela na mão, e o estado de entrada lê a pilha."""
        pilha, entrou = threading.RLock(), threading.Event()

        def estado(cliente):
            entrou.set()
            time.sleep(0.2)
            with pilha:
                cliente.enviar("ESTADO", {"n": 1})
        self.ponte.aoEntrar = estado

        def mudar():
            with pilha:
                entrou.wait(5)
                self.ponte.avisar("ESTADO", {"n": 2})
            return True
        r = emThread(mudar)
        i = self.ilha()
        i.s.settimeout(4)
        self.assertEqual([i.esperar(a) for a in ("OK", "ESTADO", "ESTADO")], [{}, {"n": 1}, {"n": 2}])      # o de entrada vai primeiro
        self.assertTrue(r())

    def test_erro_numa_acao_nao_fecha_a_janela(self):
        erros, recebidas = [], []
        self.ponte.log = lambda texto, nivel="info": erros.append(texto)

        def receber(acao, dados):
            if acao == "TAREFA_MUDAR":
                raise PermissionError("tarefas.json travado")
            recebidas.append(acao)
        self.ponte.aoReceber = receber
        i = self.ilha()
        i.esperar("OK")
        i.enviar("TAREFA_MUDAR", {"id": 1})
        i.enviar("RESPONDER", {"id": ["lista"]})
        i.enviar("MENSAGEM", {"texto": "oi"})
        r = emThread(lambda: self.ponte.pedir({}, 5))
        i.enviar("RESPONDER", {"id": i.esperar("PEDIDO")["id"], "decisao": "permitir"})
        self.assertEqual((r(), recebidas, len(erros)), ({"decisao": "permitir"}, ["MENSAGEM"], 2))
        self.assertIn("tarefas.json travado", erros[0])

    def test_quem_desiste_na_fila_nao_fecha_a_porta(self):
        """No Windows, o accept dá ConnectionResetError quando o outro lado sai antes de ser atendido."""
        a, b = socket.socketpair()
        self.addCleanup(b.close)
        chamadas = []

        class Escuta:
            def accept(escuta):
                chamadas.append(1)
                if len(chamadas) == 1:
                    raise ConnectionResetError(10054, "fechou")
                if len(chamadas) == 2:
                    return a, None
                self.ponte._escuta = None
                raise OSError("fechada")
        escuta, verdadeira = Escuta(), self.ponte._escuta
        self.addCleanup(verdadeira.close)
        self.ponte._escuta = escuta
        with b.makefile("rb") as leitor:
            t = threading.Thread(target=self.ponte._aceitar, args=(escuta,), daemon=True)
            t.start()
            b.sendall((json.dumps({"action": "ENTRAR", "data": {"chave": self.ponte.chave, "papel": "gancho"}}) + "\n").encode())
            b.settimeout(3)
            self.assertEqual(json.loads(leitor.readline())["action"], "OK")
            t.join(3)
        self.assertFalse(t.is_alive())

    def test_o_numero_do_processo_sai_com_a_janela(self):
        i = self.ilha()
        i.esperar("OK")
        app = self.ilha(papel="app", app="email")
        app.fechar()
        app = IlhaFalsa.__new__(IlhaFalsa)
        app.s = socket.create_connection(("127.0.0.1", self.ponte.porta), timeout=5)
        app.leitor = app.s.makefile("rb")
        app.enviar("ENTRAR", {"chave": chaveDe(self.arquivo, "app", "email"), "pid": 987654})
        app.esperar("OK")
        self.assertIn(987654, contexto_agente.processos)
        app.fechar()
        fim = time.monotonic() + 3
        while 987654 in contexto_agente.processos and time.monotonic() < fim:
            time.sleep(0.02)
        self.assertNotIn(987654, contexto_agente.processos)

    def test_arquivo_travado_ao_abrir(self):
        real, vezes = Path.write_text, []

        def travado(caminho, *a, **k):
            vezes.append(1)
            if len(vezes) < 3:
                raise PermissionError("OneDrive")
            return real(caminho, *a, **k)
        with mock.patch.object(Path, "write_text", travado):
            p = PonteLocal(self.arquivo.with_name("outra.json")).iniciar()
        self.addCleanup(p.parar)
        self.assertEqual(json.loads(p.arquivo.read_text(encoding="utf-8"))["porta"], p.porta)
        with mock.patch.object(Path, "write_text", side_effect=PermissionError("OneDrive")), self.assertRaises(OSError):
            q = PonteLocal(self.arquivo.with_name("terceira.json"))
            q.iniciar()
        self.assertIsNone(q.porta)                       # o painel e o relógio sabem que não há canal

    def test_arquivo_some_ao_fechar(self):
        self.ponte.parar()
        self.assertFalse(self.arquivo.exists())


class TesteControlador(Base):
    def setUp(self):
        super().setUp()
        self.agente = Agente(cerebro=Cerebro())     # eco
        self.config = {"servidor": {"host": "127.0.0.1", "porta": 1, "nome": "agente", "apiKey": ""},
                       "ilha": {"ativa": True, "usuario": "", "conectarServidor": False}}
        self.c = ControladorIlha(self.agente, self.config, arquivo=self.arquivo)
        self.c.iniciar()
        self.addCleanup(self.c.parar)
        self.ilha = IlhaFalsa(self.arquivo)
        self.addCleanup(self.ilha.fechar)
        self.ilha.esperar("SERVIDOR")

    def test_o_conjunto_aberto_fala_com_o_agente(self):
        self.c.layout = lambda: {"posicao": "centro"}
        self.c.mandarLayout()
        self.assertEqual(self.ilha.esperar("LAYOUT", bool), {"posicao": "centro"})
        while not self.agente.eventos.empty():
            self.agente.eventos.get()
        self.ilha.enviar("ILHA_ABERTA", {"aberta": True})
        self.ilha.enviar("RELOGIO_LIGAR", {"ligar": False})
        self.ilha.fechar()                                             # caiu aberta: vale como fechada
        eventos = []
        while len(eventos) < 3:
            ev = self.agente.eventos.get(timeout=3)
            eventos += [ev] if ev[0] == "painel" else []
        self.assertEqual(eventos, [("painel", "ILHA_ABERTA", {"aberta": True}), ("painel", "RELOGIO_LIGAR", {"ligar": False}),
                                   ("painel", "ILHA_ABERTA", {"aberta": False})])

    def test_conversa_sem_servidor(self):
        self.ilha.enviar("MENSAGEM", {"texto": "oi"})
        self.ilha.esperar("ESTADO", lambda d: d["estado"] == "pensando")
        f = self.ilha.esperar("FALA", lambda d: d["quem"] == "agente")
        self.assertEqual((f["texto"], f["local"]), ("[eco] você disse: oi", True))
        self.ilha.esperar("ESTADO", lambda d: d["estado"] == "desconectado")
        outra = IlhaFalsa(self.arquivo)             # reabrir a ilha mostra a conversa
        self.addCleanup(outra.fechar)
        self.assertEqual(len(outra.esperar("HISTORICO")["falas"]), 2)

    def test_confirmar(self):
        for decisao, esperado in (("permitir", True), ("negar", False)):
            p = controle.Pergunta("x")
            p.autor, p.descricao, p.motivo = "ana", "apagar tudo", "perigoso"
            r = emThread(lambda: self.c.confirmar(p, 5))
            d = self.ilha.esperar("PEDIDO")
            self.assertEqual((d["autor"], d["descricao"], d["motivo"]), ("ana", "apagar tudo", "perigoso"))
            self.ilha.enviar("RESPONDER", {"id": d["id"], "decisao": decisao})
            self.assertIs(r(), esperado)
        self.assertIs(self.c.confirmar("x", 0.2), False)    # ninguém respondeu = recusado
        self.ilha.fechar()
        for _ in range(50):
            if not self.c.ponte.temIlha():
                break
            time.sleep(0.05)
        self.assertIsNone(self.c.confirmar("x", 1))         # sem ilha = o painel pergunta

    def test_desligar_e_ligar_a_ilha_depressa(self):
        self.ilha.fechar()
        fim = time.monotonic() + 3
        while self.c.ponte.temIlha() and time.monotonic() < fim:
            time.sleep(0.01)
        abertos = []

        def processo(*a, **k):
            p = mock.Mock(poll=lambda: None, wait=lambda *a: 0)
            abertos.append(p)
            return p
        self.c._abrirProcesso, self.c.faltaInstalar = processo, lambda: False
        self.c.abrirJanela()
        self.c.fecharJanela()                            # ainda abrindo: não ouviu o FECHAR
        abertos[0].terminate.assert_called_once()
        self.c.abrirJanela()
        self.assertEqual(len(abertos), 2)
        self.c.abrirNaAba("voz")
        i = IlhaFalsa(self.arquivo)
        self.addCleanup(i.fechar)
        i.esperar("OK")
        self.assertEqual(i.esperar("ABRIR"), {"aba": "voz"})
        self.c.fecharJanela()                            # aberta: sai sozinha
        i.esperar("FECHAR")
        abertos[1].terminate.assert_not_called()

    def test_ligacao_com_o_servidor_que_cai(self):
        estados, cair = [], []

        class Conexao:
            conectado = True

            def __init__(self, aoReceber, aoCair):
                self.receber = aoReceber
                cair.append(aoCair)

            def conectar(self, *a):
                self.receber({"action": "ACK_CONNECT", "data": {"user": {"name": "Ana"}, "chats": []}})

            def enviar(self, *a, **k):
                pass

            def desconectar(self):
                pass
        with mock.patch.object(usuario_servidor, "ConexaoServidor", Conexao):
            u = usuario_servidor.UsuarioServidor(lambda acao, dados: estados.append(dados.get("estado")))
            u.conectar("127.0.0.1", 1, "Ana")
            fim = time.monotonic() + 3
            while "conectado" not in estados and time.monotonic() < fim:
                time.sleep(0.01)
            cair[0]("caiu")
            time.sleep(0.3)                              # a próxima tentativa só vem em 2 s
            self.assertEqual((u.estado, estados[-1]), ("conectando", "conectando"))
            u.desconectar()

    def test_nome_do_agente_nao_serve_para_o_usuario(self):
        self.ilha.enviar("SERVIDOR_CONECTAR", {"nome": "Agente"})
        self.assertIn("nome do agente", self.ilha.esperar("SERVIDOR_ERRO")["texto"])


class TestePermissaoLocal(Base):
    def setUp(self):
        super().setUp()
        import contexto_agente
        self.ctx = contexto_agente
        antigos = controle.ARQUIVO_CONFIG, controle.ARQUIVO_LOG, controle.cidades.PASTA_DADOS
        pasta = Path(self.pasta.name)
        controle.cidades.PASTA_DADOS = pasta
        controle.ARQUIVO_CONFIG, controle.ARQUIVO_LOG = pasta / "c.json", pasta / "c.log"

        def voltar():
            controle.ARQUIVO_CONFIG, controle.ARQUIVO_LOG, controle.cidades.PASTA_DADOS = antigos
            controle.definirPausa(None)
            controle.definirConfirmador(None)
            self.ctx.local.set(False)
        self.addCleanup(voltar)
        controle.salvarConfig({"ativo": True, "usuariosPermitidos": []})

    def rodar(self, **kw):
        return controle.executar("algo", lambda g: "feito", precisaGui=False, **kw)

    def test_so_a_ilha_dispensa_a_lista(self):
        self.assertIn("Não fiz", self.rodar())
        self.ctx.local.set(True)
        self.assertEqual(self.rodar(), "feito")

    def test_ilha_respeita_o_interruptor_e_a_confirmacao(self):
        self.ctx.local.set(True)
        vistos = []
        controle.definirConfirmador(lambda p: vistos.append(p) or False)
        self.assertIn("recusada", self.rodar(perigosa="motivo", detalhe="texto inteiro"))
        self.assertEqual(vistos[0].descricao, "texto inteiro")
        controle.salvarConfig({"ativo": False})
        self.assertIn("desligado", self.rodar())

    def test_agente_nao_mexe_no_pc_com_pedido_aberto(self):
        self.ctx.local.set(True)
        controle.definirPausa(lambda: True)
        self.assertIn("esperando resposta na ilha", self.rodar())


class TesteGancho(Base):
    def setUp(self):
        super().setUp()
        self.ponte = PonteLocal(self.arquivo).iniciar()
        self.addCleanup(self.ponte.parar)

    def rodar(self, evento):
        r = subprocess.run([sys.executable, str(GANCHO)], input=json.dumps(evento).encode(), capture_output=True,
                           env={**os.environ, "ILHA_PONTE": str(self.arquivo)}, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout else None

    def comIlha(self, evento, resposta):
        i = IlhaFalsa(self.arquivo)
        self.addCleanup(i.fechar)
        i.esperar("OK")
        r = emThread(lambda: self.rodar(evento))
        p = i.esperar("PEDIDO")
        i.enviar("RESPONDER", {"id": p["id"], **resposta})
        return p, r()

    PERMISSAO = {"hook_event_name": "PermissionRequest", "tool_name": "Bash", "cwd": "C:/x/proj",
                 "tool_input": {"command": "rm -rf á", "description": "Apaga"}}

    def test_permissao(self):
        p, r = self.comIlha(self.PERMISSAO, {"decisao": "permitir"})
        self.assertEqual((p["descricao"], p["motivo"]), ("rm -rf á", "Apaga · pasta proj"))
        self.assertEqual(r["hookSpecificOutput"]["decision"], {"behavior": "allow"})
        _, r = self.comIlha(self.PERMISSAO, {"decisao": "negar"})
        self.assertEqual(r["hookSpecificOutput"]["decision"]["behavior"], "deny")
        _, r = self.comIlha(self.PERMISSAO, {"decisao": "la"})
        self.assertIsNone(r)

    def test_trocar_em_todo_o_arquivo_aparece_no_pedido(self):
        edicao = {"file_path": "a.py", "old_string": "x", "new_string": "y"}
        self.assertNotIn("todas", gancho_claude.descrever("Edit", edicao))
        self.assertIn("em todas as vezes", gancho_claude.descrever("Edit", {**edicao, "replace_all": True}))

    def test_pergunta(self):
        entrada = {"questions": [{"question": "Qual?", "header": "h", "options": [{"label": "A"}, {"label": "B"}]}]}
        ev = {"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion", "tool_input": entrada}
        _, r = self.comIlha(ev, {"decisao": "respondido", "respostas": {"Qual?": "B"}})
        saida = r["hookSpecificOutput"]
        self.assertEqual(saida["permissionDecision"], "allow")
        self.assertEqual(saida["updatedInput"], {**entrada, "answers": {"Qual?": "B"}})

    def test_sem_ilha_ou_sem_agente_fica_em_silencio(self):
        self.assertIsNone(self.rodar(self.PERMISSAO))
        self.ponte.parar()
        self.assertIsNone(self.rodar(self.PERMISSAO))
        self.arquivo.write_text('{"porta": 1, "chave": "velha"}')      # agente fechado à força
        self.assertIsNone(self.rodar(self.PERMISSAO))

    def test_aviso_de_fim(self):
        i = IlhaFalsa(self.arquivo)
        self.addCleanup(i.fechar)
        i.esperar("OK")
        self.assertIsNone(self.rodar(self.FIM))
        self.assertEqual(i.esperar("AVISO"), self.AVISO)

    FIM = {"hook_event_name": "Stop", "last_assistant_message": "Pronto", "cwd": "C:/x/proj", "session_id": "s1"}
    AVISO = {"origem": "claude", "titulo": "O Claude terminou · proj", "texto": "Pronto", "conversa": "s1", "tipo": "Stop", "pasta": "proj"}

    def test_sem_a_janela_da_ilha_o_aviso_chega_ao_agente(self):
        chegou, pedidos = [], []
        self.ponte.aoAviso, self.ponte.aoPedidoDoGancho = chegou.append, pedidos.append
        self.rodar(self.FIM)
        self.assertIsNone(self.rodar(self.PERMISSAO))            # sem ninguém para clicar, o Claude pergunta do jeito dele
        fim = time.monotonic() + 5
        while not chegou and time.monotonic() < fim:
            time.sleep(0.02)
        self.assertEqual((chegou, pedidos), ([self.AVISO], []))

    def test_pedido_que_expira_vira_aviso_e_o_respondido_nao(self):
        chegou, pedidos = [], []
        self.ponte.aoAviso, self.ponte.aoPedidoDoGancho = chegou.append, pedidos.append
        i = IlhaFalsa(self.arquivo)
        self.addCleanup(i.fechar)
        i.esperar("OK")
        self.comIlha(self.PERMISSAO, {"decisao": "negar"})
        g = IlhaFalsa(self.arquivo, papel="gancho")
        self.addCleanup(g.fechar)
        g.enviar("PEDIR", {"espera": 1, "pedido": {"tipo": "permissao", "descricao": "x"}})
        self.assertEqual(g.esperar("RESPOSTA")["decisao"], EXPIROU)
        fim = time.monotonic() + 5
        while not chegou and time.monotonic() < fim:
            time.sleep(0.02)
        self.assertEqual([p["descricao"] for p in pedidos], ["rm -rf á", "x"])
        self.assertEqual(chegou, [{"origem": "claude", "tipo": "permissao", "descricao": "x"}])


class TesteInstalador(Base):
    def test_liga_e_desliga_sem_mexer_no_resto(self):
        original = {"model": "x", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "meu"}]}]}}
        ligado = instalar_claude.instalar(original)
        self.assertEqual(set(ligado["hooks"]), {"PermissionRequest", "PreToolUse", "Notification", "Stop"})
        self.assertEqual(len(ligado["hooks"]["Stop"]), 2)
        self.assertEqual(instalar_claude.instalar(ligado), ligado)      # repetir não duplica
        self.assertEqual(instalar_claude.remover(ligado), original)

    def test_json_invalido_nao_e_tocado(self):
        arq = Path(self.pasta.name) / "settings.json"
        arq.write_text("{quebrado")
        r = subprocess.run([sys.executable, str(AGENTE / "ilha" / "instalar_claude.py"), "--sim", "--arquivo", str(arq)],
                           capture_output=True)
        self.assertEqual((r.returncode, arq.read_text()), (1, "{quebrado"))


if __name__ == "__main__":
    unittest.main()
