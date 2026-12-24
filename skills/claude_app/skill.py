# SKILL — claude_app: escrever no app do Claude para desktop, pela voz ou pela ilha ("manda pro Claude que pode seguir").
# Quem acha a caixa, confere e escreve é skills/_comum/app_claude.py.

import sys
from pathlib import Path

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _comum import app_claude  # noqa: E402

INSTRUCOES = """"Manda", "responde", "fala", "diz" ou "escreve" pro Claude é sempre escreverNoClaude: a pessoa quer que a
mensagem dela apareça no app do Claude deste PC, mesmo que fale de seguir, fazer ou aprovar algo.
Escreva a mensagem como ela mesma digitaria, em primeira pessoa e sem acrescentar nada:
"fala pro Claude que eu aprovei" vira "Aprovei."; "manda pro Claude que pode publicar" vira "Pode publicar.".
Só "pede pro Claude fazer/criar..." é um trabalho novo para ele: aí use criarTarefa com destino claude.
"No projeto" ou sem dizer onde: lugar "chat". "Na conversa aberta", "na thread" ou "na tarefa": lugar "conversa".
Depois diga só se foi enviado. Não mande nada para o Claude sem a pessoa pedir."""

QUANDO = r"claude|cloud\b|clode|cl[aá]udio"      # por voz, "Claude" às vezes vira "Cloud" ou "Cláudio"

def escreverNoClaude(texto, lugar="chat"):
    return app_claude.enviar(texto, "conversa" if str(lugar).lower().startswith(("conv", "thread", "tarefa")) else "chat")


FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "escreverNoClaude",
        "description": "Escreve e envia uma mensagem no app do Claude aberto neste PC, como se a pessoa digitasse.",
        "parameters": {"type": "object", "properties": {
            "texto": {"type": "string", "description": "A mensagem, com as palavras da pessoa."},
            "lugar": {"type": "string", "enum": ["chat", "conversa"],
                      "description": "chat: a caixa principal do projeto. conversa: a da conversa aberta ao lado."}},
            "required": ["texto"], "additionalProperties": False}}},
]
