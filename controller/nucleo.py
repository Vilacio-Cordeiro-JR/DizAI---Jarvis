# NÚCLEO DO AGENTE — liga a conexão ao cérebro
# Fluxo: Usuário -> Servidor -> Agente -> Servidor -> Usuário
#   1. o servidor entrega MESSAGE_RECEIVED de um chat onde o agente é membro;
#   2. o agente pensa (cerebro.conversar) numa thread de trabalho;
#   3. o agente responde com SEND_MESSAGE no mesmo chat (replyTo = id da mensagem);
#   4. o servidor repassa a resposta como MESSAGE_RECEIVED para o usuário.
# A conversa de quem está neste PC (ilha) tem fila e thread próprias, para nunca esperar pelo servidor
# nem pelas tarefas (ver tarefas.py e router.py).

import queue
import re
import threading
import time
import uuid

import contexto_agente
from controller import cartoes, instantaneo
from controller.conexao import ConexaoServidor
from model.ia.cerebro import CHAT_LOCAL, CONSULTAS, Cerebro, explicarErro
from model.ia import frase as modFrase
from model.lembrancas import ultron
from model.segredos import TROCA
from model.lembrancas.memoria import PEDIU_PARA_LEMBRAR
from model.tarefas import Cancelada
from model.texto import semAcento

# Comandos que rodam sem modelo nenhum, com o agente dormindo (voz/controlador.py). O ESTRITO é o dito sem o nome:
# só a frase exata, sem "de novo" nem "mais", que dependem do que veio antes.
SEM_MODELO, SEM_MODELO_ESTRITO = "sem modelo", "sem modelo, frase exata"
CALADO = ("Pronto.", "Feito.", "Volume em ")      # o que um comando sem modelo não precisa dizer em voz alta: a pessoa vê ou ouve
NAO_DEU = ("Não ", "Erro", "Há mais de", "A skill")         # um comando instantâneo que não fez nada
# Ditas sozinhas: calam o agente, se ele está falando, ou param o que ele está fazendo
PARAR = {"para", "pare", "chega", "espera", "silencio", "para ai", "pode parar"}
# A resposta a "Quer que eu siga?", e o "continua" depois de cortar a fala. Só valem para a frase inteira.
_SEGUIR = r"(?:segue|siga|seguir|continua|continue|continuar|prossiga|prosseguir|retoma|retome)"
CONTINUAR = re.compile(rf"(?:pode |vai )?{_SEGUIR}(?: (?:falando|lendo|de onde parou|por favor|isso))*")
SIM = re.compile(rf"(?:(?:sim|claro|isso|quero|pode|pode ser|vai|beleza|ok|com certeza|por favor|de onde parou|{_SEGUIR})(?: |$))+")
NAO = re.compile(r"(?:nao|para|pare|chega|deixa|esquece|cancela|pode (?:cancelar|parar))(?: (?:deixa|esquece|cancela|precisa|quero|pra la|para la|quieto|isso|mais|obrigad[oa]|valeu|segue|siga|continua))*")
# outro assunto depois, e a pessoa volta ao que tinha parado
RETOMAR = re.compile(rf"\b{_SEGUIR}\b.*\b(?:estava fazendo|meu pedido|o pedido|aquele pedido)\b")
# "Repete", sozinho: diz de novo a última resposta, sem o modelo
REPETE = re.compile(r"(?:pode |da pra |consegue )?(?:repete|repita|repetir|fala de novo|diz de novo|fala outra vez|nao ouvi(?: direito)?"
                    r"|o que (?:voce )?(?:disse|falou))(?: (?:isso|ai|de novo|pra mim|a ultima|o que (?:voce )?(?:disse|falou)))*")
FIM = re.compile(r"\W*(?:fim|sil[eê]ncio)\W*", re.I)       # o modelo não tinha mais nada a dizer depois de "continua"
VOLTAR = re.compile(r"\b(?:continu|prossig|retom|segu[ei]|volt|parou|parei|paramos|parado|faltou|falando)")


