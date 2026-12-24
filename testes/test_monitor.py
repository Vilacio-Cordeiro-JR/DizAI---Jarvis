"""Monitor do PC: os sensores (com fontes falsas), o LibreHardwareMonitor, a skill Local Only, o processo do monitor na tela,
a página do painel e o desenho. Nada aqui lê os sensores de verdade nem abre a janela do monitor."""
import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills"), str(RAIZ / "testes")]
import contexto_agente  # noqa: E402
from controller import monitor as modMonitor  # noqa: E402
from model.pc import fps as modFps  # noqa: E402
from model.pc import sensores  # noqa: E402
from model.ia.cerebro import Cerebro  # noqa: E402
from monitor_pc import skill  # noqa: E402
from test_bandeja import Base as BasePainel  # noqa: E402
from test_ilha import IlhaFalsa  # noqa: E402

# um data.json do LibreHardwareMonitor (Ryzen + RTX 50 + placa-mãe + NVMe), com vírgula decimal como no Windows em português
LHM = {"id": 0, "Text": "Sensor", "Children": [{"Text": "DESKTOP", "Children": [
    {"Text": "AMD Ryzen 5 7600", "Children": [
        {"Text": "Voltages", "Children": [
            {"Text": "Core (SVI3 TFN)", "SensorId": "/amdcpu/0/voltage/0", "Type": "Voltage", "Value": "1,244 V"},
            {"Text": "SoC (SVI3 TFN)", "SensorId": "/amdcpu/0/voltage/1", "Type": "Voltage", "Value": "1,050 V"}]},
        {"Text": "Temperatures", "Children": [
            {"Text": "Core (Tctl/Tdie)", "SensorId": "/amdcpu/0/temperature/2", "Type": "Temperature", "Value": "61,5 °C"},
            {"Text": "CCD1 (Tdie)", "SensorId": "/amdcpu/0/temperature/3", "Type": "Temperature", "Value": "66,0 °C"},
            {"Text": "Core #1 Distance to TjMax", "SensorId": "/amdcpu/0/temperature/9", "Type": "Temperature", "Value": "30,0 °C"}]},
        {"Text": "Powers", "Children": [
            {"Text": "Package", "SensorId": "/amdcpu/0/power/0", "Type": "Power", "Value": "88,2 W"}]}]},
    {"Text": "Nuvoton NCT6799D", "Children": [
        {"Text": "Fans", "Children": [
            {"Text": "Fan #1", "SensorId": "/lpc/nct6799d/0/fan/0", "Type": "Fan", "Value": "1150 RPM"},
            {"Text": "Fan #2", "SensorId": "/lpc/nct6799d/0/fan/1", "Type": "Fan", "Value": "0 RPM"}]}]},
    {"Text": "NVIDIA GeForce RTX 5060", "Children": [
        {"Text": "GPU Core", "SensorId": "/gpu-nvidia/0/temperature/0", "Type": "Temperature", "Value": "62,0 °C"},
        {"Text": "GPU Hot Spot", "SensorId": "/gpu-nvidia/0/temperature/2", "Type": "Temperature", "Value": "74,3 °C"},
        {"Text": "GPU Memory Junction", "SensorId": "/gpu-nvidia/0/temperature/3", "Type": "Temperature", "Value": "70,0 °C"}]},
    {"Text": "Samsung SSD 980", "Children": [
        {"Text": "Composite Temperature", "SensorId": "/nvme/0/temperature/0", "Type": "Temperature", "Value": "44 °C"}]},
    {"Text": "Generic Memory", "Children": [
        {"Text": "Memory Used", "SensorId": "/ram/data/0", "Type": "Data", "Value": "9,8 GB"}]}]}]}


class Contadores:
    def ler(self):
        return {"cpu": 23.4, "threads": {"0,0": 12.0, "0,1": 118.0, "0,_Total": 40.0, "_Total": 23.0},
                "desempenho": 105.0, "frequencia": 3800.0,
                "disco_ocioso": {"0 C:": 96.8, "1 D:": 50.0, "_Total": 70.0}, "disco_le": {"0 C:": 12_300_000.0},
                "disco_escreve": {"0 C:": 400_000.0}, "rede_recebe": {"eth": 1_000_000.0, "wifi": 200_000.0}, "rede_envia": {"eth": 100_000.0}}


class Placa:
    nome = "NVIDIA GeForce RTX 5060"

    def ler(self):
        return {"gpu_nome": self.nome, "gpu_uso": 45.0, "vram_uso": 3120.0, "vram_total": 8151.0, "gpu_temp": 61.0, "gpu_power": 96.3,
                "gpu_limite": 145.0, "gpu_fan": 41.0, "gpu_clock": 2805.0, "vram_clock": 13801.0}


def leitor(lhm=None, falhaLhm=False):
    def buscar(url):
        if falhaLhm:
            raise OSError("recusado")
        return lhm or LHM
    return sensores.Leitor(contadores=Contadores(), nvidia=Placa(), disco=lambda n: (41.0, "Samsung SSD 980"), buscar=buscar,
                           mem=lambda: (9.81, 15.9, 61.0))


