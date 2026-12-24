# CONTROLADOR DA ILHA — liga o agente, a ponte local, a janela da ilha (ilha/ilha.py) e a dos apps (ilha/app_janela.py).
# Não depende do painel nem do Qt: a janela roda em outro processo, então um problema nela não derruba o agente.

import ctypes
import importlib.util
import re
import subprocess
import sys
import threading
import uuid
from collections import deque
from datetime import date, datetime
from pathlib import Path

from model.apps import agenda
import contexto_agente
from controller.assistente import Assistente, presente
from model.avisos import Avisos
from model.ia import claude_local
from model.ia.claude_local import ClaudeLocal
from controller.caixa_email import CaixaEmail
from controller.caixa_github import CaixaGithub
from controller.caixa_navegador import CaixaNavegador
from controller.caixa_whatsapp import CaixaWhatsapp
from controller import cartoes
from controller.conversa import Conversa
from model.ia.frase import Frase
from model.lembrancas import memoria as modMemoria
from model.lembrancas import memoria_base, personalidades
from model.lembrancas import ultron
from model.lembrancas import memoria_curta
from model.ia import modelos
from model.apps import navegador
from controller.escritorio import Escritorio
from controller.midia import Midia
from controller.nucleo import CHAT_LOCAL, PARAR
from model.ia.gemini import Gemini, SemCota
from model.ia.pesquisa import Groq, SemGroq
from model.pc.placa import Placa
from controller.ponte_local import ARQUIVO, EXPIROU, SEM_ILHA, PonteLocal
from controller.router import Router
from model.tarefas import Cancelada, Pilha
from model.texto import semAcento
from controller.usuario_servidor import UsuarioServidor
from voz import olhos
from voz.controlador import ControladorVoz

PASTA = Path(__file__).resolve().parents[1]
JANELA = PASTA / "ilha" / "ilha.py"
JANELA_APP = PASTA / "ilha" / "app_janela.py"
DENTRO = {"email", "github", "whatsapp", "calendario", "navegador"}       # os que abrem por cima do painel da ilha. O Escritório tem janela própria


