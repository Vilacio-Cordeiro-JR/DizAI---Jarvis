# PAINEL — liga o agente, o ícone ao lado do relógio, a ilha e a janela de configuração.
#
# A janela (ilha/painel_janela.py e ilha/telas/Painel.qml) é outro processo: só existe enquanto está aberta, e conversa com este
# arquivo pela ponte local. Fechar a janela não desliga o agente; para desligar, use o menu do ícone.
# As chaves de API nunca vão para a janela: ela só sabe se há uma guardada.

import ctypes
import importlib
import os
import queue
import subprocess
import sys
import threading
from collections import deque
from datetime import date, datetime
from pathlib import Path

from model import configuracao
from model import guia
from model.ia import modelo_local
from model.ia import modelos
from model.apps import navegador
from model.ia import skills as modSkills
from model.lembrancas import personalidades, ultron
from view import marca
from view.bandeja import CORES, NOME, Bandeja
from controller.controlador_ilha import ControladorIlha
from controller.monitor import Monitor
from controller.relogio import ESTILOS, Relogio
import contexto_agente

PASTA = Path(__file__).resolve().parents[1]
JANELA = PASTA / "ilha" / "painel_janela.py"
TEXTO_STATUS = {"desconectado": "Fora do servidor", "conectando": "Conectando", "conectado": "No servidor", "pensando": "Pensando"}

# os apps da página Apps e da coluna da ilha aberta. Para um novo: uma linha aqui e a tela dele em ilha/telas/App<Id>.qml.
# icone: uma letra da fonte Segoe MDL2 Assets, do Windows.
# O Monitor e o Relógio não são janelas: ligam e desligam na própria página, e as escolhas ficam em ilha/telas/PaginaMonitor.qml
# e ilha/telas/PaginaRelogio.qml. O Navegador abre na ilha (ilha/janela_navegador.py) ou no Edge (model/apps/navegador.py).
APPS = {"calendario": {"nome": "Calendário", "icone": "\ue787", "descricao": "O mês, com os seus eventos e lembretes.",
                       "abrir": lambda ilha: ilha.mostrarCalendario(date.today())},
        "monitor": {"nome": "Monitor do PC", "icone": "\ue7f4", "descricao": "Uso, temperaturas, voltagem, coolers e consumo em textos no canto da "
                    "tela, como o MSI Afterburner. Não recebe cliques.", "chave": True},
        "relogio": {"nome": "Relógio", "icone": "\ue823", "descricao": "Um relógio pequeno embaixo na tela, com calendário e os orbs do agente em "
                    "volta. Não recebe cliques.", "chave": True},
        "email": {"nome": "E-mail", "icone": "\ue715", "descricao": "As caixas de entrada das suas contas: Outlook, Gmail e outras.",
                  "abrir": lambda ilha: ilha.email.mostrar()},
        "github": {"nome": "GitHub", "icone": "\ue943", "descricao": "As suas notificações, e o que o Jarvis pode ver e mexer nos seus repositórios.",
                   "abrir": lambda ilha: ilha.github.mostrar()},
        "whatsapp": {"nome": "WhatsApp", "icone": "\ue8f2", "descricao": "O WhatsApp Web, com avisos de mensagem nova. Você escolhe "
                     "quem é importante.", "abrir": lambda ilha: ilha.whatsapp.mostrar()},
        "navegador": {"nome": "Navegador", "icone": "\ue774", "descricao": "O navegador do Jarvis, com logins só dele, separados dos seus. "
                      "O Jarvis abre páginas nele, mas não lê nem clica.", "abrir": lambda ilha: navegador.abrir()},
        # o interruptor liga e desliga o recurso; clicar no app abre a sala
        "escritorio": {"nome": "Escritório", "icone": "\ue716", "descricao": "A sala da equipe de agentes. Ela abre sozinha quando você aprova uma "
                       "tarefa com equipe. Desligado, nenhuma equipe começa.", "chave": True, "abrir": lambda ilha: ilha.escritorio.abrir()}}


def perguntarNaTela(texto, espera):
    """Sem a ilha aberta, a pergunta aparece numa caixa do Windows. Sem resposta a tempo = não."""
    if sys.platform != "win32":
        return False
    # sim/não, alerta, "não" já marcado, por cima das outras janelas
    return ctypes.windll.user32.MessageBoxTimeoutW(None, str(texto), "O agente quer usar o PC",
                                                   0x4 | 0x30 | 0x100 | 0x40000 | 0x10000, 0, int(espera * 1000)) == 6