class TesteSensores(unittest.TestCase):
    def test_lhm(self):
        r = sensores.lerLhm(LHM)
        self.assertEqual((r["cpu_temp"], r["cpu_hotspot"], r["cpu_volt"], r["cpu_power"]), (61.5, 66.0, 1.244, 88.2))
        self.assertEqual(r["cpu_nucleos"], [66.0])                  # "Distance to TjMax" não é temperatura
        self.assertEqual((r["gpu_hotspot"], r["vram_temp"], r["ssd_temp_lhm"]), (74.3, 70.0, 44.0))
        self.assertEqual(r["fans"], [("Fan #1", 1150.0)])           # cooler parado (0 RPM) = sem cooler ligado ali
        self.assertIsNone(r["ram_temp"])
        self.assertEqual(sensores.lerLhm({"Text": "Sensor"})["cpu_temp"], None)

    def test_le_tudo_e_soma_o_consumo(self):
        r = leitor().ler()
        self.assertEqual((r["cpu_uso"], r["cpu_thread"], r["cpu_clock"]), (23.4, 100.0, 3990.0))
        self.assertAlmostEqual(r["ssd_uso"], 3.2)
        self.assertEqual((r["ssd_leitura"], r["ssd_escrita"], r["ssd_temp"]), (12.3, 0.4, 41.0))
        self.assertAlmostEqual(r["rede_baixa"], 1.2)
        self.assertEqual((r["gpu_temp"], r["gpu_hotspot"], r["cpu_temp"], r["ram_uso"]), (61.0, 74.3, 61.5, 61.0))
        self.assertAlmostEqual(r["consumo"], 88.2 + 96.3)
        self.assertFalse(r.get("consumo_medido"))
        self.assertRegex(r["hora"], r"^\d\d:\d\d$")

    def test_sem_lhm_os_itens_ficam_vazios_e_ele_nao_trava(self):
        lt = leitor(falhaLhm=True)
        r = lt.ler()
        self.assertIsNone(r["cpu_temp"])
        self.assertIsNone(r["consumo"])
        self.assertEqual(r["gpu_temp"], 61.0)
        self.assertFalse(lt.lhmOk)
        chamou = []
        lt._buscar = lambda url: chamou.append(url) or LHM
        lt.ler()
        self.assertEqual(chamou, [])               # espera um tempo antes de tentar de novo
        fontes = {f["id"]: f for f in lt.fontes()}
        self.assertFalse(fontes["lhm"]["ok"])
        self.assertIn("127.0.0.1:8085", fontes["lhm"]["detalhe"])
        texto = sensores.descrever(r, ["cpu_uso", "cpu_temp", "gpu_temp"])
        self.assertIn("Processador, uso total (multi thread): 23 %", texto)
        self.assertIn("Placa de vídeo, temperatura: 61 °C", texto)
        self.assertIn("precisa do LibreHardwareMonitor", texto)

    def test_uma_fonte_que_quebra_nao_cala_as_outras(self):
        class Quebrado:
            def ler(self):
                raise OSError("PDH")
        l = leitor()
        l._fontes["windows"] = Quebrado()
        r = l.ler()
        self.assertEqual((r["cpu_uso"], r["gpu_temp"]), (None, 61.0))
        self.assertIsNone(l._fontes["windows"])                                  # tenta abrir de novo mais tarde

    def test_placa_que_para_de_responder_e_reaberta(self):
        codigo = [0]
        nvml = mock.Mock()
        for nome in ("nvmlInit_v2", "nvmlDeviceGetHandleByIndex_v2", "nvmlDeviceGetName", "nvmlShutdown"):
            getattr(nvml, nome).return_value = 0
        for nome in ("nvmlDeviceGetUtilizationRates", "nvmlDeviceGetMemoryInfo", "nvmlDeviceGetTemperature", "nvmlDeviceGetPowerUsage",
                     "nvmlDeviceGetEnforcedPowerLimit", "nvmlDeviceGetFanSpeed", "nvmlDeviceGetClockInfo"):
            getattr(nvml, nome).side_effect = lambda *a: codigo[0]
        l = leitor()
        l._fontes["nvidia"] = sensores.Nvidia(nvml)
        self.assertEqual(l.ler()["gpu_temp"], 0.0)
        codigo[0] = 15                                                           # NVML_ERROR_GPU_IS_LOST: o driver reiniciou
        l.ler()
        self.assertIsNone(l._fontes["nvidia"])
        nvml.nvmlShutdown.assert_called_once()

    def test_formatar(self):
        self.assertEqual(sensores.formatar("cpu_volt", 1.2444), "1,244 V")
        self.assertEqual(sensores.formatar("ram_usada", 9.81), "9,8 GB")
        self.assertEqual(sensores.formatar("cpu_nucleos", [52.4, 55.6]), "52 56 °C")
        self.assertEqual(sensores.formatar("fans", [("Fan #1", 1150)], comUnidade=False), "1150")
        self.assertEqual(sensores.formatar("gpu_temp", None), "")
        self.assertEqual(set(sensores.PADRAO) <= set(sensores.ITENS), True)

    def test_fonte_medida_vale_mais_que_a_soma(self):
        com = copy.deepcopy(LHM)
        com["Children"][0]["Children"].append({"Text": "Corsair HX1000i", "Children": [
            {"Text": "Total watts", "SensorId": "/psu/0/power/0", "Type": "Power", "Value": "231 W"}]})
        r = leitor(com).ler()
        self.assertEqual((r["consumo"], r["consumo_medido"]), (231.0, True))
        self.assertIn("medido na fonte", sensores.descrever(r, ["consumo"]))


