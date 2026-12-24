# MONITOR DO PC — o app "Monitor" da página Apps: textos por cima de tudo, no canto da tela, como o MSI Afterburner.
#
# O monitor é outro processo (ilha/overlay_monitor.py), que lê os sensores sozinho e não recebe cliques. Este arquivo liga e
# desliga esse processo e guarda as escolhas do painel em config_agente.json ("monitor"). O que o monitor mostra vai para
# dados/monitor.json, que ele relê quando muda. O agente lê os mesmos sensores (model/pc/sensores.py) quando a pessoa pergunta.

import copy
import importlib.util
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import contexto_agente
from model import arquivo as disco
from model.pc import fps as modFps
from model.pc import sensores
from model.configuracao import PADRAO_MONITOR as PADRAO

PASTA = Path(__file__).resolve().parents[1]
JANELA = PASTA / "ilha" / "overlay_monitor.py"
ARQUIVO = PASTA / "dados" / "monitor.json"
TAMANHOS = {"pequeno": "Pequeno", "medio": "Médio", "grande": "Grande"}
CANTOS = {"superior-esquerdo": "Em cima, à esquerda", "superior-direito": "Em cima, à direita",
          "inferior-esquerdo": "Embaixo, à esquerda", "inferior-direito": "Embaixo, à direita"}
INTERVALOS = {"0.5": "Meio segundo", "1": "1 segundo", "2": "2 segundos", "5": "5 segundos"}


