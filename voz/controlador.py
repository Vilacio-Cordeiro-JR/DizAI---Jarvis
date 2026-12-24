# CONVERSA POR VOZ — acorda quando chamam o agente pelo nome, conversa e volta a dormir.
#
# "Conversando" não é "pensando": a conversa continua aberta enquanto o agente trabalha, e o agente
# pode trabalhar sem conversa nenhuma. Por isso o estado fica aqui, separado do estado do núcleo.
#
# Dormindo, o agente ouve tudo mas não chama modelo nenhum (voz/sentinela.py):
#   - um comando exato ("aumenta o volume", "toca Legião Urbana", "abre o Spotify") roda na hora, sem modelo, se a voz é a
#     da pessoa (Voice ID) e não há uma chamada na tela (voz/olhos.py). Com o nome antes ou depois, roda com qualquer voz;
#   - se parece que era com ele, pergunta "Precisa de mim?" e espera um "sim" por alguns segundos. Sem "sim", volta a dormir;
#   - o resto é descartado na hora: não vai para o log, a ilha nem o LLM.
# O modelo só acorda quando chamam pelo nome com um pedido que não é comando, quando dizem "sim" ou para contar um aviso (assistente.py).
# Uma despedida ou um "valeu" seco fecham a conversa na hora, sem modelo (voz/despedida.py). Fora isso, quem decide o fim é o
# agente, pela skill fim_de_conversa. O silêncio longo é só uma garantia.

import importlib.util
import re
import threading
import time

import contexto_agente
from controller import instantaneo
from controller.nucleo import CHAT_LOCAL, PARAR, SEM_MODELO, SEM_MODELO_ESTRITO

from . import identidade as quem, modelos, olhos, sentinela, turnos
from .aovivo import FalaAoVivo
from .despedida import despedida
from .escuta import Escuta, microfones
from .filtro import comUltron
from .fala import PADRAO as PADRAO_FALA, VOZES as VOZES_FALA, Fala, carregar as carregarFala, motor as motorDaVoz
from .nome import COMUNS, chamou, chave, normalizar
from model.lembrancas import personalidades, ultron

OI = "Oi! Pode falar."

# lidas em voz alta para o agente aprender a voz da pessoa (Voice ID)
FRASES_VOZ = ("{nome}, como vai estar o tempo amanhã de manhã?",
              "{nome}, abre o bloco de notas e escreve a lista do mercado.",
              "{nome}, me lembra de beber água daqui a meia hora, por favor.")
# só hesitação, tosse ou respiração transcrita: não é pedido nem motivo para cortar a fala do agente ("uhum" e "é" são respostas)
HESITACAO = re.compile(r"(?:hu+m+|hm+|mm+|a+h+n?|ha+n+|e+h+|uh+|ha+)(?:[ ,.!?…]+(?:hu+m+|hm+|mm+|a+h+n?|ha+n+|e+h+|uh+|ha+))*")


SO_FABER = "Está escrito na ilha. Mensagens e senhas, só leio em voz alta com a voz Faber."