class MonitorFalso:
    def __init__(self):
        self.c = {"ativo": False, "itens": ["cpu_uso"]}
        self.ligados, self.mudancas = [], []

    def ler(self):
        return leitor().ler()

    def ligar(self, sim):
        self.ligados.append(sim)
        self.c["ativo"] = sim
        return ""

    def mudarItens(self, mostrar, esconder):
        self.mudancas.append((mostrar, esconder))


class PresentMonFalso:
    """Um PresentMon que escreve o CSV de sempre: um jogo a 125 FPS (8 ms) e o navegador a 60."""
    def __init__(self, linhas):
        self.linhas, self.comandos = linhas, []

    def __call__(self, comando, **k):
        self.comandos.append(comando)
        p = mock.Mock(stdout=iter(self.linhas))
        p.poll.return_value = None
        return p


class TesteFps(unittest.TestCase):
    CABECALHO = "Application,ProcessID,SwapChainAddress,PresentRuntime,SyncInterval,PresentFlags,CPUStartTime,MsBetweenPresents"

    def linhas(self):
        jogo = [f"jogo.exe,100,0x1,DXGI,0,0,{n * 0.008:.3f},8.000" for n in range(300)]
        navegador = [f"chrome.exe,200,0x2,DXGI,1,0,{n / 60:.3f},16.667" for n in range(100)]
        return [b"PresentMon 2.6.0\r\n", (self.CABECALHO + "\r\n").encode()] + [(l + "\r\n").encode() for l in jogo + navegador]

    def quadros(self, frente=100, linhas=None):
        self.tempo = [1000.0]
        pm = PresentMonFalso(self.linhas() if linhas is None else linhas)
        q = modFps.Quadros(exe=Path("C:/x/PresentMon-2.6.0-x64.exe"), popen=pm, frente=lambda: frente, relogio=lambda: self.tempo[0])
        with mock.patch.object(modFps, "_amarrar", lambda p: None), mock.patch.object(modFps.threading, "Thread") as fio:
            self.assertTrue(q.iniciar())
            fio.call_args.kwargs["target"](*fio.call_args.kwargs["args"])           # lê tudo aqui mesmo
        return q, pm

    def test_le_o_fps_da_janela_da_frente(self):
        q, pm = self.quadros()
        self.assertIn("--output_stdout", pm.comandos[0])
        self.assertIn("--no_track_display", pm.comandos[0])
        r = q.ler()
        self.assertAlmostEqual(r["fps"], 125.0)
        self.assertAlmostEqual(r["frametime"], 8.0)
        self.assertEqual((r["fps_app"], len(r["fps_grafico"])), ("jogo.exe", modFps.GRAFICO))
        q.processo = None
        q._frente = lambda: 200
        self.assertAlmostEqual(q.ler()["fps"], 60.0, places=1)
        q._frente = lambda: 999                                                    # a área de trabalho: sem FPS
        self.assertIsNone(q.ler()["fps"])
        q._frente = lambda: 100
        self.tempo[0] += 5                                                         # o jogo parou de desenhar
        self.assertIsNone(q.ler()["fps"])

    def test_sem_permissao_avisa_e_espera(self):
        q, pm = self.quadros(linhas=[b"error: failed to start trace session (access denied).\r\n"])
        self.assertIn("Usuários de log de desempenho", q.estado())
        self.assertFalse(q.iniciar())                                              # só tenta de novo depois de um minuto
        self.assertEqual(len(pm.comandos), 1)

    def test_sem_presentmon(self):
        q = modFps.Quadros(popen=lambda *a, **k: self.fail("não devia abrir nada"))
        with mock.patch.object(modFps, "PASTA", Path(tempfile.mkdtemp())):
            self.assertFalse(q.iniciar())
        self.assertIn("não encontrado", q.estado())
        pasta = Path(tempfile.mkdtemp())
        for nome in ("PresentMon-2.3.1-x64.exe", "PresentMon-2.6.0-x64.exe", "leia.txt"):
            (pasta / nome).write_text("x")
        self.assertEqual(modFps.acharPresentMon(pasta).name, "PresentMon-2.6.0-x64.exe")
        for nome in ("PresentMon-2.10.0-x64.exe", "PresentMon.exe"):
            (pasta / nome).write_text("x")
        self.assertEqual(modFps.acharPresentMon(pasta).name, "PresentMon-2.10.0-x64.exe")

    def test_o_job_que_falha_e_fechado_e_avisado(self):
        k = mock.Mock()
        k.CreateJobObjectW.return_value, k.AssignProcessToJobObject.return_value = 77, 0
        with mock.patch.object(modFps.sys, "platform", "win32"), mock.patch.object(modFps.ctypes, "WinDLL", lambda *a, **o: k, create=True), \
                mock.patch.object(modFps.ctypes, "get_last_error", lambda: 5, create=True):
            with self.assertRaisesRegex(OSError, "erro 5"):
                modFps._amarrar(mock.Mock(_handle=1))
            k.CloseHandle.assert_called_once_with(77)
            k.AssignProcessToJobObject.return_value = 1
            self.assertEqual(modFps._amarrar(mock.Mock(_handle=1)), 77)
        q = modFps.Quadros(exe=Path("C:/x/PresentMon-2.6.0-x64.exe"), popen=PresentMonFalso([]), frente=lambda: 1)
        with mock.patch.object(modFps, "_amarrar", side_effect=OSError("erro 5")), mock.patch.object(modFps.threading, "Thread"), \
                mock.patch.object(sys, "stderr", io.StringIO()) as saida:
            self.assertTrue(q.iniciar())                                           # o FPS continua
        self.assertIn("erro 5", saida.getvalue())

    def test_arquivo_para_o_agente(self):
        arquivo = Path(tempfile.mkdtemp()) / "fps.json"
        modFps.gravar(arquivo, {"fps": 60.0, "frametime": 16.7, "fps_app": "a.exe", "fps_grafico": [1, 2]}, "ok")
        dados = modFps.lerArquivo(arquivo)
        self.assertEqual((dados["fps"], dados["estado"]), (60.0, "ok"))
        self.assertNotIn("fps_grafico", dados)
        self.assertIsNone(modFps.lerArquivo(arquivo, agora=dados["quando"] + 10))


