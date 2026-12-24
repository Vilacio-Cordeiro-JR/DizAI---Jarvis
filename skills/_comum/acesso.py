# QUEM PODE USAR — fecha as ferramentas de uma skill para quem fala pelo servidor: o que é da pessoa deste PC é só dela.

import functools

import contexto_agente


def soDaqui(modulo, ferramentas, recusa):
    """Chame no fim do skill.py, com globals() e FERRAMENTAS. recusa: o que o modelo recebe no lugar do resultado."""
    def fechar(funcao):
        @functools.wraps(funcao)
        def rodar(*a, **k):
            return funcao(*a, **k) if contexto_agente.local.get() else recusa
        return rodar
    for descricao in ferramentas:
        nome = descricao["function"]["name"]
        modulo[nome] = fechar(modulo[nome])