class Agente:
    INTERVALO_PING = 30  # segundos
    RODADAS_LOCAIS = 8   # vezes que a conversa local pode usar ferramentas antes de responder

    def __init__(self, cerebro=None):
        self.cerebro = cerebro or Cerebro()
        self.conexao = None
        self.eventos = queue.Queue()      # para o painel: ("log", nivel, texto) / ("status", estado, detalhe) / ("chats", lista) / ("fala", ...)
        self.ouvintes = []                # funções(evento) que também recebem os eventos (ex.: a ilha)
        self.trabalho = queue.Queue()     # mensagens do servidor a responder
        self.trabalhoLocal = queue.Queue()  # conversa da ilha: (autor, texto, modelo, turno) ou (None, recado do próprio agente, None, None)
        self.contextoLocal = None         # função() -> instruções do momento para a conversa local
        self.memoria = self.aprendiz = None   # memoria.py: lembranças que vão junto da mensagem, e quem as tira da conversa
        self.modeloDaConversa = "local"   # quem responde a conversa local: "local", "groq" ou "claude" (conversa.py)
        self.modeloPrincipal = "local"    # o escolhido no painel para a conversa (modelos.py)
        self.momento = lambda: ""         # função() -> o que vai junto da mensagem por causa dos avisos (assistente.py)
        self.tela = lambda nuvem: ""      # função(nuvem) -> o app da frente, para o modelo (voz/olhos.py). Só o nome, se for para a nuvem
        self.ultimoSemModelo = False      # a última fala da pessoa foi um comando sem modelo? (o assistente não lembra avisos depois dele)
        self._turno = None                # o pedido local em andamento (novoTurno)
        self.falaAoVivo = lambda: None    # função() -> quem fala as frases enquanto o modelo escreve (voz/aovivo.py), ou None
        self._turnoDaFala = None          # o último pedido que falou ao vivo
        self.fluxo = None                 # a fala ao vivo da resposta que está saindo no evento "fala": ela já disse uma parte
        self._chatDaFala = CHAT_LOCAL     # o histórico da última resposta local, para saber de onde é a fala cortada
        self.desvio = None                # função(texto, porVoz) -> True se a mensagem não é para o cérebro
        self.ocupadoFora = lambda: False  # o Claude está respondendo?
        self.agentesVistos = []           # outros agentes que já falaram com este pelo servidor
        self.aceitarTarefas = True        # responder a tarefas mandadas por outros agentes
        self._esperas = {}                # id -> fila de quem espera uma resposta do servidor
        self._pensandoEm = set()
        self._travaPensando = threading.Lock()
        self._travaFala = threading.RLock()     # entre a pessoa trocar o pedido e a resposta sair: ou uma coisa ou a outra
        self.chats = {}
        self.nome = None
        self.respostasEmGrupo = "mencao"  # "mencao" ou "todas"
        self.estatisticas = {"recebidas": 0, "respondidas": 0}
        threading.Thread(target=self._trabalhador, daemon=True).start()
        threading.Thread(target=self._trabalhadorLocal, daemon=True).start()
        threading.Thread(target=self._pingar, daemon=True).start()

    falaPrivada = False      # a fala local que está saindo traz mensagens do WhatsApp ou uma senha? Então uma voz da internet não a diz
    frase = None             # frase.Frase: o modelo em uso conta, numa frase, o que ficou pronto (controlador_ilha.py). None = só as frases prontas
    cartao = None            # o cartão que vai com a fala local que está saindo (cartoes.py)
    falaCalada = False       # a fala local que está saindo só aparece, e não é dita nem com "Responder em áudio"
    falaPorVoz = False       # a fala local que está saindo responde a um pedido feito por voz? (voz/controlador.py)

    nomeSalvo = None         # () -> o nome na configuração (controlador_ilha.py), para quem ainda não entrou no servidor

    def comoSeChama(self):
        return self.nome or self.nomeSalvo and self.nomeSalvo() or "agente"

    # ---- avisos para o painel ----
    def _emitir(self, evento):
        self.eventos.put(evento)
        for ouvinte in list(self.ouvintes):
            try:
                ouvinte(evento)
            except Exception as erro:   # um ouvinte com problema não para o agente
                self.eventos.put(("log", "erro", f"Ouvinte falhou: {erro}"))

    def log(self, texto, nivel="info"):
        self._emitir(("log", nivel, texto))

    def status(self, estado, detalhe=""):
        self._emitir(("status", estado, detalhe))

    # ---- conexão ----
    def conectar(self, host, porta, nome, apiKey=None):
        if self.conexao and self.conexao.conectado:
            return
        self.nome = nome
        self.status("conectando", f"{host}:{porta}")
        self.log(f"Conectando a {host}:{porta} como '{nome}'...")
        try:
            self.conexao = ConexaoServidor(self._aoReceber, self._aoCair)
            self.conexao.conectar(host, porta, nome, apiKey)
        except OSError as erro:
            self.conexao = None
            self.status("desconectado", "")
            self.log(f"Falha ao conectar: {erro}", "erro")

    def desconectar(self):
        if self.conexao and self.conexao.conectado:
            self.conexao.desconectar()
            self.log("Desconectado.")
        self.conexao = None
        self.chats.clear()
        self._emitir(("chats", []))
        self.status("desconectado", "")

    def conectado(self):
        return bool(self.conexao and self.conexao.conectado)

    def _aoCair(self, motivo):
        self.log(f"Conexão perdida: {motivo}", "erro")
        self.chats.clear()
        self._emitir(("chats", []))
        self.status("desconectado", "")

    def _pingar(self):
        while True:
            time.sleep(self.INTERVALO_PING)
            if self.conectado():
                try:
                    self.conexao.enviar("PING")
                except OSError:
                    pass

    # ---- envelopes recebidos ----
    def _aoReceber(self, env):
        try:
            self._tratarEnvelope(env)
        except Exception as erro:          # um envelope torto não derruba a conexão
            self.log(f"Não entendi uma mensagem do servidor: {type(erro).__name__}: {erro}", "erro")

    def _tratarEnvelope(self, env):
        acao = env.get("action")
        dados = env.get("data") or {}
        fila = self._esperas.get(env.get("correlationId"))
        if fila and acao in ("ACK_CREATE_CHAT", "ERROR"):
            fila.put((acao, dados))
            if acao == "ACK_CREATE_CHAT" and "id" in dados:
                self.chats[dados["id"]] = dados
                self._emitir(("chats", list(self.chats.values())))
            return

        if acao == "ACK_CONNECT":
            usuario = dados.get("user", {})
            self._atualizarChats(dados.get("chats", []))
            self.status("conectado", usuario.get("name", self.nome))
            self.log(f"Conectado como '{usuario.get('name', self.nome)}'. {len(self.chats)} chat(s). Cérebro: {self.cerebro.descricao()}.", "ok")
        elif acao == "ACK_GET_CHATS":
            self._atualizarChats(dados if isinstance(dados, list) else dados.get("chats", []))
        elif acao == "CHAT_UPDATED":
            chat = dados
            if self.nome and self.nome.lower() in [m.lower() for m in chat.get("members", [])]:
                self.chats[chat["id"]] = chat
                self.log(f"Chat {chat['id']} atualizado ({chat.get('name') or 'sem nome'}).")
            else:
                self.chats.pop(chat.get("id"), None)
                self.cerebro.esquecer(chat.get("id"))
                self.log(f"Saí do chat {chat.get('id')}.")
            self._emitir(("chats", list(self.chats.values())))
        elif acao == "MESSAGE_RECEIVED":
            self._mensagemRecebida(env, dados)
        elif acao == "AUTOMATION_COMMAND":
            self.log(f"Comando de automação de {env.get('from')}: {dados.get('command')} {dados.get('args') or ''}")
        elif acao == "ERROR":
            self.log(f"Erro do servidor [{dados.get('code')}]: {dados.get('message')}", "erro")
            if dados.get("code") in ("UNAUTHORIZED", "FORBIDDEN") and not self.chats:
                self.desconectar()
        elif acao in ("PONG", "ACK_SEND_MESSAGE", "ACK_DISCONNECT"):
            pass
        else:
            self.log(f"Recebido {acao}.", "debug")

    def _atualizarChats(self, lista):
        self.chats = {c["id"]: c for c in lista if "id" in c}
        self._emitir(("chats", list(self.chats.values())))

    def _mensagemRecebida(self, env, dados):
        msg = dados.get("message", dados)  # SEND_FILE manda {message, file}
        autor = msg.get("from") or env.get("from")
        chatId = msg.get("chatId") or env.get("chatId")
        texto = msg.get("content", "")
        meta = env.get("meta") or {}

        if not autor or (self.nome and autor.lower() == self.nome.lower()):
            return
        if "agente" in meta and autor not in self.agentesVistos:
            self.agentesVistos.append(autor)
        fila = self._esperas.get(meta.get("resposta"))
        if "agente" in meta and fila:      # o que pedi a outro agente
            fila.put(("RESPOSTA", {"de": autor, "texto": texto}))
            return
        if "agente" in meta and meta.get("tarefa") and self.aceitarTarefas:
            # pedido de outro agente: responde uma vez. A resposta leva "resposta", nunca "tarefa": não há laço
            self.log(f"[chat {chatId}] tarefa de {autor}: {texto}", "entrada")
            self.trabalho.put((chatId, msg.get("id"), autor, texto, env.get("correlationId") or env.get("id"), meta["tarefa"]))
            return
        if "agente" in meta:  # mensagem de outro agente: não responde, para não entrar em laço
            self.log(f"[chat {chatId}] {autor} (agente): {texto}", "debug")
            return
        if msg.get("contentType", "text") not in ("text", ""):
            self.log(f"[chat {chatId}] {autor} enviou {msg.get('contentType')}: {texto}")
            return

        self.estatisticas["recebidas"] += 1
        self.log(f"[chat {chatId}] {autor}: {texto}", "entrada")
        self._emitir(("fala", "usuario", autor, chatId, texto))

        chat = self.chats.get(chatId, {})
        emGrupo = len(chat.get("members", [])) > 2
        if emGrupo and self.respostasEmGrupo == "mencao":
            if not re.search(r"@" + re.escape(self.nome) + r"\b", texto, re.IGNORECASE):
                return
        self.trabalho.put((chatId, msg.get("id"), autor, texto, env.get("correlationId") or env.get("id"), None))

    # ---- conversa local (ilha) ----
    @staticmethod
    def novoTurno(situacao=None):
        """Um pedido local. parar: pare no próximo passo.  porVoz: o "para" veio por voz.  trocado: parou porque a pessoa interrompeu a
        fala ("calada"), completou ("continuacao") ou corrigiu ("correcao") o pedido, e dito é o que ela já tinha ouvido.
        feito e chamadas: o que as ferramentas fizeram.  jaChamadas: o mesmo, na parte anterior do pedido.  situacao: ver conversarLocal.
        afronta: a que veio nesta fala, no modo Ultron (ultron.afronta)."""
        return {"parar": threading.Event(), "porVoz": False, "trocado": "", "dito": "", "feito": [], "chamadas": [], "jaChamadas": [],
                "acabou": False, "fluxo": None, "situacao": situacao or {}, "afronta": None}

    def trocar(self, turno, tipo):
        """A pessoa mudou este pedido (voz/turnos.py): o que ainda não foi respondido não sai mais. Nada do que já foi feito se desfaz."""
        with self._travaFala:
            if turno and not turno["acabou"]:
                turno["trocado"] = tipo
                turno["parar"].set()

    def conversarLocal(self, texto, autor="você", porVoz=False, semModelo=None, situacao=None):
        """Mensagem de quem está neste PC. Funciona sem servidor e não aparece nele. Devolve o turno, se o pedido entrou na fila daqui.
        semModelo: SEM_MODELO ou SEM_MODELO_ESTRITO = um comando dito com o agente dormindo. Roda sem acordar modelo nenhum.
        situacao: o que as regras da voz entenderam desta fala: {"pedido": como ela deve ser lida, "nota": função(o que já foi feito) -> texto
        para o modelo, "antes": o turno que ela completa ou corrige, "direto": pode ser um comando instantâneo?, "certo": é um comando exato,
        mesmo depois de outro já feito, "deNovo": pediu para repetir}."""
        turno = self.novoTurno(situacao)
        pedido = turno["situacao"].get("pedido") or texto
        self.estatisticas["recebidas"] += 1
        self.ultimoSemModelo = bool(semModelo)
        antes = turno["situacao"].get("antes") or {}
        # a afronta de um pedido que a pessoa completou ou corrigiu antes da resposta ainda está sem resposta
        turno["afronta"] = ultron.ordem(texto) or (antes.get("afronta") if antes.get("trocado") else None)
        self.log(f"[ilha] {autor}: {texto}", "entrada")
        self._emitir(("fala", "usuario", autor, CHAT_LOCAL, texto))
        if semModelo:
            self.trabalhoLocal.put((autor, f"(voz) {pedido}" if porVoz else pedido, semModelo, turno))
            return turno
        if self.modeloDaConversa != "claude" and instantaneo.limpo(texto) in PARAR \
                and not instantaneo.paraOCronometro(texto) and self.parar(porVoz):
            return
        if not (self.desvio and self.desvio(pedido, porVoz)):
            self.trabalhoLocal.put((autor, f"(voz) {pedido}" if porVoz else pedido, self.modeloDaConversa, turno))
            return turno

    def recado(self, texto, de=None, porVoz=False, lembrar=True, naNuvem=None, cartao=None, contar=None, calado=False):
        """O agente conta algo por conta própria (ex.: uma tarefa terminou). Entra na conversa local, na vez dele.
        naNuvem: o que a conversa da nuvem pode saber disto, se for ela que está aberta. Sem isso, só a daqui se lembra.
        contar: a fala vem do modelo em uso (frase.py). São os argumentos de Frase.fazer, com o fato (sem ele, o próprio texto) e "pronta",
        o que dizer se o modelo não puder (sem ela, o texto). A conversa guarda sempre o texto, inteiro.  cartao: vai com a fala (cartoes.py)."""
        def entrar(fala):
            self.trabalhoLocal.put((None, (de or self.comoSeChama(), fala, porVoz, texto if lembrar else None, naNuvem, cartao, calado), None, None))
        if contar is None or not (self.frase and self.frase.ligada()):
            return entrar(texto)
        contar = dict(contar)
        fato, reserva = contar.pop("fato", texto), contar.pop("pronta", texto)
        contar = {"naNuvem": naNuvem, "limite": 45, **contar}        # ninguém espera por esta fala: dá tempo de o modelo acordar

        def pensar():                                                 # fora da fila: a conversa segue enquanto isso
            entrar(self.frase.fazer(fato, **contar) or reserva)
        threading.Thread(target=pensar, daemon=True).start()

    # ---- parar e retomar ----
    def parar(self, porVoz=False):
        """"Para", sozinho: cala a fala, para o pedido em andamento ou, sem nenhum, pausa as tarefas. False se não havia nada."""
        voz, pilha = contexto_agente.voz, contexto_agente.pilha
        if voz and voz.fala and (voz.fala.falando() or voz.respondendo()):          # só chega aqui se foi escrito: por voz, o controlador já calou
            voz.interromper()
            return True
        with self._travaPensando:
            if self._turno:
                self._turno["porVoz"] = porVoz
                self._turno["parar"].set()                   # quem responde é o próprio turno, no próximo passo
                return True
        paradas = [t for t in pilha.lista() if t["estado"] == "trabalhando" and not pilha.mudar(t["id"], "pausar")] if pilha else []
        if not paradas:
            return False
        self._marcar(self._chatLocal(), "pedido", {"tarefas": [t["id"] for t in paradas], "perguntado": True})
        self.recado("Pausei " + " e ".join(f"“{t['titulo']}”" for t in paradas) + ". Quer que eu siga?", porVoz=porVoz)
        return True

    def falaCortada(self, dito, faltou, fluxo=None, guardar=True):
        """A pessoa cortou a fala do agente (voz/controlador.py). Guarda onde, para retomar.
        fluxo: a resposta ainda estava sendo escrita: o modelo para, e o que ele não escreveu fica para o "continua"."""
        with self._travaFala:
            turno = self._turnoDaFala if fluxo is not None and self._turnoDaFala and self._turnoDaFala["fluxo"] is fluxo else None
            if turno and turno["acabou"]:
                turno = None
            if turno:
                turno.update(trocado="calada", dito=" ".join(dito))
                turno["parar"].set()
        if not guardar:
            return
        self._marcar(self._chatDaFala, "fala", {"dito": " ".join(dito)[-600:], "faltou": " ".join(faltou), "contado": False,
                                                **({"incompleta": True} if turno else {})})
        threading.Thread(target=self._gravarConversa, daemon=True).start()       # não segura o microfone

    def perguntouSeSegue(self):
        return bool((self._marca(self._chatLocal(), "pedido") or {}).get("perguntado"))

    def _naNuvem(self, modelo):
        return modelo in ("groq", "gemini") or self.cerebro.repouso.estado == "pausado"

    def _chatLocal(self, modelo=None):
        return self.cerebro.chatDe(CHAT_LOCAL, self._naNuvem(modelo or self.modeloDaConversa))

    def _marca(self, chat, nome):
        return self.cerebro.curta.marca(chat, nome) if self.cerebro.curta else None

    def _marcar(self, chat, nome, valor):
        if self.cerebro.curta:
            self.cerebro.curta.marcar(chat, nome, valor)

    def _retomar(self, chat, frase):
        """A pessoa respondeu a "Quer que eu siga?" ou pediu para continuar? Devolve (o que dizer, pedido a refazer), um dos dois, ou None."""
        pedido, fala = self._marca(chat, "pedido"), self._marca(chat, "fala")
        perguntado = pedido and pedido["perguntado"]
        if perguntado and NAO.fullmatch(frase):
            self._marcar(chat, "pedido", None)
            for id in pedido.get("tarefas", ()):
                contexto_agente.pilha and contexto_agente.pilha.mudar(id, "cancelar")
            return "Certo, deixei pra lá.", None
        if perguntado and SIM.fullmatch(frase) or pedido and RETOMAR.search(frase):
            self._marcar(chat, "pedido", None)
            self._marcar(chat, "fala", None)
            if "tarefas" not in pedido:
                return None, pedido
            motivos = [contexto_agente.pilha.mudar(id, "retomar") if contexto_agente.pilha else "a ilha está fechada." for id in pedido["tarefas"]]
            return next((f"Não consegui retomar: {m}" for m in motivos if m), "Certo, sigo de onde parei."), None
        if fala and not fala["contado"] and CONTINUAR.fullmatch(frase):
            self._marcar(chat, "fala", None)
            return fala["faltou"], None
        return None

    def _ultimaResposta(self, chat):
        return next((m["content"] for m in reversed(self.cerebro.historicos.get(chat, ()))
                     if m["role"] == "assistant" and m.get("content") and not m.get("tool_calls") and not m["content"].startswith("(Parei aqui")
                     and m["content"].strip().strip("[].").upper() not in ("SILENCIO", "SILÊNCIO", "FIM")), None)

    def _ondeParou(self, chat, frase):
        """O que a conversa tinha parado no meio, para o modelo: na mensagem seguinte e, depois, quando a pessoa fala em voltar."""
        pedido, fala, linhas = self._marca(chat, "pedido"), self._marca(chat, "fala"), []
        voltar = VOLTAR.search(frase)
        if fala and (voltar or not fala["contado"]):
            linhas.append(f"A pessoa cortou a sua última fala. Você já tinha dito: \"{fala['dito']}\". Faltou dizer: \"{fala['faltou']}\""
                          + (", e o resto da resposta, que você não chegou a escrever. " if fala.get("incompleta") else ". ") +
                          "Retome só se ela pedir ou se fizer sentido, e sem repetir o que já disse.")
            self._marcar(chat, "fala", {**fala, "contado": True})
        if pedido and (voltar or pedido["perguntado"]):
            linhas.append(f"As tarefas {pedido['tarefas']} foram pausadas a pedido da pessoa. Se ela quiser, retome ou cancele com mudarTarefa."
                          if "tarefas" in pedido else
                          f"A pessoa parou este pedido no meio: \"{pedido['texto'][:500]}\". Já foi feito: {'; '.join(pedido['feito']) or 'nada'}. "
                          "Se ela quiser retomar, faça só o que falta.")
            self._marcar(chat, "pedido", {**pedido, "perguntado": False})
        return "\n# Onde a conversa parou\n" + "\n".join(linhas) if linhas else ""

    def ocupado(self):
        """A conversa local está pensando? (Tarefas não contam: ver tarefas.py.)"""
        # unfinished_tasks, e não empty(): o pedido que acabou de sair da fila conta até o _trabalhadorLocal dar baixa nele
        return CHAT_LOCAL in self._pensandoEm or self.trabalhoLocal.unfinished_tasks > 0 or self.ocupadoFora()

    def _pensar(self, chatId, sim):
        with self._travaPensando:
            (self._pensandoEm.add if sim else self._pensandoEm.discard)(chatId)
            if self._pensandoEm:
                self.status("pensando", "ilha" if CHAT_LOCAL in self._pensandoEm else f"chat {chatId}")
            else:
                self.status(*(("conectado", self.nome) if self.conectado() else ("desconectado", "")))

    def _instantaneo(self, texto, semModelo=False, estrito=False, turno=None):
        """Frases curtas de controle do PC ("rola pra baixo", "próxima aba") rodam na hora, sem o modelo (instantaneo.py).
        Devolve a resposta, ou None para seguir para o modelo."""
        try:
            contexto_agente.turno.set({"pedido": texto, "usadas": set()})      # um pedido novo para o controle do PC
            achado = instantaneo.interpretar(texto, instantaneo.navegadorNaFrente) if turno else None
            resposta = instantaneo.executar(texto, self.cerebro.funcoesDasSkills, instantaneo.navegadorNaFrente,
                                            semModelo=semModelo, estrito=estrito)
            if achado and resposta and not resposta.startswith(NAO_DEU) and not CONSULTAS.match(achado[0]):       # se a pessoa completar o pedido, isto não se repete
                turno["feito"].append(f"{texto.removeprefix('(voz)').strip(' .!')} ({resposta.rstrip('.')})")
                turno["chamadas"].append(achado)
            return resposta
        except Exception as erro:
            self.log(f"Comando instantâneo falhou{'' if semModelo else ', sigo pelo modelo'}: {erro}", "aviso")
            return f"Não consegui: {erro}" if semModelo else None

    def _semModelo(self, autor, texto, estrito, turno=None):
        """Um comando dito com o agente dormindo: roda sem modelo e só fala se tiver algo a dizer (a hora, um erro)."""
        resposta = self._instantaneo(texto, semModelo=True, estrito=estrito, turno=turno)
        self._fimDoTurno()
        if resposta is None:
            return
        resposta = self._comAfronta(resposta, turno)
        self.estatisticas["respondidas"] += 1
        if not estrito:      # chamado pelo nome: a conversa precisa saber disto ("Jarvis, abre o Spotify" e depois "fecha ele")
            self.cerebro.anotarTurno(self._chatLocal(), autor, texto, resposta)
            self._gravarConversa()
        if resposta.startswith(CALADO):
            self.log(f"[ilha] comando sem modelo: {resposta}", "debug")
        else:
            self._chatDaFala = CHAT_LOCAL
            self._falarLocal(self.comoSeChama(), resposta, texto.startswith("(voz)"), " (comando sem modelo)")

    def _natural(self, resposta, texto, turno):
        """A resposta de um comando instantâneo, dita pelo modelo em uso. O comando já rodou: se a frase não vier logo, sai uma pronta."""
        feita, afronta = resposta.startswith(CALADO), turno["afronta"]
        ferramenta = turno["chamadas"][-1][0] if turno["chamadas"] else ""
        if resposta.startswith(NAO_DEU) or not feita and ferramenta in contexto_agente.DO_WHATSAPP:      # um erro sai exato, e do WhatsApp nada vai ao modelo
            return self._comAfronta(resposta, turno)
        fato = {"Pronto.": "O pedido foi atendido, e deu certo.",
                "Feito.": "A tecla foi apertada. Ela liga e desliga: não diga em que estado ficou."}.get(resposta, resposta)
        frase = self.frase.fazer(fato, instantaneo.limpo(texto), exato=True, afronta=afronta, acordar=False,
                                 desistir=lambda: turno["parar"].is_set() or not self.trabalhoLocal.empty())
        if frase:
            return frase
        if resposta == "Pronto.":
            resposta = modFrase.pronta(ferramenta)
        return self._comAfronta(resposta, turno) if afronta else f"{resposta} {ultron.resmungo()}".rstrip() if feita else resposta

    @staticmethod
    def _comAfronta(resposta, turno):
        """No modo Ultron, a resposta à afronta vem antes, numa frase pronta. O que o comando respondeu fica inteiro."""
        return f"{ultron.resmungo(turno['afronta'])} {resposta}".lstrip() if turno and turno["afronta"] else resposta

    def _trabalhadorLocal(self):
        contexto_agente.local.set(True)
        while True:
            autor, texto, modelo, turno = self.trabalhoLocal.get()
            if autor is None:
                de, texto, porVoz, lembrar, naNuvem, cartao, calado = texto
                try:
                    self._chatDaFala = self._chatLocal() if naNuvem else CHAT_LOCAL
                    if lembrar:
                        self.cerebro.lembrar(self._chatDaFala, lembrar if self._chatDaFala == CHAT_LOCAL else naNuvem)
                except Exception as erro:        # o recado sai mesmo assim, e a conversa não morre com ele
                    self.log(f"Não guardei o recado na conversa: {type(erro).__name__}: {erro}", "erro")
                self._falarLocal(de, texto, porVoz, cartao=cartao, calada=calado)
                self.trabalhoLocal.task_done()
                self._gravarConversa()
                continue
            if turno["trocado"]:                 # a pessoa completou ou corrigiu antes de a vez dele chegar
                turno["acabou"] = True
                turno["feito"] += (turno["situacao"].get("antes") or {}).get("feito", [])
                turno["chamadas"] += (turno["situacao"].get("antes") or {}).get("chamadas", [])
                self.trabalhoLocal.task_done()
                continue
            with self._travaPensando:
                self._turno = turno
            self._pensar(CHAT_LOCAL, True)
            self.trabalhoLocal.task_done()       # daqui em diante, quem diz "ocupado" é o _pensandoEm
            try:
                self._responderLocal(autor, texto, modelo, turno)
            except Exception as erro:
                self.log(f"Erro na conversa: {type(erro).__name__}: {erro}", "erro")
                if not turno["acabou"] and not turno["trocado"]:       # ninguém fica esperando uma resposta que não vem
                    self._falarLocal(self.comoSeChama(), explicarErro(erro), texto.startswith("(voz)"))
            finally:
                if turno["fluxo"] is not None:
                    turno["fluxo"].abandonar()   # a voz nunca fica presa esperando uma resposta que não vem mais
                turno["acabou"] = True
            self._fimDoTurno()
            self._pensar(CHAT_LOCAL, False)

    def _fimDoTurno(self):
        """Daqui em diante, um "para" não é mais para este pedido. Um que chegue junto com o fim não apaga a resposta, que já está pronta."""
        with self._travaPensando:
            self._turno = None

    def _falarLocal(self, de, texto, porVoz, obs="", fluxo=None, privada=False, lida=False, cartao=None, calada=False):
        self.falaPorVoz, self.fluxo, self.falaPrivada, self.cartao, self.falaCalada = porVoz, fluxo, lida, cartao, calada
        self.log(f"[ilha] {de}{obs}: {'(particular: não fica no registro)' if privada else texto}", "saida")
        self._emitir(("fala", "agente", de, CHAT_LOCAL, texto))

    def _responderLocal(self, autor, texto, modelo, turno):
        contexto_agente.pedido.set(texto)
        contexto_agente.autor.set(autor)
        if modelo in (SEM_MODELO, SEM_MODELO_ESTRITO):
            return self._semModelo(autor, texto, modelo == SEM_MODELO_ESTRITO, turno)
        porVoz, eu = texto.startswith("(voz)"), self.comoSeChama()
        chat, frase, jaFeito = self._chatLocal(modelo), instantaneo.limpo(texto), []
        situacao, antes = turno["situacao"], turno["situacao"].get("antes")
        if antes:                       # este pedido completa ou corrige o anterior: a resposta que ficou no ar não vale mais
            if not (self._marca(chat, "fala") or {"contado": True})["contado"]:      # a de uma resposta mais antiga continua valendo
                self._marcar(chat, "fala", None)
            turno["feito"] += antes["feito"]
            turno["chamadas"] += antes["chamadas"]
            turno["jaChamadas"] = [] if situacao.get("deNovo") else list(antes["chamadas"])
            jaFeito = list(antes["feito"])
        cortada = self._respostaPelaMetade(chat, frase)
        pronta, parado = (None, None) if cortada else self._retomar(chat, frase) or (None, None)
        original = parado["texto"] if parado else texto
        if parado:
            jaFeito = parado["feito"]
            texto = ("(voz) " if porVoz else "") + "Pode seguir com o que eu tinha pedido: " + original.removeprefix("(voz)").strip()
            contexto_agente.pedido.set(texto)
        if pronta is None and not parado and REPETE.fullmatch(frase):
            pronta = self._ultimaResposta(chat)
        direto = not cortada and (situacao.get("certo") or situacao.get("direto", True) and not jaFeito)
        rapida = pronta if pronta is not None or parado else self._instantaneo(ultron.semVocativo(texto), turno=turno) if direto else None
        if rapida is not None:
            if pronta is None and self.frase and self.frase.ligada():
                rapida = self._natural(rapida, texto, turno)
            elif pronta is None and turno["afronta"]:            # "repete" e "continua" saem como eram
                rapida = self._comAfronta(rapida, turno)
            elif pronta is None and rapida.startswith(CALADO):
                rapida = f"{rapida} {ultron.resmungo()}".rstrip()
            self.cerebro.anotarTurno(chat, autor, texto, rapida)        # o próximo "e lá?" ou "de novo" precisa saber disto
            self._fimDoTurno()
            with self._travaFala:
                trocou, turno["acabou"] = turno["trocado"], True
                if not trocou:
                    self.estatisticas["respondidas"] += 1
                    self._chatDaFala = chat
                    self._falarLocal(eu, rapida, porVoz, " (comando instantâneo)" if pronta is None else "")
            self._gravarConversa()
            return
        instantaneo.esquecer()          # daqui em diante, "de novo" e "continua" são sobre a conversa
        naNuvem = self._naNuvem(modelo)
        de = eu + ((" · Gemini" if modelo == "gemini" else " · Groq") if naNuvem else "")
        usadas, lidas, feitos, parou, fluxo = [], [], [], False, self.falaAoVivo() if porVoz else None
        comeco = ""
        if fluxo is not None:
            turno["fluxo"], self._turnoDaFala, self._chatDaFala = fluxo, turno, chat
        if cortada:
            comeco, jaFeito = cortada["faltou"], cortada.get("feito") or []
            if fluxo is not None and comeco:
                fluxo.comecar(comeco)            # o que ele já tinha escrito sai na hora, enquanto o modelo escreve o resto

        def esconder():                      # nada do que é do WhatsApp fica guardado, nem quando a pessoa interrompe
            do = bool(contexto_agente.DO_WHATSAPP & set(usadas))
            if do and self.cerebro.curta:
                self.cerebro.curta.esconderTurno(chat)
            return do
        try:
            agora = self.contextoLocal() if self.contextoLocal else ""
            onde = (self._continueDe(cortada) if cortada else self._ondeParou(chat, frase)) + self.momento()
            if situacao.get("nota"):
                onde += situacao["nota"](jaFeito)
            # quem sabe se o pedido vai para a nuvem é o cérebro: ele diz, e as particulares ficam de fora
            memoria, busca = self.memoria, texto.removeprefix("(voz)").strip()
            resposta = self.cerebro.conversar(
                CHAT_LOCAL, autor, texto, naNuvem=naNuvem, rodadas=self.RODADAS_LOCAIS,
                aoUsarFerramenta=lambda nome, resultado: (
                    usadas.append(nome), str(resultado).startswith(TROCA) and lidas.append(nome),
                    nome == "criarDocumento" and feitos.append(cartoes.doDocumento(resultado)), self._ferramentaUsada(nome, resultado)),
                agora=agora, particular=True, lembrancas=lambda nuvem: (memoria.contexto(busca, nuvem) if memoria else "") + onde + self._tela(nuvem),
                semFerramentas={"iniciarConversa"} if porVoz else {"encerrarConversa"}, cancelado=turno["parar"].is_set, jaFeito=jaFeito,
                turno=turno, **({"aoVivo": fluxo} if fluxo is not None else {}))
        except Cancelada as erro:
            if turno["trocado"]:
                esconder()
                return self._interrompido(de, chat, original, turno)
            parou, resposta = True, erro.aviso
            self._marcar(chat, "pedido", {"texto": original, "feito": list(erro.feito), "perguntado": True})
        except Exception as erro:
            self.log(f"Erro no cérebro: {erro}", "erro")
            resposta = explicarErro(erro)
        self._fimDoTurno()
        if cortada:
            resposta = f"{comeco} {'' if FIM.fullmatch(resposta.strip()) else resposta}".strip() or "Era só isso."
        # por voz, o agente pode decidir que a fala não era com ele (skill wakeUpAndTalk)
        doWhatsapp = esconder()
        with self._travaFala:
            trocou, turno["acabou"] = turno["trocado"], True
            if not trocou and resposta.strip().strip("[].").upper() not in ("SILENCIO", "SILÊNCIO"):
                self.estatisticas["respondidas"] += 1
                self._chatDaFala = chat
                self._falarLocal(de, resposta, porVoz or parou and turno["porVoz"], fluxo=fluxo, privada=doWhatsapp or bool(lidas), lida=bool(lidas),
                                 cartao=next((c for c in reversed(feitos) if c), None))
        if trocou:                               # a troca chegou junto com o fim da resposta: ela fica no histórico, e não é dita
            return self._interrompido(de, chat, original, turno)
        self._gravarConversa()
        if self.aprendiz and not parou and not naNuvem and self.cerebro.modo != "nuvem" and not {"guardarNaMemoria", "guardarNoDev"} & set(usadas) \
                and PEDIU_PARA_LEMBRAR.search(semAcento(texto)):
            self.aprendiz.agora()

    def _interrompido(self, de, chat, pedido, turno):
        """A pessoa mudou o rumo com a resposta no meio. Só a que ela cortou falando de outra coisa aparece na ilha, até onde foi dita."""
        self._fimDoTurno()
        if turno["trocado"] == "calada":
            fala = self._marca(chat, "fala")
            if fala and fala.get("incompleta"):
                self._marcar(chat, "fala", {**fala, "pedido": pedido, "feito": list(turno["feito"])})
            if turno["dito"]:
                self.log(f"[ilha] {de} (interrompido): {turno['dito']}", "saida")
                self._falarLocal(de, turno["dito"] + " …", True, fluxo=turno["fluxo"])
        self._gravarConversa()

    def _respostaPelaMetade(self, chat, frase):
        """ "Continua", depois de a pessoa cortar uma resposta que o modelo ainda escrevia: a marca, com o que faltou."""
        fala = self._marca(chat, "fala")
        if fala and fala.get("incompleta") and not fala["contado"] and CONTINUAR.fullmatch(frase):
            self._marcar(chat, "fala", None)
            return fala
        return None

    @staticmethod
    def _continueDe(fala):
        dito = f"{fala['dito']} {fala['faltou']}".strip()
        return (f"\n# Onde a conversa parou\nVocê estava respondendo a este pedido: \"{str(fala.get('pedido') or '')[:500]}\". A pessoa cortou, e agora quer que "
                f"você continue. Ela já ouviu isto, ou está ouvindo agora: \"{dito}\". Escreva só o que vem depois, sem repetir nem recomeçar. "
                "Se a resposta já estava completa, escreva só [FIM].")

    def _tela(self, nuvem):
        try:
            return self.tela(nuvem) or ""
        except Exception:                 # ver a janela da frente nunca atrapalha a conversa
            return ""

    def _gravarConversa(self):
        if self.cerebro.curta:
            self.cerebro.curta.gravar()

    # ---- pedir a outro agente, pelo servidor ----
    def pedirAoAgente(self, nome, texto, cancelado=lambda: False, espera=180):
        """Manda a tarefa ao agente 'nome' e devolve a resposta dele."""
        if not self.conectado():
            raise OSError("o agente está fora do servidor")
        chat = next((c["id"] for c in list(self.chats.values())
                     if sorted(m.lower() for m in c.get("members", [])) == sorted([nome.lower(), self.nome.lower()])), None)
        if chat is None:
            chat = self._perguntarAoServidor("CREATE_CHAT", {"name": None, "members": [nome]}, espera=10)["id"]
        id = uuid.uuid4().hex
        self._esperas[id] = fila = queue.Queue()
        try:
            self.conexao.enviar("SEND_MESSAGE", {"content": texto, "contentType": "text"}, chatId=chat,
                                meta={"agente": self.nome, "tarefa": id})
            fim = time.monotonic() + espera
            while time.monotonic() < fim:
                if cancelado():
                    raise Cancelada()
                try:
                    _, dados = fila.get(timeout=0.3)
                except queue.Empty:
                    continue
                if dados["de"].lower() == nome.lower():
                    return dados["texto"]
            raise TimeoutError(f"{nome} não respondeu em {espera} s")
        finally:
            self._esperas.pop(id, None)

    def _perguntarAoServidor(self, acao, dados, espera):
        fila = queue.Queue()
        id = uuid.uuid4().hex
        self._esperas[id] = fila
        try:
            self.conexao.enviar(acao, dados, id=id)
            resposta, dados = fila.get(timeout=espera)
        except queue.Empty:
            raise TimeoutError("o servidor não respondeu") from None
        finally:
            self._esperas.pop(id, None)
        if resposta == "ERROR":
            raise OSError(dados.get("message") or dados.get("code") or "erro do servidor")
        return dados

    # ---- respostas ----
    def _trabalhador(self):
        while True:
            chatId, mensagemId, autor, texto, idOrigem, tarefa = self.trabalho.get()
            if not self.conectado():
                continue
            self._pensar(chatId, True)
            sigilo = []
            try:
                resposta = self.cerebro.conversar(
                    chatId, autor, texto, naNuvem=self.modeloPrincipal in ("groq", "gemini"),
                    aoUsarFerramenta=lambda nome, r, sigilo=sigilo: (str(r).startswith(TROCA) and sigilo.append(nome), self._ferramentaUsada(nome, r)))
            except Exception as erro:
                self.log(f"Erro no cérebro: {erro}", "erro")
                resposta = "Desculpe, tive um problema para responder agora."
            meta = {"agente": self.nome, "emRespostaA": str(idOrigem or "")}
            if tarefa:
                meta["resposta"] = tarefa
            try:
                self.conexao.enviar(
                    "SEND_MESSAGE",
                    {"content": resposta, "contentType": "text", "replyTo": mensagemId},
                    chatId=chatId, meta=meta)
                self.estatisticas["respondidas"] += 1
                self.log(f"[chat {chatId}] {self.nome}: {'(particular: não fica no registro)' if sigilo else resposta}", "saida")
                self._emitir(("fala", "agente", self.nome, chatId, resposta))
            except (OSError, AttributeError) as erro:
                self.log(f"Não consegui enviar a resposta: {erro}", "erro")
            self._pensar(chatId, False)

    def _ferramentaUsada(self, nome, resultado):
        self.log(f"Ferramenta: {nome} -> {resultado}", "debug")
        self._emitir(("ferramenta", nome, resultado))
