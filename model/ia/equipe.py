"""Equipe de subagentes para uma tarefa: um gerente planeja, especialistas fazem cada passo, o gerente junta.

Ideias de onde veio:
- CrewAI (processo hierárquico): um gerente divide o trabalho entre agentes com papéis e confere o resultado.
- LangGraph (supervisor): um agente central decide quem age e lê o resultado de cada um.
- Sistema de pesquisa multiagente da Anthropic: cada subagente recebe objetivo, formato da entrega e limites claros
  (pedido vago faz trabalho repetido), e o esforço cresce com a tarefa: pedido simples fica com um agente só.
Diferente deles, aqui é tudo o mesmo modelo (o Qwen local, ou o "forte" do router), um papel de cada vez: o que muda
entre os papéis são as instruções e as ferramentas. Cada especialista começa uma conversa limpa e só vê o seu passo e o
que os anteriores entregaram, o que deixa o contexto curto para um modelo pequeno.
"""
import json
import re

from model.tarefas import Cancelada, chatDa

# As ferramentas de cada papel. "operacao" pode tudo o que uma tarefa comum pode.
PAPEIS = {
    "pesquisa": {
        "nome": "Pesquisa",
        "faz": "procura e confere informação (internet, memória, arquivos, clima, datas, contas)",
        "ferramentas": {"pesquisar", "buscarNaMemoria", "buscarNoDev", "lerArquivo", "listarArquivos", "previsaoDoTempo", "climaTipico",
                        "horaEmCidade", "hoje", "diaDaSemana", "feriadosDoAno", "proximoFeriado",
                        "diferencaEntreDatas", "minhaLocalidade", "buscarCidade", "distanciaEntreCidades", "calcular",
                        "porcentagem", "converterUnidade", "listarApps", "listarAnotacoes", "obterHoraAtual"},
        "regras": "Só procure e relate: não mexa no PC e não mande mensagens. Diga de onde veio cada informação.",
    },
    "operacao": {
        "nome": "Operação",
        "faz": "age no PC: abre apps e sites, clica, digita, salva notas e lembretes",
        "ferramentas": None,
        "regras": "Faça as ações pedidas, uma de cada vez, e confira cada uma. Relate o que fez e o que não deu certo.",
    },
    "decisao": {
        "nome": "Decisão",
        "faz": "compara opções e recomenda uma, com o porquê",
        "ferramentas": {"calcular", "porcentagem", "buscarNaMemoria", "buscarNoDev"},
        "regras": "Pese as opções com o que os passos anteriores trouxeram e com o que sabe da pessoa. "
                  "Recomende uma, diga por quê e o principal risco. Não invente dados que ninguém trouxe.",
    },
    "redacao": {
        "nome": "Redação",
        "faz": "escreve o texto final: mensagem, e-mail, post, roteiro, resumo, documento em PDF",
        "ferramentas": {"contarTexto", "transformarTexto", "criarDocumento"},
        "regras": "Escreva o texto pronto para usar, no tom pedido. Não envie nada para ninguém. "
                  "Só crie um documento se o passo pedir um arquivo ou PDF.",
    },
}
FORA = {"criarTarefa", "mudarTarefa", "iniciarConversa", "encerrarConversa", "abrirSkill"}
MAXIMO_PASSOS = 4

PLANEJAR = """Você é o gerente de uma pequena equipe e vai dividir uma tarefa em passos. Não faça a tarefa.
Especialistas:
{papeis}
Regras:
- Use o menor número de passos que resolve: muita tarefa precisa de um passo só. No máximo {maximo}.
- Cada passo tem um especialista, um objetivo claro e o que ele deve entregar. Ele não vê esta conversa:
  escreva no objetivo tudo o que ele precisa saber (nomes, lugares, datas, preferências).
- Os passos rodam em ordem, e cada um recebe o que os anteriores entregaram.
- pesquisa é só para o que está fora desta conversa (internet, clima, arquivos, memória). Não pesquise o que o pedido
  já diz nem dados pessoais de alguém. Ação no PC (salvar nota, abrir app, digitar) é sempre operacao.
  Um documento ou PDF, quem escreve e salva é a redacao, num passo só.
Exemplos:
- "veja o clima de sábado e domingo, escolha o melhor dia e salve uma nota": pesquisa (clima) → decisao (dia) → operacao (nota)
- "escreva uma mensagem de aniversário para a minha mãe": redacao, um passo só
- "compare dois notebooks e diga qual comprar": pesquisa (preços e fichas) → decisao
Responda só com JSON, sem mais nada:
{{"passos": [{{"papel": "pesquisa", "objetivo": "...", "entrega": "..."}}]}}

Tarefa "{titulo}": {descricao}"""

GERENTE = """
Você é o gerente de uma equipe que faz tarefas em segundo plano para {autor}. Siga o formato pedido."""

