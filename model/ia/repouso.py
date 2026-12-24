# STAND-BY — o modelo local só fica na memória enquanto alguém precisa dele.
#
# Carregado, o Qwen ocupa uns 5 GB da placa de vídeo. Aqui ele é descarregado quando fica uns minutos sem uso (o tempo se
# escolhe no painel) e volta quando chamam o agente (por voz, escrevendo, pelo servidor ou por uma tarefa).
# No modo Nuvem não há o que descarregar, e tudo isto fica desligado.
#
# Com um jogo ou outro programa pesado na placa de vídeo (placa.py), o estado é "pausado": o modelo é descarregado e
# não volta até o programa fechar. Enquanto isso, quem conversa é a Groq (Cerebro.reserva).

import contextlib
import threading
import time

from model.ia import modelo_local


class Repouso:
    ESPERA = 600         # segundos sem uso até descarregar. Carregar de novo leva uns 10 s
    RENOVAR = 5          # segundos parado até avisar o Ollama para não descarregar por conta própria
    OLHAR = 5            # de quantos em quantos segundos confere se há um jogo na placa

    def __init__(self, aquecer=modelo_local.preparar, descarregar=modelo_local.descarregar,
                 placa=None):
        self.placa = placa                  # placa.Placa, ou None para não olhar
        self.programa = ""                  # quem está usando a placa, no estado "pausado"
        self._aquecer, self._descarregar = aquecer, descarregar
        self.estado = ""                    # "" (nuvem), "dormindo", "acordando", "acordado" ou "pausado"
        self.aoMudar = lambda: None
        self.segurar = lambda: False        # True = não dormir agora (conversa por voz aberta)
        self.log = lambda texto, nivel="info": None
        self._alvo = None
        self._usos, self._ate, self._uso = 0, 0.0, 0.0
        self._renovar = False
        self._pronto = threading.Event()
        self._trava = threading.RLock()
        self._fechado = threading.Event()
        self._vigia = None

    def configurar(self, alvo):
        """alvo: (url, modelo) do modelo local, ou None."""
        with self._trava:
            if alvo == self._alvo:
                return
            antigo, estava = self._alvo, self.estado
            self._alvo, self.estado, self.programa = alvo, "dormindo" if alvo else "", ""
            if alvo and not self._vigia:
                self._vigia = threading.Thread(target=self._vigiar, daemon=True)
                self._vigia.start()
        if antigo and estava in ("acordado", "acordando"):
            threading.Thread(target=self._soltar, args=(antigo,), daemon=True).start()
        self.aoMudar()

    def acordar(self):
        """Começa a carregar, sem esperar. Devolve True se estava dormindo."""
        with self._trava:
            self._ate = time.monotonic() + self.ESPERA
            if self.estado != "dormindo":
                return False
            self.estado, alvo = "acordando", self._alvo
            self._pronto = pronto = threading.Event()
        self.aoMudar()

        def rodar():
            inicio, erro = time.monotonic(), None
            try:
                self._aquecer(*alvo)
            except Exception as e:          # quem pediu recebe o erro da própria chamada ao modelo
                erro = e
            with self._trava:
                vale = alvo == self._alvo
                if vale:
                    self.estado = "dormindo" if erro else "acordado"
                    self._ate = time.monotonic() + self.ESPERA
            if not vale and not erro:       # trocaram de modelo enquanto este carregava: ninguém mais o tiraria da placa
                self._soltar(alvo)
            self.log(f"O modelo local não carregou: {erro}" if erro else
                     f"Agente acordado em {time.monotonic() - inicio:.0f} s.", "erro" if erro else "ok")
            pronto.set()
            self.aoMudar()
        threading.Thread(target=rodar, daemon=True).start()
        return True

    @contextlib.contextmanager
    def usando(self):
        """Em volta de cada uso do modelo: acorda, espera carregar e não deixa dormir no meio."""
        with self._trava:                   # junto com a conta: um jogo que chegue agora espera esta resposta
            fora = not self._alvo or self.estado == "pausado"
            self._usos += not fora
        if fora:
            yield
            return
        try:
            self.acordar()
            self._pronto.wait(300)
            yield
        finally:
            with self._trava:
                self._usos -= 1
                self._uso = time.monotonic()
                self._ate = self._uso + self.ESPERA
                self._renovar = True

    def esperar(self, segundos):
        """Muda quanto tempo o modelo fica carregado sem uso."""
        with self._trava:
            self.ESPERA = segundos
            self._ate = min(self._ate, time.monotonic() + segundos)

    def _vigiar(self):
        olhou = 0.0
        while not self._fechado.wait(min(1, self.ESPERA / 3)):
            if self.placa and self._alvo and time.monotonic() - olhou >= self.OLHAR:
                olhou = time.monotonic()
                self._conferirPlaca(self.placa.ocupadaPor())
            self._manter()
            with self._trava:
                if self.estado != "acordado" or self._usos or time.monotonic() < self._ate or self.segurar():
                    continue
                # com a trava: quem chamar agora espera descarregar e carrega de novo
                self._soltar(self._alvo)
                self.estado = "dormindo"
            self.log("Agente em stand-by: memória e placa de vídeo liberadas.")
            self.aoMudar()

    def _manter(self):
        """Cada resposta faz o Ollama marcar a saída do modelo para dali a 5 minutos. Aqui o prazo volta a ser o nosso."""
        with self._trava:
            if not self._renovar or self.estado != "acordado" or self._usos or time.monotonic() - self._uso < self.RENOVAR:
                return
            self._renovar, alvo = False, self._alvo
        try:                                # sem a trava: com o Ollama pendurado, quem chamasse o agente ficaria preso aqui
            self._aquecer(*alvo)            # já carregado: volta na hora
        except Exception as erro:
            self.log(f"Não consegui manter o modelo carregado: {erro}", "debug")
        if alvo != self._alvo:              # trocaram de modelo enquanto isso
            self._soltar(alvo)

    def _conferirPlaca(self, programa):
        with self._trava:
            if programa and self.estado != "pausado":
                if self._usos or self.estado == "acordando":
                    return                  # termina a resposta que começou; confere de novo daqui a pouco
                if self.estado == "acordado":
                    self._soltar(self._alvo)
                self.estado, self.programa = "pausado", programa
                aviso = f"{programa} está usando a placa de vídeo: modelo local em pausa."
            elif not programa and self.estado == "pausado":
                self.estado, self.programa = "dormindo", ""
                aviso = "Placa de vídeo livre: o modelo local volta quando chamarem."
            else:
                return
        self.log(aviso)
        self.aoMudar()

    def _soltar(self, alvo):
        try:
            self._descarregar(*alvo)
        except Exception as erro:
            self.log(f"Não consegui descarregar o modelo: {erro}", "debug")

    def fechar(self):
        self._fechado.set()
        if self.estado in ("acordado", "acordando"):
            self._soltar(self._alvo)
