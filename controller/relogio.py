# RELÓGIO-ILHA — o app "Relógio" da página Apps: um relógio pequeno embaixo na tela, com o calendário e os orbs do agente.
#
# O relógio é outro processo (ilha/overlay_relogio.py), que não recebe cliques e só obedece. Ele se liga à ponte local como
# "relogio". Este arquivo liga e desliga esse processo, guarda as escolhas do painel em config_agente.json ("relogio") e manda
# para ele o que mudou: as escolhas, o que o agente está fazendo (os orbs), o próximo compromisso, o calendário e o cronômetro.
#
# O que o agente está fazendo sai do que já vai para a ilha (ponte.aoAvisar) e das ferramentas (cerebro.aoExecutar).

import importlib.util
import os
import re
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import contexto_agente
from model.apps import agenda
from model.configuracao import PADRAO_RELOGIO as PADRAO
from model.apps.feriados import feriados
from model.lembrancas import personalidades, ultron
from model.texto import DIAS_SEMANA, MESES

PASTA = Path(__file__).resolve().parents[1]
JANELA = PASTA / "ilha" / "overlay_relogio.py"
ESTILOS = {"mergulho": "Mergulho", "romano": "Romano", "corrida": "Corrida", "digital": "Digital", "bicolor": "Bicolor",
           "reator": "Reator", "triangulo": "Triângulo", "ultron": "Ultron"}        # estes três têm luz própria (ilha/brilhos.py)
PERSONALIDADE = {"ultron": personalidades.ULTRON}            # a de cada estilo, enquanto a pessoa não escolhe outra; os que faltam são a Jarvis
COM_LUZ = ("reator", "triangulo", "ultron")
TAMANHOS = {"P": ("Pequeno", 80), "M": ("Médio", 104), "G": ("Grande", 132)}        # as alturas de overlay_relogio.TAMANHO
POSICOES = {"esquerda": "Esquerda", "centro": "Centro", "direita": "Direita"}        # do relógio e do painel da ilha aberta
CANTO = {"esquerda": "esquerdo", "direita": "direito"}                             # como o monitor do PC chama os lados
LARGURA_CARTAO, LARGURA_CENTRO, LARGURA_ILHA = 300, 440, 512       # as duas do overlay; a do painel da ilha aberta (Ilha.qml), com as margens
ANTES = timedelta(minutes=10)            # o calendário se abre sozinho este tempo antes de um compromisso
NO_MOSTRADOR = timedelta(hours=12)       # os ponteiros dão uma volta em 12 h: antes disso a marca apontaria a hora errada
ABERTO, ABERTO_AVISO = 30, 20            # segundos do calendário aberto: a pedido e sozinho
SEM_PRAZO = 1e9                          # com a ilha aberta, quem fecha o calendário é ela
MINIMO, RESPONDENDO = 1.2, 2.5           # segundos dos orbs em uma ferramenta rápida e em uma resposta escrita
PREPARO = 0.7                            # segundos do ponteiro até as 12h; a contagem começa quando ele chega (o mesmo do overlay)
ZERADO = 300                             # segundos com o cronômetro parado no zero até o relógio voltar a mostrar a hora
BUSCA = re.compile(r"pesquis|busc|ver|ler|list|localiz|previs|clima|analis")
CURTOS = {"Confraternização Universal": "Ano-Novo", "Independência do Brasil": "Independência", "Proclamação da República": "República",
          "Nossa Senhora Aparecida": "N. Sra. Aparecida", "Dia Nacional de Zumbi e da Consciência Negra": "Consciência Negra"}


def _daqui(dias):
    return "hoje" if dias == 0 else "amanhã" if dias == 1 else f"em {dias} dias"


def _hora(e):
    if not e["hora"]:
        return "o dia todo"
    if not e.get("duracao"):
        return e["hora"]
    return f"{e['hora']} a {agenda._inicio(e) + timedelta(minutes=e['duracao']):%H:%M}"


