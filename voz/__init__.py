# VOZ DO AGENTE — escuta (microfone -> texto) e fala (texto -> som), tudo neste PC.
#   modelos.py      baixa e confere os arquivos de voz
#   escuta.py       microfone, detecção de fala e transcrição
#   fala.py         voz do agente
#   aparelhos.py    a lista de microfones e caixas de som, refeita quando um some e volta
#   nome.py         reconhece quando chamam o agente pelo nome
#   controlador.py  a conversa: acordar, ouvir, responder e dormir
#   sentinela.py    dormindo: comandos sem modelo e "Precisa de mim?", só com regras
#   turnos.py       de quem é a vez: quanto esperar, "uhum", correção e continuação, só com regras
#   aovivo.py       fala as frases enquanto o modelo ainda escreve
#   olhos.py        o app e a janela da frente (sem foto da tela)
