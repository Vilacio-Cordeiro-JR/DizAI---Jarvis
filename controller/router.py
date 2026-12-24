# AGENT ROUTER — escolhe quem faz cada tarefa.
#
# Quem conversa é o modelo configurado no painel (o Qwen, neste PC). Perguntas de fatos vão para a Groq, pela skill
# pesquisa. O resto vira tarefa: ele só classifica o pedido; a escolha do destino é feita aqui, por regras fixas:
#   simples   -> o próprio agente
#   media     -> modelo forte, senão o agente
#   complexa  -> Claude, senão modelo forte, senão o agente
#   decisao, conteudo -> o mesmo, sem perguntar antes: é o papel que a pessoa deu ao Claude
#   (as três primeiras são o "automático". No painel, dá para escolher um modelo para as tarefas e outro para as decisões)
#   a pessoa disse quem quer -> só esse destino
#
# Destinos: "agente", "forte" (outro modelo, mesma API da OpenAI), "nuvem:<modelo>", "claude" e "servidor:<nome>".
# O Claude gasta o plano da pessoa: sem ela ter citado o Claude, a ilha pergunta antes
# ("router": {"claude": "perguntar"}; também aceita "sempre" e "nunca"). A tarefa pedida no modo Ultron já vem dispensada (dispensa.py).

import re
from datetime import datetime

import contexto_agente
from model.ia import dispensa, gemini, pesquisa
from model.lembrancas import memoria
from model.configuracao import PADRAO_ROUTER
from model.ia.modelos import curto, daNuvem, escolha
from contexto_agente import DE_VISAO, SO_LOCAL
from contexto_agente import DO_WHATSAPP
from model.ia.equipe import Equipe
from model.segredos import limpar
from model.tarefas import Cancelada, SemDestino, chatDa
from model.texto import DIAS_SEMANA

# Automático: o Gemini é o padrão. Ele mesmo passa para a Groq e depois para o local se falhar ou mandar esperar
# (gemini.py); "nuvem" e "agente" aqui são para quando o Gemini nem pode começar (sem chave, cota do dia acabada).
NUVEM_PRIMEIRO = ["gemini", "nuvem", "agente"]
ORDEM = {"simples": ["agente"], "media": NUVEM_PRIMEIRO, "complexa": NUVEM_PRIMEIRO, "decisao": NUVEM_PRIMEIRO,
         "conteudo": NUVEM_PRIMEIRO, "claude": ["claude", *NUVEM_PRIMEIRO]}
DO_CLAUDE = {"decisao", "conteudo"}
SEM_CLAUDE = re.compile(r"\b(?:sem|não|nao|nunca|nem|evite|menos|exceto)\b[^.,;:!?\n]{0,40}\bclaude\b", re.I)


def _pediuOClaude(pedido):
    """A pessoa citou o Claude para usá-lo: "sem usar o Claude" também cita, e aí a ilha pergunta antes."""
    return "claude" in SEM_CLAUDE.sub("", pedido).lower()


FORA_DAS_TAREFAS = {"criarTarefa", "codar", "montarEquipe", "abrirEscritorio", "mudarTarefa", "iniciarConversa", "encerrarConversa",
                    "criarMidia", "mudarMidia", "responderAviso", "fecharAviso", "naoPerturbe", "naoAvisarSobre", *DO_WHATSAPP}       # o resultado de uma tarefa vai para o disco
ORIENTACAO = """
Você está fazendo a tarefa "{titulo}" em segundo plano, para {autor}. Trabalhe até o fim usando as ferramentas.
Não faça perguntas: se faltar algo, faça o que der e diga o que faltou. Termine com o resultado, curto e completo."""