class ControladorIlha:
    def __init__(self, agente, config, salvar=None, arquivo=ARQUIVO):
        """config: o dict inteiro do painel (usa "servidor" e "ilha"). salvar(): grava a config."""
        self.agente, self.config, self.salvar = agente, config, salvar or (lambda: None)
        config.setdefault("voz", {}), config.setdefault("claude", {})
        self.processo, self.processosApps = None, {}      # {app: a janela dele}
        self._travaApp = threading.Lock()
        self._encaixes = {}            # {app: onde a ilha o quer}: vai para a janela dele quando ela se liga
        self._calendario = None        # o último mês mostrado: vai para a janela quando ela se liga
        self.relogio = None            # relogio.Relogio, o calendário no canto da tela (painel.py)
        self.layout = lambda: {}       # onde a ilha aberta põe o painel, o calendário e os apps (painel.py)
        self.estado = ("desconectado", "")
        self.falas = deque(maxlen=40)
        self.ponte = PonteLocal(arquivo, aoEntrar=self._ilhaEntrou, aoReceber=self._aoReceber,
                                aoMudarIlhas=self._ilhasMudaram)
        self.ponte.log = agente.log
        self.ponte.aoEntrarApp, self.ponte.aoReceberApp = self._appEntrou, self._aoReceberApp
        self.email = CaixaEmail(self.ponte, lambda: self._abrirApp("email", "O e-mail"))
        self.github = CaixaGithub(self.ponte, lambda: self._abrirApp("github", "O GitHub"))
        self.navegador = CaixaNavegador(self.ponte, lambda: self._abrirApp("navegador", "O navegador"),
                                        lambda: self._abreDentro("navegador") and not CaixaWhatsapp.falta(), lambda: self._viva("navegador"),
                                        lambda texto: self.ponte.avisar("AVISO", {"origem": "navegador", "titulo": "Navegador", "texto": texto}))
        self.usuario = UsuarioServidor(self.ponte.avisar)
        self.voz = ControladorVoz(agente, config, self.salvar, self._vozMudou)
        self.voz.aoPedido = self._respostaPorVoz
        self.claude = ClaudeLocal(self._avisoDoClaude, config["claude"].get("pasta") or str(PASTA.parent),
                                  self.ponte.arquivo, aoResponder=lambda t: self.conversa.claudeRespondeu(t))
        self.claude.jeito = personalidades.noClaude
        self.groq = Groq(config)
        self.gemini = Gemini(config, log=agente.log)
        self.gemini.local = self._localParaGemini
        self.gemini.groq = lambda: self.groq.reserva()
        self.conversa = Conversa(agente, self.claude, self.groq, self.voz, self._estadoMudou)
        self.repouso = agente.cerebro.repouso
        # as tarefas usam outra sessão do Claude, para não se misturar com a conversa da ilha
        self.claudeTarefas = ClaudeLocal(lambda acao, dados: None, self.claude.pasta, self.ponte.arquivo)
        self.claudeConsultas = ClaudeLocal(lambda acao, dados: None, self.claude.pasta, self.ponte.arquivo)
        self.groq.outros = {"claude": self._consultarClaude, "local": self._consultarLocal, "gemini": self._consultarGemini}
        self.conversa.gemini = self.gemini
        self.router = Router(agente, config, self.claude, self.claudeTarefas, self._permitir)
        self.router.groq = self.groq
        self.router.gemini = self.gemini
        self.pilha = Pilha(self.router.destinos, self.router.executar, self._tarefasMudaram, self._tarefaAcabou,
                           Path(arquivo).with_name("tarefas.json"))
        self.escritorio = self.router.escritorio = Escritorio(
            config, self.ponte, self.router, self.claude, self.gemini, self.groq, agente.cerebro, self._permitir,
            lambda semFoco: self._abrirApp("escritorio", "O Escritório", semFoco), agente.log, self.mandarLayout)
        self.escritorio.pilha = self.pilha
        self.midia = Midia(config, self.ponte, lambda: self.router.problema("claude"), self.claude.comando, self._permitir,
                           lambda texto, porVoz, **k: agente.recado(texto, porVoz=porVoz, **k), self.voz.dizer, agente.log)
        agente.contextoLocal = lambda: self.router.descrever(self.pilha)
        config.setdefault("memoria", {"aprender": True})
        self.memoria = modMemoria.Memoria(Path(arquivo).with_name("memoria.json"),
                                          modMemoria.Embutidor(((config.get("llm") or {}).get("local") or {}).get("url") or "http://127.0.0.1:11434"))
        self.dev = modMemoria.MemoriaDev(Path(arquivo).with_name("memoria_dev.json"), self.memoria.embutir)
        self.aprendiz = modMemoria.Aprendiz(self.memoria, lambda: agente.cerebro.historicos.get(CHAT_LOCAL, []), self._perguntarAoLocal,
                                            nome=lambda: self.config["ilha"].get("usuario") or "a pessoa",
                                            log=agente.log, base=lambda: memoria_base.atual)
        agente.memoria, agente.aprendiz = self.memoria, self.aprendiz
        self.email.limpeza.perguntar = self._perguntarAoLocal          # as categorias de e-mail: nunca na nuvem
        self.base = memoria_base.MemoriaBase(Path(arquivo).with_name("memoria_base.json"),
                                             nome=lambda: self.config["ilha"].get("usuario") or "a pessoa")
        self.personalidades = personalidades.Personalidades(Path(arquivo).with_name("personalidades.json"))
        self.curta = memoria_curta.MemoriaCurta(
            Path(arquivo).with_name("memoria_curta.json"), agente.cerebro, (CHAT_LOCAL, f"{CHAT_LOCAL} (nuvem)"), self.memoria,
            self._perguntarAoLocal, podeUsar=self._podeResumir, nome=lambda: self.config["ilha"].get("usuario") or "a pessoa",
            aprender=lambda: bool(self.config["memoria"].get("aprender", True)), fim=lambda: self.config["memoria"].get("fimMinutos"),
            base=lambda: memoria_base.atual, aoGuardar=self.aprendiz.guardou, log=agente.log)
        self.assistente = Assistente(agente, self.voz, Avisos(Path(arquivo).with_name("avisos.json"), agente.log), self.memoria, self._perguntarAoLocal,
                                     base=lambda: memoria_base.atual, temPedido=self.ponte.temPedido,
                                     nome=lambda: self.config["ilha"].get("usuario") or "a pessoa",
                                     presente=lambda: not self.repouso.programa and presente())
        self.ponte.aoAviso, self.ponte.aoPedidoDoGancho = self.assistente.receber, self.assistente.pedidoDoClaude
        self.ponte.aoChegarAviso = self.assistente.chegou
        agente.nomeSalvo = lambda: self.config["servidor"]["nome"]
        agente.frase = Frase(agente.cerebro, lambda: agente._naNuvem(agente.modeloDaConversa), lambda: agente.nome or "Jarvis")
        self.whatsapp = CaixaWhatsapp(self.ponte, lambda semFoco: self._abrirApp("whatsapp", "O WhatsApp", semFoco), config, self.salvar, self.voz,
                                      self.assistente, lambda: self.processosApps.get("whatsapp"), self._perguntarAoLocal,
                                      lambda: self.config["ilha"].get("usuario") or "a pessoa", agente.log)
        self.voz.aoAtender, self.voz.saudacao = self.assistente.atendido, self.assistente.saudacao
        agente.aceitarTarefas = self.router.config["aceitarTarefas"]
        agente.ouvintes.append(self._eventoDoAgente)

    # ---- ciclo de vida ----
    def iniciar(self):
        self.ponte.iniciar()
        contexto_agente.voz, contexto_agente.claude, contexto_agente.groq = self.voz, self.claude, self.groq
        self.repouso.segurar, self.repouso.log = (lambda: self.voz.conversando), self.agente.log
        self.agente.cerebro.log = self.agente.log
        self.repouso.aoMudar = self._estadoMudou
        jogos = {"pausar": True, "ignorar": [], **(self.config.get("jogos") or {})}
        self.repouso.esperar(60 * float((self.config.get("repouso") or {}).get("minutos") or 10))
        self.repouso.placa = Placa(ignorar=jogos["ignorar"]) if jogos["pausar"] else None
        self.aplicarModelos(abrindo=True)
        contexto_agente.pilha, contexto_agente.router = self.pilha, self.router
        contexto_agente.calendario, contexto_agente.email = self.calendarioDoAgente, self.email.mostrar
        contexto_agente.github, contexto_agente.escritorio = self.github.mostrar, self.escritorio
        contexto_agente.midia = self.midia
        navegador.naIlha = self.navegador.abrir
        self._fimAgenda = threading.Event()
        threading.Thread(target=self._vigiarAgenda, daemon=True).start()
        modMemoria.atual, modMemoria.dev = self.memoria, self.dev
        self.agente.cerebro.influencia = self._influencia
        self.agente.cerebro.base = memoria_base.atual = self.base
        personalidades.atual = self.personalidades
        self.agente.cerebro.curta = memoria_curta.atual = self.curta
        self.curta.iniciar()
        contexto_agente.assistente, self.agente.momento = self.assistente, self.assistente.momento
        # o app da frente vai junto de cada mensagem: o título só para o modelo daqui (voz/olhos.py). "voz": {"verJanela": false} desliga
        self.agente.tela = lambda nuvem: olhos.contexto(nuvem, proprios=contexto_agente.processos | navegador.processos()) \
            if self.config["voz"].get("verJanela", True) else ""
        # quem fala pelo servidor não ganha a skill por causa dos avisos da pessoa daqui
        self.agente.cerebro.forcadas = lambda: self.assistente.skills() | self.midia.skills() | self.whatsapp.skills() if contexto_agente.local.get() else set()
        self.assistente.iniciar()
        contexto_agente.whatsapp = self.whatsapp
        self.whatsapp.iniciar()
        self.claude.atualizar()       # o router precisa saber se há conta e limite
        self.voz.iniciar()
        c = self.config["ilha"]
        if c.get("conectarServidor") and c.get("usuario"):
            self._conectarUsuario(c["usuario"])

    def _influencia(self):
        """Quanto do Ultron ficou no agente. Com a memória travada, nenhum: nunca atrapalha a conversa."""
        try:
            return ultron.nivel(self.memoria.marcas())
        except OSError:
            return 0

    def aplicarModelos(self, abrindo=False):
        """As escolhas do painel (modelos.py) passam a valer."""
        antes = self.agente.modeloPrincipal
        modelos.aplicar(self.config, self.agente, self.groq, self.gemini)
        if abrindo or antes != self.agente.modeloPrincipal:
            self.conversa.escolher(self.agente.modeloPrincipal)
        self._estadoMudou()

    def _consultarClaude(self, texto):
        try:
            return self.claudeConsultas.perguntar(f"Responda em até 3 frases, em texto simples, pesquisando na internet se for preciso: {texto}")
        except (OSError, Cancelada) as erro:
            raise SemGroq(f"o Claude não respondeu ({erro})") from erro

    def _localParaGemini(self):
        """O Ollama, para responder quando a cota do Gemini acaba. None se não houver (ou um jogo estiver na placa)."""
        c = self.agente.cerebro
        if c.modo != "local" or c.modoEco or c.repouso.estado == "pausado":
            return None
        return c.clienteDaAPI, c.modelo, c.repouso.usando

    def _consultarGemini(self, texto):
        pronto = self.gemini.cliente("orquestrador")
        if not pronto:
            raise SemGroq(self.gemini.problema() or "o Gemini não está configurado")
        try:
            r = pronto[0].chat.completions.create(model=pronto[1], messages=[
                {"role": "system", "content": "Responda em português do Brasil, em até 3 frases, em texto simples. O que você sabe "
                 "de memória pode estar desatualizado: se o assunto muda com o tempo, avise."}, {"role": "user", "content": texto}])
        except SemCota as erro:
            raise SemGroq(str(erro)) from erro
        return r.choices[0].message.content or ""

    def _consultarLocal(self, texto):
        c = self.agente.cerebro
        if c.modoEco or c.repouso.estado == "pausado":
            raise SemGroq("o modelo local não está disponível agora")
        with c.repouso.usando():
            r = c._pedir([{"role": "system", "content": "Responda em até 3 frases. Você não tem internet: se o assunto muda com o "
                           "tempo, avise que pode estar desatualizado. Se não souber, diga."}, {"role": "user", "content": texto}], comFerramentas=False)
        return r.choices[0].message.content or ""

    def _podeResumir(self):
        """O modelo local está livre para resumir uma conversa? Pode estar dormindo, mas ninguém pode estar esperando por ele."""
        c = self.agente.cerebro
        return c.modo == "local" and c.repouso.estado in ("acordado", "dormindo") and not self.agente.ocupado() \
            and not self.agente._pensandoEm and not self.voz.conversando and not self.pilha.trabalhando()

    def _perguntarAoLocal(self, texto):
        c = self.agente.cerebro
        if c.modo not in ("local", "simulado") or c.repouso.estado == "pausado":        # a conversa não pode ir para a nuvem por aqui
            raise OSError("o modelo local não está disponível agora")
        with c.repouso.usando():
            r = c._pedir([{"role": "user", "content": texto}], comFerramentas=False)
        return r.choices[0].message.content or ""

    def parar(self):
        if self._eventoDoAgente in self.agente.ouvintes:
            self.agente.ouvintes.remove(self._eventoDoAgente)
        self.repouso.segurar, self.repouso.aoMudar = (lambda: False), (lambda: None)
        contexto_agente.groq = contexto_agente.voz = contexto_agente.claude = contexto_agente.pilha = contexto_agente.router = None
        contexto_agente.calendario = contexto_agente.assistente = contexto_agente.email = contexto_agente.github = None
        contexto_agente.escritorio = contexto_agente.midia = None
        navegador.naIlha = lambda url: False
        self.email.parar()
        contexto_agente.whatsapp = None
        self.whatsapp.parar()
        self.assistente.parar()
        self.agente.momento, self.agente.cerebro.forcadas = (lambda: ""), (lambda: set())
        self.agente.tela = lambda nuvem: ""
        if getattr(self, "_fimAgenda", None):
            self._fimAgenda.set()
        self.agente.contextoLocal = None
        self.agente.memoria = self.agente.aprendiz = None
        modMemoria.atual = modMemoria.dev = None
        self.agente.cerebro.base = memoria_base.atual = personalidades.atual = None
        self.curta.fechar()
        self.agente.cerebro.curta = memoria_curta.atual = None
        self.pilha.fechar()
        self.escritorio.fechar()
        self.midia.fechar()
        self.claudeTarefas.parar()
        self.claudeConsultas.parar()
        self.voz.fechar()
        self.claude.parar()
        self.usuario.desconectar()
        self.ponte.parar()            # as janelas se fecham sozinhas quando a ponte some
        with self._travaApp:
            abertos, self.processo, self.processosApps = (self.processo, *self.processosApps.values()), None, {}
        for processo in filter(None, abertos):
            try:
                processo.wait(3)
            except subprocess.TimeoutExpired:
                processo.terminate()

    @staticmethod
    def faltaInstalar():
        return importlib.util.find_spec("PySide6") is None

    def abrirJanela(self):
        """Abre a janela da ilha. Devolve None ou o motivo de não ter aberto."""
        if self.processo and self.processo.poll() is None:
            return None
        if self.faltaInstalar():
            return "falta o PySide6. Rode: python -m pip install -r requirements.txt"
        self.processo = self._abrirProcesso("A ilha", JANELA)
        return None

    def _abrirProcesso(self, quem, janela, *argumentos, aoSair=lambda processo: None):
        processo = subprocess.Popen(
            [sys.executable, str(janela), str(self.ponte.arquivo), *argumentos], cwd=str(PASTA),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            env={**(self.ponte.ambiente("app", argumentos[0]) if argumentos else self.ponte.ambiente("ilha")), "QT_FORCE_STDERR_LOGGING": "1"},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        threading.Thread(target=self._vigiar, args=(quem, processo, aoSair), daemon=True).start()
        return processo

    _abaPedida = None

    def abrirNaAba(self, aba=None):
        """Expande a ilha: na aba "agente" (Conversa), "tarefas", "servidor" ou "voz", ou, sem aba, na que estava.
        Se a janela ainda está abrindo, a aba espera por ela (_ilhaEntrou)."""
        self._abaPedida = aba
        if self.ponte.temIlha():
            self._abaPedida = None
            self.ponte.avisar("ABRIR", {"aba": aba} if aba else {})

    def fecharJanela(self):
        self._abaPedida = None
        self.ponte.avisar("FECHAR")
        processo, self.processo = self.processo, None          # ligar de novo logo depois abre outra, sem esperar esta sair
        if processo and processo.poll() is None and not self.ponte.temIlha():       # ainda abrindo: não ouviu o FECHAR
            processo.terminate()

    def _vigiar(self, quem, processo, aoSair=lambda processo: None):
        erro = processo.stderr.read().decode("utf-8", "replace").strip()
        if processo.wait() != 0 and erro:
            self.agente.log(f"{quem} parou com erro: {erro.splitlines()[-1]}", "erro")
        aoSair(processo)

    # ---- confirmação de ações perigosas ----
    def confirmar(self, pergunta, espera=60):
        """True/False se a ilha respondeu (sem resposta a tempo = False).
        None se não há ilha aberta: painel.py mostra uma caixa do Windows."""
        return self._perguntar({
            "tipo": "permissao", "origem": "agente", "titulo": getattr(pergunta, "titulo", "") or "O agente quer usar o PC",
            "autor": getattr(pergunta, "autor", "") or "", "descricao": getattr(pergunta, "descricao", str(pergunta)),
            "motivo": getattr(pergunta, "motivo", "")}, espera)

    def _permitir(self, pedido):
        return self._perguntar(pedido, 120) is True

    # Respostas por voz a um pedido de permissão: só "sim" ou só "não". "Responda sim ou não" ouvido de volta tem as duas
    # e não vale; o que foi ouvido enquanto o agente falava também não (voz/controlador.py).
    SIM = re.compile(r"^(sim|pode|pode mandar|pode enviar|pode sim|manda|envia|confirm[ao]|permit[oe]|ok|beleza|claro|isso)\b")
    NAO = re.compile(r"\b(nao|cancela|nega|negad[oa]|espera|melhor nao)\b")

    def _perguntar(self, pedido, espera):
        id = uuid.uuid4().hex
        parado = contexto_agente.turno.get().get("cancelado", lambda: False)      # a pessoa mandou parar: o pedido se fecha, negado
        if self.ponte.temIlha():
            if self.voz.conversando:
                self._pedidoPorVoz = id
                self.voz.dizer(self._lerPedido(pedido, self.voz.vozLocal()) + " Responda sim ou não.", urgente=True)
            else:
                self.voz.dizer("Preciso da sua permissão, na ilha.", urgente=True)
        try:
            r = self.ponte.pedir(pedido, espera, id, parado)
        finally:
            if self._pedidoPorVoz == id:
                self._pedidoPorVoz = None
        if r == SEM_ILHA:
            return None
        if r == EXPIROU:
            self.ponte.avisar("AVISO", {"origem": "agente", "titulo": "Pedido expirou",
                                        "texto": "Ninguém respondeu a tempo e a ação foi recusada."})
        return isinstance(r, dict) and r.get("decisao") == "permitir" and not parado()

    _pedidoPorVoz = None

    # ---- calendário ----
    def mostrarCalendario(self, dia, destaque=None, abrir=True):
        """Manda o mês do dia para a janela do calendário. abrir: abre a janela ou a traz para a frente."""
        self._calendario = {**agenda.mes(dia.year, dia.month), "dia": dia.isoformat(), "destaque": destaque,
                            "hoje": date.today().isoformat()}
        self.ponte.avisarApps("CALENDARIO", self._calendario)
        if abrir:
            self._abrirApp("calendario", "O calendário")

    def calendarioDoAgente(self, dia, destaque=None, janela=False):
        """O agente quer mostrar um dia: no relógio do canto da tela, se ele estiver ligado, ou na janela do calendário.
        Devolve onde mostrou."""
        noRelogio = not janela and self.relogio is not None and self.relogio.mostrar(dia, destaque)
        self.mostrarCalendario(dia, destaque, abrir=not noRelogio)       # a janela, se já está aberta, vai para o dia também
        return "relogio" if noRelogio else "janela"

    def _abrirApp(self, app, quem, semFoco=False):
        """semFoco: o Escritório abre sozinho e não pode tirar o teclado de quem está digitando. Devolve True se abriu uma janela nova.
        Os de DENTRO aparecem por cima do painel da ilha, se ela está na tela: a ilha responde ao APP_DENTRO com o lugar (_encaixar)."""
        dentro = not semFoco and self._abreDentro(app)
        with self._travaApp:          # dois pedidos juntos não abrem duas janelas
            aberta = self.processosApps.get(app)
            if aberta and aberta.poll() is None:
                if semFoco:
                    return False
                if sys.platform == "win32":
                    ctypes.windll.user32.AllowSetForegroundWindow(-1)
                if dentro:
                    self._mostrarDentro(app, quem)
                else:
                    self._soltar(app)
            elif self.faltaInstalar():
                self.agente.log(f"{quem} não abriu: falta o PySide6. Rode: python -m pip install -r requirements.txt", "erro")
            else:
                self._encaixes.pop(app, None)
                self.processosApps[app] = self._abrirProcesso(quem, JANELA_APP, app, *(["sem-foco"] if semFoco else ["dentro"] if dentro else []),
                                                              aoSair=lambda processo: self._appSaiu(app, processo))
                if dentro:
                    self._mostrarDentro(app, quem)
                return True

    # ---- os apps por cima do painel da ilha ----
    def _viva(self, app):
        processo = self.processosApps.get(app)
        return processo is not None and processo.poll() is None

    def _abreDentro(self, app):
        return app in DENTRO and self.config["ilha"].get("appsDentro", True) is not False and self.ponte.temIlha()

    def _largos(self):
        largos = self.config["ilha"].get("appsLargos")
        return [a for a in largos if a in DENTRO] if isinstance(largos, list) else []

    def _mostrarDentro(self, app, quem):
        self.ponte.avisar("APP_DENTRO", {"app": app, "nome": (nome := quem.partition(" ")[2])[:1].upper() + nome[1:], "largo": app in self._largos()})

    def _soltar(self, app):
        """O app vai para uma janela dele, na frente."""
        self._encaixes.pop(app, None)
        self.ponte.avisarApps("FRENTE", {"app": app})

    def _encaixar(self, dados):
        """A ilha disse onde o app aparece, ou que ele se esconde."""
        if dados.get("app") in DENTRO:
            self._encaixes[dados["app"]] = dados
            self.ponte.avisarApps("APP_ENCAIXE", dados)

    def _alargar(self, dados):
        app = dados.get("app")
        if app in DENTRO:
            self.config["ilha"]["appsLargos"] = [a for a in self._largos() if a != app] + ([app] if dados.get("sim") is True else [])
            self.salvar()

    def _appSaiu(self, app, processo):
        if self.processosApps.get(app) is processo:      # se já abriram outro, a ilha espera por ele
            self._encaixes.pop(app, None)
            if app == "navegador":
                self.navegador.saiu()
            self.ponte.avisar("APP_SAIU", {"app": app})

    def _appEntrou(self, cliente):
        self.email.entrou(cliente)
        self.github.entrou(cliente)
        self.whatsapp.entrou(cliente)
        cliente.enviar("ESCRITORIO", self.escritorio.estado())
        for encaixe in list(self._encaixes.values()):
            cliente.enviar("APP_ENCAIXE", encaixe)
        if self._calendario:
            cliente.enviar("CALENDARIO", self._calendario)

    def _aoReceberApp(self, acao, dados):
        if acao in ("APP_PRONTO", "APP_ESCONDEU"):
            return self.ponte.avisar(acao, dados)
        if acao.startswith("EMAIL_"):
            return self.email.receber(acao, dados)
        if acao.startswith("GITHUB_"):
            return self.github.receber(acao, dados)
        if acao.startswith("WHATSAPP_"):
            return self.whatsapp.receber(acao, dados)
        if acao.startswith("NAVEGADOR_"):
            return self.navegador.receber(acao, dados)
        if acao == "ESCRITORIO_PARAR":
            return self.escritorio.pararTudo()
        if acao == "CALENDARIO_GRAVAR":
            return self._gravarCompromisso(dados)
        falha = "Não consegui abrir a agenda"
        try:
            dia = dados.get("dia")
            if acao == "CALENDARIO_APAGAR":
                falha = "Não apaguei"
                dia = agenda.apagar(dados.get("id"))["dia"]
                falha = "Apaguei, mas não consegui abrir a agenda"
            self.mostrarCalendario(date.fromisoformat(str(dia)), abrir=False)
            if acao == "CALENDARIO_APAGAR":
                self._agendaMudou()
        except (KeyError, ValueError, TypeError):
            pass
        except OSError as erro:       # a ilha pode estar fechada: o aviso sai também na janela do app
            texto = f"{falha}: {erro}"
            self.ponte.avisar("AVISO", {"origem": "agenda", "titulo": "Agenda", "texto": texto})
            self.ponte.avisarApps("AVISO", {"texto": texto, "nivel": "erro"})

    def _agendaMudou(self):
        if self.relogio is not None:
            self.relogio.agendaMudou()

    def _gravarCompromisso(self, d):
        """O que a pessoa preencheu na janela do calendário. id: muda um que já existe. A janela só fecha o formulário com certo=True."""
        def responder(texto, certo=False):
            self.ponte.avisarApps("CALENDARIO_GRAVADO", {"certo": certo, "texto": texto, "pedido": d.get("pedido")})
        try:
            dia, hora = agenda.lerDia(str(d.get("dia") or "")), agenda.lerHora(str(d.get("hora") or ""))
            duracao, aviso = (self._minutos(d.get(k), padrao, limite, nome) for k, padrao, limite, nome in
                              (("duracao", 60, 7 * 1440, "a duração"), ("aviso", 15, 30 * 1440, "o aviso")))
            id = d.get("id") or None
            e = agenda.gravar(id, d.get("titulo"), dia, hora, duracao, d.get("local"), aviso)
            choque = agenda.conflitos(dia, hora, duracao, ignorar=e["id"])
        except KeyError:
            return responder("Esse compromisso não existe mais.")
        except (ValueError, TypeError) as erro:
            return responder(f"Não gravei: {erro}.")
        except OSError as erro:
            return responder(f"Não gravei, a agenda está travada: {erro}")
        texto = ("Compromisso mudado." if id else "Compromisso marcado.") + (
            " Bate com: " + "; ".join(f"{c['titulo']}, às {c['hora']}" for c in choque[:3]) + "." if choque else "")
        responder(texto, True)
        try:
            self.mostrarCalendario(dia, e["id"], abrir=False)
            self._agendaMudou()
        except OSError as erro:
            self.agente.log(f"Agenda: gravei, mas não consegui reler ({erro})", "erro")

    @staticmethod
    def _minutos(texto, padrao, limite, nome):
        texto = str(texto if texto is not None else "").strip()
        if not texto:
            return padrao
        if not re.fullmatch(r"\d{1,5}", texto) or int(texto) > limite:
            raise ValueError(f"{nome} deve ser em minutos, até {limite}")
        return int(texto)

    def _vigiarAgenda(self):
        fim = self._fimAgenda
        while not fim.wait(20):
            try:
                for e in agenda.vencendo():
                    falta = int((agenda._inicio(e) - datetime.now()).total_seconds() // 60)
                    quando = f"daqui a {falta} minutos" if falta > 1 else "agora"
                    texto = f"{e['titulo']}, {quando}, às {e['hora']}" + (f", em {e['local']}" if e.get("local") else "") + "."
                    self.ponte.avisar("AVISO", {"origem": "agenda", "titulo": "Agenda", "texto": texto})
                    if self.voz.resumo().get("ligada"):
                        self.voz._falar(f"{self.config['ilha'].get('usuario') or ''}, lembrete: {texto}".lstrip(", "))
            except Exception as erro:
                self.agente.log(f"Agenda: {erro}", "erro")

    @staticmethod
    def _lerPedido(pedido, vozLocal):
        """O pedido em voz alta: curto, com o destino e o começo da mensagem. Uma voz da internet manda o que lê para a Microsoft: com
        ela, só do que se trata."""
        descricao = str(pedido.get("descricao") or "")
        if not vozLocal:
            motivo, (primeira, _, resto) = str(pedido.get("motivo") or ""), descricao.strip().partition("\n")
            if pedido.get("titulo") == "O agente quer enviar uma mensagem":
                return f"Preciso da sua permissão para mandar {'um e-mail' if chr(10) + 'Assunto: ' in descricao else 'uma mensagem'}. O texto está na ilha."
            if "caixa de e-mail" in motivo:
                return "Preciso da sua permissão para mexer no seu e-mail. Os detalhes estão na ilha."
            if resto and pedido.get("titulo") == "O agente quer usar o PC":        # "digitar:" e, nas outras linhas, o texto
                return f"Preciso da sua permissão para {primeira.rstrip(' :')[:120]}. O resto está na ilha."
        if pedido.get("titulo") == "O agente quer enviar uma mensagem":
            destino, _, texto = descricao.partition("\n\n")
            destino = destino.removeprefix("Para: ") if destino.startswith("Para: ") else "lá"
            texto = " ".join((texto or descricao).split())
            return f"Posso mandar para {destino}: {texto[:160]}{'...' if len(texto) > 160 else ''}?"
        if pedido.get("titulo") == "O agente quer mudar a sua memória":       # a voz pode ser da nuvem: o texto fica só na tela
            return "Preciso da sua permissão para mudar a sua memória. O texto está na ilha."
        if pedido.get("titulo") == "Abrir o escritório para a tarefa?":
            return f"Posso abrir o escritório para {descricao.partition(chr(10))[0].removeprefix('Tarefa: ')}? A pasta, os provedores e os limites estão na ilha."
        resumo = " ".join(descricao.split())
        return f"Preciso da sua permissão para {resumo[:120]}{'...' if len(resumo) > 120 else ''}."

    def _respostaPorVoz(self, texto):
        """Chamada pela voz a cada fala. True se a fala era a resposta ao pedido que está esperando."""
        id = self._pedidoPorVoz
        if not id:
            return False
        frase = semAcento(texto).strip(" .,!?")
        sim = bool(self.SIM.search(frase) or re.search(r"\bsim\b", frase))
        nao = bool(self.NAO.search(frase))
        if frase in PARAR and not nao:      # "para": para o pedido inteiro, e a permissão é negada junto (nucleo.parar)
            return False
        if len(frase.split()) > 6:          # resposta comprida não é um sim ou não
            sim = nao = False
        if sim == nao:
            self.voz.dizer("Não entendi. Responda sim ou não, ou use a ilha.")
            return True
        if self.ponte.responder(id, {"decisao": "permitir" if sim else "negar", "porVoz": True}):
            self.voz.dizer("Certo." if sim else "Ok, não faço.")
        return True

    # ---- voz ----
    _conversava = False

    def _vozMudou(self):
        self.ponte.avisar("VOZ", self.voz.resumo())
        if self._conversava and not self.voz.conversando:
            self.conversa.conversaPorVozAcabou()
            self.assistente.conversaAcabou()
        self._conversava = self.voz.conversando

    # ---- tarefas ----
    def _tarefas(self):
        return {"tarefas": [{**{k: t[k] for k in ("id", "titulo", "prioridade", "estado", "andamento")},
                             "resultado": t["resultado"][:3000], "descricao": t["descricao"][:1000],
                             "com": self.router.nome(t["destino"]) if t["destino"] else ""} for t in self.pilha.lista()],
                "trabalhando": self.pilha.trabalhando(), "destinos": self.router.resumo()}

    def _tarefasMudaram(self):
        if hasattr(self, "pilha"):
            self.ponte.avisar("TAREFAS", self._tarefas())

    def _tarefaAcabou(self, t):
        com = f" ({self.router.nome(t['destino'])})" if t["destino"] not in ("", "agente") else ""
        deu = t["estado"] == "pronta"
        curto = f"Terminei “{t['titulo']}”{com}." if deu else f"Não consegui fazer “{t['titulo']}”."
        cartao = cartoes.novo(f"tarefa-{t['id']}", "tarefa", "pronto" if deu else "falhou", t["titulo"],
                              self.router.nome(t["destino"]) if t["destino"] else "", t["resultado"], arquivo=cartoes.documento(t["resultado"]) if deu else None,
                              botoes=[{"texto": "Abrir o Escritório", "acao": "APP_ABRIR", "dados": {"app": "escritorio"}}] if t.get("escritorio") else ())
        self.agente.recado(f"{curto} {t['resultado']}", porVoz=t["pedido"].startswith("(voz)"), cartao=cartao,
                           contar={"pronta": curto, "negativo": not deu})

    # ---- agente -> ilha ----
    def _ilhasMudaram(self, aberta):
        self.agente.log("Ilha aberta." if aberta else "Ilha fechada.", "debug")
        if not aberta:                 # caiu com o painel aberto? o calendário não fica preso
            self.agente.eventos.put(("painel", "ILHA_ABERTA", {"aberta": False}))
            self.agente.eventos.put(("painel", "ILHA_APP", {"largura": 0}))
            self._encaixes.clear()
            self.ponte.avisarApps("ILHA_SAIU", {})       # quem estava por cima do painel ganha uma janela

    def mandarLayout(self):
        self.ponte.avisar("LAYOUT", self.layout())

    def _eventoDoAgente(self, ev):
        tipo = ev[0]
        if tipo == "status":
            self.estado = (ev[1], ev[2])
            self._estadoMudou()
        elif tipo == "fala":
            _, quem, autor, chatId, texto = ev
            fala = {"quem": quem, "autor": autor, "chatId": chatId, "local": chatId == CHAT_LOCAL, "texto": texto}
            if quem == "agente" and fala["local"] and self.agente.cartao:
                fala["cartao"] = self.agente.cartao
            self._mostrar(fala)
        elif tipo == "ferramenta":
            self.ponte.avisar("FERRAMENTA", {"nome": ev[1], "resultado": str(ev[2])[:400]})

    def _mostrar(self, fala):
        if fala["local"]:
            self.falas.append(fala)
        self.ponte.avisar("FALA", fala)

    def _avisoDoClaude(self, acao, dados):
        """O que o Claude diz entra na mesma conversa. A fala da pessoa já entrou, pelo núcleo."""
        if acao == "CLAUDE_FALA":
            if dados["quem"] == "claude":
                self.agente.log(f"[ilha] Claude: {dados['texto']}", "saida")
                self._mostrar({"quem": "agente", "autor": "Claude", "chatId": CHAT_LOCAL, "local": True, "texto": dados["texto"]})
            elif dados["quem"] == "ferramenta":
                self.ponte.avisar("FERRAMENTA", {"nome": "Claude", "resultado": dados["texto"]})
            return
        self.ponte.avisar(acao, dados)
        if acao == "CLAUDE" and hasattr(self, "conversa"):
            self._estadoMudou()
            self.conversa.claudeMudou(dados)

    def _estadoMudou(self):
        self.ponte.avisar("ESTADO", self._estado())

    def _estado(self):
        estado, detalhe = self.estado
        return {"estado": estado, "detalhe": detalhe, "agente": self.config["servidor"]["nome"],
                "noServidor": self.agente.conectado(), "cerebro": self.agente.cerebro.descricao(),
                "repouso": self.repouso.estado, "programa": self.repouso.programa,
                "modelo": self.conversa.modelo, "modelos": self.conversa.opcoes()}

    def _ilhaEntrou(self, cliente):
        cliente.enviar("LAYOUT", self.layout())
        cliente.enviar("ESTADO", self._estado())
        cliente.enviar("HISTORICO", {"falas": list(self.falas)})
        cliente.enviar("SERVIDOR", {**self.usuario.resumo(),
                                    "nome": self.usuario.nome or self.config["ilha"].get("usuario", "")})
        cliente.enviar("VOZ", self.voz.resumo())
        cliente.enviar("CLAUDE", self.claude.resumo())
        cliente.enviar("TAREFAS", self._tarefas())
        self.midia.entrou(cliente)
        aba, self._abaPedida = self._abaPedida, None
        if aba:
            cliente.enviar("ABRIR", {"aba": aba})

    # ---- ilha -> agente ----
    def _aoReceber(self, acao, dados):
        texto = str(dados.get("texto") or "").strip()
        if acao == "MENSAGEM" and texto:
            self.agente.conversarLocal(texto, self.config["ilha"].get("usuario") or "você")
        elif acao in ("CARTAO_ABRIR", "CARTAO_PASTA"):
            def abrir():                   # em outra linha de execução: o programa pode demorar, e a ponte não espera
                if erro := cartoes.abrir(dados.get("id"), pasta=acao == "CARTAO_PASTA"):
                    self.agente.recado(erro, lembrar=False, calado=True)
            threading.Thread(target=abrir, daemon=True).start()
        elif acao.startswith("MIDIA_"):
            self.midia.receber(acao, dados)
        elif acao == "AGENTE_CONECTAR":
            self.agente.eventos.put(("hud", "conectar"))
        elif acao == "AGENTE_DESCONECTAR":
            self.agente.eventos.put(("hud", "desconectar"))
        elif acao == "ABRIR_HUD":
            self.agente.eventos.put(("hud", "mostrar"))
        elif acao == "APP_ENCAIXE":
            self._encaixar(dados)
        elif acao == "APP_SOLTAR" and dados.get("app") in DENTRO:
            self._soltar(dados["app"])
        elif acao == "APP_LARGO":
            self._alargar(dados)
        elif acao in ("ILHA_ABERTA", "ILHA_APP", "APP_ABRIR", "MONITOR_LIGAR", "RELOGIO_LIGAR"):      # os apps ao lado do calendário: o mesmo caminho do painel
            self.agente.eventos.put(("painel", acao, dados))
        elif acao == "VOZ_LIGAR":
            self.voz.ligar() if dados.get("ligada") else self.voz.desligar()
        elif acao == "VOZ_BAIXAR":
            self.voz.baixar()
        elif acao == "VOZ_NOME":
            self.voz.trocarNome(str(dados.get("nome") or ""))
        elif acao == "VOZ_FALA":
            self.voz.trocarVoz(str(dados.get("voz") or ""))
        elif acao == "VOZ_MICROFONE":
            self.voz.trocarMicrofone()
        elif acao == "VOZ_LER_ESCRITAS":
            self.voz.lerEscritas(bool(dados.get("ligar")))
        elif acao == "VOZ_CALAR":
            self.voz.interromper()
        elif acao == "CONVERSA_MODELO":
            self.conversa.escolher(str(dados.get("modelo") or ""))
        elif acao == "CONVERSA_VER":
            self._estadoMudou()            # a chave da Groq pode ter mudado no painel
            if self.conversa.modelo == "claude":
                self.claude.atualizar()
            elif self.conversa.modelo == "local":
                self.repouso.acordar()     # vai carregando enquanto a pessoa escreve
        elif acao == "CONVERSA_NOVA":
            self.falas.clear()
            self.assistente.nova()
            self.conversa.nova([CHAT_LOCAL, f"{CHAT_LOCAL} (nuvem)"])
            self.ponte.avisar("HISTORICO", {"falas": []})
        elif acao == "CONVERSA_INICIAR":
            self.voz.iniciarConversa(self.voz.saudacao())
        elif acao == "CONVERSA_ENCERRAR":
            self.voz.encerrarConversa()
        elif acao == "CLAUDE_PARAR":
            self.claude.parar()
        elif acao == "CLAUDE_ENTRAR":
            self.claude.entrar()
        elif acao == "CLAUDE_AVISOS":
            self.claude.ligarAvisos(bool(dados.get("ligar")))
        elif acao == "CLAUDE_RECENTES":
            self.ponte.avisar("CLAUDE_RECENTES", {"lista": claude_local.recentes()})
        elif acao == "CLAUDE_CONTINUAR":
            erro = self.claude.continuar(str(dados.get("id") or ""))
            if erro:
                self.ponte.avisar("AVISO", {"origem": "claude", "titulo": "Não continuei", "texto": erro})
            else:
                self.falas.clear()
                self.ponte.avisar("HISTORICO", {"falas": []})
        elif acao == "VOZ_ENSINAR":
            self.voz.ensinarNome()
        elif acao == "VOZ_ENSINAR_VOZ":
            self.voz.ensinarVoz()
        elif acao == "VOZ_ESQUECER_VOZ":
            self.voz.esquecerVoz()
        elif acao == "TAREFA_MUDAR":
            self.pilha.mudar(dados.get("id"), str(dados.get("acao") or ""))
        elif acao == "TAREFAS_LIMPAR":
            self.pilha.limpar()
        elif acao == "TAREFAS_VER":
            self._tarefasMudaram()
        elif acao == "SERVIDOR_CONECTAR":
            self._conectarUsuario(str(dados.get("nome") or "").strip())
        elif acao == "SERVIDOR_DESCONECTAR":
            self._lembrar(conectarServidor=False)
            self.usuario.desconectar()
        elif acao == "CHAT_ABRIR":
            self.usuario.abrirChat(dados.get("chatId"))
        elif acao == "CHAT_ENVIAR" and texto:
            self.usuario.enviarMensagem(dados.get("chatId"), texto)
        elif acao == "CHAT_CRIAR":
            membros = [str(m).strip() for m in dados.get("membros") or [] if str(m).strip()]
            self.usuario.criarChat(str(dados.get("nome") or "").strip() or None,
                                   membros or [self.config["servidor"]["nome"]])

    def _conectarUsuario(self, nome):
        sv = self.config["servidor"]
        if not nome:
            return self.ponte.avisar("SERVIDOR_ERRO", {"texto": "Escreva o seu nome para entrar."})
        if nome.lower() == sv["nome"].lower():
            return self.ponte.avisar("SERVIDOR_ERRO", {"texto": f"'{nome}' é o nome do agente. Use o seu."})
        self._lembrar(usuario=nome, conectarServidor=True)
        self.usuario.conectar(sv["host"], sv["porta"], nome, sv.get("apiKey") or None)

    def _lembrar(self, **valores):
        if any(self.config["ilha"].get(k) != v for k, v in valores.items()):
            self.config["ilha"].update(valores)
            self.salvar()
