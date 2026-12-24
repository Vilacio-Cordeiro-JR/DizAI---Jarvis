# PILHA DE TAREFAS — o que o agente tem para fazer, por prioridade, enquanto a conversa continua livre.
#
# Cada tarefa vai para um destino (o próprio agente, um modelo mais forte, o Claude, outro agente do
# servidor: ver router.py). Um destino faz uma tarefa por vez; destinos diferentes trabalham em paralelo.
# Uma tarefa urgente passa na frente das que estão em espera, mas não interrompe a que já começou.
#
# A pilha fica em dados/tarefas.json. Ao reabrir o agente, o que não terminou volta PAUSADO: nada que
# mexe no PC recomeça sozinho.

import threading
import time
from pathlib import Path

from model import arquivo as disco

PRIORIDADES = ("alta", "normal", "baixa")
ABERTAS = ("espera", "trabalhando", "pausada")
GUARDAR = 40          # tarefas terminadas que ficam na lista


class SemDestino(Exception):
    """Este destino não pode ou não quis fazer. A pilha tenta o próximo."""


class Interrompida(Exception):
    """Parou no meio e nenhum outro destino deve seguir por conta própria. O texto inteiro vira o resultado da tarefa, que falhou."""


class Cancelada(Exception):
    """A pessoa parou no meio. aviso: o que dizer a ela. feito: o que já tinha sido feito."""
    aviso, feito = "Parei.", ()


def chatDa(tarefa):
    """O histórico desta execução. Retomada depressa, a tarefa roda de novo antes de a execução antiga perceber: cada uma tem o seu."""
    vez = tarefa.get("vez") or 1
    return f"tarefa-{tarefa['id']}" + (f".{vez}" if vez > 1 else "")