def proximo(agora=None):
    """O próximo compromisso ou lembrete com hora, se couber no mostrador; senão None."""
    agora = agora or datetime.now()
    for e in agenda.entre(agora.date(), agora.date() + timedelta(days=1)):
        if e["hora"] and agora < agenda._inicio(e) <= agora + NO_MOSTRADOR:
            return e


def _doMes(dia):
    """(em que coluna cai o dia 1, começando no domingo; quantos dias o mês tem)."""
    primeiro = dia.replace(day=1)
    return (primeiro.weekday() + 1) % 7, ((primeiro + timedelta(days=32)).replace(day=1) - primeiro).days


def alturaCartao(dia, tamanho):
    """A altura do calendário do mês do dia, em pixels: a mesma conta do overlay (Relogio.alturaCartao)."""
    return 46 + 30 * (1 - sum(_doMes(dia)) // -7) + TAMANHOS[tamanho][1] + 28


def cartao(dia, destaque=None, hoje=None):
    """O mês do dia, com os feriados e o que está marcado, como o relógio desenha. destaque: o id de um evento do dia."""
    hoje = hoje or date.today()
    mes = agenda.mes(dia.year, dia.month)
    primeiro, dias = _doMes(dia)
    doDia = sorted((e for e in mes["eventos"] if e["dia"] == dia.isoformat()), key=lambda e: e["id"] != destaque)
    itens = [[_hora(e), e["titulo"]] for e in doDia]
    if not itens:
        depois = [e for e in agenda.entre(max(dia, hoje), max(dia, hoje) + timedelta(days=60)) if e["dia"] != dia.isoformat()]
        for e in depois[:1]:
            d = date.fromisoformat(e["dia"])
            itens = [[("Amanhã" if (d - hoje).days == 1 else f"{d:%d/%m}") + (f", {e['hora']}" if e["hora"] else ""), e["titulo"]]]
    base = max(dia, hoje)
    folga = next((f for ano in (base.year, base.year + 1) for f in feriados(ano) if f[0] >= base), None)
    return {"titulo": f"{MESES[dia.month - 1].capitalize()} {dia.year}", "primeiro": primeiro, "dias": dias,
            "hoje": hoje.day if (hoje.year, hoje.month) == (dia.year, dia.month) else 0, "escolhido": 0 if dia == hoje else dia.day,
            "feriados": [f[0].day for f in feriados(dia.year) if f[0].month == dia.month],
            "marcados": sorted({int(e["dia"][8:]) for e in mes["eventos"]}),
            "dia": f"{DIAS_SEMANA[dia.weekday()]}, {dia.day}",
            "feriado": f"{CURTOS.get(folga[1], folga[1])} {_daqui((folga[0] - hoje).days)}" if folga else "",
            "itens": itens or [["Agenda", "Nada marcado"]]}


class Relogio:
    def __init__(self, config, ponte, salvar=lambda: None, log=lambda texto, nivel="info": None, popen=None):
        """config: o dict inteiro do painel; usa config["relogio"]. salvar(): grava a config."""
        salvo = config.get("relogio") if isinstance(config.get("relogio"), dict) else {}
        self.c = config["relogio"] = {**PADRAO, **salvo}
        for campo, validos in (("estilo", ESTILOS), ("tamanho", TAMANHOS), ("posicao", POSICOES)):
            if self.c[campo] not in validos:
                self.c[campo] = PADRAO[campo]
        self.c["personalidades"] = {k: str(v) for k, v in self.c["personalidades"].items() if k in ESTILOS} \
            if isinstance(self.c["personalidades"], dict) else {}         # uma cópia: a de PADRAO não pode mudar
        self.ponte, self.salvar, self.log = ponte, salvar, log
        self._popen = popen or subprocess.Popen
        self.processo = None
        self._trava = threading.Lock()
        self.aoMudar = lambda: None              # o painel atualiza a página, e o monitor sai de baixo do relógio
        self._visto, self._ferramentas = {}, []  # o último estado de cada parte do agente; as ferramentas rodando agora
        self._usou, self._respondeu, self._noPc = ("espera", 0), 0, False
        self._mandado, self._avisados = {}, set()
        self.crono = None                        # {estado: rodando | pausado | zerado, antes: segundos já contados, desde: time.monotonic()}
        self._calendarioAte = -1e9               # até quando o calendário fica aberto
        self._ilha, self._comIlha = False, None  # a ilha está aberta?; (o dia que o calendário mostra com ela, o "hoje" dele)
        self._app = 0                            # a largura do app aberto por cima do painel da ilha (0 = nenhum): do calendário só fica a faixa do relógio
        self.aoMostrar = lambda: None            # com a ilha aberta, o calendário mudou de mês: a altura pode ser outra
        self.voltas = []                         # os tempos registrados, em segundos
        self._acorda, self._fim = threading.Event(), False
        ponte.aoAvisar, ponte.aoEntrarRelogio = self._viu, self._entrou

    # ---- o processo do relógio ----
    def ativo(self):
        return self.processo is not None and self.processo.poll() is None

    def faltaInstalar(self):
        return importlib.util.find_spec("PySide6") is None

    def _abrir(self):
        if self.ativo():
            return ""
        if self.faltaInstalar():
            return "falta o PySide6. Feche o agente e abra de novo pelo ABRIR_AGENTE.bat"
        if self.ponte.porta is None:
            return "a ligação com o agente não abriu. Feche o agente e abra de novo"
        self.processo = self._popen(
            [sys.executable, str(JANELA), str(self.ponte.arquivo)], cwd=str(PASTA),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=self.ponte.ambiente("relogio"),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        contexto_agente.processos.add(self.processo.pid)
        threading.Thread(target=self._vigiar, args=(self.processo,), daemon=True).start()
        return ""

    def _vigiar(self, processo):
        erro = (processo.stderr.read() or b"").decode("utf-8", "replace").strip() if processo.stderr else ""
        if processo.wait() not in (0, None) and erro and processo is self.processo:
            self.log(f"O relógio parou com erro: {erro.splitlines()[-1]}", "erro")

    def iniciar(self):
        """Quando o agente abre: o relógio aparece, se não foi desligado."""
        threading.Thread(target=self._rodar, daemon=True).start()
        if self.c["ativo"]:
            with self._trava:
                try:
                    motivo = self._abrir()
                except OSError as erro:          # o agente abre mesmo assim
                    motivo = str(erro)
            if motivo:
                self.log(f"Não abri o relógio: {motivo}.", "erro")

    def ligar(self, sim):
        """Liga ou desliga, e lembra a escolha. Devolve "" ou o motivo de não ter aberto."""
        with self._trava:
            if self.c["ativo"] != bool(sim):
                self.c["ativo"] = bool(sim)
                self.salvar()
            if not sim:
                ultron.acalmar()
            motivo = self._abrir() if sim else self._fechar()
        self.aoMudar()
        return motivo

    def _fechar(self):
        processo, self.processo = self.processo, None
        if processo is not None and processo.poll() is None:
            processo.terminate()
            contexto_agente.processos.discard(processo.pid)
        return ""

    def parar(self):
        """O agente está fechando: a escolha não muda."""
        self._fim = True
        self._acorda.set()
        self._fechar()

    def ultron(self):
        """A personalidade de agora é a Ultron? É o que liga o modo dele (model/lembrancas/ultron.py)."""
        return self.personalidade() == personalidades.ULTRON

    def personalidadeDe(self, estilo):
        """O id da personalidade deste relógio. Uma que foi apagada volta para a padrão dele."""
        padrao = PERSONALIDADE.get(estilo, personalidades.JARVIS)
        id = self.c["personalidades"].get(estilo, padrao)
        return id if (personalidades.atual or personalidades.PADRAO).ver(id)["id"] == id else padrao

    def personalidade(self):
        """A do relógio que está na tela. Sem relógio, a Jarvis."""
        return self.personalidadeDe(self.c["estilo"]) if self.c["ativo"] else personalidades.JARVIS

    def som(self, niveis):
        """O volume da frase que a voz começou a dizer agora: o brilho acompanha."""
        if self.c["estilo"] in COM_LUZ:
            self.ponte.avisarRelogio("SOM", {"niveis": niveis})

    def largar(self, id):
        """A personalidade foi apagada: outra criada depois com o mesmo nome não herda os relógios dela."""
        restam = {k: v for k, v in self.c["personalidades"].items() if v != id}
        if restam != self.c["personalidades"]:
            self.c["personalidades"] = restam
            self.salvar()

    # ---- as escolhas do painel ----
    def estado(self):
        todas, sua = (personalidades.atual or personalidades.PADRAO).lista(), self.personalidadeDe(self.c["estilo"])
        return {**{k: self.c[k] for k in ("estilo", "tamanho", "segundos", "marcar", "posicao")}, "ligado": bool(self.c["ativo"]), "ativo": self.ativo(),
                "estilos": [{"id": k, "nome": v} for k, v in ESTILOS.items()], "tamanhos": [[k, v[0]] for k, v in TAMANHOS.items()],
                "posicoes": [[k, v] for k, v in POSICOES.items()],
                "personalidade": sua, "personalidades": [[p["id"], p["nome"]] for p in todas],          # as do estilo escolhido, mesmo com o relógio desligado
                "chamada": next((p["chamada"] for p in todas if p["id"] == sua), "")}

    def mudar(self, dados):
        """personalidade: a do estilo que ficar escolhido. Uma que não existe não muda nada."""
        for campo, validos in (("estilo", ESTILOS), ("tamanho", TAMANHOS), ("posicao", POSICOES)):
            if dados.get(campo) in validos:
                self.c[campo] = dados[campo]
        for campo in ("segundos", "marcar"):
            if campo in dados:
                self.c[campo] = bool(dados[campo])
        id = str(dados.get("personalidade") or "")
        if id and (personalidades.atual or personalidades.PADRAO).ver(id)["id"] == id:
            self.c["personalidades"][self.c["estilo"]] = id
        if not self.ultron():
            ultron.acalmar()
        self.salvar()
        self._acorda.set()
        self.aoMudar()

    def altura(self, canto):
        """Quanto deste canto da tela o relógio ocupa, em pixels (o monitor do PC fica em cima dele)."""
        return round(26 + TAMANHOS[self.c["tamanho"]][1] * 1.2) if self.c["ativo"] and canto == "inferior-" + CANTO.get(self.c["posicao"], "") else 0

    def largura(self, canto):
        """Quanto a ilha aberta ocupa do lado deste canto, em pixels (o monitor do PC vai para o lado dela)."""
        return max(LARGURA_ILHA, self._app) if self._ilha and canto.endswith(CANTO.get(self.c["posicao"], "-")) else 0

    # ---- a ilha aberta (ilha/telas/Ilha.qml): o painel dela, o calendário e os apps formam um conjunto ----
    def ilha(self, aberta):
        """A ilha abriu ou fechou. A thread do relógio abre e fecha o calendário junto (passo)."""
        self._ilha = aberta
        self._acorda.set()

    def app(self, largura):
        """Um app cobriu o painel da ilha, ou saiu de cima dele (0)."""
        self._app = largura
        self._acorda.set()

    def layout(self):
        """Onde a ilha põe o conjunto: o lado e o tamanho do calendário (altura 0 = sem relógio na tela)."""
        dia = self._comIlha[0] if self._ilha and self._comIlha else date.today()
        return {"posicao": self.c["posicao"], "largura": LARGURA_CENTRO if self.c["posicao"] == "centro" else LARGURA_CARTAO,
                "altura": alturaCartao(dia, self.c["tamanho"]) if self.c["ativo"] else 0, "faixa": TAMANHOS[self.c["tamanho"]][1] + 28}

    # ---- o que o agente está fazendo ----
    # Estas três são chamadas no meio do trabalho dos outros: só anotam e acordam a thread do relógio.
    def _viu(self, acao, dados):
        if acao == "FALA":
            if dados.get("quem") != "agente" or not dados.get("local"):
                return
            self._respondeu = time.monotonic() + RESPONDENDO
        elif acao in ("ESTADO", "VOZ", "CLAUDE", "TAREFAS"):
            self._visto[acao] = dados
        elif acao not in ("PEDIDO", "PEDIDO_FECHADO"):
            return
        self._acorda.set()

    def ferramenta(self, nome, comecou):
        if comecou:
            self._respondeu = 0
            self._ferramentas = [*self._ferramentas, nome]
        else:
            resto = list(self._ferramentas)
            if nome in resto:
                resto.remove(nome)
            self._usou, self._ferramentas = (self._tipo(nome), time.monotonic() + MINIMO), resto
        self._acorda.set()

    def perguntando(self, sim):
        """Sem a ilha, a permissão é pedida numa caixa do Windows (painel.py)."""
        self._noPc = sim
        self._acorda.set()

    def _entrou(self):
        self._mandado, self._comIlha = {}, None          # um relógio novo recebe tudo
        self._acorda.set()

    @staticmethod
    def _tipo(nome):
        return "buscando" if BUSCA.match(nome) else "tarefa"

    def anim(self, agora=None):
        """O que os orbs mostram, do mais importante para o menos."""
        agora = time.monotonic() if agora is None else agora
        voz = self._visto.get("VOZ") or {}
        if self._noPc or self.ponte.temPedido():
            return "pede"
        if voz.get("falando"):
            return "escreve"
        if voz.get("fase") == "escutando":
            return "ouvindo"
        if self._ferramentas:
            return self._tipo(self._ferramentas[-1])
        if agora < self._respondeu:
            return "escreve"
        if agora < self._usou[1]:
            return self._usou[0]
        if (self._visto.get("ESTADO") or {}).get("estado") == "pensando" or (self._visto.get("CLAUDE") or {}).get("ocupado"):
            return "pensando"
        if voz.get("conversando"):
            return "ouvindo"
        return "tarefa" if (self._visto.get("TAREFAS") or {}).get("trabalhando") else "espera"

    # ---- cronômetro (skills/cronometro) ----
    # O relógio é outro processo do mesmo PC: time.monotonic() é o mesmo nos dois, e ele conta sozinho a partir de "desde".
    def tempo(self, em=None):
        """Quantos segundos o cronômetro marca agora, ou marcava em "em" (time.monotonic())."""
        c = self.crono
        if not c:
            return 0.0
        return c["antes"] + (max(0.0, (time.monotonic() if em is None else em) - c["desde"]) if c["estado"] == "rodando" else 0.0)

    def cronometro(self, acao, em=None):
        """ligar (no zero, parado), iniciar, registrar, parar, zerar, reiniciar, ver ou fechar. Devolve (o estado de antes ou None, os
        segundos). em: quando a pessoa falou. registrar e parar valem o que o cronômetro marcava naquela hora."""
        with self._trava:
            antes, agora = (self.crono or {}).get("estado"), time.monotonic()
            tempo = self.tempo(em if acao in ("registrar", "parar") else None)
            if acao == "ligar" and antes != "rodando":
                self.crono, self.voltas = {"estado": "zerado", "antes": 0.0, "desde": agora}, []
            elif acao == "reiniciar" or acao == "iniciar" and antes in (None, "zerado"):
                chegou = antes == "zerado" and agora - self.crono["desde"] >= PREPARO       # o ponteiro já está nas 12h
                self.crono, self.voltas = {"estado": "rodando", "antes": 0.0, "desde": agora + (0 if chegou else PREPARO)}, []
            elif acao == "iniciar" and antes == "pausado":
                self.crono = {"estado": "rodando", "antes": tempo, "desde": agora}
            elif acao == "registrar" and antes == "rodando":
                self.voltas = [*self.voltas, tempo]
            elif acao == "parar" and antes == "rodando":
                self.crono = {"estado": "pausado", "antes": tempo, "desde": agora}
            elif acao == "zerar" and antes:
                self.crono, self.voltas = {"estado": "zerado", "antes": 0.0, "desde": agora}, []
            elif acao == "fechar":
                self.crono, self.voltas = None, []
        self._acorda.set()
        return antes, tempo

    # ---- agente -> relógio ----
    def _rodar(self):
        while not self._fim:
            self._acorda.clear()
            try:
                espera = self.passo()
            except Exception as erro:            # a agenda pode estar travada pelo OneDrive: tenta de novo daqui a pouco
                self.log(f"Relógio: {type(erro).__name__}: {erro}", "erro")
                espera = 60
            self._acorda.wait(espera)

    def passo(self):
        """Manda o que mudou. Devolve quantos segundos esperar, se nada acontecer antes (None = até alguém chamar)."""
        agora = time.monotonic()
        with self._trava:
            if self.crono and self.crono["estado"] == "zerado" and agora - self.crono["desde"] >= ZERADO:
                self.crono = None
            crono = self.crono
        if not self.ponte.temRelogio():
            return None
        self._mandar("RELOGIO", {k: self.c[k] for k in ("estilo", "tamanho", "segundos", "marcar", "posicao")})
        if self._ilha and (self._comIlha is None or self._comIlha[1] != date.today()):
            self.mostrar(date.today())
        elif self._comIlha and not self._ilha:
            self._comIlha = None
            self.fecharCalendario()
        self._mandar("FAIXA", {"sim": bool(self._ilha and self._app)})       # depois de fechar: o relógio não estica o calendário que está sumindo
        jogo = (self._visto.get("ESTADO") or {}).get("repouso") == "pausado"
        self._mandar("ANIM", {"anim": self.anim(agora), "jogo": jogo})
        self._mandar("CRONOMETRO", crono or {})
        e = proximo()
        self._mandar("PROXIMO", {"hora": e["hora"]} if e else {})
        if e and agenda._inicio(e) - datetime.now() <= ANTES:
            qual = (e["id"], e["dia"], e["hora"])
            if qual not in self._avisados:
                self._avisados.add(qual)
                self.mostrar(date.fromisoformat(e["dia"]), e["id"], ABERTO_AVISO)
        prazos = [p - agora for p in (self._respondeu, self._usou[1]) if p > agora]
        if crono and crono["estado"] == "zerado":
            prazos.append(crono["desde"] + ZERADO - agora)
        return min([10, *prazos])

    def _mandar(self, acao, dados):
        if self._mandado.get(acao) != dados:
            self._mandado[acao] = dados
            self.ponte.avisarRelogio(acao, dados)

    def fecharCalendario(self):
        """False se não há relógio na tela ou o calendário já se fechou."""
        if not self.ponte.temRelogio() or time.monotonic() >= self._calendarioAte:
            return False
        self._calendarioAte = -1e9
        self.ponte.avisarRelogio("CALENDARIO_FECHAR", {})
        return True

    def agendaMudou(self):
        """A pessoa marcou, mudou ou apagou algo na janela do calendário: o que está na tela se atualiza, sem abrir nada."""
        if self._ilha:
            self.mostrar(self._comIlha[0] if self._comIlha else date.today())
        self._mandado.pop("PROXIMO", None)
        self._acorda.set()

    def mostrar(self, dia, destaque=None, segundos=ABERTO):
        """Abre o calendário em cima do relógio por uns segundos, ou até a ilha fechar. False se não há relógio na tela."""
        if not self.ponte.temRelogio():
            return False
        comIlha = self._ilha
        segundos = SEM_PRAZO if comIlha else segundos
        self.ponte.avisarRelogio("CALENDARIO", {**cartao(dia, destaque), "segundos": segundos})
        self._calendarioAte = time.monotonic() + segundos
        if comIlha:                              # por último: se a ilha fechou no meio, o próximo passo vê isto e fecha o calendário
            self._comIlha = (dia, date.today())
            self.aoMostrar()
        self._acorda.set()                       # o que foi marcado agora pode ser o próximo compromisso
        return True