class Painel:
    def __init__(self, agente, instancia=None):
        """instancia: bandeja.InstanciaUnica."""
        self.agente, self.instancia = agente, instancia
        self.config = configuracao.carregar()
        self.linhas = deque(maxlen=400)
        self.status, self.chats = ("desconectado", ""), []
        self.processo = None
        self.fim = self._avisouBandeja = self._perguntando = False
        self._daNuvem, self._instalados, self._erroNuvem, self._erroLocal = [], [], "", ""
        self._guiaVisto = None                      # o que guia.olhar() trouxe por último
        agente.respostasEmGrupo = self.config["servidor"]["grupo"]
        self.bandeja = Bandeja(lambda oQue: agente.eventos.put(("hud", oQue)))
        self.ilha = ControladorIlha(agente, self.config, salvar=self._salvar)
        self.monitor = contexto_agente.monitor = Monitor(self.config, salvar=self._salvar, log=agente.log,
                                                         arquivo=Path(self.ilha.ponte.arquivo).with_name("monitor.json"))
        self.monitor.aoMudar = lambda: (self._mandar("APPS", "MONITOR"), self.ilha.mandarLayout())
        self.relogio = self.ilha.relogio = contexto_agente.relogio = Relogio(self.config, self.ilha.ponte, salvar=self._salvar, log=agente.log)
        self._quemEra = None
        self.relogio.aoMudar = self._relogioMudou
        self.relogio.aoMostrar = self.ilha.mandarLayout
        self.ilha.voz.aoSom, ultron.ligado, personalidades.ativa = self.relogio.som, self.relogio.ultron, self.relogio.personalidade
        self.monitor.acima, self.monitor.aoLado = self.relogio.altura, self.relogio.largura
        self.ilha.escritorio.posicao = lambda: self.relogio.c["posicao"]
        self.ilha.layout = lambda: {**self.relogio.layout(), "apps": self._apps()["lista"]}
        agente.cerebro.aoExecutar = self.relogio.ferramenta
        ponte = self.ilha.ponte
        ponte.aoEntrarPainel = self._janelaEntrou
        # as ações da janela entram na mesma fila do resto: uma de cada vez, na thread principal
        ponte.aoReceberPainel = lambda acao, dados: agente.eventos.put(("painel", acao, dados))
        ponte.aoFecharPainel = lambda: agente.eventos.put(("hud", "fechou"))
        self._prepararControle()
        agente.cerebro.desligadas = set(self.config["skillsDesligadas"])
        self._aplicarLlm()
        self._recarregarSkills(avisar=False)
        self.ilha.memoria.aoMudar = self.ilha.dev.aoMudar = self.ilha.base.aoMudar = lambda: self._mandar("MEMORIA")
        self.ilha.personalidades.aoMudar = self._personalidadesMudaram
        motivo = self.bandeja.abrir()
        self._iniciarIlha()
        self.relogio.iniciar()
        self.monitor.iniciar()
        if configuracao.naoLidos:
            self._log("A configuração salva está travada (OneDrive?). Estou com a padrão, e nada será salvo até fechar e abrir o agente.", "erro")
        if configuracao.portaRuim:
            self._log("A SERVIDOR_PORTA do arquivo .env não é uma porta (um número de 1 a 65535). Estou com a 9060 no lugar.", "aviso")
        if semIcone := marca.faltando(CORES):
            self._log(f"Faltam ícones em recursos/marca ({', '.join(semIcone)}). O agente funciona, com o desenho simples no lugar.", "aviso")
        if motivo:
            self._log(f"Sem ícone ao lado do relógio ({motivo}). Fechar o painel desliga o agente.", "erro")
            self.mostrar()

    # ---------- laço principal ----------
    def rodar(self):
        while not self.fim:
            self.passo(0.2)

    def passo(self, espera=0):
        if self.instancia and self.instancia.chamada():
            self.mostrar()
        try:
            ev = self.agente.eventos.get(timeout=espera) if espera else self.agente.eventos.get_nowait()
        except queue.Empty:
            return False
        try:
            self._tratar(ev)
        except Exception as erro:               # um erro numa ação não derruba o agente
            self._aviso(f"Não consegui: {type(erro).__name__}: {erro}", "erro")
        return True

    def _tratar(self, ev):
        tipo = ev[0]
        if tipo == "log":
            self._log(ev[2], ev[1])
        elif tipo == "status":
            self.status = (ev[1], ev[2])
            self.bandeja.estado(ev[1], f"{TEXTO_STATUS.get(ev[1], ev[1])} {ev[2]}".strip())
            self._mandar("GERAL")
        elif tipo == "chats":
            self.chats = sorted(ev[1], key=lambda c: c.get("id", 0))
            self._mandar("GERAL")
        elif tipo == "fala":
            self._mandar("GERAL")
        elif tipo == "hud":
            {"mostrar": self.mostrar, "ilha": self._abrirIlha, "sair": self.fechar, "fechou": self._janelaFechou,
             "conectar": self._conectar, "desconectar": self.agente.desconectar}[ev[1]]()
        elif tipo == "painel":
            acao = self.ACOES.get(ev[1])
            if acao:
                acao(self, ev[2])

    # ---------- a janela ----------
    def mostrar(self):
        if self.processo and self.processo.poll() is None:
            if sys.platform == "win32":
                ctypes.windll.user32.AllowSetForegroundWindow(-1)
            self.ilha.ponte.avisarPainel("FRENTE")
            return
        if self.ilha.faltaInstalar() or self.ilha.ponte.porta is None:
            motivo = "Falta o PySide6. Feche o agente e abra de novo pelo ABRIR_AGENTE.bat." if self.ilha.faltaInstalar() \
                else "O canal local do agente não abriu. Feche o agente e abra de novo."
            threading.Thread(target=lambda: ctypes.windll.user32.MessageBoxW(None, motivo, NOME, 0x10), daemon=True).start()
            return
        self.processo = subprocess.Popen(
            [sys.executable, str(JANELA), str(self.ilha.ponte.arquivo)], cwd=str(PASTA),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            env={**self.ilha.ponte.ambiente("painel"), "QT_FORCE_STDERR_LOGGING": "1"}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        threading.Thread(target=self._vigiar, args=(self.processo,), daemon=True).start()

    def _vigiar(self, processo):
        erro = processo.stderr.read().decode("utf-8", "replace").strip()
        if processo.wait() != 0 and erro:
            self.agente.log(f"O painel parou com erro: {erro.splitlines()[-1]}", "erro")

    def _janelaEntrou(self, cliente):
        """Na thread da ponte, quando a janela se liga."""
        for tipo in self.ESTADOS:
            cliente.enviar(tipo, self.ESTADOS[tipo](self))
        cliente.enviar("LOG", {"linhas": list(self.linhas)})
        if not self._guia()["cerebro"]:             # nada configurado? Só o Ollama pode dizer: aí a janela abre nos Primeiros passos
            self._verGuia()

    def _janelaFechou(self):
        if not self.bandeja.icone:
            self.fechar()
        elif not self._avisouBandeja:
            self._avisouBandeja = True
            self.bandeja.avisar("Continuo ligado aqui. Para desligar, clique com o botão direito neste ícone.")

    def _mandar(self, *tipos):
        for tipo in tipos:
            self.ilha.ponte.avisarPainel(tipo, self.ESTADOS[tipo](self))

    def _log(self, texto, nivel="info"):
        linha = {"hora": datetime.now().strftime("%H:%M:%S"), "nivel": nivel, "texto": str(texto)}
        self.linhas.append(linha)
        self.ilha.ponte.avisarPainel("LOG_LINHA", linha)

    def _aviso(self, texto, nivel="ok"):
        """Resultado de algo que a pessoa fez no painel: aparece na hora e fica no registro."""
        self._log(texto, nivel)
        self.ilha.ponte.avisarPainel("AVISO", {"texto": str(texto), "nivel": nivel})

    def _salvar(self):
        try:
            configuracao.salvar(self.config)
        except OSError as erro:
            self._aviso(f"Não consegui salvar a configuração: {erro}", "erro")

    def fechar(self):
        if self.fim:
            return
        self.fim = True
        self.bandeja.fechar()
        if self.instancia:
            self.instancia.fechar()
        self.controle.definirConfirmador(None)
        self.controle.definirPausa(None)
        self.relogio.parar()
        self.ilha.parar()                           # sem a ponte, a ilha, o painel e os apps se fecham
        self.monitor.parar()
        if contexto_agente.monitor is self.monitor:
            contexto_agente.monitor = None
        if contexto_agente.relogio is self.relogio:
            contexto_agente.relogio = None
            ultron.ligado, personalidades.ativa = lambda: False, lambda: personalidades.JARVIS
        self.agente.cerebro.repouso.fechar()        # libera a memória do modelo local
        self.agente.desconectar()

    # ---------- geral ----------
    def _geral(self):
        sv, c, e = self.config["servidor"], self.agente.cerebro, self.agente.estatisticas
        return {"estado": self.status[0], "detalhe": self.status[1], "textoEstado": TEXTO_STATUS.get(self.status[0], self.status[0]),
                "cerebro": c.descricao(), "repouso": c.repouso.estado, "programa": c.repouso.programa,
                "recebidas": e["recebidas"], "respondidas": e["respondidas"],
                "host": sv["host"], "porta": str(sv["porta"]), "nome": sv["nome"], "temChave": bool(sv["apiKey"]),
                "grupo": self.agente.respostasEmGrupo, "ilha": bool(self.config["ilha"]["ativa"]),
                "fala": (voz := self.ilha.voz.resumo())["fala"], "vozes": voz["vozes"],
                "chats": [{"id": str(x.get("id")), "nome": x.get("name") or "", "membros": ", ".join(x.get("members", []))}
                          for x in self.chats]}

    def _trocarVoz(self, voz):
        """A voz do agente, escolhida na central (aba Geral)."""
        self.ilha.voz.trocarVoz(voz)
        self._mandar("GERAL")

    def _conectar(self, dados=None):
        if self.agente.conectado():
            return
        sv = self.config["servidor"]
        if dados:
            porta, nome = str(dados.get("porta") or "").strip(), str(dados.get("nome") or "").strip()
            if not porta.isdigit() or not 0 < int(porta) < 65536:
                return self._aviso("Porta inválida.", "erro")
            if not nome:
                return self._aviso("Informe o nome do agente.", "erro")
            sv.update(host=str(dados.get("host") or "").strip(), porta=int(porta), nome=nome)
            if dados.get("chave") is not None:
                sv["apiKey"] = str(dados["chave"]).strip()
            self._salvar()
            self._mandar("GERAL")
        # conectar bloqueia até 5 s
        threading.Thread(target=self.agente.conectar, args=(sv["host"], sv["porta"], sv["nome"], sv["apiKey"] or None),
                         daemon=True).start()

    def _grupo(self, dados):
        self.agente.respostasEmGrupo = self.config["servidor"]["grupo"] = "todas" if dados.get("valor") == "todas" else "mencao"
        self._salvar()
        self._mandar("GERAL")

    def _verChats(self, dados):
        if self.agente.conectado():
            self.agente.conexao.enviar("GET_CHATS")

    # ---------- ilha ----------
    def _iniciarIlha(self):
        try:
            self.ilha.iniciar()
        except OSError as erro:
            self._log(f"A ilha e o painel não vão funcionar nesta sessão: {erro}", "erro")
            return
        self.controle.definirPausa(lambda: self._perguntando or self.ilha.ponte.temPedido())
        if self.config["ilha"]["ativa"]:
            self._mostrarIlha(True)

    def _mostrarIlha(self, mostrar):
        if self.config["ilha"]["ativa"] != mostrar:
            self.config["ilha"]["ativa"] = mostrar
            self._salvar()
        motivo = self.ilha.abrirJanela() if mostrar else self.ilha.fecharJanela()
        if motivo:
            self._aviso(f"Não abri a ilha: {motivo}", "erro")
        self._mandar("GERAL")

    def _abrirIlha(self, aba=None):
        self._mostrarIlha(True)
        self.ilha.abrirNaAba(aba)

    # ---------- modelos ----------
    def _modelos(self):
        llm, conversa = self.config["llm"], self.ilha.conversa
        problemas = {"nuvem": self.ilha.groq.problema() or "", "claude": conversa.problema("claude"), "local": self._erroLocal,
                     "gemini": self.ilha.gemini.problema() or ""}
        dados = lambda d: {"url": d["url"], "modelo": d["modelo"], "modeloVisao": d.get("modeloVisao", ""), "temChave": bool(d["chave"])}  # noqa: E731
        return {"papeis": modelos.resumo(self.config, self._daNuvem, problemas), "modo": llm["modo"], "local": dados(llm["local"]),
                "nuvem": dados(llm["nuvem"]), "instalados": self._instalados, "erroLocal": self._erroLocal,
                "erroNuvem": self._erroNuvem, "minutos": str(self.config["repouso"]["minutos"]), "eco": self.agente.cerebro.modoEco,
                "gemini": self.ilha.gemini.resumo(),
                "geminiSalvo": {k: v for k, v in self.config["gemini"].items() if k != "chave"}}

    def _verModelos(self, dados=None):
        """Pergunta aos serviços quais modelos existem. Não gasta cota nem acorda o modelo local."""
        def buscar():
            self._instalados, self._erroLocal, self._daNuvem, self._erroNuvem = [], "", self._daNuvem, ""
            try:
                self._instalados = modelos.locais(self.config["llm"]["local"]["url"])
            except (OSError, ValueError, KeyError):
                self._erroLocal = "o Ollama não está aberto"
            if not self.ilha.groq.problema():
                try:
                    self._daNuvem = modelos.nuvens(self.ilha.groq)
                except Exception as erro:
                    self._erroNuvem = f"O serviço da nuvem não respondeu ({type(erro).__name__})."
            self._mandar("MODELOS")
        threading.Thread(target=buscar, daemon=True).start()

    def _escolherModelo(self, dados):
        papel = next((p for p in modelos.PAPEIS if p["id"] == dados.get("papel")), None)
        escolha = str(dados.get("escolha") or "")
        if not papel or escolha.split(":")[0] not in papel["aceita"]:
            return
        self.config["modelos"][papel["id"]] = escolha
        self._salvar()
        self.ilha.aplicarModelos()
        self._mandar("MODELOS", "GERAL")
        opcao = next(o for o in modelos.opcoes(self.config, papel, self._daNuvem, {}) if o["id"] == escolha)
        self._aviso(f"{papel['nome']}: {opcao['nome']}.")

    def _aplicarLlm(self):
        modo = self.config["llm"]["modo"]
        d, c = self.config["llm"][modo], self.agente.cerebro
        descricao = c.configurar(modo, d["url"], d["chave"], d["modelo"], d.get("modeloVisao", ""))
        self.ilha.aplicarModelos()
        if c.modo == "local":
            threading.Thread(target=self._conferirModeloLocal, args=(d["url"], d["modelo"]), daemon=True).start()
        elif c.modoEco:
            self._log(f"Cérebro: {descricao}", "erro")
        return descricao

    def _conferirModeloLocal(self, url, modelo):
        """Não carrega o modelo, que fica em stand-by."""
        try:
            modelo_local.garantir(url, modelo)
            self.agente.log("Modelo local em stand-by. Ele acorda quando chamarem o agente.", "ok")
        except Exception as erro:
            self.agente.log(f"O modelo local não está pronto: {erro}", "erro")

    def _salvarLlm(self, dados):
        llm = self.config["llm"]
        if dados.get("modo") in ("nuvem", "local"):
            llm["modo"] = dados["modo"]
        for modo in ("nuvem", "local"):
            for campo, valor in (dados.get(modo) or {}).items():
                if campo in ("url", "modelo", "modeloVisao", "chave") and valor is not None:
                    llm[modo][campo] = str(valor).strip()
        self._salvar()
        descricao = self._aplicarLlm()
        self._mandar("MODELOS", "GERAL")
        self._verModelos()
        self._aviso(f"Salvo. Agora: {descricao}.", "erro" if self.agente.cerebro.modoEco else "ok")

    def _salvarGemini(self, dados):
        g = self.config["gemini"]
        for campo in ("router", "orquestrador", "complexo", "chave"):
            valor = dados.get(campo)
            if valor is not None:
                g[campo] = str(valor).strip()
        self._salvar()
        self.ilha.aplicarModelos()
        self._mandar("MODELOS", "GERAL")
        problema = self.ilha.gemini.problema()
        self._aviso(f"Gemini: {problema}." if problema else "Gemini salvo.", "erro" if problema else "ok")

    def _mudarRepouso(self, dados):
        minutos = {"1": 1, "5": 5, "10": 10, "30": 30, "60": 60}.get(str(dados.get("minutos")))
        if minutos:
            self.config["repouso"]["minutos"] = minutos
            self._salvar()
            self.agente.cerebro.repouso.esperar(60 * minutos)
            self._mandar("MODELOS")
            self._aviso(f"O modelo deste PC sai da memória depois de {minutos} min sem uso.")

    def _usarEco(self, dados):
        self.agente.cerebro.configurar("eco")
        self._mandar("MODELOS", "GERAL")
        self._aviso("Modo eco: o agente só repete o que ouvir, até você salvar as conexões de novo.")

    def _testarLlm(self, dados):
        self._aviso("Testando o modelo principal...", "info")

        def rodar():
            try:
                self._aviso(f"O modelo respondeu: {self.agente.cerebro.testar()[:200]}")
            except Exception as erro:
                self._aviso(f"O teste falhou: {str(erro)[:300]}", "erro")
        threading.Thread(target=rodar, daemon=True).start()

    # ---------- primeiros passos ----------
    def _guia(self):
        return guia.paraTela(self.ilha, self.monitor, self.config, self.agente, self._guiaVisto)

    def _verGuia(self, dados=None):
        """Confere tudo de novo, fora da fila: o Ollama, os sensores e o Claude podem demorar."""
        def novidade(visto):
            self._guiaVisto = visto
            self._mandar("GUIA")
        threading.Thread(target=guia.olhar, args=(self.ilha, self.monitor, self.config, novidade), daemon=True).start()

    def _abrirDoGuia(self, dados):
        """A janela diz o serviço e o número do link; o endereço é sempre o da lista de guia.py."""
        try:
            if not guia.abrir(dados.get("id"), dados.get("link")):
                self._aviso("Não consegui abrir o navegador.", "erro")
        except ValueError as erro:
            self._aviso(f"Não abri: {erro}.", "erro")

    def _configurarDoGuia(self, dados):
        """O que se preenche fora do painel. As abas do painel, a própria janela troca (Painel.qml)."""
        destino = (guia.POR_ID.get(str(dados.get("id"))) or {}).get("destino") or {}
        if "app" in destino:
            self._abrirApp(destino)
        elif "ilha" in destino:
            self._abrirIlha({"Conversa": "agente", "Voz": "voz"}[destino["ilha"]])
            self._aviso(f"Abri a ilha, no alto da tela, na aba {destino['ilha']}.", "info")

    # ---------- skills ----------
    def _skills(self):
        c = self.agente.cerebro
        return {"lista": [{
            "nome": s.nome, "descricao": s.descricao, "erro": s.erro or "", "ligada": s.nome not in c.desligadas,
            "sempre": s.quando is None,
            "ferramentas": [{"nome": f["function"]["name"], "descricao": f["function"].get("description", "")} for f in s.ferramentas]}
            for s in c.todasAsSkills]}

    # ---------- apps ----------
    def _apps(self):
        ligados = {id for id, sim in (("monitor", self.monitor.c["ativo"]), ("relogio", self.relogio.c["ativo"]),
                                      ("escritorio", self.ilha.escritorio.ligado())) if sim}
        return {"lista": [{"id": id, "nome": a["nome"], "icone": a["icone"], "descricao": a["descricao"], "chave": bool(a.get("chave")),
                           "abre": "abrir" in a, "ligado": id in ligados, "ponto": id == "escritorio" and self.ilha.escritorio.ativa()}
                          for id, a in APPS.items()], "dentro": self.config["ilha"].get("appsDentro", True) is not False}

    def _appsDentro(self, dados):
        """Os apps (menos o Escritório): por cima do painel da ilha ou cada um na sua janela. Vale para a próxima vez que abrirem."""
        self.config["ilha"]["appsDentro"] = dados.get("ligar") is True
        self._salvar()
        self._mandar("APPS")

    def _ilhaComApp(self, dados):
        """Um app cobriu o painel da ilha, ou saiu de cima dele: o calendário, o monitor e o Escritório se arrumam."""
        largura = dados.get("largura")
        largura = int(largura) if isinstance(largura, (int, float)) and 0 <= largura < 10000 else 0
        self.relogio.app(largura)
        self.monitor.reposicionar()
        self.ilha.ponte.avisarApps("ILHA_APP", {"largura": largura})

    def _ligarEscritorio(self, dados):
        self.config["escritorio"]["ativo"] = ligar = bool(dados.get("ligar"))
        self._salvar()
        self._mandar("APPS")
        self.ilha.mandarLayout()
        self._aviso("Escritório ligado." if ligar else "Escritório desligado. Uma equipe que já começou vai até o fim.")

    def _ilhaAberta(self, dados):
        """O painel da ilha abriu ou fechou, e o calendário do relógio abre e fecha junto."""
        self.relogio.ilha(bool(dados.get("aberta")))
        self.monitor.reposicionar()
        self.ilha.mandarLayout()

    def _abrirApp(self, dados):
        app = APPS.get(str(dados.get("app")))
        if not app or "abrir" not in app:
            return
        try:
            if aviso := app["abrir"](self.ilha):           # só o Navegador e o Escritório devolvem um
                self._aviso(aviso)
        except OSError as erro:
            self._aviso(f"{app['nome']}: não consegui abrir ({erro}).", "erro")

    # ---------- monitor do PC ----------
    def _monitor(self, leitura=None):
        return self.monitor.estado(leitura)

    def _verMonitor(self, dados=None):
        """A página do Monitor está aberta: valores de agora, lidos fora da fila (o LibreHardwareMonitor pode demorar)."""
        def ler():
            try:
                self.ilha.ponte.avisarPainel("MONITOR", self.monitor.estado(self.monitor.ler()))
            except Exception as erro:
                self._log(f"Monitor do PC: não li os sensores ({type(erro).__name__}: {erro})", "erro")
        threading.Thread(target=ler, daemon=True).start()

    def _ligarMonitor(self, dados):
        ligar = bool(dados.get("ligar"))
        motivo = self.monitor.ligar(ligar)
        if motivo:
            self._aviso(f"Não abri o monitor: {motivo}.", "erro")
        else:
            self._aviso("Monitor do PC ligado." if ligar else "Monitor do PC desligado.")

    def _mudarMonitor(self, dados):
        id, ligar = str(dados.get("item") or ""), bool(dados.get("ligar"))
        if "item" in dados:
            self.monitor.mudarItens([id] if ligar else [], [] if ligar else [id])
        self.monitor.mudarOpcoes({k: v for k, v in dados.items() if k != "item"})
        self._verMonitor()

    # ---------- relógio ----------
    def _relogioMudou(self):
        self.monitor.reposicionar()
        self._mandar("APPS", "RELOGIO")
        self.ilha.mandarLayout()
        quem = (personalidades.quem()["id"], [self.relogio.personalidadeDe(e) for e in ESTILOS])
        if quem != self._quemEra:                   # só quando a personalidade mudou: a memória é grande para ir a cada ajuste
            self._quemEra = quem
            self._mandar("MEMORIA")
            self.ilha.voz.aoMudar()                 # a palavra que acorda, mostrada na ilha, pode ser outra

    def _ligarRelogio(self, dados):
        ligar = bool(dados.get("ligar"))
        motivo = self.relogio.ligar(ligar)
        if motivo:
            self._aviso(f"Não abri o relógio: {motivo}.", "erro")
        else:
            self._aviso("Relógio ligado." if ligar else "Relógio desligado.")

    def _testarLhm(self, dados):
        """Salvar e testar o endereço do LibreHardwareMonitor: fora da fila, a busca pode levar alguns segundos."""
        def testar():
            try:
                ok, frase = self.monitor.mudarLhm(dados.get("lhm"))
            except Exception as erro:
                ok, frase = False, f"Não testei: {type(erro).__name__}: {erro}"
            self._aviso(frase, "ok" if ok else "erro")
            self._verMonitor()
        threading.Thread(target=testar, daemon=True).start()

    # ---------- memória ----------
    def _memoria(self):
        """As duas memórias num grafo só. Os ids delas se repetem: na janela, os do DEV RAG são "dev:<id>"."""
        pessoa, dev = self.ilha.memoria.grafo(), self.ilha.dev.grafo()
        return {"itens": [{**i, "rag": "memoria"} for i in pessoa["itens"]] + [{**i, "id": f"dev:{i['id']}", "rag": "dev"} for i in dev["itens"]],
                "ligacoes": pessoa["ligacoes"] + [[f"dev:{a}", f"dev:{b}", n] for a, b, n in dev["ligacoes"]],
                "modelo": pessoa["modelo"] or dev["modelo"], "erro": pessoa["erro"], "erroDev": dev["erro"],
                "aprender": bool(self.config.setdefault("memoria", {}).get("aprender", True)),
                "base": self.ilha.base.blocos(), "personalidades": self._personalidades(),
                "limites": {"nome": personalidades.NOME, "texto": personalidades.TEXTO, "chamada": personalidades.CHAMADA, "quantas": personalidades.QUANTAS}}

    def _mudarBase(self, dados):
        try:
            if dados.get("padrao"):
                self.ilha.base.restaurar(dados["bloco"])
            else:
                self.ilha.base.escrever(dados["bloco"], dados.get("texto") or "")
        except (KeyError, ValueError, OSError) as erro:
            self._aviso(f"Não salvei: {erro}.", "erro")
            return
        self._aviso("Memória base salva. Vale a partir da próxima mensagem.")

    # ---------- personalidades ----------
    def _personalidades(self):
        """Todas, com os relógios de cada uma e qual está valendo agora."""
        agora, de = personalidades.quem()["id"], {e: self.relogio.personalidadeDe(e) for e in ESTILOS}
        return [{**p, "vale": p["id"] == agora, "relogios": [nome for e, nome in ESTILOS.items() if de[e] == p["id"]]}
                for p in self.ilha.personalidades.lista()]

    def _personalidadesMudaram(self):
        self._mandar("MEMORIA", "RELOGIO")
        self.ilha.voz.aoMudar()                     # a palavra que acorda pode ser outra

    def _mexerNaPersonalidade(self, fazer, feito):
        try:
            fazer()
        except (ValueError, OSError) as erro:
            return self._aviso(f"Não salvei: {erro}.", "erro")
        self._aviso(feito)

    def _adicionarPersonalidade(self, dados):
        nome = " ".join(str(dados.get("nome") or "").split())
        self._mexerNaPersonalidade(lambda: self.ilha.personalidades.adicionar(nome, dados.get("texto"), dados.get("chamada")),
                                   f"Personalidade {nome} criada. Escolha o relógio dela em Apps > Relógio > Configurar.")

    def _editarPersonalidade(self, dados):
        self._mexerNaPersonalidade(lambda: self.ilha.personalidades.editar(str(dados.get("id") or ""), dados.get("nome"), dados.get("texto"), dados.get("chamada")),
                                   "Personalidade salva. Vale a partir da próxima mensagem.")

    def _personalidadePadrao(self, dados):
        self._mexerNaPersonalidade(self.ilha.personalidades.restaurar, "A Ultron voltou ao padrão.")

    def _apagarPersonalidade(self, dados):
        """Sem "certo", só pergunta: apagar não tem volta."""
        id = str(dados.get("id") or "")
        p = next((p for p in self._personalidades() if p["id"] == id), None)
        if p and not p["fixa"] and not dados.get("certo"):
            *outros, ultimo = p["relogios"] or [""]
            volta = f" Os relógios {', '.join(outros)} e {ultimo} voltam para a personalidade padrão deles." if outros \
                else f" O relógio {ultimo} volta para a personalidade padrão dele." if ultimo else ""
            return self.ilha.ponte.avisarPainel("PERGUNTA", {
                "titulo": "Apagar personalidade", "sim": "Apagar", "acao": "PERSONALIDADE_APAGAR", "dados": {"id": id, "certo": True},
                "texto": f"Vou apagar a personalidade {p['nome']}, com o texto dela.{volta} Não dá para desfazer."})
        try:
            self.ilha.personalidades.apagar(id)
        except (ValueError, OSError) as erro:
            return self._aviso(f"Não apaguei: {erro}.", "erro")
        self.relogio.largar(id)
        self._aviso(f"Personalidade {p['nome']} apagada.")

    def _esquecerUltron(self, dados):
        """Sem "certo", só pergunta: apagar não tem volta."""
        quantas = sum(i["ultron"] for m in (self.ilha.memoria, self.ilha.dev) for i in m.marcas())
        if not dados.get("certo"):
            return self.ilha.ponte.avisarPainel("PERGUNTA", {
                "titulo": "Esquecer Ultron", "sim": "Esquecer", "acao": "MEMORIA_ESQUECER_ULTRON", "dados": {"certo": True},
                "texto": (f"Vou apagar {quantas} " + ("lembrança que nasceu" if quantas == 1 else "lembranças que nasceram") + " no modo Ultron e o que foi dito nele "
                          "nas conversas que ainda não viraram lembrança. O agente esquece boa parte do que vocês fizeram nesse modo, e não dá para desfazer.")})

        def esquecer():
            self.ilha.curta.esquecerUltron()
            saiu = self.ilha.memoria.esquecerUltron() + self.ilha.dev.esquecerUltron()
            if any(i["tipo"] in ("comportamento", "preferencia") for i in saiu):      # o retrato foi escrito também com elas
                self.ilha.base.escrever("retrato", "")
                threading.Thread(target=self._refazerRetrato, daemon=True).start()
            return saiu
        self._emSegundoPlano(esquecer, lambda saiu: f"Esqueci o Ultron: {len(saiu)} " + ("lembrança apagada." if len(saiu) == 1 else "lembranças apagadas."))

    def _refazerRetrato(self):
        try:
            self.ilha.aprendiz.retratar()
        except Exception as erro:            # o modelo local pode estar fechado: o retrato volta na próxima conversa
            self._log(f"O retrato não foi refeito agora ({type(erro).__name__}: {erro}).", "aviso")

    def _emSegundoPlano(self, fazer, feito):
        """O modelo de memória pode levar um tempo para carregar: a janela não espera por ele."""
        def rodar():
            try:
                self._aviso(feito(fazer()))
            except (OSError, KeyError, ValueError) as erro:
                self._aviso(f"Não consegui: {erro}", "erro")
                self._mandar("MEMORIA")
        threading.Thread(target=rodar, daemon=True).start()

    def _qual(self, id):
        """O id que a janela mandou -> (a memória dele, o id nela)."""
        if isinstance(id, str) and id.startswith("dev:"):
            return self.ilha.dev, int(id.removeprefix("dev:"))
        return self.ilha.memoria, id

    def _lembrar(self, dados):
        texto, tipo = str(dados.get("texto") or "").strip(), dados.get("tipo")
        m = self.ilha.dev if dados.get("rag") == "dev" else self.ilha.memoria
        if texto:
            self._emSegundoPlano(lambda: m.adicionar(texto, tipo, marcada=dados.get("particular")),
                                 lambda r: "Guardei." if r[1] == "nova" else "Substituí uma lembrança parecida.")

    def _editarLembranca(self, dados):
        def editar():
            m, id = self._qual(dados["id"])
            return m.editar(id, dados.get("texto"), dados.get("tipo"), dados.get("particular"))
        self._emSegundoPlano(editar, lambda r: "Lembrança salva.")

    def _apagarLembranca(self, dados):
        def apagar():
            m, id = self._qual(dados["id"])
            return m.apagar(id)
        self._emSegundoPlano(apagar, lambda r: f"Esqueci: {r['texto']}")

    def _buscarLembranca(self, dados):
        texto = str(dados.get("texto") or "").strip()

        def rodar():
            achadas, erros = [], []
            for m, prefixo in ((self.ilha.memoria, ""), (self.ilha.dev, "dev:")) if texto else ():      # uma com erro não cala a outra
                try:
                    achadas += [[f"{prefixo}{i['id']}" if prefixo else i["id"], n] for i, n in m.buscar(texto, k=12, minimo=0.25, nuvem=False)]
                except OSError as erro:
                    erros.append(str(erro))
            if erros:
                self._aviso(f"Não consegui procurar: {erros[0]}", "erro")
            self.ilha.ponte.avisarPainel("MEMORIA_ACHADOS", {"texto": texto, "ids": sorted(achadas, key=lambda a: -a[1])})
        threading.Thread(target=rodar, daemon=True).start()

    def _aprenderSozinho(self, dados):
        self.config.setdefault("memoria", {})["aprender"] = bool(dados.get("ligar"))
        self._salvar()
        self._mandar("MEMORIA")

    def _recarregarSkills(self, avisar=True):
        c = self.agente.cerebro
        c.recarregarSkills()
        for s in c.todasAsSkills:
            if s.erro:
                self._log(f"Skill {s.nome} com erro: {s.erro}", "erro")
        self._mandar("SKILLS")
        if avisar:
            self._aviso(f"Skills recarregadas: {len(c.todasAsSkills)}.")

    def _ligarSkill(self, dados):
        c, nome, ligar = self.agente.cerebro, str(dados.get("nome") or ""), bool(dados.get("ligar"))
        if nome not in {s.nome for s in c.todasAsSkills}:
            return
        (c.desligadas.discard if ligar else c.desligadas.add)(nome)
        self.config["skillsDesligadas"] = sorted(c.desligadas)
        self._salvar()
        self._recarregarSkills(avisar=False)
        self._aviso(f"Skill {nome} {'ligada' if ligar else 'desligada'}.")

    def _importarSkill(self, dados):
        origem = Path(str(dados.get("caminho") or ""))
        pasta, sabe = Path(self.agente.cerebro.pastaSkills), dados.get("sabe") or []
        perguntar = lambda o, texto, sim: self.ilha.ponte.avisarPainel("PERGUNTA", {  # noqa: E731
            "titulo": "Importar skill", "texto": texto, "sim": sim, "acao": "SKILL_IMPORTAR",
            "dados": {"caminho": str(origem), "sabe": [*sabe, o]}})
        if "codigo" not in sabe and (origem.suffix.lower() in (".py", ".zip") or (origem.is_dir() and any(origem.rglob("*.py")))):
            return perguntar("codigo", "Esta skill pode ter código Python, que vai rodar com as permissões do agente. "
                             "Só importe skills de quem você confia.", "Importar")
        nome = modSkills.nomeDaImportada(origem)
        if "troca" not in sabe and (pasta / nome).exists():
            return perguntar("troca", f"Já existe a skill {nome}. Os arquivos dela serão substituídos.", "Substituir")
        try:
            nome = modSkills.importarSkill(origem, pasta)
        except Exception as erro:
            return self._aviso(f"Não importei a skill: {erro}", "erro")
        self._recarregarSkills(avisar=False)
        skill = next(s for s in self.agente.cerebro.todasAsSkills if s.nome == nome)
        self._aviso(f"A skill {nome} entrou com erro: {skill.erro}" if skill.erro else f"Skill {nome} importada.",
                    "erro" if skill.erro else "ok")

    def _abrirPastaSkills(self, dados):
        os.startfile(str(self.agente.cerebro.pastaSkills))

    # ---------- controle do PC ----------
    def _prepararControle(self):
        pasta = str(self.agente.cerebro.pastaSkills)
        if pasta not in sys.path:
            sys.path.insert(0, pasta)
        self.controle = importlib.import_module("_comum.controle")
        self.controle.definirConfirmador(self._confirmarNoPc)

    def _permissoes(self):
        return self.controle.config()

    def _mudarPermissoes(self, dados):
        novo = {k: v for k, v in dados.items() if k in ("usuariosPermitidos", "pastasPermitidas") and isinstance(v, list)}
        novo.update({k: bool(v) for k, v in dados.items() if k in ("ativo", "confirmarPerigosas", "visaoAtiva")})
        if "pastasPermitidas" in novo:
            novo["pastasPermitidas"] = list(dict.fromkeys(os.path.normpath(p) for p in novo["pastasPermitidas"]))
        c = self.controle.salvarConfig(novo)
        self._mandar("PERMISSOES")
        self._log(f"Controle do PC {'ligado' if c['ativo'] else 'desligado'}; confirmar ações perigosas: "
                  f"{'sim' if c['confirmarPerigosas'] else 'NÃO'}; visão {'ligada' if c['visaoAtiva'] else 'desligada'}, "
                  f"{len(c['pastasPermitidas'])} pasta(s) liberada(s); pelo servidor: "
                  f"{', '.join(c['usuariosPermitidos']) or 'ninguém'}.", "ok" if c["confirmarPerigosas"] else "erro")

    def _confirmarNoPc(self, texto, espera=60):
        """Chamado pela thread do agente: pergunta na ilha ou, se ela não estiver aberta, numa caixa do Windows."""
        permitiu, onde = self.ilha.confirmar(texto, espera), "na ilha"
        if permitiu is None:
            self._perguntando, onde = True, "no PC"
            self.relogio.perguntando(True)
            try:
                permitiu = perguntarNaTela(texto, espera)
            finally:
                self._perguntando = False
                self.relogio.perguntando(False)
        self.agente.log(f"Ação {'permitida' if permitiu else 'recusada'} {onde}.", "ok" if permitiu else "erro")
        return permitiu

    ESTADOS = {"GERAL": _geral, "MODELOS": _modelos, "SKILLS": _skills, "PERMISSOES": _permissoes, "MEMORIA": _memoria, "APPS": _apps,
               "MONITOR": _monitor, "RELOGIO": lambda self: self.relogio.estado(), "GUIA": _guia}
    ACOES = {
        "CONECTAR": _conectar, "DESCONECTAR": lambda self, d: self.agente.desconectar(), "GRUPO": _grupo, "CHATS": _verChats,
        "ILHA": lambda self, d: self._mostrarIlha(bool(d.get("ligar"))),
        "VOZ_FALA": lambda self, d: self._trocarVoz(str(d.get("voz") or "")),
        "MODELOS_VER": _verModelos, "MODELO": _escolherModelo, "LLM_SALVAR": _salvarLlm, "LLM_TESTAR": _testarLlm, "LLM_ECO": _usarEco,
        "GEMINI_SALVAR": _salvarGemini,
        "REPOUSO": _mudarRepouso,
        "SKILL_LIGAR": _ligarSkill, "SKILLS_RECARREGAR": lambda self, d: self._recarregarSkills(),
        "SKILLS_PASTA": _abrirPastaSkills, "SKILL_IMPORTAR": _importarSkill,
        "MEMORIA_ADICIONAR": _lembrar, "MEMORIA_EDITAR": _editarLembranca, "MEMORIA_APAGAR": _apagarLembranca,
        "MEMORIA_BUSCAR": _buscarLembranca, "MEMORIA_APRENDER": _aprenderSozinho, "MEMORIA_BASE": _mudarBase,
        "MEMORIA_ESQUECER_ULTRON": _esquecerUltron,
        "PERSONALIDADE_ADICIONAR": _adicionarPersonalidade, "PERSONALIDADE_EDITAR": _editarPersonalidade,
        "PERSONALIDADE_APAGAR": _apagarPersonalidade, "PERSONALIDADE_PADRAO": _personalidadePadrao,
        # da página do Relógio para a Memória base: a própria janela troca de aba (PaginaMemoria.qml)
        "PERSONALIDADES_VER": lambda self, d: self.ilha.ponte.avisarPainel("PERSONALIDADES_VER", {}),
        "APP_ABRIR": _abrirApp, "ILHA_ABERTA": _ilhaAberta, "ILHA_APP": _ilhaComApp, "APPS_DENTRO": _appsDentro,
        "MONITOR_LIGAR": _ligarMonitor, "MONITOR_MUDAR": _mudarMonitor, "MONITOR_VER": _verMonitor, "MONITOR_LHM": _testarLhm,
        "RELOGIO_LIGAR": _ligarRelogio, "RELOGIO_MUDAR": lambda self, d: self.relogio.mudar(d),
        "RELOGIO_CALENDARIO": lambda self, d: self.relogio.mostrar(date.today()),
        "ESCRITORIO_LIGAR": _ligarEscritorio,
        "GUIA_VER": _verGuia, "GUIA_ABRIR": _abrirDoGuia, "GUIA_CONFIGURAR": _configurarDoGuia,
        "PERMISSOES": _mudarPermissoes, "LOG_LIMPAR": lambda self, d: self.linhas.clear(),
    }

