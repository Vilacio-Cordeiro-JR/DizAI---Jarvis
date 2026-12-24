# SKILL — memoria: guardar, procurar e esquecer o que o agente sabe sobre quem usa este PC (memoria.py).
# Só vale na conversa local: quem fala com o agente pelo servidor não lê nem muda essa memória.
# Com a conversa ou a tarefa num modelo da nuvem (contexto_agente.nuvem), as lembranças particulares e os blocos particulares da
# memória base não aparecem em resultado nem em erro, e mudar ou apagar o que já existe pede confirmação no PC.

import sys
from pathlib import Path

import contexto_agente

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _comum import controle, lembrancas  # noqa: E402
from model.lembrancas import memoria
from model.lembrancas import memoria_base
from model.lembrancas import memoria_curta
from model.ia.skills import parametros as _p

INSTRUCOES = """Quando a pessoa pedir para você lembrar algo sobre ela, a vida ou os gostos dela, sem data e hora
("lembra que eu sou alérgico a camarão"), use guardarNaMemoria. O que tem data e hora é marcarEvento, que avisa.
Se ela pedir para esquecer algo, use esquecer. Para "o que você sabe sobre mim?", use buscarNaMemoria.
O que ela conta de si no meio da conversa, sem pedir para lembrar, você aprende sozinho depois: só responda à conversa,
sem dizer que guardou. Só diga "guardei" se chamou guardarNaMemoria nesta mensagem.
A memória base (nas instruções) vale em toda conversa. Mude com mudarMemoriaBase, e não com guardarNaMemoria:
- como a pessoa quer ser chamada, alergias, saúde e família próxima: bloco pessoa;
- um jeito novo de você agir ("a partir de agora...", "para de..."): bloco jeito ou regras;
- o que ela está fazendo agora ("essa semana tô focado em..."): bloco foco. Quando ela contar que terminou, tire com trocar.
Escreva sempre com o nome de verdade da pessoa, que está no bloco pessoa.
"Voltando àquele assunto", "onde paramos?": se o que foi dito não está mais à vista, use buscarNaConversa e retome dali."""

QUANDO = (r"lembr|esquec|memoria|sabe sobre mim|sabe de mim|guarda que|grava que|sou alergic|a partir de agora|daqui pra frente"
          r"|para de |pare de |nunca mais|focad|foco|essa semana|esta semana|seu jeito|me cham|terminei|acabei|conclui|lancei|entreguei"
          r"|voltando|aquele assunto|onde (?:a gente )?par(?:amos|ou)|(?:a gente |nos )?estav(?:a|amos) falando|e importante|e importantes")   # palavras que ligam esta skill


def guardarNaMemoria(texto, tipo="fato", particular=False):
    nuvem = contexto_agente.nuvem.get()
    try:
        item, como = lembrancas.guardar(memoria.atual, texto, tipo, particular)
    except lembrancas.ERROS as erro:
        return f"Não fiz: {erro}."
    fixou = memoria_base.atual is not None and memoria_base.SEMPRE.search(item["texto"]) and memoria_base.atual.fixar(item["texto"])
    if nuvem:            # o modelo só fica sabendo que guardou: nem que já havia uma parecida, nem o que ela dizia
        return "Guardei na memória."
    if fixou:
        return f"Guardei na memória base, que vale em toda conversa: {item['texto']}"
    return f"Guardei na memória (#{item['id']}): {item['texto']}" + (" (substituiu uma lembrança parecida)" if como == "atualizada" else "")


def buscarNaMemoria(consulta):
    return lembrancas.buscar(memoria.atual, consulta)


def buscarNaConversa(assunto):
    """Só o chat em que a pessoa está: o que foi dito ao modelo local não aparece para o da nuvem."""
    if not contexto_agente.local.get() or memoria_curta.atual is None:
        return "Não fiz: só vale na conversa com quem está neste PC."
    return memoria_curta.atual.procurar(contexto_agente.chatId.get(), assunto) or "Nada nesta conversa fala disso. Pergunte à pessoa, ou use buscarNaMemoria."


