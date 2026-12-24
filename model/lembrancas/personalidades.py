"""PERSONALIDADES — quem o agente é, por relógio. Cada estilo do relógio (controller/relogio.py) aponta para uma daqui:

  jarvis   a de sempre. O texto dela é o bloco "jeito" da memória base (memoria_base.py), e não fica guardado aqui.
  ultron   o mordomo arrogante. Além do texto, liga o modo dele: humor, voz, marca nas lembranças (ultron.py).
  outras   as que a pessoa cria no painel, na aba Memória: um nome, um texto e, se quiser, a palavra que a acorda.

Sem relógio na tela vale a jarvis. A personalidade só aparece na conversa de quem está neste PC; quem fala pelo servidor ouve a de sempre.
"""
import re
import threading
from pathlib import Path

from model import arquivo as disco
from model.lembrancas import ultron
from model.texto import semAcento

ARQUIVO = Path(__file__).resolve().parents[2] / "dados" / "personalidades.json"
JARVIS, ULTRON = "jarvis", "ultron"
FIXAS = {JARVIS: {"nome": "Jarvis", "texto": "", "chamada": ""},            # chamada vazia = o nome da aba Voz
         ULTRON: {"nome": "Ultron", "texto": ultron.JEITO, "chamada": "Ultron"}}
NOME, TEXTO, CHAMADA, QUANTAS = 30, 3000, 30, 20         # os limites, em caracteres, e quantas a pessoa pode criar

atual = None                     # as Personalidades do agente aberto (controlador_ilha.py)
ativa = lambda: JARVIS           # noqa: E731  o painel troca pela do relógio (controller/relogio.py: personalidade)


