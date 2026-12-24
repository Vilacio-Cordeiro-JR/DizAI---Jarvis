"""Relógio-ilha: o que os orbs mostram, o calendário, o processo do relógio, a página do painel e o desenho.
Nada aqui abre o relógio de verdade na tela. Rode na pasta do projeto:  python testes/test_relogio.py -v"""
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import date, datetime, time as Hora, timedelta
from math import hypot
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills"), str(RAIZ / "testes"), str(RAIZ / "ilha")]
import contexto_agente  # noqa: E402
import orbs  # noqa: E402
from calendario import skill  # noqa: E402
from cronometro import skill as skillCronometro  # noqa: E402
from controller import instantaneo  # noqa: E402
from controller import monitor as modMonitor  # noqa: E402
from controller import relogio as modRelogio  # noqa: E402
from controller.ponte_local import PonteLocal  # noqa: E402
from model.apps import agenda  # noqa: E402
from model.ia.cerebro import Cerebro  # noqa: E402
from test_bandeja import Base as BasePainel  # noqa: E402
from test_ilha import IlhaFalsa  # noqa: E402

HOJE = date(2026, 12, 22)


class ComAgenda(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        for nome in ("ARQUIVO", "ANOTACOES"):
            p = mock.patch.object(agenda, nome, self.pasta / f"{nome}.json")
            p.start()
            self.addCleanup(p.stop)


class TesteOrbs(unittest.TestCase):
    def test_em_espera_so_dao_voltas(self):
        """O ajuste pedido: nada de ondas. A distância até a caixa e entre os pontos não muda, só a posição."""
        for caixa in ((50, 50, 2), (47, 47, 12), (44, 49, 5)):
            quadros = [orbs.anel(t, caixa) for t in (0, 1.3, 5, 9.7)]
            for pontos in quadros:
                for x, y, raio, *_ in pontos:
                    contorno = (abs(x) / (caixa[0] + 7)) ** caixa[2] + abs(y / (caixa[1] + 7)) ** caixa[2]
                    self.assertAlmostEqual(contorno ** (1 / caixa[2]), 1, delta=0.002)
                passos = [hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(pontos, pontos[1:] + pontos[:1])]
                self.assertLess(max(passos) - min(passos), 0.12 * max(passos))
            self.assertEqual(len({tuple(p[2:] for p in q) for q in quadros}), 1)       # os tamanhos também não pulsam
        inicio, depois, volta = (orbs.anel(t, (50, 50, 2))[0] for t in (0, 1, orbs.SEGUNDOS_POR_VOLTA))
        self.assertGreater(depois[1], inicio[1] + 5)                                   # no sentido do relógio
        self.assertAlmostEqual(volta[0], inicio[0], places=6)

    def test_as_animacoes_cabem_no_mostrador(self):
        self.assertEqual(set(orbs.ANIMACOES), {"ouvindo", "pensando", "buscando", "tarefa", "escreve", "pede"})
        for nome, (animacao, _) in orbs.ANIMACOES.items():
            for t in (0, 0.37, 13.9, 5000.5):
                pontos = animacao(t)
                self.assertGreater(len(pontos), 20, nome)
                self.assertTrue(all(hypot(x, y) + r < 32 and 0 <= claro <= 1 and 0 <= a <= 1 for x, y, r, claro, a in pontos), nome)


class TesteCartao(ComAgenda):
    def test_o_mes(self):
        e = agenda.criar("Dentista", HOJE + timedelta(days=1), Hora(15), 60)
        c = modRelogio.cartao(HOJE, hoje=HOJE)
        self.assertEqual((c["titulo"], c["primeiro"], c["dias"], c["hoje"], c["escolhido"]), ("Dezembro 2026", 2, 31, 22, 0))
        self.assertEqual((c["feriados"], c["marcados"], c["dia"]), ([25], [23], "terça-feira, 22"))
        self.assertEqual((c["feriado"], c["itens"]), ("Natal em 3 dias", [["Amanhã, 15:00", "Dentista"]]))
        agenda.criar("Academia", HOJE + timedelta(days=1), Hora(7), 60)
        c = modRelogio.cartao(HOJE + timedelta(days=1), e["id"], HOJE)
        self.assertEqual((c["escolhido"], c["itens"][0]), (23, ["15:00 a 16:00", "Dentista"]))        # o que foi marcado vem primeiro
        c = modRelogio.cartao(date(2027, 1, 5), hoje=HOJE)
        self.assertEqual((c["hoje"], c["escolhido"], c["itens"]), (0, 5, [["Agenda", "Nada marcado"]]))

    def test_proximo_so_se_cabe_no_mostrador(self):
        agora = datetime(2026, 12, 22, 14, 0)
        agenda.criar("Dia todo", HOJE)
        agenda.criar("Passou", HOJE, Hora(13))
        self.assertIsNone(modRelogio.proximo(agora))
        agenda.criar("De manhã", HOJE + timedelta(days=1), Hora(9))
        self.assertIsNone(modRelogio.proximo(agora))                   # daqui a 19 h: a marca apontaria a hora errada
        self.assertEqual(modRelogio.proximo(agora + timedelta(hours=8))["titulo"], "De manhã")


class ComRelogio(ComAgenda):
    def setUp(self):
        super().setUp()
        self.ponte = PonteLocal(self.pasta / "ponte.json").iniciar()
        self.addCleanup(self.ponte.parar)
        self.salvas, self.abertos = [], []
        self.config = {}
        self.r = modRelogio.Relogio(self.config, self.ponte, salvar=lambda: self.salvas.append(dict(self.config["relogio"])), popen=self._popen)
        self.addCleanup(self.r.parar)

    def _popen(self, comando, **k):
        vivo = [True]
        p = mock.Mock(pid=4242 + len(self.abertos), stderr=None, wait=lambda: 0, poll=lambda: None if vivo[0] else 0)
        p.terminate.side_effect = lambda: vivo.__setitem__(0, False)
        self.abertos.append((comando, p))
        return p

    def tela(self):
        t = IlhaFalsa(self.ponte.arquivo, papel="relogio")
        self.addCleanup(t.fechar)
        fim = time.time() + 3
        while not self.ponte.temRelogio() and time.time() < fim:
            time.sleep(0.01)
        return t


class TesteRelogio(ComRelogio):
    def test_liga_uma_vez_desliga_e_lembra(self):
        self.r.iniciar()                                               # nasce ligado
        self.assertEqual(len(self.abertos), 1)
        self.assertEqual(self.abertos[0][0][1:], [str(modRelogio.JANELA), str(self.ponte.arquivo)])
        self.assertEqual(self.r.ligar(True), "")
        self.assertEqual(len(self.abertos), 1)
        self.assertEqual(self.r.altura("inferior-esquerdo"), 151)
        self.r.ligar(False)
        self.abertos[0][1].terminate.assert_called_once()
        self.assertEqual((self.salvas[-1]["ativo"], self.r.altura("inferior-esquerdo"), self.r.ativo()), (False, 0, False))
        with mock.patch.object(self.r, "faltaInstalar", return_value=True):
            self.assertIn("PySide6", self.r.ligar(True))

    def test_escolhas(self):
        self.r.mudar({"estilo": "digital", "tamanho": "G", "segundos": False})
        mudou = mock.Mock()
        self.r.aoMudar = mudou
        self.r.mudar({"posicao": "direita"})
        mudou.assert_called_once()
        self.assertEqual((self.salvas[-1]["posicao"], self.r.estado()["posicao"], self.r.layout()["posicao"]), ("direita",) * 3)
        self.r.mudar({"estilo": "rolex", "tamanho": "XG", "posicao": "teto"})             # não existe: ignora
        self.assertEqual(self.salvas[-1]["posicao"], "direita")
        self.assertEqual({k: self.salvas[-1][k] for k in ("estilo", "tamanho", "segundos", "marcar")},
                         {"estilo": "digital", "tamanho": "G", "segundos": False, "marcar": True})
        c = {"relogio": {"estilo": "sumiu", "tamanho": "P"}}
        modRelogio.Relogio(c, NS())
        self.assertEqual((c["relogio"]["estilo"], c["relogio"]["tamanho"]), ("mergulho", "P"))

    def test_os_orbs_seguem_o_agente(self):
        r, ponte = self.r, self.ponte
        self.assertEqual(r.anim(), "espera")
        ponte.avisar("TAREFAS", {"trabalhando": 1})
        self.assertEqual(r.anim(), "tarefa")
        ponte.avisar("VOZ", {"conversando": True, "fase": "ouvindo", "falando": False})
        self.assertEqual(r.anim(), "ouvindo")
        ponte.avisar("ESTADO", {"estado": "pensando", "repouso": "acordado"})
        self.assertEqual(r.anim(), "pensando")
        r.ferramenta("pesquisar", True)
        self.assertEqual(r.anim(), "buscando")
        r.ferramenta("abrirApp", True)
        self.assertEqual(r.anim(), "tarefa")
        r.ferramenta("abrirApp", False)
        r.ferramenta("pesquisar", False)
        agora = time.monotonic()
        self.assertEqual((r.anim(agora), r.anim(agora + 2)), ("buscando", "pensando"))        # uma rápida ainda aparece
        ponte.avisar("VOZ", {"conversando": True, "fase": "falando", "falando": True})
        self.assertEqual(r.anim(), "escreve")
        r.perguntando(True)
        self.assertEqual(r.anim(), "pede")
        r.perguntando(False)
        with mock.patch.object(ponte, "temPedido", return_value=True):
            self.assertEqual(r.anim(), "pede")
        for acao, dados in (("VOZ", {}), ("TAREFAS", {}), ("ESTADO", {"estado": "conectado"})):
            ponte.avisar(acao, dados)
        self.assertEqual(r.anim(time.monotonic() + 9), "espera")
        ponte.avisar("FALA", {"quem": "usuario", "local": True})
        self.assertEqual(r.anim(agora + 9), "espera")
        ponte.avisar("FALA", {"quem": "agente", "local": True})
        self.assertEqual(r.anim(time.monotonic()), "escreve")

    def test_o_cerebro_avisa_das_ferramentas(self):
        c, vistos = Cerebro(cliente=mock.Mock(), modelo="x"), []
        c.aoExecutar = lambda nome, comecou: vistos.append((nome, comecou))
        c.funcoesDasSkills = {"certa": lambda: "ok", "quebra": lambda: 1 / 0}
        for nome in ("certa", "quebra"):
            c._executar(NS(function=NS(name=nome, arguments="{}")))
        self.assertEqual(vistos, [("certa", True), ("certa", False), ("quebra", True), ("quebra", False)])

    def test_manda_so_o_que_mudou(self):
        self.assertIsNone(self.r.passo())                              # sem relógio na tela, a thread dorme
        self.assertFalse(self.r.mostrar(HOJE))
        t = self.tela()
        self.assertFalse(self.ponte.temIlha())                         # o relógio não responde a pedidos de permissão
        self.r.passo()
        self.assertEqual(t.esperar("RELOGIO")["estilo"], "mergulho")
        self.assertEqual(t.esperar("ANIM"), {"anim": "espera", "jogo": False})
        self.ponte.avisar("ESTADO", {"estado": "conectado", "repouso": "pausado"})
        with mock.patch.object(self.ponte, "avisarRelogio") as avisar:
            self.r.passo()
            self.r.passo()
        avisar.assert_called_once_with("ANIM", {"anim": "espera", "jogo": True})

    def test_abre_dez_minutos_antes_uma_vez(self):
        t = self.tela()
        daqui = datetime.now() + timedelta(minutes=8)
        e = agenda.criar("Reunião", daqui.date(), daqui.time().replace(second=0))
        self.r.passo()
        c = t.esperar("CALENDARIO")
        self.assertEqual((c["itens"][0][1], c["segundos"]), ("Reunião", modRelogio.ABERTO_AVISO))
        with mock.patch.object(self.r, "mostrar") as mostrar:
            self.r.passo()
            mostrar.assert_not_called()
            agenda.mudar(e["id"], hora=(daqui + timedelta(minutes=1)).time())
            self.r.passo()
            mostrar.assert_called_once()                               # mudou de hora: avisa de novo

    def test_a_skill_mostra_no_relogio(self):
        self.addCleanup(contexto_agente.local.reset, contexto_agente.local.set(True))
        with mock.patch.object(contexto_agente, "calendario", lambda dia, destaque=None, janela=False: "janela" if janela else "relogio"):
            self.assertIn("no relógio", skill.verAgenda("hoje"))
            self.assertIn("numa janela", skill.verAgenda("hoje", janela=True))
        with mock.patch.object(contexto_agente, "calendario", None):
            self.assertIn("Nada marcado", skill.verAgenda("hoje"))

    def test_o_agente_abre_le_e_fecha_o_calendario(self):
        self.addCleanup(contexto_agente.local.reset, contexto_agente.local.set(True))
        hoje = date.today()
        e = agenda.criar("Dentista", hoje + timedelta(days=1), Hora(15), 60)
        for frase, nome in (("abre o calendário", "verAgenda"), ("mostra minha agenda", "verAgenda"), ("abre o calendário do relógio", "verAgenda"),
                            ("fecha o calendário", "fecharCalendario"), ("abre o bloco de notas", "abrirApp")):
            self.assertEqual(instantaneo.interpretar(frase)[0], nome, frase)
        t = self.tela()
        self.addCleanup(setattr, contexto_agente, "relogio", None)
        contexto_agente.relogio = self.r
        with mock.patch.object(contexto_agente, "calendario", lambda dia, destaque=None: self.r.mostrar(dia, destaque) and "relogio"):
            texto = skill.verAgenda("hoje")
            self.assertEqual(t.esperar("CALENDARIO")["segundos"], modRelogio.ABERTO)
            for parte in ("no relógio", modRelogio.MESES[hoje.month - 1], f"Próximo compromisso: #{e['id']}", "Dentista", "Próximo feriado"):
                self.assertIn(parte, texto)
            self.assertIn("21 Tiradentes", skill.verAgenda("abril"))
            self.assertEqual(t.esperar("CALENDARIO")["titulo"].split()[0], "Abril")
            self.assertEqual(instantaneo.executar("fecha o calendário", {"fecharCalendario": skill.fecharCalendario}), "Pronto.")
            t.esperar("CALENDARIO_FECHAR")
            self.assertIn("Não fiz", skill.fecharCalendario())
        self.assertEqual(skill._mes("mês que vem", HOJE), (date(2027, 1, 1), 31))
        self.assertEqual(skill._mes("dezembro", HOJE), (HOJE, 10))
        self.assertEqual(skill._mes("março", HOJE)[0], date(2027, 3, 1))
        self.assertIsNone(skill._mes("sexta", HOJE))

    def test_o_monitor_fica_em_cima(self):
        m = modMonitor.Monitor({"monitor": {"canto": "inferior-esquerdo", "itens": ["hora"]}}, arquivo=self.pasta / "monitor.json")
        m.acima, m.aoLado = self.r.altura, self.r.largura

        def lugar(posicao, canto):
            self.r.mudar({"posicao": posicao})
            m.mudarOpcoes({"canto": canto})
            d = json.loads(m.arquivo.read_text(encoding="utf-8"))
            return d["acima"], d["aoLado"]
        self.assertEqual(lugar("esquerda", "inferior-esquerdo"), (151, 0))
        self.assertEqual(lugar("esquerda", "superior-esquerdo"), (0, 0))
        self.assertEqual(lugar("direita", "inferior-esquerdo"), (0, 0))
        self.assertEqual(lugar("direita", "inferior-direito"), (151, 0))
        self.assertEqual(lugar("centro", "inferior-direito"), (0, 0))
        self.r.ilha(True)                                              # o painel da ilha também está daquele lado
        self.assertEqual(lugar("direita", "superior-direito"), (0, modRelogio.LARGURA_ILHA))
        self.assertEqual(lugar("direita", "superior-esquerdo"), (0, 0))
        self.assertEqual(lugar("centro", "superior-esquerdo"), (0, 0))

    def test_com_a_ilha_aberta_o_calendario_so_fecha_com_ela(self):
        self.r.aoMostrar = mostrou = mock.Mock()
        t = self.tela()
        self.r.ilha(True)
        self.r.passo()
        self.assertEqual(t.esperar("CALENDARIO")["segundos"], modRelogio.SEM_PRAZO)
        self.r.passo()
        mostrou.assert_called_once()                                   # uma vez só
        self.r.mostrar(date(2026, 8, 31), segundos=modRelogio.ABERTO_AVISO)          # um aviso no meio não encurta
        self.assertEqual(t.esperar("CALENDARIO")["segundos"], modRelogio.SEM_PRAZO)
        self.assertEqual(self.r.layout()["altura"], modRelogio.alturaCartao(date(2026, 8, 31), "M"))      # seis semanas
        self.r._entrou()                                               # o relógio abriu de novo: o calendário volta
        self.r.passo()
        t.esperar("CALENDARIO")
        self.r.ilha(False)
        self.r.passo()
        t.esperar("CALENDARIO_FECHAR")
        self.assertEqual(self.r.layout()["altura"], modRelogio.alturaCartao(date.today(), "M"))
        self.r.mostrar(HOJE)
        self.assertEqual(t.esperar("CALENDARIO")["segundos"], modRelogio.ABERTO)
        self.r.ligar(False)
        self.assertEqual(self.r.layout()["altura"], 0)


class TesteCronometro(ComRelogio):
    def setUp(self):
        super().setUp()
        self.agora = 1000.0
        p = mock.patch.object(modRelogio.time, "monotonic", lambda: self.agora)
        p.start()
        self.addCleanup(p.stop)
        contexto_agente.relogio = self.r
        self.addCleanup(setattr, contexto_agente, "relogio", None)
        ficha = contexto_agente.local.set(True)
        self.addCleanup(contexto_agente.local.reset, ficha)
        instantaneo.esquecer()

    def fazer(self, acao, depois=0.0):
        resposta = skillCronometro.cronometro(acao)
        self.agora += depois
        return resposta

    def test_a_skill_do_comeco_ao_fim(self):
        self.assertEqual(self.fazer("parar"), "O cronômetro está desligado.")
        self.assertEqual(self.fazer("ligar", 20), "Cronômetro no zero.")
        self.assertEqual(len(self.abertos), 1)                         # o relógio estava fechado: abriu
        self.assertEqual((self.r.tempo(), self.r.crono["estado"]), (0, "zerado"))                 # ligado não é contando
        self.assertIn("parado", self.fazer("registrar"))
        self.assertEqual(self.fazer("iniciar", 12.5), "Cronômetro rodando.")                       # já estava no zero: conta na hora
        self.assertEqual(self.fazer("registrar", 59.5), "Tempo 1: 12,5 segundos.")
        self.assertEqual(self.fazer("registrar"), "Tempo 2: 1 minuto e 12 segundos.")              # registrar não para
        self.assertEqual(self.fazer("ligar"), "O cronômetro já está rodando: 1 minuto e 12 segundos.")
        self.assertEqual(self.fazer("parar", 500), "Parou em 1 minuto e 12 segundos.")
        self.assertEqual(self.fazer("ver"), "Parado em 1 minuto e 12 segundos. Registrados: tempo 1, 12,5 segundos; tempo 2, 1 minuto e 12 segundos.")
        self.assertEqual(self.fazer("iniciar", 3529), "Cronômetro rodando.")                       # continua de onde parou
        self.assertTrue(self.fazer("ver").startswith("Está em 1 hora e 1 segundo."))
        self.assertEqual(self.fazer("reiniciar", modRelogio.PREPARO + 4.56), "Cronômetro rodando.")
        self.assertEqual((self.fazer("parar"), self.r.voltas), ("Parou em 4,5 segundos.", []))
        self.assertEqual((self.fazer("zerar"), self.r.tempo()), ("Cronômetro zerado.", 0))
        self.assertEqual((self.fazer("fechar"), self.r.crono), ("Cronômetro fechado.", None))
        contexto_agente.local.set(False)
        self.assertIn("Não fiz", self.fazer("iniciar"))

    def test_por_voz_vale_a_hora_em_que_a_pessoa_falou(self):
        self.addCleanup(setattr, contexto_agente, "falouEm", None)
        self.fazer("ligar", 5)
        self.fazer("iniciar", 10)
        contexto_agente.falouEm = self.agora
        self.agora += 2                                                # o tempo de transcrever
        ficha = contexto_agente.pedido.set("(voz) registra")
        self.addCleanup(contexto_agente.pedido.reset, ficha)
        self.assertEqual(self.fazer("registrar"), "Tempo 1: 10 segundos.")
        self.assertEqual(self.fazer("parar"), "Parou em 10 segundos.")
        contexto_agente.pedido.set("parar")                            # escrito: vale agora
        self.fazer("iniciar", 1)
        self.assertEqual(self.fazer("parar"), "Parou em 11 segundos.")

    def test_zerado_volta_a_mostrar_a_hora(self):
        with mock.patch.object(self.ponte, "temRelogio", return_value=True), mock.patch.object(self.ponte, "avisarRelogio") as avisar:
            self.fazer("iniciar", 5)
            self.r.passo()
            self.fazer("zerar")
            self.assertLessEqual(self.r.passo(), modRelogio.ZERADO)
            self.agora += modRelogio.ZERADO
            self.r.passo()
        estados = [c.args[1].get("estado") for c in avisar.call_args_list if c.args[0] == "CRONOMETRO"]
        self.assertEqual(estados, ["rodando", "zerado", None])

    def test_por_voz_sem_modelo(self):
        for frase, acao in (("liga o cronômetro", "ligar"), ("Cronômetro!", "ligar"), ("dispara o cronômetro", "iniciar"), ("inicia o cronômetro", "iniciar"),
                            ("registra o tempo", "registrar"), ("marca o tempo no cronômetro", "registrar"), ("para o cronômetro", "parar"),
                            ("continua o cronômetro", "iniciar"), ("zera o cronômetro", "zerar"), ("reinicia o cronômetro", "reiniciar"),
                            ("Não, o Jarvis inicio o cronômetro", "iniciar"), ("Para o cronômetro e me vê quanto tempo deu", "parar"),
                            ("liga o cronômetro no zero", "ligar"), ("pode disparar o cronômetro", "iniciar"),
                            ("quanto deu no cronômetro?", "ver"), ("desliga o cronômetro", "fechar")):
            self.assertEqual(instantaneo.interpretar(frase, agora=float("inf")), ("cronometro", {"acao": acao}), frase)
        for frase in ("dispara", "registra", "para", "inicia o cronômetro e abre o Chrome"):
            self.assertIsNone(instantaneo.interpretar(frase), frase)                       # desligado, sozinhas não são do cronômetro
        self.assertEqual(instantaneo.interpretar("pausa")[0], "pressionarTecla")
        funcoes = {"cronometro": skillCronometro.cronometro}
        self.assertEqual(instantaneo.executar("liga o cronômetro", funcoes), "Pronto.")
        self.agora += 100
        self.assertEqual(instantaneo.executar("pode disparar", funcoes, estrito=True), "Pronto.")
        self.agora += 200
        self.assertEqual(instantaneo.executar("registra", funcoes), "Tempo 1: 3 minutos e 20 segundos.")
        self.assertEqual(instantaneo.executar("para", funcoes), "Parou em 3 minutos e 20 segundos.")
        instantaneo._midia["em"] = self.agora + 1                      # a música veio depois: "pausa" é dela, "zera" não
        self.assertEqual(instantaneo.interpretar("pausa")[0], "pressionarTecla")
        self.assertEqual(instantaneo.executar("zera", funcoes), "Pronto.")


class TestePainel(BasePainel):
    def test_liga_muda_e_mostra_o_calendario(self):
        abertos = []

        def popen(comando, **k):
            abertos.append(comando)
            return mock.Mock(pid=777, stderr=None, wait=lambda: 0, poll=lambda: None)
        self.trocar(modRelogio, "subprocess", mock.Mock(Popen=popen))
        for nome in ("ARQUIVO", "ANOTACOES"):
            self.trocar(agenda, nome, self.pasta / f"{nome}.json")
        p = self.abrir()
        j = IlhaFalsa(p.ilha.ponte.arquivo, papel="painel")
        self.addCleanup(j.fechar)
        apps = {a["id"]: a for a in j.esperar("APPS")["lista"]}
        self.assertEqual((apps["relogio"]["chave"], apps["relogio"]["ligado"]), (True, False))
        self.assertEqual([e["id"] for e in j.esperar("RELOGIO")["estilos"]], list(modRelogio.ESTILOS))
        self.assertEqual(abertos, [])
        j.enviar("RELOGIO_LIGAR", {"ligar": True})
        self.assertTrue(j.esperar_girando(self, "RELOGIO", lambda d: d["ligado"])["ativo"])
        self.assertEqual(len(abertos), 1)
        t = IlhaFalsa(p.ilha.ponte.arquivo, papel="relogio")
        self.addCleanup(t.fechar)
        t.esperar("ANIM")
        j.enviar("RELOGIO_MUDAR", {"estilo": "romano"})
        j.esperar_girando(self, "RELOGIO", lambda d: d["estilo"] == "romano")
        self.assertEqual(self.salvas[-1]["relogio"]["estilo"], "romano")
        self.addCleanup(contexto_agente.local.reset, contexto_agente.local.set(True))
        with mock.patch.object(p.ilha, "_abrirApp") as abrirApp:       # quem pergunta ao agente vê no relógio, sem outra janela
            self.assertIn("no relógio", skill.verAgenda("amanhã"))
            self.assertEqual(t.esperar("CALENDARIO")["segundos"], modRelogio.ABERTO)
            abrirApp.assert_not_called()
            skill.verAgenda("hoje", janela=True)
            abrirApp.assert_called_once()
            j.enviar("APP_ABRIR", {"app": "calendario"})               # pelo painel, o app abre como antes
            self.girar(0.3)
            self.assertEqual(abrirApp.call_count, 2)
            i = IlhaFalsa(p.ilha.ponte.arquivo)                        # a ilha: o conjunto aberto e os apps ao lado do calendário
            self.addCleanup(i.fechar)
            self.assertEqual([a["id"] for a in i.esperar("LAYOUT")["apps"]], list(apps))
            i.enviar("APP_ABRIR", {"app": "calendario"})
            self.girar(0.3)
            self.assertEqual(abrirApp.call_count, 3)
        i.enviar("ILHA_ABERTA", {"aberta": True})
        self.girar(0.3)
        t.esperar("CALENDARIO", lambda d: d["segundos"] == modRelogio.SEM_PRAZO)
        self.trocar(p.monitor, "ligar", mock.Mock(return_value=""))
        i.enviar("MONITOR_LIGAR", {"ligar": True})
        self.girar(0.3)
        p.monitor.ligar.assert_called_once_with(True)
        i.fechar()                                                     # a ilha caiu aberta: o calendário não fica preso
        self.girar(0.3)
        t.esperar("CALENDARIO_FECHAR")
        i = IlhaFalsa(p.ilha.ponte.arquivo)
        self.addCleanup(i.fechar)
        i.enviar("RELOGIO_LIGAR", {"ligar": False})
        d = i.esperar_girando(self, "LAYOUT", lambda d: not d["altura"])
        self.assertFalse(next(a for a in d["apps"] if a["id"] == "relogio")["ligado"])


@unittest.skipIf(os.environ.get("SEM_QT"), "sem Qt")
class TesteTelas(unittest.TestCase):
    def setUp(self):
        import PySide6.QtQuick  # noqa: F401
        from PySide6.QtWidgets import QApplication
        self.app = QApplication.instance() or QApplication([])
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)

    def achar(self, janela, nome):
        pilha = [janela.contentItem()]          # o que nasce num Repeater não aparece no findChild
        while pilha:
            i = pilha.pop()
            if i.objectName() == nome:
                return i
            pilha += i.childItems()

    def test_pagina_do_relogio(self):
        from PySide6.QtCore import Q_ARG, QMetaObject, QObject
        import painel_janela
        self.motor, ponte, janela = painel_janela.criar(self.pasta / "ponte.json")
        enviados = []
        ponte.enviar = lambda acao, dados: enviados.append((acao, dados.toVariant()))
        ponte.recebido.emit("APPS", {"lista": [{"id": "relogio", "nome": "Relógio", "descricao": "x", "chave": True, "ligado": False}]})
        ponte.recebido.emit("RELOGIO", modRelogio.Relogio({}, NS()).estado())
        janela.setProperty("aba", "apps")
        self.app.processEvents()
        QMetaObject.invokeMethod(self.achar(janela, "ligar_relogio"), "mudar", Q_ARG(bool, True))
        QMetaObject.invokeMethod(self.achar(janela, "configurar_relogio"), "acionado")
        self.app.processEvents()
        self.assertTrue(janela.findChild(QObject, "paginaRelogio").property("visible"))
        for estilo in modRelogio.ESTILOS:
            self.assertGreater(self.achar(janela, "miniatura_" + estilo).property("implicitWidth"), 0, estilo)       # a imagem carregou
        self.assertTrue(self.achar(janela, "estilo_mergulho").property("escolhido"))
        QMetaObject.invokeMethod(self.achar(janela, "estilo_mergulho"), "escolher")                         # já é ele: nada muda
        QMetaObject.invokeMethod(self.achar(janela, "estilo_digital"), "escolher")
        QMetaObject.invokeMethod(self.achar(janela, "tamanho_G"), "acionado")
        self.assertEqual([self.achar(janela, "posicao_" + k).property("tipo") for k in modRelogio.POSICOES], ["principal", "normal", "normal"])
        QMetaObject.invokeMethod(self.achar(janela, "posicao_direita"), "acionado")
        QMetaObject.invokeMethod(self.achar(janela, "relogioSegundos"), "mudar", Q_ARG(bool, False))
        self.assertEqual(enviados, [("RELOGIO_LIGAR", {"ligar": True}), ("RELOGIO_MUDAR", {"estilo": "digital"}),
                                    ("RELOGIO_MUDAR", {"tamanho": "G"}), ("RELOGIO_MUDAR", {"posicao": "direita"}), ("RELOGIO_MUDAR", {"segundos": False})])

    def test_o_conjunto_da_ilha_aberta(self):
        """O painel, o calendário (do relógio) e a coluna dos apps: dentro da tela, sem um em cima do outro, nos três lados."""
        from PySide6.QtCore import QMetaObject, QRect
        import ilha
        import overlay_relogio as o
        livre = QRect(0, 0, 1360, 768)
        tela = mock.Mock(primaryScreen=lambda: NS(availableGeometry=lambda: livre), platformName=lambda: "offscreen")
        for modulo in (ilha, o):
            p = mock.patch.object(modulo, "QGuiApplication", tela)
            p.start()
            self.addCleanup(p.stop)
        self.motor, ponte, janela = ilha.criar(self.pasta / "ponte.json")
        self.addCleanup(janela.close)
        enviados = []
        ponte.enviar = lambda acao, dados=None: enviados.append((acao, dados.toVariant() if hasattr(dados, "toVariant") else dados))
        w = o.Relogio()
        self.addCleanup(w.close)
        w.show()                                                       # antes: ganhar o foco fecharia a ilha
        self.app.processEvents()
        apps = [{"id": i, "nome": i, "icone": "x", "chave": i in ("monitor", "relogio"), "ligado": i == "relogio"} for i in ("calendario", "monitor", "relogio", "email", "github", "navegador")]
        apps.append({"id": "escritorio", "nome": "Escritório", "icone": "x", "chave": True, "abre": True, "ligado": True, "ponto": True})
        fechada = janela.geometry()
        janela.abrir("agente")
        janela.setProperty("fixada", True)
        r = modRelogio.Relogio({}, NS())
        r.ilha(True)
        with mock.patch.object(agenda, "ARQUIVO", self.pasta / "a.json"), mock.patch.object(agenda, "ANOTACOES", self.pasta / "b.json"):
            for posicao in modRelogio.POSICOES:
                for tamanho, dia in (("M", HOJE), ("G", date(2026, 8, 31)), ("P", date(2026, 2, 1))):      # cinco, seis e quatro semanas
                    r.c.update(posicao=posicao, tamanho=tamanho)
                    r._comIlha = (dia, HOJE)
                    w.receber("RELOGIO", r.c)
                    w.receber("CALENDARIO", {**modRelogio.cartao(dia, hoje=HOJE), "segundos": 1e9})
                    medidas = r.layout()
                    self.assertEqual((medidas["altura"], medidas["largura"]), (w.alturaCartao(), w.larguraCartao))
                    ponte.recebido.emit("LAYOUT", {**medidas, "apps": apps})
                    self.app.processEvents()
                    painel, coluna = (janela.property(n).toRect() for n in ("painel", "coluna"))
                    cartao = QRect(w.x() + int(w._aoLado(o.FORA, w.larguraCartao)), w.y() + w.height() - o.FORA - w.alturaCartao(), w.larguraCartao, w.alturaCartao())
                    for a, b in ((painel, cartao), (painel, coluna), (cartao, coluna)):
                        self.assertTrue(livre.contains(a) and livre.contains(b), (posicao, tamanho, a, b))
                        self.assertFalse(a.intersects(b), (posicao, tamanho, a, b))
                    self.assertGreaterEqual(painel.height(), 320)
                    if posicao == "centro":
                        self.assertEqual({(q.x() * 2 + q.width()) for q in (painel, cartao)}, {1360})
                    else:                                              # as bordas do painel são as do calendário com os apps
                        self.assertEqual((painel.left(), painel.right()), (min(cartao.left(), coluna.left()), max(cartao.right(), coluna.right())))
                        self.assertEqual(coluna.left() > cartao.left(), posicao == "esquerda")
                    self.assertTrue(janela.geometry().contains(painel) and janela.geometry().contains(coluna), (posicao, tamanho, janela.geometry(), painel, coluna))
                    fim = time.time() + 2                              # a máscara só tem o painel e a coluna depois da animação
                    certa = {painel.getRect(), coluna.getRect()}
                    while time.time() < fim and {q.translated(janela.position()).getRect() for q in janela.mask()} != certa:
                        self.app.processEvents()
                    self.assertFalse(janela.mask().translated(janela.position()).intersects(cartao))
                    self.assertEqual({q.translated(janela.position()).getRect() for q in janela.mask()}, certa)
        grade = self.achar(janela, "gradeApps")                        # 3 colunas x 7 linhas de quadrados iguais, com as vagas
        quadrados = [i for i in grade.childItems() if i.width()]
        fim = time.time() + 2                                          # a Grid só arruma os quadrados no quadro seguinte
        while time.time() < fim and max(i.y() + i.height() for i in quadrados) > grade.height():
            self.app.processEvents()
        self.assertEqual((len(quadrados), len({i.x() for i in quadrados}), len({i.y() for i in quadrados})), (21, 3, 7))
        self.assertTrue(all(36 <= i.width() == i.height() <= 44 and grade.width() >= i.x() + i.width() and grade.height() >= i.y() + i.height() for i in quadrados))
        self.assertEqual([i.objectName() for i in quadrados[:8]], ["app_" + a["id"] for a in apps] + ["vaga"])
        nome = self.achar(janela, "nomeDoApp")
        self.assertFalse(nome.isVisible())
        janela.requestActivate()
        self.app.processEvents()
        self.achar(janela, "app_escritorio").forceActiveFocus()        # pelo teclado: o nome aparece e o Enter abre
        self.assertTrue(nome.isVisible())
        for nome in ("calendario", "monitor", "relogio"):
            QMetaObject.invokeMethod(self.achar(janela, "app_" + nome), "usar")
        self.assertEqual(enviados[-3:], [("APP_ABRIR", {"app": "calendario"}), ("MONITOR_LIGAR", {"ligar": True}), ("RELOGIO_LIGAR", {"ligar": False})])
        QMetaObject.invokeMethod(self.achar(janela, "app_escritorio"), "usar")                 # abre a sala, sem mudar o interruptor
        self.assertEqual(enviados[-1], ("APP_ABRIR", {"app": "escritorio"}))
        antes = janela.property("painel").toRect()                     # um pedido com a ilha aberta: no lugar do painel, com os botões à vista
        ponte.recebido.emit("PEDIDO", {"id": "1", "tipo": "permissao", "origem": "agente", "titulo": "x", "autor": "", "motivo": "y",
                                       "descricao": "linha\n" * 40, "expiraEm": time.time() + 60, "espera": 60})
        self.app.processEvents()
        forma, rolagem = self.achar(janela, "forma"), self.achar(janela, "rolagemPedido")
        self.assertEqual((forma.property("alvoLargura"), forma.y()), (antes.width(), antes.y()))
        self.assertLessEqual(forma.property("alvoAltura"), antes.height())
        self.assertLessEqual(rolagem.property("contentHeight"), rolagem.height())
        ponte.recebido.emit("PEDIDO_FECHADO", {"id": "1"})
        r.c["ativo"] = False                                           # sem relógio não há calendário: os apps logo embaixo do painel
        for posicao in modRelogio.POSICOES:
            r.c["posicao"] = posicao
            ponte.recebido.emit("LAYOUT", {**r.layout(), "apps": apps})
            painel, coluna = (janela.property(n).toRect() for n in ("painel", "coluna"))
            self.assertEqual((coluna.y(), coluna.width()), (painel.y() + painel.height() + 8, 182))
            encosta = {"esquerda": coluna.left() == painel.left(), "centro": abs(coluna.center().x() - painel.center().x()) < 2, "direita": coluna.right() == painel.right()}
            self.assertTrue(encosta[posicao] and livre.contains(coluna) and livre.contains(painel), (posicao, painel, coluna))
        janela.fechar()
        self.app.processEvents()
        self.assertEqual(janela.geometry(), fechada)                   # de volta ao alto, no centro
        self.assertEqual([d for a, d in enviados if a == "ILHA_ABERTA"], [{"aberta": True}, {"aberta": False}])

    def test_o_relogio_na_tela(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication
        import overlay_relogio as o
        self.assertEqual((set(o.ESTILOS), o.TAMANHO), (set(modRelogio.ESTILOS), {k: v[1] for k, v in modRelogio.TAMANHOS.items()}))
        w = o.Relogio()
        self.addCleanup(w.close)
        self.assertTrue(w.windowFlags() & Qt.WindowTransparentForInput)        # os cliques passam
        self.assertTrue(w.windowFlags() & Qt.WindowStaysOnTopHint)
        self.assertFalse(w.isVisible())
        area = QGuiApplication.primaryScreen().availableGeometry()
        for estilo in o.ESTILOS:
            for tamanho in o.TAMANHO:
                w.receber("RELOGIO", {"estilo": estilo, "tamanho": tamanho, "segundos": tamanho != "P", "marcar": True})
                w.receber("PROXIMO", {"hora": "15:30"})
                self.assertTrue(w.isVisible())
                self.assertEqual((w.x(), w.y() + w.height()), (area.left(), area.bottom() + 1))
                self.assertFalse(w.grab().isNull())
        w.receber("RELOGIO", {"posicao": "direita"})
        self.assertEqual(w.x() + w.width(), area.right() + 1)
        w.receber("RELOGIO", {"posicao": "centro"})
        self.assertEqual(w.x() * 2 + w.width(), area.width())
        w.receber("RELOGIO", {"posicao": "teto"})
        self.assertEqual(w.x(), area.left())
        for nome in orbs.ANIMACOES:
            w.receber("ANIM", {"anim": nome})
            w.peso = {k: float(k == nome) for k in w.peso}
            w.grab()
        self.assertEqual(o.ponteiros(datetime(2026, 1, 1, 15, 30, 15)), {"h": 105.0, "m": 181.5, "s": 90.0})

    def test_o_cronometro_na_tela(self):
        import overlay_relogio as o
        self.assertEqual(o.PREPARO, modRelogio.PREPARO)
        agora, hora = [1000.0], datetime(2026, 1, 1, 15, 30, 20)
        with mock.patch.object(o.time, "monotonic", lambda: agora[0]):
            w = o.Relogio()                                            # dentro: ele guarda a hora em que nasceu
            self.addCleanup(w.close)
            for estilo in o.ESTILOS:
                w.receber("RELOGIO", {"estilo": estilo, "tamanho": "G", "segundos": False})
                w.receber("CRONOMETRO", {})
                agora[0] += 5
                normal = w._angulos(hora)
                w.receber("CRONOMETRO", {"estado": "rodando", "antes": 0.0, "desde": agora[0] + o.PREPARO})
                self.assertTrue(w._relogio.interval() <= o.QUADRO)     # a ida até as 12h é animada
                agora[0] += o.PREPARO
                self.assertEqual(w._angulos(hora)["s"], 120.0 if estilo == "corrida" else 0.0, estilo)
                self.assertEqual((w._angulos(hora)["h"], w._angulos(hora)["m"]), (normal["h"], normal["m"]))
                agora[0] += 90
                a = w._angulos(hora)
                if estilo == "corrida":                                # os segundos e os minutos nos mostradores pequenos
                    self.assertEqual((a["s"], a["cs"], a["cm"]), (120.0, 180.0, 18.0))
                    self.assertLessEqual({"cs", "cm"}, set(o.camadas(estilo)))
                else:
                    self.assertEqual(a["s"], 180.0)
                self.assertFalse(w.grab().isNull())
                w.receber("CRONOMETRO", {"estado": "pausado", "antes": 90.0, "desde": agora[0]})
                agora[0] += 60
                self.assertEqual(w.cronometrado(), 90.0)
            w.receber("ANIM", {"anim": "ouvindo"})                     # com a conversa aberta, os orbs não cobrem a contagem
            agora[0] += 0.05
            w.andar()
            self.assertEqual((w.peso["ouvindo"], w.peso["espera"]), (0.0, 1.0))
            w.receber("RELOGIO", {"estilo": "digital"})
            digitos = []
            with mock.patch.object(o, "digito", lambda p, n, *a: digitos.append(n)):
                w.receber("CRONOMETRO", {"estado": "pausado", "antes": 754.25, "desde": 0})
                w.grab()
                self.assertEqual("".join(digitos[-6:]), "123425")
                w.receber("CRONOMETRO", {"estado": "pausado", "antes": 3754.5, "desde": 0})
                w.grab()
                self.assertEqual("".join(digitos[-7:]), "1023450")

    def test_o_calendario_abre_e_fecha_sozinho(self):
        import overlay_relogio as o
        w = o.Relogio()
        self.addCleanup(w.close)
        w.receber("RELOGIO", {"estilo": "digital", "tamanho": "G"})
        fechado = w.size()
        with mock.patch.object(agenda, "ARQUIVO", self.pasta / "a.json"), mock.patch.object(agenda, "ANOTACOES", self.pasta / "b.json"):
            c = modRelogio.cartao(date(2026, 8, 31), hoje=HOJE)        # seis semanas: o mês mais alto
        w.receber("CALENDARIO", {**c, "segundos": 5})
        w.abertura = 1.0
        self.assertGreater(w.height(), fechado.height() + 200)
        w.grab()
        w._fecharEm = 0
        for _ in range(8):
            w._ultimo -= 0.1
            w.andar()
        self.assertIsNone(w.cartao)
        self.assertEqual(w.size(), fechado)

    def test_com_um_jogo_os_orbs_param(self):
        import overlay_relogio as o
        w = o.Relogio()
        self.addCleanup(w.close)
        w.receber("ANIM", {"anim": "espera", "jogo": False})
        self.assertLessEqual(w._relogio.interval(), o.QUADRO_ESPERA)
        w.receber("ANIM", {"anim": "espera", "jogo": True})
        fase = w.fase
        w._ultimo -= 0.1
        w.andar()
        self.assertEqual(w.fase, fase)
        self.assertGreater(w._relogio.interval(), 9)
        w.receber("ANIM", {"anim": "pede", "jogo": True})              # mas um pedido de permissão ainda chama a atenção
        w._ultimo -= 0.1
        w.andar()
        self.assertGreater(w.fase, fase)


class TesteConfiguracao(unittest.TestCase):
    def test_personalidades_do_relogio_e_grupo_nulo(self):
        from model import configuracao
        with tempfile.TemporaryDirectory() as tmp:
            c = Path(tmp) / "c.json"
            c.write_text(json.dumps({"relogio": {"personalidades": {"ultron": {"cor": "#f00"}}}, "llm": None, "voz": "x"}), encoding="utf-8")
            config = configuracao.carregar(c)
        self.assertEqual(config["relogio"]["personalidades"], {"ultron": {"cor": "#f00"}})
        self.assertEqual((config["llm"]["local"]["modelo"], config["voz"]), (configuracao.PADRAO["llm"]["local"]["modelo"], configuracao.PADRAO["voz"]))
        self.assertEqual(configuracao.PADRAO["relogio"]["personalidades"], {})


if __name__ == "__main__":
    unittest.main()
