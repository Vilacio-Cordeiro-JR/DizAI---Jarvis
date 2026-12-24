# AVISOS — a fila do que chegou de fora (por enquanto, do Claude Code) e espera a pessoa decidir o que fazer.
#
# Cada aviso fica em dados/avisos.json: novo (a pessoa ainda não ouviu), contado, resolvido ou ignorado. Um aviso da mesma conversa de
# um que ainda está aberto é juntado a ele. Aqui também ficam o "não me incomode" e os assuntos de que ela não quer saber.
# Quem decide o que é importante e chama a pessoa é controller/assistente.py.

import re
import threading
import time
from pathlib import Path

from model import arquivo as disco
from model.segredos import limpar
from model.texto import semAcento

ABERTOS = ("novo", "contado")
ESTADOS = (*ABERTOS, "resolvido", "ignorado")
ATE_MANDAR = -1             # silêncio sem hora para acabar
# palavras de uma regra que não dizem o assunto: "não me avise sobre a conversa do DizAI" é só "dizai"
SEM_ASSUNTO = set("a o as os um uma de da do das dos em no na nos nas e ou que quando se sobre com para pra por isso ele ela "
                  "aviso avisos conversa conversas projeto tarefa coisa coisas assunto me mais".split())
SEM_PROBLEMA = re.compile(r"\b(?:sem|nenhum|nenhuma|zero|0)\s+(?:erros?|falhas?|bloqueios?|errors?|failures?)\b")
PROBLEMA = re.compile(r"\b(?:erros?|falh(?:a|as|ou|aram|ei)|bloque\w+|travou|travad[oa]|quebr(?:ou|ad[oa])|nao (?:consegui|deu|foi possivel)|preciso (?:de|que) voce"
                      r"|errors?|failed|failure|blocked)\b")


def parecePrecisarDaPessoa(texto):
    """A regra fixa, para quando o modelo local não pode julgar: fala de erro, falha ou bloqueio, ou termina com uma pergunta."""
    t = SEM_PROBLEMA.sub(" ", semAcento(texto))
    return bool(PROBLEMA.search(t)) or "?" in t[-200:]


def _palavras(regra):
    return [p for p in re.findall(r"\w+", semAcento(regra)) if p not in SEM_ASSUNTO]