class TesteSkill(unittest.TestCase):
    def setUp(self):
        self.m = contexto_agente.monitor = MonitorFalso()
        self.addCleanup(setattr, contexto_agente, "monitor", None)
        fichas = (contexto_agente.nuvem.set(False), contexto_agente.local.set(True))
        self.addCleanup(lambda: (contexto_agente.nuvem.reset(fichas[0]), contexto_agente.local.reset(fichas[1])))

    def test_le_o_que_pediram(self):
        r = skill.lerSensores(["processador"])
        self.assertIn("Processador, temperatura: 62 °C", r)              # 61,5 arredondado
        self.assertIn("Processador, voltagem (vcore): 1,244 V", r)
        self.assertNotIn("Placa de vídeo", r)
        r = skill.lerSensores(["gpu_temp", "vram_uso"])
        self.assertIn("Placa de vídeo: NVIDIA GeForce RTX 5060", r)
        self.assertIn("3120 MB de 8151 MB", r)
        self.assertIn("Memória RAM", skill.lerSensores([]))             # sem itens: um resumo

    def test_liga_e_muda(self):
        self.assertIn("Monitor ligado", skill.ligarMonitor(True))
        self.assertEqual(skill.ligarMonitor(False), "Monitor desligado.")
        self.assertEqual(self.m.ligados, [True, False])
        r = skill.mudarMonitor(mostrar=["gpu_hotspot"], esconder=["ram"])
        self.assertIn("agora mostra hotspot", r)
        self.assertEqual(self.m.mudancas, [(["gpu_hotspot"], ["ram_usada", "ram_uso", "ram_temp"])])
        self.assertIn("Erro", skill.mudarMonitor(mostrar=["bobagem"]))

    def test_local_only(self):
        ficha = contexto_agente.nuvem.set(True)
        try:
            for r in (skill.lerSensores(["cpu"]), skill.ligarMonitor(True), skill.mudarMonitor(["cpu"])):
                self.assertIn("Local Only", r)
                self.assertNotRegex(r, r"\d+ ?°C")
        finally:
            contexto_agente.nuvem.reset(ficha)
        self.assertEqual(self.m.ligados, [])
        ficha = contexto_agente.local.set(False)          # pelo servidor
        try:
            self.assertIn("só quem está neste PC", skill.lerSensores(["cpu"]))
        finally:
            contexto_agente.local.reset(ficha)
        contexto_agente.monitor = None
        self.assertIn("painel", skill.lerSensores(["cpu"]))

    def test_o_cerebro_nao_oferece_para_a_nuvem(self):
        class Modelo:
            def __init__(self):
                self.ferramentas, self.chat = [], NS(completions=self)

            def create(self, **k):
                self.ferramentas.append({f["function"]["name"] for f in k.get("tools") or ()})
                return NS(choices=[NS(message=NS(content="ok", tool_calls=None))])
        local, nuvem = Modelo(), Modelo()
        c = Cerebro(cliente=local)
        c.conversar("a", "ana", "qual a temperatura do processador?", rodadas=2)
        c.conversar("b", "ana", "qual a temperatura do processador?", rodadas=2, cliente=nuvem, modelo="grande")
        self.assertIn("lerSensores", set().union(*local.ferramentas))
        self.assertFalse(contexto_agente.SO_LOCAL & set().union(*nuvem.ferramentas))
        self.assertTrue(nuvem.ferramentas)