class Personalidades:
    def __init__(self, arquivo=ARQUIVO):
        self.arquivo = Path(arquivo)
        self.aoMudar = None
        self._trava = threading.RLock()
        self._lidas = None

    @property
    def _dados(self):
        """{id: {nome, texto, chamada}}: as criadas, e a Ultron se foi mudada. Arquivo travado: OSError, e a próxima vez tenta de novo."""
        with self._trava:
            if self._lidas is None:
                salvas = disco.ler(self.arquivo, {"personalidades": {}}, lambda d: isinstance(d["personalidades"], dict))["personalidades"]
                self._lidas = {id: {k: str(p.get(k) or "") for k in ("nome", "texto", "chamada")} for id, p in salvas.items()
                               if id != JARVIS and isinstance(p, dict)}
            return self._lidas

    def _todas(self):
        """Com o arquivo travado, só as fixas: nunca atrapalha a conversa."""
        try:
            return {**FIXAS, **self._dados}
        except OSError:
            return dict(FIXAS)

    def _gravar(self, novas):
        """Grava e só depois vale. Se não gravou, fica como estava."""
        disco.gravar(self.arquivo, {"personalidades": novas}, indent=2, esquecer=True)
        self._lidas = novas

    def lista(self):
        """Para o painel: [{id, nome, texto, chamada, fixa, padrao, limite}], a Jarvis e a Ultron primeiro. O texto da Jarvis vem vazio: é o bloco "jeito"."""
        with self._trava:
            return [{"id": id, **p, "fixa": id in FIXAS, "padrao": FIXAS.get(id) == p, "limite": TEXTO} for id, p in self._todas().items()]

    def ver(self, id):
        """A personalidade, ou a Jarvis se ela não existe mais."""
        todas = self._todas()
        return {"id": id, **todas[id]} if id in todas else {"id": JARVIS, **FIXAS[JARVIS]}

    def _conferir(self, id, nome, texto, chamada):
        nome, texto, chamada = " ".join(str(nome or "").split()), str(texto or "").strip(), " ".join(str(chamada or "").split())
        if not nome or not texto:
            raise ValueError("falta o nome" if not nome else "falta dizer como ela é e como fala")
        for valor, limite, o in ((nome, NOME, "o nome"), (texto, TEXTO, "o texto"), (chamada, CHAMADA, "a palavra que acorda")):
            if len(valor) > limite:
                raise ValueError(f"{o} cabe {limite} caracteres e tem {len(valor)}")
        if chamada and len(re.sub(r"\W+", "", chamada)) < 3:
            raise ValueError("a palavra que acorda precisa de pelo menos 3 letras")
        if any(outro != id and semAcento(p["nome"]) == semAcento(nome) for outro, p in self._todas().items()):
            raise ValueError(f"já existe uma personalidade chamada {nome}")
        return {"nome": nome, "texto": texto, "chamada": chamada}

    def adicionar(self, nome, texto, chamada=""):
        """Cria e devolve o id."""
        with self._trava:
            dados = self._dados                    # travado: OSError, para não gravar por cima do que não leu
            if sum(id not in FIXAS for id in dados) >= QUANTAS:
                raise ValueError(f"cabem {QUANTAS} personalidades. Apague uma antes")
            nova = self._conferir(None, nome, texto, chamada)
            base = id = re.sub(r"\W+", "_", semAcento(nova["nome"])).strip("_") or "personalidade"
            n = 1
            while id in FIXAS or id in dados:
                n += 1
                id = f"{base}_{n}"
            self._gravar({**dados, id: nova})
        self._mudou()
        return id

    def editar(self, id, nome=None, texto=None, chamada=None):
        """None = fica como está. O nome da Ultron não muda, e o texto da Jarvis se muda na memória base."""
        with self._trava:
            dados = self._dados
            velha = {**FIXAS, **dados}.get(id)
            if velha is None or id == JARVIS:
                raise ValueError("a personalidade Jarvis se muda no bloco \"Quem você é\"" if id == JARVIS else "essa personalidade não existe mais")
            nova = self._conferir(id, velha["nome"] if nome is None or id in FIXAS else nome, velha["texto"] if texto is None else texto,
                                  velha["chamada"] if chamada is None else chamada)
            igual = id in FIXAS and {**FIXAS[id], "texto": FIXAS[id]["texto"].strip()} == nova         # voltou a ser a padrão
            self._gravar({**{k: v for k, v in dados.items() if k != id}, **({} if igual else {id: nova})}
                         if id in FIXAS else {**dados, id: nova})
        self._mudou()

    def restaurar(self, id=ULTRON):
        with self._trava:
            self._gravar({k: v for k, v in self._dados.items() if k != id or id not in FIXAS})
        self._mudou()

    def apagar(self, id):
        """Os relógios que a usavam voltam para a padrão deles (controller/relogio.py)."""
        with self._trava:
            if id in FIXAS:
                raise ValueError("a Jarvis e a Ultron não se apagam")
            if id not in self._dados:
                raise ValueError("essa personalidade não existe mais")
            self._gravar({k: v for k, v in self._dados.items() if k != id})
        self._mudou()

    def _mudou(self):
        if self.aoMudar:                  # fora da trava: o painel lê a lista de novo
            self.aoMudar()


PADRAO = Personalidades()
PADRAO._lidas = {}                        # sem a ilha (servidor, testes): só as fixas, sem ler o arquivo


def quem():
    """A personalidade que vale agora: {id, nome, texto, chamada}."""
    return (atual or PADRAO).ver(ULTRON if ultron.ligado() else ativa())


def jeito(doBloco, influencia=0):
    """O bloco "jeito" das instruções. doBloco: o da memória base (a Jarvis). influencia: o que o uso do Ultron deixou (ultron.nivel)."""
    p = quem()
    return p["texto"] if p["id"] == ULTRON else ultron.comInfluencia(p["texto"] or doBloco, influencia)


def noClaude():
    """O que a conversa da ilha com o Claude leva de quem o agente é agora. Vazio na Jarvis: lá ele sempre falou do jeito dele."""
    p = quem()
    return f"\n\nNesta conversa, a sua personalidade é esta (as ferramentas citadas que você não tem, ignore):\n{p['texto']}" if p["texto"] else ""


def chamada():
    """A palavra que acorda o agente agora, ou "" para o nome da aba Voz."""
    return quem()["chamada"]
