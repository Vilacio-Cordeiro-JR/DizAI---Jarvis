# FALA AO VIVO — diz as frases de uma resposta que o modelo ainda está escrevendo (as que model/ia/aovivo.py já conferiu).
#
# No fim chega a resposta inteira, a mesma que aparece na ilha: terminar() compara com o que já foi dito e fala só o que falta.
# Se a resposta mudou no caminho (veio quebrada, ou dizia que fez sem ter feito), fala a nova, pulando só o começo que for igual.
# Se a pessoa cortou, nada mais sai: a voz continua calada mesmo que o modelo ainda mande frases.

import threading

from .fala import MAX_FALADO, frases, limpar

RESTO = "O resto está escrito na ilha."


class FalaAoVivo:
    def __init__(self, fala, aoDizer=lambda texto, primeira: None, aoFim=None):
        """fala: voz/fala.Fala.  aoDizer(texto, primeira): o que foi mandado para a voz agora, para o filtro de eco.
        aoFim(): quando a resposta inteira terminar de ser dita."""
        self._fala, self._aoDizer, self._aoFim = fala, aoDizer, aoFim
        self._aberta = None
        self._cru = ""             # o que já saiu do texto que o modelo está escrevendo agora, como ele escreveu
        self._base = ""            # um começo que já foi mandado para a voz antes do modelo (retomar de onde parou)
        self._ditas = []           # todas as frases já mandadas para a voz nesta resposta
        self._seguindo = None      # o modelo recomeçou: quantas das primeiras frases ele já repetiu, sem serem ditas de novo
        self._tamanho = 0
        self._cheia = False        # passou de MAX_FALADO: o resto fica só na ilha
        self.cortada = self.acabou = False
        self._trava = threading.RLock()

    # ---- quem escreve (a thread do cérebro) ----
    def comecar(self, texto):
        """Diz isto antes do que o modelo escrever. A resposta final começa com este texto."""
        self._base = texto.rstrip() + " "
        self._cru = self._base
        self._por(texto)

    def rodada(self):
        """O modelo vai escrever de novo, ou uma ferramenta vai rodar: solta a vez de falar."""
        with self._trava:
            self._cru = self._base
            self._seguindo = 0 if self._ditas else None
            if self._aberta:
                self._aberta.fechar()
                self._valer()
                self._aberta = None

    def trecho(self, texto):
        with self._trava:
            self._cru += texto
            self._por(texto)

    def terminar(self, resposta, aoFim=None):
        """A resposta inteira está pronta: diz o que falta e fecha. aoFim: no lugar do que foi dado na criação."""
        with self._trava:
            if self.acabou:
                return
            self.acabou, self._aoFim = True, aoFim or self._aoFim
            self._valer()
            if self.cortada:
                return
            if self._cru and resposta.startswith(self._cru):
                self._por(resposta[len(self._cru):])
            else:
                self._seguindo = 0
                self._por(resposta)
            if self._aberta:
                self._aberta.fechar(self._aoFim)
            elif self._aoFim:
                self._aoFim()

    def abandonar(self):
        """Não vai haver mais nada: libera a voz para a próxima fala."""
        with self._trava:
            self.acabou = True
            if self._aberta:
                self._aberta.fechar()

    # ---- quem corta (a thread da escuta) ----
    def cortar(self):
        """A pessoa falou por cima, ou fechou a conversa. True se a resposta ainda estava sendo escrita e já tinha começado a sair."""
        with self._trava:
            if not self.dizendo():
                return False               # o que se ouve é de antes: esta resposta ainda vai ser dita
            self.cortada = True
            return True

    def dizendo(self):
        """Já mandou algo para a voz, e a resposta ainda não acabou de ser escrita?"""
        return bool(self._ditas) and not self.acabou and not self.cortada

    # ---- por dentro ----
    def _valer(self):
        if self._aberta and not self._fala.vale(self._aberta):
            self.cortada = True            # calaram a voz por outro caminho (trocar de voz, desligar)

    def _por(self, texto):
        with self._trava:
            self._valer()
            texto = "" if self.cortada or self._cheia else limpar(texto)
            novas = frases(texto)
            if not novas:
                return
            cabem = []
            for frase in novas:
                if self._seguindo is not None and self._seguindo < len(self._ditas) and frase == self._ditas[self._seguindo]:
                    self._seguindo += 1
                    continue
                self._seguindo = None
                self._tamanho += len(frase) + 1
                if frase == RESTO or self._tamanho > MAX_FALADO and self._ditas + cabem:
                    self._cheia = True
                    cabem.append(RESTO)
                    break
                cabem.append(frase)
            if not cabem:
                return
            novas, texto, primeira = cabem, " ".join(cabem), not self._ditas
            self._ditas += novas
            self._aoDizer(texto, primeira)
            if self._aberta is None:
                self._aberta = self._fala.abrir()
            self._aberta.por(texto)