class TesteMonitor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.arquivo = Path(tmp.name) / "dados" / "monitor.json"
        self.abertos, self.salvos = [], []
        self.config = {"monitor": {"itens": ["gpu_temp", "inexistente", "cpu_uso"], "fps": True}}

        def popen(args, **k):
            p = mock.Mock(pid=4242, stderr=mock.Mock(read=lambda: b""), wait=lambda *a: 0)
            p.poll.return_value = None
            p.terminate.side_effect = lambda: setattr(p.poll, "return_value", 0)
            self.abertos.append((args, p))
            return p
        self.m = modMonitor.Monitor(self.config, salvar=lambda: self.salvos.append(copy.deepcopy(self.config["monitor"])),
                                    arquivo=self.arquivo, popen=popen)
        self.addCleanup(self.m.parar)
        self.trocar = lambda *a: (p := mock.patch.object(*a)).start() and self.addCleanup(p.stop)

    def test_liga_uma_vez_desliga_e_lembra(self):
        self.assertEqual(self.config["monitor"]["itens"], ["gpu_temp", "cpu_uso"])        # o que não existe sai
        self.m.faltaInstalar = lambda: False
        self.assertEqual(self.m.ligar(True), "")
        self.assertEqual(self.m.ligar(True), "")
        self.assertEqual(len(self.abertos), 1)
        args, p = self.abertos[0]
        self.assertEqual((Path(args[1]).name, args[2], args[3]), ("overlay_monitor.py", str(self.arquivo), str(os.getpid())))
        self.assertIn(4242, contexto_agente.processos)
        self.assertEqual(json.loads(self.arquivo.read_text(encoding="utf-8"))["itens"], ["gpu_temp", "cpu_uso"])
        self.assertTrue(self.m.estado()["ativo"])
        self.m.ligar(False)
        p.terminate.assert_called_once()
        self.assertNotIn(4242, contexto_agente.processos)
        self.assertEqual([s["ativo"] for s in self.salvos], [True, False])

    def test_com_fps_ele_sai_sozinho_para_fechar_o_presentmon(self):
        self.m.faltaInstalar = lambda: False
        self.m.mudarItens(["fps"])
        self.m.ligar(True)
        p, espera = self.abertos[0][1], threading.Event()
        p.wait = lambda segundos: espera.wait(5) and None
        self.m.ligar(False)
        self.assertTrue(json.loads(self.arquivo.read_text(encoding="utf-8"))["fechar"])
        p.terminate.assert_not_called()
        espera.set()
        self.m.ligar(True)
        self.assertNotIn("fechar", json.loads(self.arquivo.read_text(encoding="utf-8")))
        p, acabou = self.abertos[1][1], threading.Event()
        p.wait = mock.Mock(side_effect=subprocess.TimeoutExpired("x", 10))
        p.terminate.side_effect = acabou.set
        self.m.ligar(False)                                                      # não saiu a tempo: à força
        self.assertTrue(acabou.wait(3))

    def test_arquivo_travado_nao_impede_o_agente_de_abrir(self):
        avisos = []
        self.m.log = lambda texto, nivel="info": avisos.append(texto)
        self.m.faltaInstalar = lambda: False
        self.config["monitor"]["ativo"] = True
        with mock.patch.object(Path, "replace", side_effect=PermissionError("travado")):
            self.m.iniciar()
        self.assertIn("travado", avisos[0])
        self.m.iniciar()
        self.assertTrue(self.m.ativo())
        with mock.patch.object(Path, "replace", side_effect=PermissionError("travado")):
            self.m.reposicionar()                                                # o resto da ilha continua se arrumando
        self.assertEqual(len(avisos), 2)

    def test_volta_ligado_e_sem_pyside_avisa(self):
        self.config["monitor"]["ativo"] = True
        avisos = []
        self.m.log = lambda texto, nivel="info": avisos.append(texto)
        self.m.faltaInstalar = lambda: True
        self.m.iniciar()
        self.assertEqual(self.abertos, [])
        self.assertIn("PySide6", avisos[0])
        self.m.faltaInstalar = lambda: False
        self.m.iniciar()
        self.assertEqual(len(self.abertos), 1)

    def test_itens_e_opcoes(self):
        self.assertEqual(self.m.mudarItens(["cpu_temp", "bobagem"], ["gpu_temp"]), ["bobagem"])
        self.assertEqual(self.config["monitor"]["itens"], ["cpu_uso", "cpu_temp"])       # na ordem do catálogo
        self.m.mudarOpcoes({"tamanho": "grande", "canto": "inferior-direito", "intervalo": "9", "lhm": "http://8.8.8.8:8085/data.json"})
        c = self.config["monitor"]
        self.assertEqual((c["tamanho"], c["canto"], c["intervalo"], c["lhm"]), ("grande", "inferior-direito", "1", sensores.LHM_PADRAO))
        self.m.mudarOpcoes({"lhm": "http://127.0.0.1:9999/data.json"})
        self.assertEqual(json.loads(self.arquivo.read_text(encoding="utf-8"))["lhm"], "http://127.0.0.1:9999/data.json")

    def test_endereco_do_lhm(self):
        e = sensores.enderecoLhm
        self.assertEqual(e("http://192.168.0.10:8085/"), "http://192.168.0.10:8085/data.json")
        self.assertEqual(e("192.168.0.10:8085"), "http://192.168.0.10:8085/data.json")
        self.assertEqual(e(" http://LOCALHOST:8085/data.json "), "http://localhost:8085/data.json")
        self.assertEqual(e("http://10.0.0.2:8085"), "http://10.0.0.2:8085/data.json")
        for ruim in ("", "http://8.8.8.8:8085", "https://127.0.0.1:8085", "http://exemplo.com:8085", "file:///c:/x",
                     "http://user:senha@127.0.0.1:8085", "http://169.254.1.1:8085", "http://127.0.0.1:porta"):
            self.assertIsNone(e(ruim), ruim)

    def test_salvar_e_testar_o_endereco(self):
        pedidos = []
        def buscar(url):
            pedidos.append(url)
            return LHM
        ok, frase = self.m.mudarLhm("http://192.168.0.10:8085/", buscar)
        self.assertTrue(ok, frase)
        self.assertEqual(pedidos, ["http://192.168.0.10:8085/data.json"])
        self.assertEqual(self.config["monitor"]["lhm"], "http://192.168.0.10:8085/data.json")
        self.assertEqual(json.loads(self.arquivo.read_text(encoding="utf-8"))["lhm"], "http://192.168.0.10:8085/data.json")
        self.assertEqual(self.m.leitor().lhm, "http://192.168.0.10:8085/data.json")
        ok, frase = self.m.mudarLhm("http://127.0.0.1:8085", lambda url: (_ for _ in ()).throw(OSError("recusado")))
        self.assertFalse(ok)
        self.assertIn("Não achei", frase)
        self.assertEqual(self.config["monitor"]["lhm"], sensores.LHM_PADRAO)      # guarda mesmo assim: ele pode abrir depois
        ok, frase = self.m.mudarLhm("http://8.8.8.8:8085", buscar)
        self.assertFalse(ok)
        self.assertIn("não serve", frase)
        self.assertEqual(self.config["monitor"]["lhm"], sensores.LHM_PADRAO)
        self.assertFalse(self.m.mudarLhm("http://127.0.0.1:8085", lambda url: {"Children": []})[0])
        self.assertEqual(self.m.mudarLhm("", buscar)[0], True)                  # vazio volta ao padrão

    def test_estado_para_o_painel(self):
        self.m._leitor = leitor(falhaLhm=True)
        e = self.m.estado(self.m.ler())
        itens = {i["id"]: i for g in e["grupos"] for i in g["itens"]}
        self.assertEqual(set(itens), set(sensores.ITENS))
        self.assertEqual((itens["gpu_temp"]["valor"], itens["gpu_temp"]["ligado"]), ("61 °C", True))
        self.assertTrue(itens["cpu_temp"]["semFonte"])
        self.assertEqual(itens["cpu_temp"]["valor"], "")
        self.assertEqual({f["id"] for f in e["fontes"]}, {"windows", "nvidia", "disco", "lhm", "presentmon"})
        self.assertEqual((itens["fps"]["aviso"], itens["fps"]["semFonte"]), ("PresentMon", True))

    def test_quem_ja_usava_ganha_o_fps_uma_vez(self):
        config = {"monitor": {"itens": ["gpu_temp", "cpu_uso"], "ativo": True}}
        m = modMonitor.Monitor(config, arquivo=self.arquivo)
        self.assertEqual(config["monitor"]["itens"], ["cpu_uso", "gpu_temp", "fps", "frametime", "fps_grafico"])
        m.mudarItens([], ["fps_grafico"])
        outro = modMonitor.Monitor(config, arquivo=self.arquivo)
        self.assertNotIn("fps_grafico", outro.c["itens"])                       # tirou: não volta
        self.assertEqual(modMonitor.Monitor({}, arquivo=self.arquivo).c["itens"], sensores.PADRAO)

    def test_fps_vem_do_arquivo_do_monitor(self):
        self.m._leitor = leitor(falhaLhm=True)
        self.assertIsNone(self.m.ler()["fps"])                                   # o monitor não gravou nada
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        modFps.gravar(self.arquivo.with_name("fps.json"), {"fps": 143.6, "frametime": 6.96, "fps_app": "jogo.exe"}, "ok")
        r = self.m.ler()
        self.assertEqual((r["fps"], r["frametime"], r["fps_app"]), (143.6, 6.96, "jogo.exe"))
        self.assertIn("fps do jogo em primeiro plano: 144 FPS (jogo.exe)", sensores.descrever(r, ["fps", "frametime"]))
        self.assertIn("7,0 ms", sensores.descrever(r, ["frametime"]))
        dados = json.loads(self.arquivo.with_name("fps.json").read_text(encoding="utf-8"))
        dados["quando"] -= 10                                                    # velho: o monitor fechou
        self.arquivo.with_name("fps.json").write_text(json.dumps(dados), encoding="utf-8")
        r = self.m.ler()
        self.assertIsNone(r["fps"])
        self.assertIn("Sem leitura de FPS", sensores.descrever(r, ["fps"]))