class Monitor:
    def __init__(self, config, salvar=lambda: None, log=lambda texto, nivel="info": None, arquivo=ARQUIVO, popen=None):
        """config: o dict inteiro do painel; usa config["monitor"]. salvar(): grava a config."""
        salvo = config.get("monitor") if isinstance(config.get("monitor"), dict) else {}
        self.c = config["monitor"] = {**copy.deepcopy(PADRAO), **salvo}
        self.c["itens"] = [i for i in self.c.get("itens") or [] if i in sensores.ITENS]
        if salvo and not salvo.get("fps"):          # quem já usava o monitor ganha o FPS uma vez (sai pelo painel)
            self.c["itens"] = [i for i in sensores.ITENS if i in self.c["itens"] or i in modFps.QUEREM]
        self.c["fps"] = True
        self.salvar, self.log, self.arquivo = salvar, log, Path(arquivo)
        self._popen = popen or subprocess.Popen
        self.processo = None
        self._trava, self._travaLeitura = threading.Lock(), threading.Lock()
        self._leitor, self._ultima = None, {}
        self.acima = self.aoLado = lambda canto: 0       # quantos pixels o canto já tem ocupados pelo relógio e, do lado, pela ilha aberta (relogio.py)
        self.aoMudar = lambda: None     # o painel atualiza a página quando o agente liga, desliga ou muda o monitor

    # ---- leitura (o agente e a página do painel) ----
    def leitor(self):
        if self._leitor is None or self._leitor.lhm != self.c["lhm"]:
            self._leitor = sensores.Leitor(self.c["lhm"])
        return self._leitor

    def ler(self):
        with self._travaLeitura:
            leitura = self.leitor().ler()
            quadros = modFps.lerArquivo(self.arquivo.with_name("fps.json"))      # gravado pelo monitor na tela
            leitura["fps_estado"] = (quadros or {}).get("estado") or ""
            for chave in (*modFps.ITENS, "fps_app"):
                leitura[chave] = (quadros or {}).get(chave)
            if quadros and quadros.get("frametime") is not None:
                leitura["fps_grafico"] = [quadros["frametime"]]
            self._ultima = leitura
            return self._ultima

    def fonteFps(self, leitura):
        querFps = self.ativo() and any(i in self.c["itens"] for i in modFps.QUEREM)
        estado = leitura.get("fps_estado") or ""
        if not querFps:
            detalhe = "ligue o monitor na tela com o item FPS"
        elif estado == "ok":
            detalhe = f"lendo {leitura.get('fps_app')}" if leitura.get("fps_app") else "funcionando (abra um jogo)"
        else:
            detalhe = estado or "começando..."
        return {"id": "presentmon", "nome": "PresentMon (FPS do jogo)", "ok": querFps and estado == "ok", "detalhe": detalhe}

    def estado(self, leitura=None):
        """Para a página do Monitor no painel. leitura: a última, para mostrar o valor de cada item."""
        leitura = leitura or self._ultima
        fontes = self.leitor().fontes() + [self.fonteFps(leitura)] if leitura else []
        ok = {f["id"]: f["ok"] for f in fontes}
        return {"ativo": self.ativo(), "ligado": bool(self.c["ativo"]), "tamanho": self.c["tamanho"], "canto": self.c["canto"],
                "intervalo": self.c["intervalo"], "lhm": self.c["lhm"],
                "tamanhos": [[k, v, ""] for k, v in TAMANHOS.items()], "cantos": [[k, v, ""] for k, v in CANTOS.items()],
                "intervalos": [[k, v, ""] for k, v in INTERVALOS.items()],
                "grupos": [{"id": g, "nome": sensores.NOME_GRUPO[g], "itens": [
                    {"id": i["id"], "nome": i["nome"], "ligado": i["id"] in self.c["itens"], "fonte": sensores.NOME_FONTE[i["fonte"]],
                     "precisaLhm": i["fonte"] == "lhm", "valor": sensores.formatar(i["id"], leitura.get(i["id"])),
                     "aviso": sensores.NOME_FONTE[i["fonte"]] if i["fonte"] in ("lhm", "presentmon") else "",
                     "semFonte": bool(leitura) and i["fonte"] in ("lhm", "presentmon") and not ok.get(i["fonte"])}
                    for i in sensores.ITENS.values() if i["grupo"] == g]} for g in sensores.GRUPOS],
                "fontes": fontes}

    # ---- o processo do monitor ----
    def ativo(self):
        return self.processo is not None and self.processo.poll() is None

    def faltaInstalar(self):
        return importlib.util.find_spec("PySide6") is None

    def _gravar(self, fechar=False):
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        dados = {k: self.c[k] for k in ("itens", "tamanho", "canto", "intervalo", "lhm")}
        dados["acima"], dados["aoLado"] = self.acima(self.c["canto"]), self.aoLado(self.c["canto"])
        if fechar:
            dados["fechar"] = True
        disco._por(self.arquivo, json.dumps(dados, ensure_ascii=False), firme=False)      # insiste: o monitor na tela pode estar lendo

    def _abrir(self):
        if self.ativo():
            return ""
        if self.faltaInstalar():
            return "falta o PySide6. Feche o agente e abra de novo pelo ABRIR_AGENTE.bat"
        self._gravar()
        self.processo = self._popen(
            [sys.executable, str(JANELA), str(self.arquivo), str(os.getpid())], cwd=str(PASTA),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        contexto_agente.processos.add(self.processo.pid)
        threading.Thread(target=self._vigiar, args=(self.processo,), daemon=True).start()
        return ""

    def _vigiar(self, processo):
        erro = (processo.stderr.read() or b"").decode("utf-8", "replace").strip() if processo.stderr else ""
        if processo.wait() not in (0, None) and erro and processo is self.processo:
            self.log(f"O monitor do PC parou com erro: {erro.splitlines()[-1]}", "erro")

    def iniciar(self):
        """Quando o agente abre: o monitor volta se estava ligado."""
        if self.c["ativo"]:
            with self._trava:
                try:
                    motivo = self._abrir()
                except OSError as erro:          # um arquivo travado não pode impedir o agente de abrir
                    motivo = str(erro)
            if motivo:
                self.log(f"Não abri o monitor do PC: {motivo}.", "erro")

    def ligar(self, sim):
        """Liga ou desliga, e lembra a escolha. Devolve "" ou o motivo de não ter aberto."""
        with self._trava:
            if self.c["ativo"] != bool(sim):
                self.c["ativo"] = bool(sim)
                self.salvar()
            motivo = self._abrir() if sim else self.parar() or ""
        self.aoMudar()
        return motivo

    def parar(self):
        """Fecha a janela, sem mudar a escolha (o agente está fechando)."""
        processo, self.processo = self.processo, None
        if processo is None or processo.poll() is not None:
            return
        contexto_agente.processos.discard(processo.pid)
        if any(i in self.c["itens"] for i in modFps.QUEREM):       # à força, a escuta dos quadros (PresentMon) ficaria aberta no Windows
            try:
                self._gravar(fechar=True)
                threading.Thread(target=self._esperarSair, args=(processo,), daemon=True).start()
                return
            except OSError:
                pass
        processo.terminate()

    @staticmethod
    def _esperarSair(processo):
        try:
            processo.wait(10)
        except subprocess.TimeoutExpired:
            processo.terminate()

    def reposicionar(self):
        """O relógio apareceu, sumiu, mudou de tamanho ou de lugar, ou a ilha abriu ou fechou: os textos saem de baixo deles."""
        if self.ativo():
            try:
                self._gravar()
            except OSError as erro:
                self.log(f"O monitor do PC não mudou de lugar: {erro}", "erro")

    # ---- o que aparece ----
    def mudarItens(self, mostrar=(), esconder=()):
        """Devolve os nomes que não existem (o resto é aplicado)."""
        invalidos = [i for i in [*mostrar, *esconder] if i not in sensores.ITENS]
        itens = [i for i in self.c["itens"] if i not in esconder]
        itens += [i for i in mostrar if i in sensores.ITENS and i not in itens]
        self.c["itens"] = [i for i in sensores.ITENS if i in itens]          # sempre na ordem do catálogo
        self.salvar()
        self._gravar()
        self.aoMudar()
        return invalidos

    def mudarOpcoes(self, dados):
        for campo, validos in (("tamanho", TAMANHOS), ("canto", CANTOS), ("intervalo", INTERVALOS)):
            valor = str(dados.get(campo) or "")
            if valor in validos:
                self.c[campo] = valor
        lhm = sensores.enderecoLhm(dados.get("lhm")) if "lhm" in dados else None
        if lhm:
            self.c["lhm"] = lhm
        self.salvar()
        self._gravar()

    def mudarLhm(self, texto, buscar=None):
        """O campo "Endereço dos sensores" do painel: guarda o endereço (se for deste PC ou da rede de casa) e testa.
        (conseguiu, frase para a pessoa)."""
        url = sensores.enderecoLhm(texto) if str(texto or "").strip() else sensores.LHM_PADRAO
        if not url:
            return False, "Esse endereço não serve: use o deste PC (127.0.0.1) ou um IP da rede de casa, como 192.168.0.10:8085."
        if url != self.c["lhm"]:
            self.mudarOpcoes({"lhm": url})
        return sensores.testarLhm(url, buscar)