class ControladorVoz:
    SILENCIO = 45          # segundos sem ninguém falar até a conversa se fechar sozinha
    SEGUIR = 20            # segundos depois de um comando sem modelo em que "mais alto" e "de novo" ainda valem sem o nome

    def __init__(self, agente, config, salvar=lambda: None, aoMudar=lambda: None, criarEscuta=None, criarFala=Fala,
                 identidade=None):
        """config: o dict inteiro do painel (usa "voz", "servidor" e "ilha"). identidade: voz/identidade.py (Voice ID)."""
        self.agente, self.config, self.salvar, self.aoMudar = agente, config, salvar, aoMudar
        self._simulada = criarEscuta is not None
        self._criarEscuta, self._criarFala = criarEscuta or Escuta, criarFala
        self.escuta = self.fala = None
        self.conversando = False
        self.alguemFalando = False
        self.baixando = None           # porcentagem, enquanto baixa
        self.erro = ""
        self._encerrando = False
        self._ensinando = None         # o que já ouviu enquanto aprende o nome
        self._palavraEnsinada = ""     # qual nome é: ele muda com a personalidade
        self._ensinandoVoz = None      # as falas já ouvidas enquanto aprende a voz da pessoa
        self.identidade = identidade if identidade is not None else quem.Identidade()
        self._religando = threading.Lock()
        self.aoPedido = None           # função(texto) -> True se a fala respondeu a um pedido de permissão
        self.aoAtender = lambda: None  # a pessoa falou com o agente (não o eco dele, nem outra voz)
        self.aoSom = lambda niveis: None      # o volume da frase que vai tocar agora (relogio.py mostra no brilho)
        self.saudacao = lambda: OI      # o que dizer a quem chamou só pelo nome; None = já foi dito (assistente.py)
        self._cortado = -1e9           # quando _parcial calou o agente: o "para" inteiro chega logo depois, e já foi atendido
        self._ultimo = 0.0
        self._dito = ""                # a última fala do agente, para não acordar com o eco dela
        self._fechado = threading.Event()
        self._trava = threading.RLock()
        self.sentinela = sentinela.Sentinela()
        self.olhar = olhos.janelaDaFrente           # o app e a janela da frente (os testes trocam)
        self.noNavegador = instantaneo.navegadorNaFrente
        self._vozConfirmada = False                 # o Voice ID reconheceu a última frase (e não só deixou passar)
        self._fimConversa = -1e9                    # quando a última conversa fechou
        self._ultimoComando = -1e9                  # quando rodou o último comando sem modelo
        self._pedido = None            # o último pedido dela: {"texto", "entrega", "incompleta", "turno", "modelo"} (voz/turnos.py)
        self._comecouFala = None       # quando a fala que está sendo ouvida começou, e o que o agente dizia naquela hora
        self._diziaAoFalar = None
        self._ditoEm = -1e9            # quando o agente mandou algo para a voz pela última vez
        self._aoVivo = None            # a última resposta falada enquanto o modelo escrevia (voz/aovivo.py)
        agente.falaAoVivo = self._novaFalaAoVivo
        agente.ouvintes.append(self._eventoDoAgente)
        threading.Thread(target=self._vigiarSilencio, daemon=True).start()

    # ---- estado ----
    @property
    def nomeDeSempre(self):
        return (self.config["voz"].get("nome") or self.config["servidor"]["nome"]).strip()

    @property
    def nome(self):
        """A palavra que acorda o agente agora: a da personalidade do relógio (model/lembrancas/personalidades.py) ou, sem ela, o nome de sempre."""
        return personalidades.chamada().strip() or self.nomeDeSempre

    def _aprendidos(self):
        """Como a voz da pessoa sai escrita para a palavra que vale agora. None = ainda não ensinou."""
        voz, palavra = self.config["voz"], chave(self.nome)
        return voz.get("apelidos") if palavra == chave(self.nomeDeSempre) else (voz.get("apelidosDe") or {}).get(palavra)

    @property
    def apelidos(self):
        return self._aprendidos() or ()

    @staticmethod
    def faltaInstalar():
        """Sem estas, não há voz nenhuma."""
        return [p for p in ("sherpa_onnx", "sounddevice", "numpy") if importlib.util.find_spec(p) is None]

    @staticmethod
    def faltaExtra():
        """Sem estas a voz funciona pior: as do Edge viram a Faber, e o microfone ouve o próprio agente."""
        return [p for p in ("edge_tts", "miniaudio", "pywebrtc_audio") if importlib.util.find_spec(p) is None]

    def resumo(self):
        fase = "dormindo"
        if self.conversando:
            fase = "falando" if self.fala and self.fala._ativo else "escutando" if self.alguemFalando else "ouvindo"
        extras = [] if self._simulada else self.faltaExtra()
        aviso = f"Falta instalar: {', '.join(extras)}. A voz funciona, mas pior (sem as vozes do Edge ou sem tirar o eco). " \
                "Feche o agente e abra de novo pelo ABRIR_AGENTE.bat." if extras else ""
        return {"ligada": self.escuta is not None, "conversando": self.conversando, "fase": fase, "nome": self.nome,
                "nomeDeSempre": self.nomeDeSempre, "personalidade": personalidades.quem()["nome"] if personalidades.chamada() else "",
                "perguntando": self.sentinela.pendente is not None,
                "semNome": self.config["voz"].get("semNome", True) and self.identidade.cadastrada(),
                "microfone": self.config["voz"].get("microfone") or "", "erro": self.erro or aviso, "baixando": self.baixando,
                "instalada": self._simulada or modelos.prontos(), "tamanho": modelos.TAMANHO_MB,
                "ensinando": -1 if self._ensinando is None else len(self._ensinando),
                "aprendido": self._aprendidos(),
                "ensinandoVoz": -1 if self._ensinandoVoz is None else len(self._ensinandoVoz),
                "vozCadastrada": self.identidade.cadastrada(),
                "frasesVoz": [f.format(nome=self.nome) for f in FRASES_VOZ],
                "lerEscritas": bool(self.config["voz"].get("lerEscritas")), "falando": bool(self.fala and self.fala._ativo),
                "fala": self.config["voz"].get("fala") or PADRAO_FALA,
                "vozes": [{"id": v, "nome": n, "detalhe": d, "resumo": "", "problema": "" if self._simulada or modelos.pronto(motorDaVoz(v))
                           else f"Baixa {modelos.EXTRAS[motorDaVoz(v)][0][2]} MB ao escolher"}
                          for v, (n, d, s) in VOZES_FALA.items()],
                "faltam": [] if self._simulada else self.faltaInstalar()}

    # ---- ligar / desligar ----
    def iniciar(self):
        if self.config["voz"].get("ligada"):
            self.ligar()

    def ligar(self):
        if not self._simulada:
            faltam = self.faltaInstalar()
            if faltam or not modelos.prontos():
                self.erro = f"Falta instalar: {', '.join(faltam)}. Feche o agente e abra de novo pelo ABRIR_AGENTE.bat." \
                    if faltam else "Falta baixar os arquivos de voz."
                return self.aoMudar()
        with self._trava:
            if self.escuta:
                return
            self.erro = ""
            self._prepararFala()
            self.escuta = self._criarEscuta(
                self._ouvido, aoVoz=self._vozMudou, aoErro=self._escutaCaiu,
                falando=self._falando, microfone=self.config["voz"].get("microfone") or "")
            self.escuta.aoParcial = self._parcial
            self.escuta.porta = self._porta
            if self._opcao("esperaPeloTexto"):
                self.escuta.esperaPor = self._esperaPor
            self.escuta.iniciar()
        self._lembrar(ligada=True)
        self.agente.log(f"Voz ligada. Chame por '{self.nome}'.", "ok")
        self.aoMudar()

    def _prepararFala(self):
        """Só a voz de saída: serve também com o microfone desligado. Devolve None se faltam os arquivos."""
        with self._trava:
            if self.fala is None and not self._fechado.is_set() and (self._simulada or (modelos.prontos() and not self.faltaInstalar())):
                extra = {} if self._simulada else {"carregar": lambda: comUltron(carregarFala(
                    voz=self.config["voz"].get("fala") or PADRAO_FALA,
                    **{k: self.config["voz"][k] for k in ("velocidade", "pausaFrases", "entonacao", "variacaoRitmo")
                       if k in self.config["voz"]},
                    aoFalhar=lambda motivo: self.agente.log(f"A voz do Edge falhou ({motivo}). Falo com a Faber por enquanto.", "aviso")))}
                self.fala = self._criarFala(aoMudar=self._falaMudou,
                                            aoErro=lambda t: self._falhou(f"Não consegui falar: {t}"), **extra)
                self.fala.segurar = lambda: self.conversando and self.alguemFalando
                self.fala.aoSom = lambda niveis: self.aoSom(niveis)
            return self.fala

    def _falando(self):
        """Pergunta à voz de agora: ela muda quando a pessoa troca de voz, e some quando desligam (em outra linha de execução)."""
        fala = self.fala
        return fala is not None and fala.falando()

    def lerEscritas(self, sim):
        """Liga ou desliga a resposta em áudio para o que a pessoa escreve. O que ela fala é sempre respondido em áudio."""
        self._lembrar(lerEscritas=bool(sim))
        if not sim:
            self.calar()
        self.aoMudar()

    def calar(self):
        if self.fala:
            self.fala.calar()

    def interromper(self):
        """A pessoa cortou a fala: o agente se cala e guarda o que faltou dizer. Se o modelo ainda escrevia, ele para."""
        fluxo = self._aoVivo if self._aoVivo and self._aoVivo.cortar() else None
        if self.fala and (corte := self.fala.calar()) and (corte[1] or fluxo):
            self.agente.falaCortada(*corte, fluxo=fluxo, guardar=self._opcao("guardarOndeParou"))

    def respondendo(self):
        """Uma resposta já começou a ser dita e o modelo ainda a escreve? (Entre uma frase e outra, a voz pode estar quieta.)"""
        return bool(self._aoVivo and self._aoVivo.dizendo())

    def _opcao(self, chave):
        return turnos.opcao(self.config["voz"], chave)

    def _novaFalaAoVivo(self):
        """Quem vai dizer a próxima resposta enquanto o modelo escreve. None = só depois de pronta (desligado, ou sem voz)."""
        fala = self._prepararFala() if self._opcao("falarPorFrase") else None
        if fala is None or not hasattr(fala, "abrir"):
            return None

        def dizer(texto, primeira):
            self._dito = normalizar(texto) if primeira else f"{self._dito} {normalizar(texto)}"
            self._ditoEm = self._ultimo = time.monotonic()
        self._aoVivo = FalaAoVivo(fala, dizer)
        return self._aoVivo

    def ocupada(self):
        """Alguém falando, ou a voz no meio de alguma coisa: não é hora de puxar assunto."""
        return bool(self.alguemFalando or self._encerrando or self._ensinando is not None or self._ensinandoVoz is not None
                    or self.fala and self.fala.ocupada())

    def desligar(self, lembrar=True):
        with self._trava:
            escuta, fala, self.escuta, self.fala = self.escuta, self.fala, None, None
            self.conversando = self.alguemFalando = self._encerrando = False
            self._ensinando = self._ensinandoVoz = None
        if fala:
            fala.fechar()
        if escuta:
            escuta.parar()
        if lembrar:
            self._lembrar(ligada=False)
        self.aoMudar()

    def fechar(self):
        self._fechado.set()
        if self._eventoDoAgente in self.agente.ouvintes:
            self.agente.ouvintes.remove(self._eventoDoAgente)
        self.desligar(lembrar=False)

    def baixar(self, arquivos=None, depois=None):
        """arquivos: None = os da voz e do ouvido; modelos.EXTRAS[motor] = só uma voz natural.
        depois: o que fazer quando terminar bem (no lugar de avisar que baixou uma voz nova)."""
        if self.baixando is not None:
            return
        self.baixando, self.erro = 0, ""
        self.aoMudar()

        def avancar(p):
            if p != self.baixando:
                self.baixando = p
                self.aoMudar()

        def rodar():
            try:
                modelos.baixar(avancar, self._fechado.is_set, arquivos=arquivos)
            except Exception as erro:
                self.erro = f"Não consegui baixar a voz: {erro}"
            self.baixando = None
            if not self.erro and depois:
                self.aoMudar()
                depois()
            elif self.erro or arquivos is not None:
                self.aoMudar()
                if not self.erro and (fala := self._prepararFala()):
                    fala.falar("Pronto, baixei a voz nova.")
            elif not self._fechado.is_set():
                self.ligar()
        threading.Thread(target=rodar, daemon=True).start()

    def trocarNome(self, nome):
        """Muda só o nome de sempre. A palavra de uma personalidade se muda na memória base."""
        self._lembrar(nome=nome.strip()[:40], apelidos=None)
        self.aoMudar()

    def ensinarNome(self):
        """As próximas 3 falas são a pessoa dizendo o nome. Guarda como a transcrição o escreve na voz dela."""
        if not self.escuta:
            return
        self.encerrarConversa()
        self._ensinando = None if self._ensinando is not None else []       # clicar de novo desiste
        self._palavraEnsinada = self.nome
        self.aoMudar()

    def _aprender(self, texto):
        if self.nome != self._palavraEnsinada:             # o relógio mudou no meio: as falas eram de outra palavra
            self._ensinando = None
            self.agente.log(f"Parei de aprender o nome '{self._palavraEnsinada}': agora vale '{self.nome}'.", "aviso")
            return self.aoMudar()
        self._ensinando.append(" ".join(re.findall(r"\w+", normalizar(texto))))
        if len(self._ensinando) >= 3:
            # palavras demais ou curtas demais acordariam o agente sem querer
            comuns = {a for a in self._ensinando if COMUNS & set(a.split())}
            novos = sorted({a for a in self._ensinando if len(a.split()) <= 3 and len(a) >= 4 and chamou(a, self.nome) is None} - comuns)
            soComuns, self._ensinando = all(a in comuns for a in self._ensinando), None
            if comuns:
                self.agente.log(f"Ouvi {', '.join(sorted(comuns))} no lugar de '{self.nome}'. Não guardei: é palavra comum, e eu acordaria sem querer.", "aviso")
            if not soComuns:
                if chave(self.nome) == chave(self.nomeDeSempre):
                    self._lembrar(apelidos=novos)
                else:
                    self._lembrar(apelidosDe={**(self.config["voz"].get("apelidosDe") or {}), chave(self.nome): novos})
                self.agente.log(f"Aprendi o nome '{self.nome}' na sua voz.", "ok")
        self.aoMudar()

    # ---- Voice ID: só atende a voz da pessoa ----
    def ensinarVoz(self):
        """As próximas 3 frases (lidas da ilha) ensinam a voz da pessoa. Clicar de novo desiste."""
        if not self.escuta:
            return
        if self._ensinandoVoz is not None:
            self._ensinandoVoz = None
            return self.aoMudar()
        if not self.identidade.modeloPronto():
            return self.baixar(quem.ARQUIVOS, depois=self.ensinarVoz)      # 26 MB, uma vez
        self.encerrarConversa()
        self._ensinando, self._ensinandoVoz = None, []
        self.aoMudar()

    def esquecerVoz(self):
        self._ensinandoVoz = None
        self.identidade.esquecer()
        self.agente.log("Esqueci a sua voz: o agente volta a atender qualquer voz.", "ok")
        self.aoMudar()

    def _porta(self, amostras, parcial):
        """A escuta pergunta antes de transcrever: False = descarta (não é a voz da pessoa, ou é uma frase para aprender)."""
        if self._ensinandoVoz is not None:
            if not parcial and len(amostras) >= quem.PARA_ENSINAR * quem.TAXA:
                self._aprenderVoz(amostras)
            return False
        if self.identidade.ehDono(amostras, self._limiteDaVoz()):
            if not parcial:
                self._vozConfirmada = self.identidade.ultimaNota is not None       # None: curta demais ou sem voz ensinada
            return True
        if not parcial:
            nota = self.identidade.ultimaNota
            self.agente.log("Ignorei uma fala: não parece a sua voz" + (f" (nota {nota:.2f})." if nota is not None else "."), "debug")
        return False

    def _limiteDaVoz(self):
        """Um valor torto ("0,4") vale o padrão: um erro aqui deixaria passar qualquer voz."""
        try:
            return float(self.config["voz"].get("limiteDaVoz") or quem.PARECIDA)
        except (TypeError, ValueError):
            return quem.PARECIDA

    def _aprenderVoz(self, amostras):
        falas = self._ensinandoVoz
        if falas is None:
            return
        falas.append(amostras)
        if len(falas) >= len(FRASES_VOZ):
            self._ensinandoVoz = None
            try:
                pior = self.identidade.aprender(falas)
                self.agente.log(f"Aprendi a sua voz (frases parecidas entre si: {pior:.2f}). Agora só atendo você.", "ok")
                self._falar("Pronto, agora eu conheço a sua voz.")
            except Exception as erro:
                self._falhou(f"Não consegui aprender a sua voz: {erro}")
        self.aoMudar()

    def trocarVoz(self, voz):
        """Troca a voz de saída (Edge na nuvem ou a Faber local) e fala uma frase com ela."""
        if voz not in VOZES_FALA:
            return
        self._lembrar(fala=voz)
        with self._trava:
            if self.fala:
                self.fala.fechar()
                self.fala = None
        if not self._simulada and not modelos.pronto(motorDaVoz(voz)):
            return self.baixar(modelos.EXTRAS[motorDaVoz(voz)])
        self.aoMudar()
        if not self._simulada and (fala := self._prepararFala()):
            fala.falar(f"Oi, agora eu falo com a voz {VOZES_FALA[voz][0]}.")

    def trocarMicrofone(self):
        """Passa para o próximo: padrão do Windows, depois cada microfone."""
        try:
            opcoes = [""] + microfones()
        except Exception as erro:
            self.erro = f"Não consegui listar os microfones: {erro}"
            return self.aoMudar()
        atual = self.config["voz"].get("microfone") or ""
        self._lembrar(microfone=opcoes[(opcoes.index(atual) + 1) % len(opcoes)] if atual in opcoes else "")
        if self.escuta:
            self.desligar(lembrar=False)
            self.ligar()
        self.aoMudar()

    # ---- a conversa ----
    def iniciarConversa(self, saudacao=OI):
        """Devolve None ou o motivo de não ter começado."""
        if not self.escuta:
            return "a voz está desligada. Ligue na aba Voz da ilha."
        with self._trava:
            self.conversando, self._encerrando = True, False
            self._ultimo = time.monotonic()
        if self.agente.modeloDaConversa == "local":
            self.agente.cerebro.repouso.acordar()  # carrega o modelo enquanto a pessoa ainda fala
        if saudacao:
            self.dizer(ultron.dita(saudacao))
        self.aoMudar()
        return None

    def encerrarConversa(self, depoisDaResposta=False):
        """depoisDaResposta: o agente ainda vai se despedir; fecha quando ele terminar de falar."""
        with self._trava:
            if not self.conversando:
                return
            if depoisDaResposta:
                self._encerrando = True
                return
            self.conversando = self._encerrando = False
            self._fimConversa = time.monotonic()
        if self._aoVivo:
            self._aoVivo.cortar()                  # o resto da resposta fica escrito na ilha
        if self.fala:
            self.fala.calar()
        self.aoMudar()

    def dizer(self, texto, aoFim=None, urgente=False):
        """Fala em voz alta, só durante uma conversa. urgente: mesmo que a pessoa esteja falando."""
        if self.conversando:
            self._falar(texto, aoFim, urgente)

    def _falar(self, texto, aoFim=None, urgente=False, retomavel=False):
        fala = self._prepararFala()
        if fala:
            self._dito, self._ditoEm = normalizar(texto), time.monotonic()
            fala.falar(texto, aoFim, urgente, retomavel)

    def responder(self, texto, porVoz=False):
        """Resposta do Claude, que não passa pelo cérebro. O que foi escrito só é lido se a pessoa ligou isso."""
        if porVoz or self.config["voz"].get("lerEscritas"):
            self._ultimo = time.monotonic()
            self._falar(texto, aoFim=self._fim())

    def _eco(self, texto):
        """O microfone ouviu a própria voz do agente? Quase todas as palavras estão no que ele acabou de falar."""
        palavras = [p for p in re.findall(r"\w+", normalizar(texto)) if len(p) > 2]
        if not palavras:
            return True
        dito = set(re.findall(r"\w+", self._dito))
        return sum(p not in dito for p in palavras) < max(1, len(palavras) // 2)

    def _parcial(self, texto):
        """A pessoa começou a falar por cima do agente: ele para de falar e escuta. A tarefa continua."""
        if not (self.conversando and self.fala and self.fala.falando()):
            return
        frase = normalizar(texto).strip(" .,!?")
        if HESITACAO.fullmatch(frase) or self._soAcompanha(texto, self._diziaAoFalar):
            return
        if frase in PARAR or chamou(texto, self.nome, self.apelidos) is not None or not self._eco(texto):
            self.agente.log(f"Interrompido por voz: {texto}", "debug")
            self.interromper()
            self._cortado = time.monotonic()
            if self.escuta and hasattr(self.escuta, "cortar"):
                self.escuta.cortar()

    def _ouvido(self, texto, sobreposto=False):
        self._ultimo = time.monotonic()
        comecou, dizia, self._comecouFala, self._diziaAoFalar = self._comecouFala or self._ultimo, self._diziaAoFalar, None, None
        if self._ensinando is not None:
            return self._aprender(texto)
        apelidos = self.apelidos
        resto = chamou(texto, self.nome, apelidos)
        if not self.conversando:
            if sobreposto and resto is None and self._doCronometro(texto):
                self.interromper()                 # "registra" ou "para" por cima da resposta anterior
                if self._comandoSemModelo(texto, estrito=False, agora=time.monotonic()):
                    return
            if sobreposto and normalizar(texto).strip(" .,!?") in PARAR:
                return self.interromper()
            agora = time.monotonic()
            if resto is None and not sobreposto:
                resto = sentinela.chamouNoFim(texto, self.nome, apelidos)       # "abre o Spotify, Jarvis"
            if resto is None and self.sentinela.esperando(agora):
                if sobreposto and self._eco(texto):
                    return                         # o microfone ouviu o próprio "Precisa de mim?"
                return self._respostaAPergunta(texto, agora)
            if resto is None or (sobreposto and normalizar(self.nome) in self._dito):
                if not sobreposto or resto is None and not self._eco(texto):
                    self._dormindo(texto, agora, comecou, sobreposto)
                return
            self.sentinela.chamado()
            if resto and (tchau := despedida(resto, self.nome)):
                return self._falar(tchau)          # "valeu, Jarvis" depois de um comando: responde e continua dormindo
            if resto and self._comandoSemModelo(resto, estrito=False, agora=agora):
                return                             # "Jarvis, aumenta o volume": faz e continua dormindo
            self.interromper()
            dormia = self.agente.modeloDaConversa == "local" and self.agente.cerebro.repouso.estado == "dormindo"
            self.iniciarConversa(None if resto else self.saudacao())
            if resto and dormia:
                self.dizer(ultron.dita("Um instante, estou acordando."))
        elif sobreposto:
            # falou por cima do agente: o eco da própria voz não conta; a pessoa, sim (ele para de falar e escuta)
            parar = normalizar(texto).strip(" .,!?") in PARAR and not instantaneo.paraOCronometro(texto)
            if resto is None and not parar and not self._doCronometro(texto) and self._eco(texto):
                return
            if self._soAcompanha(resto or texto, dizia):
                return self.agente.log(f"Continuei falando: \"{texto}\" era só acompanhando.", "debug")
            self.interromper()
            resto = "" if parar else (resto if resto is not None else texto)
        elif resto is None:
            resto = texto
        if resto and HESITACAO.fullmatch(normalizar(resto).strip(" .,!?…")):
            resto = ""
        if resto and time.monotonic() - self._cortado < 3 and normalizar(resto).strip(" .,!?") in PARAR \
                and not instantaneo.paraOCronometro(resto):
            resto = ""
        if resto and not sobreposto and self.agente.ocupado() and self._soAcompanha(resto, dizia):
            return                           # "ok", "tá" enquanto ele ainda pensa no pedido
        self.aoAtender()
        situacao = self._situar(resto, comecou, sobreposto, dizia) if resto else (turnos.NORMAL, "", False)
        muda = situacao[0] in (turnos.CORRIGE, turnos.CONTINUA)      # muda o pedido que estava esperando a permissão: ela cai junto
        if resto and not muda and self.aoPedido and self.aoPedido(resto):
            return                           # era a resposta a um pedido de permissão
        if resto and (tchau := despedida(resto, self.nome, perguntou=self._dito.rstrip().endswith("?"))):
            return self._despedir(tchau)
        if resto:
            self._encerrando = False         # a pessoa continuou: a conversa não acabou
            self._pedir(resto, situacao)

    # ---- a vez de cada um (as regras ficam em voz/turnos.py) ----
    def _esperaPor(self, texto):
        """Quanto silêncio esperar antes de dar esta frase por terminada. A escuta pergunta na primeira pausa."""
        voz, resto = self.config["voz"], chamou(texto, self.nome, self.apelidos)
        if resto == "" or self._ensinando is not None:       # só o nome: o pedido costuma vir logo depois
            return turnos.opcao(voz, "esperaAcao")
        p = self._pedido if self._pedido and time.monotonic() - self._pedido["entrega"] < self._opcao("janelaCorrecao") else None
        if resto is not None:                                # chamou() tira a pontuação do fim, e ela diz se a frase terminou
            texto = resto + re.search(r"[^\w]*$", texto).group()
        return turnos.esperaPara(texto, voz, p["texto"] if p else "")

    def _perguntou(self, dizia=None):
        """O agente tinha acabado de fazer uma pergunta, e a pessoa ainda não respondeu? dizia: a frase que ele dizia quando ela começou a falar."""
        if self._pedido and self._ditoEm < self._pedido["entrega"]:
            return False
        return turnos.ehPergunta(dizia if dizia else self._dito)

    def _soAcompanha(self, texto, dizia):
        """ "uhum", "sei": a pessoa só mostra que está ouvindo. Depois de uma pergunta, é a resposta."""
        return self._opcao("ignorarUhum") and turnos.reconhece(texto) and not self._perguntou(dizia) and not self.agente.perguntouSeSegue()

    def _situar(self, resto, comecou, sobreposto, dizia):
        """O que a pessoa quis com esta fala: (situação, o pedido como deve ser lido, se é um comando exato)."""
        p = self._pedido
        if self.agente.modeloDaConversa == "claude" or p and p["modelo"] != self.agente.modeloDaConversa:
            return turnos.NORMAL, resto, False                 # o Claude recebe o que foi dito, como foi dito
        respondeu = bool(p) and self._ditoEm >= p["entrega"]         # >=: no Windows o relógio anda de 15 em 15 ms
        try:
            return turnos.classificar(
                resto, p["texto"] if p else "", desde=comecou - p["entrega"] if p else 1e9, desdeQueFalou=comecou - self._ditoEm,
                sobrepos=sobreposto, perguntou=self._perguntou(dizia), respondeu=respondeu,
                ouviu=respondeu and not sobreposto and time.monotonic() - self._cortado > 3 and not (self.fala and self.fala.ocupada()),
                incompleta=bool(p) and p["incompleta"], voz=self.config["voz"])
        except Exception as erro:                              # uma regra com problema nunca engole a fala
            self.agente.log(f"Não consegui classificar a fala: {type(erro).__name__}: {erro}", "aviso")
            return turnos.NORMAL, resto, False

    def _pedir(self, texto, situacao=None, semModelo=None):
        """Manda a fala ao agente: sozinha, ou com o pedido anterior, se ela o completa ou corrige."""
        tipo, pedido, certo = situacao or (turnos.NORMAL, texto, False)
        antes, extra = self._pedido, None
        if tipo in (turnos.CONTINUA, turnos.CORRIGE):
            self.agente.log(f"Juntei com o pedido anterior ({tipo}): {pedido}", "debug")
            self.agente.trocar(antes["turno"], tipo)           # antes de calar: depois disto a resposta velha não sai mais
            if self._aoVivo:
                self._aoVivo.cortar()
            self.calar()
            extra = {"pedido": pedido, "antes": antes["turno"], "certo": certo, "direto": tipo == turnos.CONTINUA,
                     "deNovo": bool(turnos.DE_NOVO.search(turnos.limpo(texto))),
                     "nota": lambda feito: turnos.nota(tipo, antes["texto"], texto, feito)}
        elif tipo == turnos.SEGUIDA:
            extra = {"pedido": pedido, "certo": True}
        elif tipo == turnos.INCOMPLETA:
            extra = {"direto": False, "nota": lambda feito: turnos.nota(tipo)}
        turno = self.agente.conversarLocal(texto, self.config["ilha"].get("usuario") or "você", porVoz=True, semModelo=semModelo,
                                           **({"situacao": extra} if extra else {}))
        self._pedido = {"texto": pedido, "entrega": time.monotonic(), "incompleta": turnos.emAberto(pedido), "turno": turno,
                        "modelo": self.agente.modeloDaConversa} if turno else None

    def _despedir(self, resposta):
        """Responde e dorme quando terminar de falar. Um trabalho em andamento continua."""
        self.agente.log("A pessoa se despediu: volto a dormir.", "debug")
        if self._prepararFala() is None:
            return self.encerrarConversa()
        self.encerrarConversa(depoisDaResposta=True)
        self.dizer(resposta, aoFim=self._fim())

    # ---- dormindo: sem modelo nenhum ----
    def _comandoSemModelo(self, texto, estrito, agora):
        """Um comando exato roda sem acordar o modelo. Devolve True se era um."""
        try:
            achado = instantaneo.interpretar(texto, self.noNavegador, agora=float("inf") if estrito else None)
        except Exception:
            achado = None
        if not achado:
            return False
        self._ultimoComando = agora
        self._pedir(texto, semModelo=SEM_MODELO_ESTRITO if estrito else SEM_MODELO)
        return True

    def _completouDormindo(self, texto, comecou, agora):
        """ "Jarvis, abre o Chrome" (pausa) "e o Spotify": a segunda parte vale sem o nome, por uns segundos."""
        if not self._pedido or self._pedido["entrega"] < self._fimConversa:
            return False
        tipo, pedido, certo = self._situar(texto, comecou, False, None)
        if tipo == turnos.SEGUIDA or tipo == turnos.CORRIGE and certo:
            return self._comandoSemModelo(pedido, estrito=False, agora=agora)
        if tipo in (turnos.CONTINUA, turnos.CORRIGE) and self._vozConfirmada:      # precisa do modelo: só acorda com a voz da pessoa
            self.iniciarConversa(None)
            self.aoAtender()
            self._pedir(texto, (tipo, pedido, False))
            return True
        return False

    def _seguimento(self, texto):
        """ "mais alto", "de novo": só valem por causa do comando de antes (a frase sozinha não é um comando)."""
        try:
            return instantaneo.interpretar(texto, self.noNavegador, agora=float("inf")) is None \
                and instantaneo.interpretar(texto, self.noNavegador) is not None
        except Exception:
            return False

    def _doCronometro(self, texto):
        return instantaneo.cronometroLigado() and (instantaneo.interpretar(texto, self.noNavegador) or ("",))[0] == "cronometro"

    def _dormindo(self, texto, agora, comecou=None, sobreposto=False):
        """Uma frase sem o nome, com o agente dormindo. Nada dela é guardado, a não ser que vire comando ou pergunta.
        sobreposto: por cima da resposta dele ("abri o Chrome"). Aí só vale o que completa o pedido ("e o Spotify")."""
        frase = normalizar(texto).strip(" .,!?…")
        if not frase or HESITACAO.fullmatch(frase):
            return
        voz = self.config["voz"]
        try:
            chamada = olhos.emChamada(self.olhar())
        except Exception:
            chamada = False
        if chamada:
            return                                 # numa chamada, a pessoa fala com os outros
        if voz.get("semNome", True):
            # com o cronômetro ligado, "dispara", "registra" e "para" são curtas demais para o Voice ID e não podem esperar pelo nome
            if self._doCronometro(texto) and self._comandoSemModelo(texto, estrito=False, agora=agora):
                return
            if self._completouDormindo(texto, comecou or agora, agora):
                return
        if voz.get("semNome", True) and not sobreposto:
            seguindo = agora - self._ultimoComando < self.SEGUIR      # "mais alto" logo depois de "aumenta o volume"
            if self._vozConfirmada and self._comandoSemModelo(texto, estrito=not seguindo, agora=agora):
                return
            # sem a voz confirmada (curta demais, ou sem Voice ID), logo depois de um comando: só "mais alto", "de novo"...
            if not self._vozConfirmada and seguindo and self._seguimento(texto) and self._comandoSemModelo(texto, estrito=False, agora=agora):
                return
        if sobreposto or not voz.get("perguntarSeEraComigo", True) or not self.sentinela.podePerguntar(agora) or self.agente.ocupado() \
                or self._ensinando is not None or self._ensinandoVoz is not None or (self.fala and self.fala.ocupada()):
            return
        pontos, motivo, ouviuONome = sentinela.pontos(texto, self.nome, self.apelidos, agora - self._fimConversa)
        if pontos < sentinela.PONTOS or not (ouviuONome or self._vozConfirmada):
            return
        self.sentinela.perguntou(texto, agora)
        self.agente.log(f"Achei que era comigo ({motivo}). Perguntei se precisa de mim.", "debug")
        self._falar(sentinela.PERGUNTA)
        self.aoMudar()

    def _respostaAPergunta(self, texto, agora):
        """O que a pessoa disse depois de "Precisa de mim?". Só um "sim" acorda o modelo; o resto é "não"."""
        frase = normalizar(texto).strip(" .,!?…")
        if not frase or HESITACAO.fullmatch(frase):
            return
        sim, pedido = sentinela.respostaSim(texto, self.nome)
        if not sim:
            self.sentinela.recusou(agora)
            self.agente.log("Não era comigo. Volto a dormir.", "debug")
            self.aoMudar()
            return self._dormindo(texto, agora)    # "não, abaixa o volume" ainda pode ser um comando
        original = self.sentinela.aceitou()
        dormia = self.agente.modeloDaConversa == "local" and self.agente.cerebro.repouso.estado == "dormindo"
        self.iniciarConversa(None)
        if dormia:
            self.dizer(ultron.dita("Um instante, estou acordando."))
        self.aoAtender()
        self._pedir(pedido or original)

    def _eventoDoAgente(self, ev):
        if ev[0] == "fala" and ev[1] == "agente" and ev[3] == CHAT_LOCAL \
                and (self.agente.falaPorVoz or self.config["voz"].get("lerEscritas") and not getattr(self.agente, "falaCalada", False)):
            self._ultimo = time.monotonic()
            fluxo = getattr(self.agente, "fluxo", None)
            if getattr(self.agente, "falaPrivada", False):      # do WhatsApp, ou uma senha gerada: as vozes do Edge mandariam para a Microsoft
                if fluxo is not None:
                    fluxo.abandonar()
                return self._falar(ev[4] if self.vozLocal() else SO_FABER, aoFim=self._fim())      # sem "continua": o que faltou iria para o disco
            if fluxo is None:
                return self._falar(ev[4], aoFim=self._fim(), retomavel=True)
            fluxo.terminar(ev[4], self._fim())     # uma parte já foi dita: só o que falta
            if not fluxo.cortada:
                self._dito = normalizar(ev[4])

    def vozLocal(self):
        """A voz escolhida fala neste PC? As outras mandam cada frase para a Microsoft."""
        return motorDaVoz(self.config["voz"].get("fala") or PADRAO_FALA) == "piper"

    def _fim(self):
        """O que rodar quando a fala que começa agora terminar. Só fecha a conversa a que veio depois da despedida: a de antes,
        que a pessoa cortou com o "tchau", também avisa que terminou, e calaria o "Até mais!"."""
        despedida = self._encerrando
        return lambda: self._fimDaFala(despedida)

    def _fimDaFala(self, despedida):
        self._ultimo = time.monotonic()
        if despedida and self._encerrando:
            self.encerrarConversa()

    def _falaMudou(self, falando):
        self._ultimo = time.monotonic()
        self.aoMudar()

    def _vozMudou(self, falando):
        self._ultimo = time.monotonic()
        if falando != self.alguemFalando:
            if falando:
                contexto_agente.falouEm = self._comecouFala = time.monotonic()
                self._diziaAoFalar = self.fala.dizendo if self.fala and self.fala.falando() else None
            self.alguemFalando = falando
            if self.conversando:
                self.aoMudar()

    def _vigiarSilencio(self):
        while not self._fechado.wait(0.5):
            if self.sentinela.pendente and not self.sentinela.esperando(time.monotonic()):
                self.aoMudar()                     # ninguém respondeu "Precisa de mim?": a ilha para de mostrar a pergunta
            if self.conversando and not self.agente.ocupado() and not self.alguemFalando \
                    and not self._falando() and time.monotonic() - self._ultimo > self.SILENCIO:
                self.agente.log("Conversa encerrada por silêncio.", "debug")
                self.encerrarConversa()

    RELIGAR = (3, 30)      # segundos: primeira espera e espera máxima entre as tentativas de voltar a ouvir

    def _escutaCaiu(self, texto):
        """O microfone caiu (desconectado, suspensão, driver). Desliga e tenta voltar sozinho, de tempos em tempos,
        enquanto a voz estiver ligada. Clicar em Desligar voz para as tentativas."""
        self._falhou(f"Parei de ouvir: {texto}. Vou tentar de novo sozinho.")
        threading.Thread(target=self._religar, daemon=True).start()

    def _religar(self):
        self.desligar(lembrar=False)
        if not self._religando.acquire(blocking=False):
            return                         # já há quem esteja tentando
        try:
            espera = self.RELIGAR[0]
            while not self._fechado.wait(espera) and self.config["voz"].get("ligada"):
                if self.escuta is None:
                    self.ligar()
                if self._fechado.wait(min(espera, 4)):
                    return
                # só voltou quando chega som: carregar os modelos pode passar desta espera, e o microfone falhar depois
                while (escuta := self.escuta) is not None and hasattr(escuta, "pronta") and not escuta.pronta.is_set():
                    if self._fechado.wait(0.2):
                        return
                if self.escuta is not None:
                    self.erro = ""
                    self.agente.log("O microfone voltou. Estou ouvindo de novo.", "ok")
                    return self.aoMudar()
                espera = min(espera * 2, self.RELIGAR[1])
        finally:
            self._religando.release()

    def _falhou(self, texto):
        self.erro = texto
        self.agente.log(texto, "erro")
        self.aoMudar()

    def _lembrar(self, **valores):
        if any(self.config["voz"].get(k) != v for k, v in valores.items()):
            self.config["voz"].update(valores)
            self.salvar()