class TestePainel(BasePainel):
    def test_liga_pelo_painel_e_fecha_junto(self):
        abertos = []

        def popen(args, **k):
            p = mock.Mock(pid=4343, stderr=mock.Mock(read=lambda: b""), wait=lambda *a: 0)
            p.poll.return_value = None
            abertos.append((args, p))
            return p
        self.trocar(modMonitor, "subprocess", mock.Mock(Popen=popen, DEVNULL=-3, PIPE=-1))
        self.abrir()
        self.p.monitor.faltaInstalar = lambda: False
        self.p.monitor._leitor = leitor(falhaLhm=True)
        self.assertIs(contexto_agente.monitor, self.p.monitor)
        j = IlhaFalsa(self.pasta / "ponte.json", papel="painel")
        self.addCleanup(j.fechar)
        apps = {a["id"]: a for a in j.esperar("APPS")["lista"]}
        self.assertEqual((apps["monitor"]["chave"], apps["monitor"]["ligado"], apps["calendario"]["chave"]), (True, False, False))
        j.enviar("APP_ABRIR", {"app": "monitor"})                 # não é janela: ignora
        j.enviar("MONITOR_LIGAR", {"ligar": True})
        self.assertTrue(j.esperar_girando(self, "APPS", lambda d: d["lista"][1]["ligado"]))
        self.assertEqual(j.esperar("AVISO")["texto"], "Monitor do PC ligado.")
        self.assertEqual(len(abertos), 1)
        self.assertEqual(Path(abertos[0][0][2]), self.pasta / "monitor.json")       # nada em dados/ de verdade
        self.assertTrue(self.salvas[-1]["monitor"]["ativo"])
        j.enviar("MONITOR_MUDAR", {"item": "cpu_temp", "ligar": True, "tamanho": "grande"})
        e = j.esperar_girando(self, "MONITOR", lambda d: d["tamanho"] == "grande" and any(
            i["valor"] for g in d["grupos"] for i in g["itens"]))
        itens = {i["id"]: i for g in e["grupos"] for i in g["itens"]}
        self.assertTrue(itens["cpu_temp"]["ligado"])
        self.assertEqual(itens["gpu_temp"]["valor"], "61 °C")
        with mock.patch.object(modMonitor.sensores, "testarLhm", return_value=(True, "LibreHardwareMonitor conectado: 9 leituras.")):
            j.enviar("MONITOR_LHM", {"lhm": "192.168.0.10:8085"})
            self.assertEqual(j.esperar_girando(self, "AVISO", lambda d: "conectado" in d["texto"])["nivel"], "ok")
        self.assertEqual(self.p.config["monitor"]["lhm"], "http://192.168.0.10:8085/data.json")
        self.p.fechar()
        self.assertTrue(json.loads((self.pasta / "monitor.json").read_text(encoding="utf-8"))["fechar"])      # com o FPS, ele sai sozinho
        self.assertIsNone(contexto_agente.monitor)