def esquecer(consulta):
    return lembrancas.esquecer(memoria.atual, consulta)


def _mudarBaseDaNuvem(b, bloco, texto, trocar):
    """Um bloco particular não volta para o modelo, nem por erro: o que deu errado nele fica só neste PC."""
    particular = next((p for id, _, _, p in memoria_base.BLOCOS if id == str(bloco).strip().lower()), False)
    try:
        antes = b.ler(bloco)
        sai, novo = b.proposta(bloco, texto, trocar)
        if sai:
            controle.confirmarMemoria(f"mudar a memória base ({bloco})", f"Tirar: {sai}\n\nPôr: {texto or '(nada)'}")
        b.escrever(bloco, novo, se=antes)
    except (OSError, ValueError, controle.Bloqueado) as erro:
        if particular:
            return "Não fiz: a mudança não foi aceita. Diga à pessoa que ela pode mudar esse bloco no painel, em Memória."
        raise ValueError(str(erro).rstrip(".")) from erro
    return f'Pronto, mudei o bloco "{bloco}".' if particular else f'Bloco "{bloco}" agora diz:\n{novo}'


def mudarMemoriaBase(bloco, texto, trocar=""):
    try:
        if not contexto_agente.local.get():
            raise PermissionError("a memória base só muda na conversa com quem está neste PC")
        if memoria_base.atual is None:
            raise RuntimeError("a memória base está desligada")
        b = memoria_base.atual
        if contexto_agente.nuvem.get():
            return _mudarBaseDaNuvem(b, bloco, texto, trocar)
        novo = b.trocar(bloco, trocar, texto) if trocar else b.acrescentar(bloco, texto)
    except (PermissionError, RuntimeError, OSError, ValueError) as erro:
        return f"Não fiz: {erro}."
    return f'Bloco "{bloco}" agora diz:\n{novo}'


FERRAMENTAS = [
    {"type": "function", "function": {"name": "guardarNaMemoria",
        "description": "Guarda um fato duradouro sobre a pessoa (quem ela é, gostos, rotina, projetos, pessoas próximas) para lembrar em outras conversas.",
        "parameters": _p({"texto": {"type": "string", "description": "Frase curta e completa, ex.: Ana é alérgica a camarão."},
                          "tipo": {"type": "string", "enum": list(memoria.TIPOS)},
                          "particular": {"type": "boolean", "description": "true se for saúde, família, dinheiro, documento ou algo íntimo."}}, ["texto"])}},
    {"type": "function", "function": {"name": "buscarNaMemoria", "description": "Procura o que você lembra sobre um assunto.",
        "parameters": _p({"consulta": {"type": "string"}}, ["consulta"])}},
    {"type": "function", "function": {"name": "buscarNaConversa",
        "description": "Procura na conversa de agora, inteira, o que já foi dito sobre um assunto, para voltar a ele.",
        "parameters": _p({"assunto": {"type": "string", "description": "Palavras do assunto, ex.: viagem Curitiba hotel."}}, ["assunto"])}},
    {"type": "function", "function": {"name": "esquecer", "description": "Apaga da memória a lembrança mais parecida com o texto.",
        "parameters": _p({"consulta": {"type": "string"}}, ["consulta"])}},
    {"type": "function", "function": {"name": "mudarMemoriaBase",
        "description": "Muda a sua memória base, que vale em toda conversa. Sem trocar, acrescenta o texto no fim do bloco. "
                       "Com trocar, põe o texto no lugar desse trecho (texto vazio apaga o trecho).",
        "parameters": _p({"bloco": {"type": "string", "enum": [b[0] for b in memoria_base.BLOCOS],
                                    "description": "jeito: como você fala. regras: como você trabalha. pessoa: quem é a pessoa. foco: o que ela está fazendo agora. retrato: como ela é e conversa (o aprendizado escreve sozinho)."},
                          "texto": {"type": "string", "description": "Frase curta, ex.: Ana está focada em entregar o site até sexta."},
                          "trocar": {"type": "string", "description": "Trecho exato do bloco a substituir. Vazio para acrescentar."}},
                         ["bloco", "texto"])}},
]
