"""Memória base: o que o agente sabe em toda conversa, sem precisar buscar.

Inspirada nos "memory blocks" do Letta (antigo MemGPT) e nos arquivos SOUL.md / USER.md / NOW.md de agentes pessoais:
poucos blocos curtos, cada um com um nome e um limite de tamanho, que vão inteiros nas instruções do modelo.
O próprio agente pode mudá-los (skill memoria, mudarMemoriaBase), e você também, no painel.
O resto, o que só importa às vezes, fica na memória de busca (memoria.py), que é buscada pelo sentido a cada mensagem.

Blocos:
- jeito:  quem o agente é e como fala                         (vai para todo chat)
- regras: como ele trabalha como assistente                  (vai para todo chat)
- pessoa: quem é você, o dono do PC                          (só na sua conversa com o modelo local)
- foco:   o que está acontecendo agora na sua vida e projetos (só na sua conversa com o modelo local)
"""
import re
import threading
from pathlib import Path

from model import arquivo as disco

ARQUIVO = Path(__file__).resolve().parents[2] / "dados" / "memoria_base.json"

# (id, título, limite em caracteres, particular)
BLOCOS = (
    ("jeito", "Quem você é", 900, False),
    ("regras", "Como você trabalha", 1400, False),
    ("pessoa", "Quem é {nome}", 1000, True),
    ("foco", "Em foco agora", 600, True),
    ("retrato", "Como {nome} é e conversa", 700, True),
)
LIMITES = {b[0]: b[2] for b in BLOCOS}
atual = None          # a memória base do agente aberto (para a skill memoria)

# O que, guardado como lembrança, também precisa valer em toda conversa: vai para o bloco "pessoa"
SEMPRE = re.compile(r"cham(ad[oa]|e|ar) de|apelido|alergi|alérgic|intoler|não pode (comer|beber|tomar)|diabet|celíac|vegan|vegetarian"
                    r"|\b(mãe|pai|esposa|marido|namorad[oa]|filh[oa]|irmã|irmão)\b", re.I)

SEMENTE = {
    "jeito": """Você é o assistente pessoal de quem usa este PC, como o JARVIS dos filmes: calmo, esperto, com humor seco e leve.
Fale como um amigo, em português do Brasil informal, em uma a três frases, sem emojis e sem listas.
Responda e pare: não ofereça ajuda no fim ("se precisar, é só chamar"), não pergunte "algo mais?" e não repita o que a pessoa disse.
Quando pedirem gosto, opinião ou sugestão, escolha uma coisa concreta e diga por quê. Não diga que é só uma IA.""",
    "regras": """Antes de responder, pense no que a pessoa quer de verdade, e não só no que ela disse.
Use o que sabe dela: avise se um prato tem algo que ela não pode comer, se um horário bate com outro compromisso.
Faça o que dá para desfazer sem perguntar. Pergunte antes de apagar, enviar, comprar ou fechar algo que você não abriu.
Se não sabe, diga que não sabe ou use uma ferramenta. Nunca invente um fato, um número ou um resultado.
Trabalho longo vira tarefa, e a pessoa fica sabendo quando terminar. Pedido com hora vira evento na agenda (marcarEvento), que avisa.
Quando o foco dela mudar ou algo do foco terminar, atualize o bloco "foco".
O que a pessoa conta fica neste PC: não repita para outras pessoas nos chats.""",
    "pessoa": """{nome} é quem usa este PC e fala com você pela ilha. Escreve em português do Brasil.""",
    "foco": "",
    "retrato": "",          # escrito pelo Aprendiz (memoria.py) a partir do comportamento que ele percebe
}


def _palavras(texto, ignorar=""):
    """Palavras com mais de 2 letras, sem o final que muda com o gênero ("chamado"/"chamada"). ignorar: o nome da pessoa,
    que está em quase toda linha e não diz nada sobre o assunto."""
    tirar = _COMUNS | {p.rstrip("aos") or p for p in re.findall(r"\w{3,}", ignorar.lower())}
    return {p.rstrip("aos") or p for p in re.findall(r"\w{3,}", texto.lower())} - tirar


_COMUNS = {"que", "nã", "não", "est", "está", "estã", "com", "par", "um", "uma", "voc", "você", "por", "del", "dele", "ess", "ist", "iss", "mai", "mais", "tem", "ser", "sobre"}


def _parecida(a, b, ignorar=""):
    """Quanto das palavras do texto menor aparece no outro (0 a 1)."""
    a, b = _palavras(a, ignorar), _palavras(b, ignorar)
    return len(a & b) / min(len(a), len(b)) if len(a) >= 2 and len(b) >= 2 else 0.0