class Pilha:
    """destinos(tarefa) -> lista de destinos a tentar, em ordem.
    executar(tarefa, destino, cancelado, aoAndar) -> texto do resultado (roda numa thread própria)."""

    def __init__(self, destinos, executar, aoMudar=lambda: None, aoTerminar=lambda t: None, arquivo=None):
        self.destinos, self.executar = destinos, executar
        self.aoMudar, self.aoTerminar = aoMudar, aoTerminar
        self.arquivo = Path(arquivo) if arquivo else None
        self.tarefas = []
        self._naoLi = self.arquivo is not None
        self._fechada = False
        self._trava = threading.Condition(threading.RLock())
        self._ler()
        threading.Thread(target=self._distribuir, daemon=True).start()

    # ---- o que a conversa e a ilha pedem ----
    def criar(self, titulo, descricao, prioridade="normal", complexidade="simples", destino="", autor="", pedido="", codigo=None, escritorio=None):
        """codigo: só das tarefas da skill codar, {"pasta", "ler"} (ver claude_local.perguntar).
        escritorio: só das que têm equipe, o que a pessoa aprovou no cartão (ver controller/escritorio.py)."""
        with self._trava:
            t = {"id": max((x["id"] for x in self.tarefas), default=0) + 1, "titulo": titulo.strip()[:80] or "Tarefa",
                 "descricao": descricao.strip(), "prioridade": prioridade if prioridade in PRIORIDADES else "normal",
                 "complexidade": complexidade, "pedidoPara": destino, "autor": autor, "pedido": pedido,
                 "estado": "espera", "destino": "", "recusas": [], "andamento": "", "resultado": "", "criada": time.time(),
                 **({"codigo": codigo} if codigo else {}), **({"escritorio": escritorio} if escritorio else {})}
            self.tarefas.append(t)
            self._mudou()
            return dict(t)

    def mudar(self, id, acao):
        """acao: pausar, retomar, cancelar ou uma prioridade. Devolve None ou o motivo de não ter feito."""
        with self._trava:
            t = self._achar(id)
            if t is None:
                return f"não existe a tarefa {id}."
            if t["estado"] not in ABERTAS:
                return f"a tarefa {t['id']} já acabou ({t['estado']})."
            if acao in PRIORIDADES:
                t["prioridade"] = acao
            elif acao == "cancelar":
                t["estado"] = "cancelada"
            elif acao == "pausar":
                t["estado"] = "pausada"          # em andamento, para no próximo passo
            elif acao == "retomar":
                if t["estado"] == "pausada":
                    t.update(estado="espera", recusas=[], andamento="")
            else:
                return f"não conheço a ação '{acao}'."
            self._mudou()

    def ver(self, id):
        with self._trava:
            t = self._achar(id)
            return dict(t) if t else None

    def lista(self):
        """Abertas primeiro (trabalhando, depois na ordem em que serão feitas), terminadas por último."""
        with self._trava:
            ordem = {"trabalhando": 0, "espera": 1, "pausada": 2}
            return [dict(t) for t in sorted(self.tarefas, key=lambda t: (
                ordem.get(t["estado"], 3), PRIORIDADES.index(t["prioridade"]) if t["estado"] in ABERTAS else 0,
                t["id"] if t["estado"] in ABERTAS else -t["id"]))]

    def trabalhando(self):
        with self._trava:
            return sum(t["estado"] == "trabalhando" for t in self.tarefas)

    def limpar(self):
        with self._trava:
            self.tarefas = [t for t in self.tarefas if t["estado"] in ABERTAS]
            self._mudou()

    def acordar(self):
        """Um destino pode ter voltado (login, conexão): olhar a fila de novo."""
        with self._trava:
            self._trava.notify_all()

    def fechar(self):
        with self._trava:
            self._fechada = True
            self._gravar()
            self._trava.notify_all()

    # ---- por dentro ----
    def _achar(self, id):
        try:
            return next((t for t in self.tarefas if t["id"] == int(id)), None)
        except (TypeError, ValueError):
            return None

    def _distribuir(self):
        while True:
            with self._trava:
                if self._fechada:
                    return
                ocupados = {t["destino"] for t in self.tarefas if t["estado"] == "trabalhando"}
                fila = sorted((t for t in self.tarefas if t["estado"] == "espera"),
                              key=lambda t: (PRIORIDADES.index(t["prioridade"]), t["id"]))
                comecou = False
                for t in fila:
                    try:
                        opcoes = [d for d in self.destinos(dict(t)) if d not in t["recusas"]]
                    except Exception as erro:            # a fila não morre por causa de uma tarefa
                        opcoes, t["andamento"] = [], f"Não consegui escolher quem faz: {type(erro).__name__}: {erro}"
                    if not opcoes:
                        self._acabar(t, "falhou", t["andamento"] or "Nenhum destino disponível para esta tarefa.")
                        comecou = True
                    elif opcoes[0] not in ocupados:
                        # vez: se ela foi pausada e retomada depressa, a execução antiga para, e só a nova segue
                        t.update(estado="trabalhando", passos=t.get("passos") or [] if opcoes[0] == t["destino"] else [],
                                 destino=opcoes[0], andamento="", vez=t.get("vez", 0) + 1)
                        threading.Thread(target=self._fazer, args=(t, opcoes[0]), daemon=True).start()
                        self._mudou()
                        comecou = True
                    if comecou:
                        break
                if not comecou:
                    self._trava.wait()

    def _fazer(self, t, destino):
        vez = t["vez"]
        cancelado = lambda: self._fechada or t["estado"] != "trabalhando" or t["vez"] != vez  # noqa: E731

        def andar(texto):
            if not cancelado():
                t["andamento"] = str(texto)[:200]
                t["passos"] = [*t["passos"], t["andamento"]][-12:]
                self._contar()
        try:
            resultado = self.executar(dict(t), destino, cancelado, andar)
        except Cancelada as erro:
            with self._trava:
                if not cancelado():              # parou sem ninguém ter mandado: sem isto, ficaria "trabalhando" para sempre
                    self._acabar(t, "falhou", erro.aviso)
            return self.acordar()
        except Interrompida as erro:
            with self._trava:
                if not cancelado():
                    self._acabar(t, "falhou", str(erro))
            return
        except Exception as erro:      # tenta o próximo destino; sem outro, a tarefa falha com este motivo
            with self._trava:
                if not cancelado():
                    t["recusas"].append(destino)
                    t.update(estado="espera", andamento=f"{destino}: {erro}"[:200])
                    self._mudou()
            return
        with self._trava:
            if not cancelado():
                self._acabar(t, "pronta", resultado or "Feito.")
            self._trava.notify_all()

    def _acabar(self, t, estado, resultado):
        t.update(estado=estado, resultado=str(resultado), andamento="")
        velhas = [x for x in self.tarefas if x["estado"] not in ABERTAS][:-GUARDAR]
        self.tarefas = [x for x in self.tarefas if x not in velhas]
        self._mudou()
        threading.Thread(target=self.aoTerminar, args=(dict(t),), daemon=True).start()

    def _mudou(self):
        self._gravar()
        self._trava.notify_all()
        self._contar()

    def _contar(self):
        """Um erro de quem mostra as tarefas não para a fila nem a tarefa."""
        try:
            self.aoMudar()
        except Exception:
            pass

    def _gravar(self):
        if not self.arquivo:
            return
        self._ler()
        if self._naoLi:              # ainda travado: a próxima mudança tenta de novo, e nada vai por cima das tarefas salvas
            return
        try:
            disco.gravar(self.arquivo, self.tarefas, indent=1)
        except OSError:
            pass

    def _ler(self):
        """Uma vez só. As tarefas criadas enquanto o arquivo estava travado ficam, e as lidas ganham outro número se ele repetir."""
        if not self._naoLi:
            return
        try:
            lidas = disco.ler(self.arquivo, [], lambda d: isinstance(d, list))
        except OSError:
            return
        self._naoLi = False
        usados, antigas = {t["id"] for t in self.tarefas}, []
        for t in (x for x in lidas if isinstance(x, dict)):
            t = {"titulo": "Tarefa", "descricao": "", "complexidade": "simples", "pedidoPara": "", "autor": "", "pedido": "", "destino": "",
                 "andamento": "", "resultado": "", "criada": 0, **t, "recusas": t.get("recusas") or []}
            if not isinstance(t.get("id"), int) or t["id"] in usados:
                t["id"] = max((i for i in (*usados, *(x.get("id") for x in lidas if isinstance(x, dict))) if isinstance(i, int)), default=0) + 1
            usados.add(t["id"])
            if t.get("prioridade") not in PRIORIDADES:
                t["prioridade"] = "normal"
            if t.get("estado", "espera") in ABERTAS:
                t.update(estado="pausada", destino="", andamento="O agente foi fechado antes de terminar.")
            antigas.append(t)
        self.tarefas = antigas + self.tarefas
