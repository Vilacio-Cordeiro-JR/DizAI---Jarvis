# CAIXA DO NAVEGADOR — liga o navegador de dentro da ilha (ilha/janela_navegador.py) ao agente.
# O agente só manda abrir um endereço: não lê a página, não clica nela e não sabe o que a pessoa visita.

import threading

from model.apps import navegador
from model.email.correio_base import Falhou


class CaixaNavegador:
    def __init__(self, ponte, abrir, podeAbrir, aberta, avisar):
        """abrir(): mostra a janela. podeAbrir(): ela pode aparecer na ilha? aberta(): o processo dela está vivo? avisar(texto): um recado na ilha."""
        self.ponte, self._abrir, self.podeAbrir, self.aberta, self.avisar = ponte, abrir, podeAbrir, aberta, avisar
        self._trava = threading.Lock()
        self._paginas, self._pronta = [], False       # os endereços que esperam a janela se ligar

    def abrir(self, url=""):
        """False se quem deve abrir é o Edge."""
        viva = self.aberta()
        if not viva and not self.podeAbrir():
            return False
        with self._trava:
            self._pronta = self._pronta and viva
            if url:
                self._paginas.append(url)
        self._abrir()
        self._mandar()
        return True

    def saiu(self):
        with self._trava:
            self._pronta = False

    def _mandar(self):
        with self._trava:
            paginas = self._paginas if self._pronta else []
            if paginas:
                self._paginas = []
            for url in paginas:
                self.ponte.avisarApps("NAVEGADOR_ABRIR", {"url": url})

    def receber(self, acao, dados):
        if acao == "NAVEGADOR_PRONTO":
            with self._trava:
                self._pronta = True
            self._mandar()
        elif acao == "NAVEGADOR_EDGE":                 # a pessoa pediu: a página, ou só o Edge
            try:
                aviso = navegador.noEdge(str(dados.get("url") or ""))
            except Falhou as erro:
                aviso = f"Não abri no Edge: {erro}."
            if aviso:
                self.avisar(aviso)