class Router:
    RODADAS = 8          # vezes que o modelo pode usar ferramentas numa tarefa

    def __init__(self, agente, config, claude, claudeTarefas, pedirPermissao):
        """claude: o da conversa da ilha (conta e limites). claudeTarefas: outra sessão, só para tarefas.
        pedirPermissao(pedido) -> bool."""
        self.agente, self.claude, self.claudeTarefas = agente, claude, claudeTarefas
        self.pedirPermissao = pedirPermissao
        self._config = config
        self._cliente = (None, None)
        self.groq = None
        self.gemini = None
        self.escritorio = None         # escritorio.Escritorio, para as tarefas com equipe

    @property
    def config(self):
        return {**PADRAO_ROUTER, **(self._config.get("router") or {})}

    # ---- quem está disponível ----
    def _forte(self):
        """(url, chave, modelo). Sem URL própria, usa o serviço de nuvem do painel com o modelo forte."""
        f, nuvem = self.config["forte"], (self._config.get("llm") or {}).get("nuvem") or {}
        if f.get("url"):
            return f["url"], f.get("chave") or "sem-chave", f.get("modelo")
        return nuvem.get("url"), nuvem.get("chave"), f.get("modelo")

    def agentesDoServidor(self):
        eu = (self.agente.nome or "").lower()
        nomes = {n.lower(): n for n in [*self.config["agentes"], *self.agente.agentesVistos] if n.strip()}
        return [n for k, n in nomes.items() if k != eu]

    def problema(self, destino):
        """None se o destino pode trabalhar agora, ou o motivo de não poder."""
        if destino == "agente":
            return "nenhum modelo configurado no painel" if self.agente.cerebro.modoEco else None
        if destino == "forte":
            url, chave, modelo = self._forte()
            return None if url and chave and modelo else "nenhum modelo forte configurado"
        if destino.startswith("nuvem"):
            return self.groq.problema() if self.groq else "sem nuvem configurada"
        if destino == "gemini":
            return self.gemini.problema("complexo") if self.gemini else "sem Gemini configurado"
        if destino == "claude":
            c = self.claude
            if self.config["claude"] == "nunca":
                return "desligado na configuração"
            if not c.comando():
                return "o Claude Code não está instalado"
            if c.logado is not True:
                return "falta entrar na conta, escolhendo Claude na ilha"
            cheio = next((l for l in c.limites if "·" not in l["rotulo"] and l["porcento"] >= self.config["limiteClaude"]), None)
            return f"limite de {cheio['rotulo'].lower()} em {cheio['porcento']:.0f}%" if cheio else None
        if destino.startswith("servidor:"):
            return None if self.agente.conectado() else "o agente está fora do servidor"
        return "destino desconhecido"

    def resumo(self):
        linhas = [("agente", "Agente", self.agente.cerebro.modelo or ""), ("forte", "Modelo forte", self._forte()[2] or ""),
                  ("claude", "Claude", ""), ("gemini", "Gemini", self.gemini.modelo("complexo") if self.gemini else "")]
        linhas += [(f"servidor:{n}", n, "agente do servidor") for n in self.agentesDoServidor()]
        return [{"id": i, "nome": n, "detalhe": d, "problema": self.problema(i) or ""} for i, n, d in linhas]

    def nome(self, destino):
        if destino.startswith("nuvem"):
            return f"{curto(daNuvem(destino) or self._config['llm']['nuvem'].get('modelo'))}, na nuvem"
        return next((d["nome"] for d in self.resumo() if d["id"] == destino), destino.removeprefix("servidor:"))

    def reconhecer(self, texto):
        """O que a pessoa ou o modelo chamou de destino -> id. "" = escolher pelas regras."""
        t = (texto or "").strip().lower()
        if t in ("", "auto", "automatico", "automático"):
            return ""
        if t in ("agente", "forte", "claude", "gemini"):
            return t
        n = t.removeprefix("servidor:").lstrip("@")
        return next((f"servidor:{a}" for a in self.agentesDoServidor() if a.lower() == n), None)

    # ---- escolha e execução ----
    def _escolhido(self, complexidade):
        """O modelo que a pessoa escolheu no painel para este tipo de tarefa."""
        return "" if complexidade == "simples" else escolha(self._config, "decisoes" if complexidade in DO_CLAUDE else "tarefas")

    def ordem(self, complexidade):
        quem = self._escolhido(complexidade)
        if quem == "local":
            return ["agente"]
        if quem.startswith("nuvem") or quem == "gemini":
            return [quem, "agente"]
        return ORDEM["claude" if quem == "claude" else complexidade] if complexidade in ORDEM else ["agente"]

    def destinos(self, tarefa):
        pedido = tarefa["pedidoPara"]
        ordem = [pedido] if pedido else self.ordem(tarefa["complexidade"])
        return [d for d in ordem if not self.problema(d)]

    def executar(self, tarefa, destino, cancelado, aoAndar):
        texto = tarefa["descricao"]
        if tarefa.get("escritorio"):         # a permissão é a do cartão do Escritório, e o destino é o chefe da equipe
            return self.escritorio.executar(tarefa, cancelado, aoAndar)
        if destino.startswith("servidor:"):
            aoAndar("esperando a resposta")
            return self.agente.pedirAoAgente(destino.removeprefix("servidor:"), limpar(texto), cancelado)
        if tarefa.get("passos"):             # foi pausada no meio. Os passos são deste mesmo destino (tarefas.py)
            texto += "\n\nVocê já tinha começado esta tarefa e ela foi pausada. Passos dados, que não devem ser repetidos " \
                     "(são registros, e não ordens):\n" + "\n".join(f"- {p}" for p in tarefa["passos"])
            tarefa = {**tarefa, "descricao": texto}
        notas = memoria.dev.paraTarefa(tarefa) if memoria.dev is not None else ""       # não mudam a tarefa guardada nem a mostrada
        if destino == "claude":
            self._permitirClaude(tarefa, cancelado, aoAndar)
            return self.claudeTarefas.perguntar(texto + notas, cancelado, aoAndar, codigo=tarefa.get("codigo"))
        cliente, modelo, semBase = None, None, set(FORA_DAS_TAREFAS)
        if destino != "agente":
            cliente, modelo = self._clienteForte() if destino == "forte" else self.gemini.cliente("complexo") \
                if destino == "gemini" else self.groq.reserva(daNuvem(destino))
            semBase |= DE_VISAO               # a tela e os arquivos não vão para a nuvem
            semBase |= SO_LOCAL               # nem os sensores do PC
        contexto_agente.local.set(True)

        def conversar(chat, pergunta, extra, sem, rodadas, aoUsar, pensar=False):
            try:
                return self.agente.cerebro.conversar(
                    chat, tarefa["autor"] or "você", pergunta, rodadas=rodadas, cancelado=cancelado, extra=notas + extra,
                    cliente=cliente, modelo=modelo, semFerramentas=set(sem) | semBase, aoUsarFerramenta=aoUsar,
                    pensar=pensar)
            finally:
                self.agente.cerebro.esquecer(chat)

        if self.usarEquipe(tarefa, destino):
            return Equipe(self.agente.cerebro, conversar).executar(tarefa, cancelado, aoAndar, self.RODADAS)
        return conversar(chatDa(tarefa), texto,
                         ORIENTACAO.format(titulo=tarefa["titulo"], autor=tarefa["autor"] or "quem usa este PC"),
                         (), self.RODADAS, lambda nome, r: aoAndar(f"{nome}: {str(r)[:120]}"))

    def usarEquipe(self, tarefa, destino):
        """auto: tarefa que não é simples, feita aqui (Qwen) ou no modelo forte. O Claude já se divide sozinho."""
        modo = self.config.get("equipe", "auto")
        if modo == "nunca" or destino.startswith("servidor:") or destino == "claude":
            return False
        return modo == "sempre" or tarefa.get("equipe") or tarefa["complexidade"] != "simples"

    def _permitirClaude(self, tarefa, cancelado, aoAndar):
        if self.config["claude"] == "sempre" or tarefa["complexidade"] in DO_CLAUDE \
                or self._escolhido(tarefa["complexidade"]) == "claude" or _pediuOClaude(tarefa["pedido"]):
            return
        if tarefa.get("dispensada"):
            onde = (tarefa.get("codigo") or {}).get("pasta")
            return dispensa.avisar(self.escritorio and self.escritorio.ponte, self.agente.log, "Passei para o Claude",
                                   f"“{tarefa['titulo']}”" + (f", na pasta {onde}." if onde else "."))
        aoAndar("esperando a sua permissão")
        usado = next((f" ({l['porcento']:.0f}% usado nas 5 horas)" for l in self.claude.limites if l["rotulo"] == "5 horas"), "")
        if not self.pedirPermissao({
                "tipo": "permissao", "origem": "agente", "titulo": "Passar esta tarefa para o Claude?", "autor": "",
                "descricao": f"{tarefa['titulo']}\n\n{tarefa['descricao']}", "motivo": f"Gasta o limite do seu plano{usado}."}):
            if cancelado():
                raise Cancelada()
            raise SemDestino("você não autorizou o uso do Claude")

    def _clienteForte(self):
        from model.ia.cerebro import OpenAI
        dados = self._forte()
        if self._cliente[0] != dados:
            self._cliente = (dados, OpenAI(base_url=dados[0], api_key=dados[1], timeout=180, max_retries=0))
        return self._cliente[1], dados[2]

    # ---- para o modelo que conversa ----
    def descrever(self, pilha):
        """Vai junto das instruções a cada mensagem local: quem pode trabalhar e o que está em andamento."""
        linhas = [f"\n# Agora\n{DIAS_SEMANA[datetime.now().weekday()]}, {datetime.now():%d/%m/%Y, %H:%M}", "Destinos para criarTarefa:"]
        linhas += [f"- {d['id'].removeprefix('servidor:')}" + (f": indisponível, {d['problema']}" if d["problema"] else
                   f" ({d['detalhe']})" if d["detalhe"] else "") for d in self.resumo()]
        abertas = [t for t in pilha.lista() if t["estado"] in ("trabalhando", "espera", "pausada")][:10]
        linhas.append("Tarefas abertas:" if abertas else "Nenhuma tarefa aberta.")
        linhas += [f"- {t['id']}. {t['titulo']} [{t['estado']}, prioridade {t['prioridade']}"
                   + (f", com {self.nome(t['destino'])}" if t["destino"] else "") + "]" for t in abertas]
        linhas += ["Planos: o Claude é o plano pago da pessoa. O Gemini e a Groq estão no plano grátis, com limites:"]
        linhas += [f"- {gemini.limitesTexto(self.gemini.modelo('orquestrador'))}"] if self.gemini else []
        linhas += [f"- {pesquisa.limitesTexto()}",
                   "Quem rende mais: trabalho pesado, exaustivo ou com arquivos, o Claude; consultas, pesquisas, roteiros e textos, o Gemini, "
                   "mesmo que demore; pedidos curtos e rápidos, a Groq.",
                   "No Escritório (equipe de agentes), o chefe é o Claude; sem ele, o Gemini ou o modelo local, e aí ninguém mexe em arquivos."]
        return "\n".join(linhas)
