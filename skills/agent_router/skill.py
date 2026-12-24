# SKILL — agent_router: cria as tarefas em segundo plano e escolhe quem faz cada uma.

import re
import sys
from pathlib import Path

import contexto_agente
from controller.router import DO_CLAUDE
from model.ia import dispensa
from model.lembrancas.memoria import trazParticular

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _comum import controle  # noqa: E402

INSTRUCOES = """Na conversa com quem está neste PC, você é quem conversa. Responda na hora o que for rápido (perguntas,
hora, conta, clima, uma ação simples). Para o que leva vários passos ou demora, chame criarTarefa e avise em uma frase:
a tarefa roda em segundo plano, a conversa continua e o resultado chega sozinho. Não invente o resultado.
Na descricao, escreva tudo o que quem for fazer precisa saber: ele não vê esta conversa.
complexidade, pelo tipo do pedido:
- decisao: pedir conselho, comparar opções ou decidir o que fazer ("devo...?", "qual é melhor para mim?", planejar).
- conteudo: criar textos, roteiros, posts, e-mails, ideias, apresentações.
- complexa: programar, mexer em projetos, pesquisa longa.
- media: resumir ou analisar algo longo.
- simples: várias ações com as suas ferramentas.
decisao e conteudo são trabalho de um modelo mais forte: crie a tarefa, em vez de responder você mesmo.
destino: deixe vazio, a não ser que a pessoa diga quem quer ("pede pro Claude" = claude; ou o nome de outro agente).
prioridade: alta só se ela tiver pressa; baixa se puder ficar para depois.
Os planos e os limites do Gemini, da Groq e do Claude estão em "Planos", nas informações do sistema: responda por ali."""

FERRAMENTAS = [{
    "type": "function",
    "function": {
        "name": "criarTarefa",
        "description": "Põe uma tarefa na pilha, para ser feita em segundo plano enquanto a conversa continua.",
        "parameters": {"type": "object", "properties": {
            "titulo": {"type": "string", "description": "Nome curto, de 2 a 6 palavras."},
            "descricao": {"type": "string", "description": "O pedido completo, com tudo o que é preciso saber."},
            "complexidade": {"type": "string", "enum": ["simples", "media", "complexa", "decisao", "conteudo"]},
            "prioridade": {"type": "string", "enum": ["alta", "normal", "baixa"]},
            "destino": {"type": "string", "description": "Só se a pessoa pediu alguém: claude, forte, agente ou o nome de um agente do servidor."}},
            "required": ["titulo", "descricao", "complexidade"], "additionalProperties": False}}}]


def criarTarefa(titulo, descricao, complexidade="simples", prioridade="normal", destino=""):
    pilha, router = contexto_agente.pilha, contexto_agente.router
    if not contexto_agente.local.get():
        return "Não fiz: só quem está neste PC pode criar tarefas."
    if pilha is None:
        return "Não consegui: a ilha não está aberta."
    pedido = contexto_agente.pedido.get()
    if not destino and re.search(r"\b(pr[oa]|para o|ao|com o|pelo|[ou]|usa|chama) claude\b", pedido, re.I) \
            and not re.search(r"\b(?:n[aã]o|sem|nem|nunca)\b[^.,;?!]{0,25}\bclaude\b", pedido, re.I):
        destino = "claude"               # a pessoa disse quem quer, e o modelo esqueceu de repassar
    escolhido = router.reconhecer(destino)
    if escolhido is None:
        return f"Não conheço o destino '{destino}'. Destinos: " + ", ".join(
            d["id"].removeprefix("servidor:") for d in router.resumo())
    # o modelo local vê as lembranças particulares e pode tê-las posto na tarefa: aí ela é feita neste PC. Para outro agente,
    # a pessoa confere o texto mais abaixo.
    if not contexto_agente.nuvem.get() and not str(escolhido).startswith("servidor:") \
            and trazParticular(f"{titulo} {descricao}", contexto_agente.turno.get().get("pedido", "")):
        escolhido = "agente"
    if escolhido and router.problema(escolhido):
        return f"Não criei: {router.nome(escolhido)} não está disponível ({router.problema(escolhido)}). Ofereça outro destino."
    if complexidade in DO_CLAUDE and not escolhido:
        quem = router.ordem(complexidade)[0]
        if quem == "agente":                # foi o que a pessoa escolheu no painel
            return "Não criei: isso é com você mesmo. Faça agora, sem tarefa."
        fora, nome = router.problema(quem), "o Claude" if quem == "claude" else router.nome(quem)
        if fora and not router.destinos({"pedidoPara": "", "complexidade": complexidade})[:1] == ["forte"]:
            return (f"Não criei: quem faz isso é {nome}, que não está disponível ({fora}). "
                    f"Faça você mesmo agora, curto, e diga à pessoa o que falta para {nome} fazer.")
    if escolhido and str(escolhido).startswith("servidor:"):      # vai como mensagem para outro agente: a pessoa confere antes
        try:
            controle.confirmarEnvio(f"tarefa para {router.nome(escolhido)}: {titulo}",
                                    f"Para: {router.nome(escolhido)}, pelo servidor\n\n{titulo}\n{descricao}")
        except controle.Bloqueado as erro:
            return f"Não criei: {erro}"
    t = dispensa.criarTarefa(pilha, str(titulo), str(descricao), prioridade, complexidade, escolhido,
                             contexto_agente.autor.get() or "", pedido)
    quem = router.destinos(t)
    return f"Tarefa {t['id']} criada" + (f", vai para {router.nome(quem[0])}." if quem else ", mas ninguém está disponível agora.")