class Avisos:
    MAXIMO = 60                          # avisos guardados: os fechados saem primeiro
    MAX_TEXTO, MAX_TITULO = 2000, 160

    def __init__(self, arquivo, log=lambda t, n="": None, relogio=time.time):
        self.arquivo, self.log, self.relogio = Path(arquivo), log, relogio
        self._trava = threading.RLock()
        self._itens, self._regras, self._silencio, self._proximo, self._li = [], [], 0, 1, False
        try:
            self._ler()
        except OSError as erro:
            self.log(f"Os avisos guardados estão travados ({erro}). Tento de novo no próximo.", "erro")

    # ---- arquivo ----
    @staticmethod
    def _conferir(d):
        for i in d["itens"]:
            i["id"] + 0, i["vezes"] + 0, i["hora"] + 0, i["origem"] + i["conversa"] + i["tipo"] + i["titulo"] + i["texto"] + i["resumo"], i["critico"]
            if i["estado"] not in ESTADOS:
                return False
        return d["silencio"] + 0 is not None and all(_palavras(r) for r in d["regras"]) and d["proximo"] > max((i["id"] for i in d["itens"]), default=0)

    def _ler(self):
        """Uma vez só. OSError se o arquivo está travado: o que chegar enquanto isso fica na memória e entra depois do que estava guardado."""
        if self._li:
            return
        d = disco.ler(self.arquivo, {"itens": [], "regras": [], "silencio": 0, "proximo": 1}, self._conferir, lambda erro, voltou: self.log(
            "A fila de avisos estava quebrada. " + ("Voltei à cópia anterior." if voltou else "Começo sem ela."), "erro"))
        self._li = True
        for n, i in enumerate(self._itens):
            i["id"] = d["proximo"] + n
        self._itens, self._proximo = d["itens"] + self._itens, d["proximo"] + len(self._itens)
        self._regras = d["regras"] + [r for r in self._regras if r not in d["regras"]]
        self._silencio = self._silencio or d["silencio"]

    def _gravar(self):
        try:
            self._ler()                  # ainda travado: nada vai por cima do que estava guardado
            disco.gravar(self.arquivo, {"itens": self._itens, "regras": self._regras, "silencio": self._silencio, "proximo": self._proximo})
        except OSError as erro:
            self.log(f"Não gravei os avisos: {erro}", "erro")

    # ---- a fila ----
    def entrar(self, origem, conversa, tipo, titulo, texto, pasta="", critico=None):
        """Guarda o aviso e devolve uma cópia. critico None: ainda não julgado."""
        novo = {"tipo": str(tipo)[:40], "titulo": limpar(" ".join(str(titulo).split()))[:self.MAX_TITULO], "pasta": str(pasta)[:80],
                "texto": limpar(str(texto))[:self.MAX_TEXTO], "resumo": "", "critico": critico, "hora": self.relogio(), "estado": "novo"}
        origem, conversa = str(origem)[:40], str(conversa)[:80]
        with self._trava:
            barrado = self.barrado(f"{origem} {novo['titulo']} {novo['pasta']} {novo['texto']}")
            item = None if barrado or not conversa else next((i for i in self._itens if i["estado"] in ABERTOS and (i["origem"], i["conversa"]) == (origem, conversa)), None)
            if item:
                item.update(novo, vezes=item["vezes"] + 1)
            else:
                item = {"id": self._proximo, "origem": origem, "conversa": conversa, "vezes": 1, **novo, **({"estado": "ignorado"} if barrado else {})}
                self._proximo += 1
                self._itens.append(item)
                while len(self._itens) > self.MAXIMO:
                    self._itens.remove(next((i for i in self._itens if i["estado"] not in ABERTOS), self._itens[0]))
            self._gravar()
            return dict(item)

    def abertos(self):
        """Os importantes primeiro e, entre eles, os mais recentes. "importante" já vale para os que ninguém julgou ainda."""
        with self._trava:
            itens = [{**i, "importante": parecePrecisarDaPessoa(i["texto"]) if i["critico"] is None else i["critico"]}
                     for i in self._itens if i["estado"] in ABERTOS]
        return sorted(itens, key=lambda i: (not i["importante"], -i["hora"]))

    def ver(self, id):
        with self._trava:
            return next((dict(i) for i in self._itens if i["id"] == id), None)

    def julgar(self, aviso, critico, resumo):
        """aviso: o que foi julgado. Se chegou mais coisa na mesma conversa enquanto isso, o julgamento não vale."""
        self._mudar([aviso], critico=bool(critico), resumo=limpar(" ".join(str(resumo).split()))[:200])

    def contar(self, avisos):
        """A pessoa ouviu estes. O que chegou depois, na mesma conversa, continua novo."""
        self._mudar([a for a in avisos if a["estado"] == "novo"], estado="contado")

    def _mudar(self, avisos, **campos):
        versoes = {(a["id"], a["vezes"]) for a in avisos}
        with self._trava:
            achados = [i for i in self._itens if (i["id"], i["vezes"]) in versoes and i["estado"] in ABERTOS]
            for i in achados:
                i.update(campos)
            if achados:
                self._gravar()

    def fechar(self, ids, estado):
        """estado: resolvido ou ignorado. Devolve os que fechou."""
        with self._trava:
            achados = [i for i in self._itens if i["id"] in ids and i["estado"] in ABERTOS]
            for i in achados:
                i["estado"] = estado
            if achados:
                self._gravar()
            return [dict(i) for i in achados]

    # ---- o que a pessoa não quer ----
    def silenciar(self, minutos):
        """0: volta a avisar. ATE_MANDAR: até a pessoa pedir para voltar."""
        with self._trava:
            self._silencio = self.relogio() + 60 * minutos if minutos > 0 else minutos
            self._gravar()

    def emSilencio(self):
        with self._trava:
            return self._silencio == ATE_MANDAR or self.relogio() < self._silencio

    def regras(self):
        with self._trava:
            return list(self._regras)

    def naoAvisar(self, assunto):
        """Os avisos abertos que falam disso também saem da fila. Devolve quantos."""
        assunto = " ".join(str(assunto).split())[:120]
        if not _palavras(assunto):
            raise ValueError("falta dizer o assunto")
        with self._trava:
            if assunto not in self._regras:
                self._regras.append(assunto)
            saem = [i for i in self._itens if i["estado"] in ABERTOS and self.barrado(f"{i['origem']} {i['titulo']} {i['pasta']} {i['texto']}")]
            for i in saem:
                i["estado"] = "ignorado"
            self._gravar()
            return len(saem)

    def voltarAAvisar(self, assunto):
        """Tira as regras sobre o assunto. Devolve as que saíram."""
        palavras = set(_palavras(assunto))
        with self._trava:
            saem = [r for r in self._regras if palavras & set(_palavras(r))]
            self._regras = [r for r in self._regras if r not in saem]
            if saem:
                self._gravar()
            return saem

    def barrado(self, texto):
        """Alguma regra fala disto? Todas as palavras do assunto têm de estar no texto, no singular ou no plural."""
        texto = semAcento(texto)
        with self._trava:
            return any(all(re.search(rf"\b{re.escape(p.rstrip('s') or p)}s?\b", texto) for p in _palavras(r)) for r in self._regras)
