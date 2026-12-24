# CAIXA DO GITHUB — liga o app GitHub (ilha/telas/AppGithub.qml) às notificações e aos repositórios (model/apps/github.py).
# O que a pessoa faz na janela é ordem dela e não abre cartão. É só aqui que o acesso do Jarvis a cada repositório muda.

import threading

from model.apps import github, navegador
from model.email.correio_base import Falhou


class CaixaGithub:
    def __init__(self, ponte, abrir, servico=None):
        """abrir(): abre a janela do app ou a traz para a frente."""
        self.ponte, self.mostrar, self.github = ponte, abrir, servico or github.atual

    def entrou(self, cliente):
        try:
            cliente.enviar("GITHUB_ESTADO", self.github.estado())
        except Falhou as erro:
            cliente.enviar("GITHUB_AVISO", {"texto": f"{erro}.", "nivel": "erro"})

    def _avisar(self, texto, nivel="ok"):
        self.ponte.avisarApps("GITHUB_AVISO", {"texto": texto, "nivel": nivel})

    def _estado(self):
        self.ponte.avisarApps("GITHUB_ESTADO", self.github.estado())

    def receber(self, acao, dados):
        if acao in self.PERMISSOES:            # na ordem dos cliques: o último é o que vale
            self._rodar(self.PERMISSOES[acao], acao, dados)
        elif acao in self.PEDIDOS:
            threading.Thread(target=self._rodar, args=(self.PEDIDOS[acao], acao, dados), daemon=True).start()

    def _rodar(self, fazer, acao, dados):
        try:
            fazer(self, dados)
            if acao in self.PERMISSOES:
                self._estado()
        except Falhou as erro:
            self._avisar(f"{str(erro)[:1].upper()}{str(erro)[1:]}.", "erro")
            self.ponte.avisarApps("GITHUB_FALHOU", {"acao": acao})
        except (KeyError, TypeError, ValueError, AttributeError):
            self._avisar("Não entendi a resposta do GitHub.", "erro")
            self.ponte.avisarApps("GITHUB_FALHOU", {"acao": acao})

    def _ligar(self, d):
        conta = self.github.ligar(d["tipo"], d.get("token"))
        self.ponte.avisarApps("GITHUB_LIGADO", {"tipo": d["tipo"]})
        self._estado()
        self._avisar(f"Token ligado, na conta {conta}.")

    def _notificacoes(self, d):
        pagina = int(d.get("numero") or 1)
        self.ponte.avisarApps("GITHUB_NOTIFICACOES", {**self.github.notificacoes(d.get("soNovas") is True, pagina), "numero": pagina, "pedido": d.get("pedido")})

    def _lida(self, d):
        self.github.lida(d["id"])
        self.ponte.avisarApps("GITHUB_LIDA", {"id": d["id"]})

    def _abrir(self, d):
        if not str(d["pagina"]).startswith("https://github.com/"):
            raise Falhou("daqui só abro páginas do GitHub")
        if aviso := navegador.abrir(d["pagina"]):
            self._avisar(aviso)

    PERMISSOES = {"GITHUB_ACESSO": lambda self, d: self.github.definirAcesso(d["repo"], d["acesso"]),
                  "GITHUB_PERMITIR": lambda self, d: self.github.permitir(d["chave"], d["sim"]),
                  "GITHUB_REMOVER": lambda self, d: self.github.remover(d["tipo"])}
    PEDIDOS = {"GITHUB_LIGAR": _ligar, "GITHUB_NOTIFICACOES": _notificacoes, "GITHUB_LIDA": _lida, "GITHUB_ABRIR": _abrir,
               "GITHUB_REPOS": lambda self, d: self.ponte.avisarApps("GITHUB_REPOS", self.github.repositorios())}