@unittest.skipIf(os.environ.get("SEM_QT"), "sem Qt")
class TesteTelas(unittest.TestCase):
    def setUp(self):
        import PySide6.QtQuick  # noqa: F401
        from PySide6.QtWidgets import QApplication
        self.app = QApplication.instance() or QApplication([])
        sys.path.insert(0, str(RAIZ / "ilha"))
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

    def test_pagina_do_monitor(self):
        from PySide6.QtCore import QMetaObject, QObject
        import painel_janela
        self.motor, ponte, janela = painel_janela.criar(self.pasta / "ponte.json")
        enviados = []
        ponte.enviar = lambda acao, dados: enviados.append((acao, dados.toVariant()))
        m = modMonitor.Monitor({}, arquivo=self.pasta / "monitor.json")
        m._leitor = leitor(falhaLhm=True)
        ponte.recebido.emit("APPS", {"lista": [{"id": "calendario", "nome": "Calendário", "descricao": "x", "chave": False, "ligado": False},
                                               {"id": "monitor", "nome": "Monitor do PC", "descricao": "y", "chave": True, "ligado": False}]})
        ponte.recebido.emit("MONITOR", m.estado(m.ler()))
        janela.setProperty("aba", "apps")
        self.app.processEvents()
        self.assertFalse(self.achar(janela, "abrir_monitor").property("visible"))
        QMetaObject.invokeMethod(self.achar(janela, "ligar_monitor"), "mudar", self._arg(True))
        QMetaObject.invokeMethod(self.achar(janela, "configurar_monitor"), "acionado")
        self.app.processEvents()
        self.assertTrue(janela.findChild(QObject, "paginaMonitor").property("visible"))
        QMetaObject.invokeMethod(self.achar(janela, "item_cpu_temp"), "mudar", self._arg(True))
        self.assertEqual(enviados[0], ("MONITOR_LIGAR", {"ligar": True}))
        self.assertIn(("MONITOR_VER", {}), enviados)                       # a página aberta pede os valores
        self.assertIn(("MONITOR_MUDAR", {"item": "cpu_temp", "ligar": True}), enviados)
        campo = self.achar(janela, "monitorLhm")
        self.assertEqual(campo.property("texto"), "http://127.0.0.1:8085")
        campo.setProperty("texto", " http://192.168.0.10:8085/ ")
        QMetaObject.invokeMethod(self.achar(janela, "monitorTestarLhm"), "acionado")
        self.assertIn(("MONITOR_LHM", {"lhm": "http://192.168.0.10:8085/"}), enviados)
        QMetaObject.invokeMethod(self.achar(janela, "voltarApps"), "acionado")
        self.app.processEvents()
        self.assertFalse(janela.findChild(QObject, "paginaMonitor").property("visible"))

    @staticmethod
    def _arg(valor):
        from PySide6.QtCore import Q_ARG
        return Q_ARG(bool, valor)

    def test_o_monitor_na_tela(self):
        from PySide6.QtCore import Qt
        import overlay_monitor
        arquivo = self.pasta / "monitor.json"
        arquivo.write_text(json.dumps({"itens": ["cpu_uso", "cpu_temp", "gpu_temp", "fans", "hora"], "tamanho": "grande"}), encoding="utf-8")
        with mock.patch.object(overlay_monitor, "Leituras", lambda config: NS(chegou=NS(connect=lambda f: None))):
            w = overlay_monitor.criar(arquivo, os.getpid())
        self.addCleanup(w.close)
        self.assertTrue(w.windowFlags() & Qt.WindowTransparentForInput)        # os cliques passam
        self.assertTrue(w.windowFlags() & Qt.WindowStaysOnTopHint)
        r = leitor(falhaLhm=True).ler()
        w.mostrar(r)
        self.assertTrue(w.isVisible())
        textos = [t for t, *_ in w._desenho]
        self.assertEqual(textos[:3], ["CPU", "23", "%"])
        self.assertNotIn("FAN", textos)                       # sem o LibreHardwareMonitor, a linha dos coolers some
        self.assertIn("61", textos)
        arquivo.write_text(json.dumps({"itens": []}), encoding="utf-8")
        os.utime(arquivo, (1, 1))
        w.conferir()
        self.assertFalse(w.isVisible())                       # nada escolhido: some, sem fechar
        self.assertEqual(overlay_monitor.linhas(["fans"], {"fans": [("Fan #1", 1150.0), ("Fan #2", 900.0)]}),
                         [("FAN", [("1150", "RPM", ""), ("900", "RPM", "")])])
        self.assertTrue(overlay_monitor.agenteVivo(os.getpid()))

    def test_fps_e_grafico_na_tela(self):
        import overlay_monitor
        arquivo = self.pasta / "monitor.json"
        arquivo.write_text(json.dumps({"itens": ["gpu_temp", "fps", "frametime", "fps_grafico"]}), encoding="utf-8")
        falso = mock.Mock()
        falso.ler.return_value = {"fps": 72.4, "frametime": 13.8, "fps_app": "jogo.exe", "fps_grafico": [13.0, 14.6, 13.8]}
        falso.estado.return_value = "ok"
        with mock.patch.object(overlay_monitor, "Leituras", lambda config: NS(chegou=NS(connect=lambda f: None))), \
                mock.patch.object(overlay_monitor.modFps, "Quadros", lambda: falso):          # nada de PresentMon de verdade
            w = overlay_monitor.criar(arquivo, os.getpid())
        self.addCleanup(w.close)
        w.mostrar({"gpu_temp": 61.0})
        w.contarQuadros()
        falso.iniciar.assert_called_once()
        textos = [t for t, *_ in w._desenho]
        self.assertEqual(textos, ["GPU", "61", "°C", "FPS", "72", "FPS", "13,8", "ms"])
        self.assertEqual(w._grafico, [13.0, 14.6, 13.8])
        self.assertIsNotNone(w._areaGrafico)
        w.grab()                                               # desenha o gráfico sem erro
        w.conferir()
        dados = json.loads((self.pasta / "fps.json").read_text(encoding="utf-8"))
        self.assertEqual((dados["fps"], dados["estado"]), (72.4, "ok"))
        arquivo.write_text(json.dumps({"itens": ["gpu_temp"]}), encoding="utf-8")
        os.utime(arquivo, (5, 5))
        falso.processo = object()
        w.conferir()
        falso.parar.assert_called()                            # sem o item FPS, o PresentMon fecha
        arquivo.write_text(json.dumps({"itens": ["fps"], "fechar": True}), encoding="utf-8")
        os.utime(arquivo, (9, 9))
        with mock.patch.object(overlay_monitor.QApplication, "quit") as sair:
            w.conferir()
        sair.assert_called_once()                              # o agente pediu para sair: main() ainda fecha o PresentMon
        w.fechar()


if __name__ == "__main__":
    unittest.main()