PASSO = """
Você é o especialista em {nome} de uma equipe, fazendo em segundo plano um passo da tarefa "{titulo}" para {autor}.
Você {faz}. {regras}
Trabalhe até o fim com as suas ferramentas. Nunca diga que fez algo sem ter usado a ferramenta que faz.
Não faça perguntas: se faltar algo, faça o que der e diga o que faltou."""

JUNTAR = """Você é o gerente da equipe. Os especialistas terminaram a tarefa "{titulo}" para {autor}.
Pedido: {descricao}

{entregas}

Escreva a resposta final para {autor}, sem falar da equipe. Se a redação escreveu um texto, entregue o texto inteiro.
Use o que os especialistas fizeram e não peça mais informação: se algum passo não conseguiu algo, diga o que faltou
em uma frase. Não diga que algo foi feito se nenhum especialista fez."""


def _json(texto):
    texto = re.sub(r"<think>.*?</think>", "", texto or "", flags=re.S)
    m = re.search(r"\{.*\}", texto, re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except ValueError:
        return None


def plano(resposta):
    """Os passos válidos que o gerente devolveu, ou [] se não deu para entender."""
    dados = _json(resposta)
    passos = dados.get("passos") if isinstance(dados, dict) else None
    if not isinstance(passos, list):
        return []
    bons = []
    for p in passos[:MAXIMO_PASSOS]:
        if not isinstance(p, dict):
            continue
        papel = str(p.get("papel", "")).lower().replace("ã", "a").replace("ç", "c").replace("operaçao", "operacao")
        objetivo = str(p.get("objetivo") or "").strip()
        if papel in PAPEIS and objetivo:
            bons.append({"papel": papel, "objetivo": objetivo, "entrega": str(p.get("entrega") or "").strip()})
    return bons


class Equipe:
    def __init__(self, cerebro, conversar):
        """conversar(chat, texto, extra, semFerramentas, rodadas, aoUsarFerramenta) -> resposta.
        O router passa uma que já usa o modelo do destino da tarefa e esquece a conversa depois."""
        self.cerebro, self.conversar = cerebro, conversar

    def _todas(self):
        return {f["function"]["name"] for f in self.cerebro.ferramentas()} | FORA

    def _sem(self, papel):
        permitidas = PAPEIS[papel]["ferramentas"]
        todas = self._todas()
        return FORA if permitidas is None else todas - permitidas

    def executar(self, tarefa, cancelado, aoAndar, rodadas=8):
        titulo, descricao = tarefa["titulo"], tarefa["descricao"]
        autor = tarefa["autor"] or "quem usa este PC"
        chat = chatDa(tarefa)
        aoAndar("Gerente: planejando")
        papeis = "\n".join(f"- {k}: {v['faz']}" for k, v in PAPEIS.items())
        passos = plano(self.conversar(f"{chat}-gerente", PLANEJAR.format(
            papeis=papeis, maximo=MAXIMO_PASSOS, titulo=titulo, descricao=descricao), GERENTE.format(autor=autor),
            self._todas(), 1, None, pensar=True))      # planejar é onde pensar mais compensa
        if not passos:              # não planejou direito: um especialista faz tudo, como uma tarefa comum
            passos = [{"papel": "operacao", "objetivo": descricao, "entrega": "o resultado"}]
        aoAndar("Plano: " + " → ".join(PAPEIS[p["papel"]]["nome"] for p in passos))
        entregas, respostas = [], []
        for n, p in enumerate(passos, 1):
            if cancelado():
                raise Cancelada()
            papel = PAPEIS[p["papel"]]
            rotulo = f"{papel['nome']} ({n}/{len(passos)})"
            aoAndar(f"{rotulo}: {p['objetivo'][:100]}")
            texto = p["objetivo"] + (f"\nEntregue: {p['entrega']}" if p["entrega"] else "")
            if entregas:
                texto += "\n\nO que os passos anteriores entregaram:\n" + "\n\n".join(entregas)
            resposta = self.conversar(
                f"{chat}-{n}", texto,
                PASSO.format(nome=papel["nome"].lower(), titulo=titulo, autor=autor, faz=papel["faz"], regras=papel["regras"]),
                self._sem(p["papel"]), rodadas,
                lambda nome, r, rotulo=rotulo: aoAndar(f"{rotulo} · {nome}: {str(r)[:100]}"))
            respostas.append((resposta or "").strip())
            entregas.append(f"[{papel['nome']}] {p['objetivo']}\n{respostas[-1] or '(nada)'}")
        if len(passos) == 1:
            return respostas[0]
        if cancelado():
            raise Cancelada()
        aoAndar("Gerente: juntando o resultado")
        final = self.conversar(f"{chat}-final", JUNTAR.format(
            titulo=titulo, autor=autor, descricao=descricao, entregas="\n\n".join(entregas)), GERENTE.format(autor=autor),
            self._todas(), 1, None)
        if not (final or "").strip() or final.strip() == "Sem resposta.":   # o gerente falhou: vale o que a equipe fez
            return "\n\n".join(r for r in respostas if r)
        return final
