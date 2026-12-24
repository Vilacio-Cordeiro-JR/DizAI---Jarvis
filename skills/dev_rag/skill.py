# SKILL — dev_rag: guardar, procurar e esquecer como a pessoa programa: tecnologias, estilo, erros resolvidos e vícios a evitar.
# É uma memória à parte (memoria.MemoriaDev), com as mesmas regras da skill memoria: só na conversa local, e com confirmação na nuvem.

import sys
from pathlib import Path

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _comum import lembrancas  # noqa: E402
from model.lembrancas import memoria
from model.ia.skills import parametros as _p

INSTRUCOES = """O DEV RAG é a sua memória de código. Nele fica como a pessoa programa: tecnologias, estilo, como algo foi feito,
erros já resolvidos e o que evitar. Use guardarNoDev quando ela pedir para lembrar algo assim ("lembra que no código eu prefiro..."),
uma coisa por nota, e não guarde o mesmo com guardarNaMemoria. O que é da pessoa ou do projeto (o que ele é, para que serve,
decisões, prazos) vai para guardarNaMemoria. Nunca ponha senha, chave ou token numa nota.
As tarefas de código já recebem as notas ligadas a elas. Para falar disso na conversa, use buscarNoDev."""

QUANDO = (r"codigos?\b|codar\b|programar\b|programacao|programo\b|dev\b|refator|python|javascript|typescript|html\b|css\b|sql\b|apis?\b"
          r"|bugs?\b|variave(?:l|is)\b|bibliotecas?\b|frameworks?\b")   # palavras que ligam esta skill


def guardarNoDev(texto, tipo):
    try:
        item, como = lembrancas.guardar(memoria.dev, texto, tipo, False)
    except lembrancas.ERROS as erro:
        return f"Não fiz: {erro}."
    return f"Guardei no DEV RAG: {item['texto']}" + (" (no lugar de uma nota parecida)" if como == "atualizada" else "")


def buscarNoDev(consulta):
    return lembrancas.buscar(memoria.dev, consulta)


def esquecerDoDev(consulta):
    return lembrancas.esquecer(memoria.dev, consulta)


FERRAMENTAS = [
    {"type": "function", "function": {"name": "guardarNoDev", "description": "Guarda no DEV RAG uma nota sobre como a pessoa programa.",
        "parameters": _p({"texto": {"type": "string", "description": "Frase curta e completa, ex.: Nomes de funções em português, em camelCase."},
                          "tipo": {"type": "string", "enum": list(memoria.MemoriaDev.TIPOS),
                                   "description": "tecnologia: o que usa. estilo: como escreve. padrao: regra a seguir. feito: como algo foi feito e por quê. "
                                                  "erro: problema resolvido e a solução. evitar: vício que não é para repetir."}}, ["texto", "tipo"])}},
    {"type": "function", "function": {"name": "buscarNoDev", "description": "Procura no DEV RAG como a pessoa programa ou como algo foi feito.",
        "parameters": _p({"consulta": {"type": "string"}}, ["consulta"])}},
    {"type": "function", "function": {"name": "esquecerDoDev", "description": "Apaga do DEV RAG a nota mais parecida com o texto.",
        "parameters": _p({"consulta": {"type": "string"}}, ["consulta"])}},
]