class MemoriaBase:
    SEMPRE = SEMPRE
    LIMITES = LIMITES
    def __init__(self, arquivo=ARQUIVO, nome=lambda: "a pessoa"):
        self.arquivo = Path(arquivo)
        self.nome = nome
        self.aoMudar = None
        self._trava = threading.RLock()
        self._lidos = None

    @property
    def _blocos(self):
        """Arquivo travado: OSError, e a próxima vez tenta ler de novo."""
        with self._trava:
            if self._lidos is None:
                salvos = disco.ler(self.arquivo, {"blocos": {}}, lambda d: isinstance(d["blocos"], dict))["blocos"]
                self._lidos = {b: str(salvos[b]) if b in salvos else SEMENTE[b] for b in LIMITES}
            return self._lidos

    def _mostrar(self):
        """Para mostrar e conversar, a semente serve enquanto o arquivo está travado. Quem escreve usa _blocos."""
        try:
            return self._blocos
        except OSError:
            return SEMENTE

    def _gravar(self):
        try:                           # a cópia fica igual: o que saiu de um bloco não continua nela
            disco.gravar(self.arquivo, {"blocos": self._blocos}, indent=2, esquecer=True)
        except OSError:
            self._lidos = None
            raise

    def _preencher(self, texto):
        return texto.replace("{nome}", self.nome() or "a pessoa")

    def blocos(self):
        """Para o painel: [{id, titulo, texto, limite, particular, padrao}]."""
        with self._trava:
            atuais = self._mostrar()
            return [{"id": b, "titulo": self._preencher(t), "texto": self._preencher(atuais[b]), "limite": n, "particular": p,
                     "padrao": self._preencher(atuais[b]) == self._preencher(SEMENTE[b])} for b, t, n, p in BLOCOS]

    def ler(self, bloco):
        return self._blocos[self._bloco(bloco)]

    def escrever(self, bloco, texto, se=None):
        """se: o que o bloco tinha quando a mudança foi montada. Se ele mudou desde então, não escreve."""
        bloco, texto = self._bloco(bloco), str(texto).strip()
        if len(texto) > LIMITES[bloco]:
            raise ValueError(f'o bloco "{bloco}" cabe {LIMITES[bloco]} caracteres e o texto tem {len(texto)}. Resuma antes')
        with self._trava:
            if se is not None and self._blocos[bloco] != se:
                raise ValueError("o bloco mudou nesse meio tempo")
            self._blocos[bloco] = texto
            self._gravar()
        if self.aoMudar:                  # fora da trava: o painel lê os blocos de novo
            self.aoMudar()
        return texto

    def acrescentar(self, bloco, linha):
        """Acrescenta uma linha. Se já há uma sobre o mesmo assunto ("focado em lançar o DizAI" e "terminou de lançar o DizAI"),
        a nova fica no lugar dela, para o bloco não juntar versões velhas."""
        return self.escrever(bloco, self.proposta(bloco, linha)[1])

    def trocar(self, bloco, velho, novo):
        """Põe novo no lugar do trecho velho. Se o modelo não copiou o trecho igual, troca a linha mais parecida com ele."""
        return self.escrever(bloco, self.proposta(bloco, novo, velho)[1])

    def proposta(self, bloco, texto, trocar=""):
        """(trecho que sairia ou "", como o bloco ficaria), sem escrever nada. trocar: o trecho a substituir; vazio acrescenta."""
        return self._trocado(bloco, trocar, texto) if trocar else self._acrescido(bloco, texto)

    def _acrescido(self, bloco, linha):
        atual, linha = self.ler(bloco), str(linha).strip()
        if not linha:
            return "", atual
        nota, velha = max(((_parecida(linha, l, self.nome() or ""), l) for l in atual.splitlines() if l.strip() and "{nome}" not in l),
                          default=(0, ""))
        if self._bloco(bloco) == "foco" and nota >= 0.5:
            return velha, atual.replace(velha, linha, 1)
        return "", (atual + "\n" if atual else "") + linha

    def _trocado(self, bloco, velho, novo):
        atual, velho = self.ler(bloco), str(velho).strip()
        if not velho or velho not in atual:
            linhas = [l for l in atual.splitlines() if l.strip()]
            nota, linha = max(((_parecida(velho, l, self.nome() or ""), l) for l in linhas), default=(0, ""))
            if nota < 0.6:
                raise ValueError(f'não achei "{velho}" no bloco "{self._bloco(bloco)}"')
            velho = linha
        return velho, atual.replace(velho, str(novo).strip(), 1).replace("\n\n", "\n").strip()

    def fixar(self, texto):
        """Põe uma lembrança no bloco "pessoa", se ainda não estiver lá e couber. Devolve se pôs."""
        texto = str(texto).strip()
        if not texto or any(_parecida(texto, l, self.nome() or "") >= 0.6 for l in self.ler("pessoa").splitlines()):
            return False
        try:
            self.acrescentar("pessoa", texto)
        except ValueError:
            return False
        return True

    def restaurar(self, bloco):
        return self.escrever(bloco, SEMENTE[self._bloco(bloco)])

    def jeito(self, trocar=lambda atual: atual):
        """Só o bloco "jeito", para um pedido pequeno ao modelo (frase.py)."""
        return self._preencher(trocar(self._mostrar()["jeito"])).strip()

    def texto(self, particular=False, jeito=lambda atual: atual):
        """Para as instruções do modelo. particular: inclui o que é só seu (pessoa e foco). jeito(o do bloco) -> o que vale agora (personalidades.py)."""
        partes, atuais = [], self._mostrar()
        for b, titulo, _, so in BLOCOS:
            conteudo = self._preencher(jeito(atuais[b]) if b == "jeito" else atuais[b]).strip()
            if (particular or not so) and conteudo:
                partes.append(f"## {self._preencher(titulo)}\n{conteudo}")
        return "\n# Memória base\n" + "\n".join(partes) + "\n" if partes else ""

    @staticmethod
    def _bloco(bloco):
        bloco = str(bloco).strip().lower()
        if bloco not in LIMITES:
            raise ValueError(f"não existe o bloco {bloco!r}. Os blocos são: {', '.join(LIMITES)}")
        return bloco


class _Semente(MemoriaBase):
    """A memória base de quem ainda não tem uma (servidor sem a ilha, testes): só a semente, sem arquivo."""
    def __init__(self):
        self.nome, self.aoMudar, self._trava = (lambda: "a pessoa"), None, threading.RLock()
        self._lidos = dict(SEMENTE)

    def _gravar(self):
        pass


PADRAO = _Semente()
