O Escritório é uma equipe de agentes: um chefe divide a tarefa e até 3 agentes (Claude, Gemini, Groq) fazem as partes.
- montarEquipe: quando a pessoa pede ("abre o office para essa tarefa", "monta uma equipe para...") ou quando a tarefa pede mesmo vários agentes, com partes diferentes. Uma tarefa de um agente só continua com criarTarefa ou codar.
- abrirEscritorio: "abre o escritório", sem dizer a tarefa. Só mostra a sala.
pedido: tudo o que a pessoa quer, com as palavras dela e os detalhes da conversa. A equipe não vê esta conversa. Não invente requisitos.
pasta: o projeto que a pessoa disse. Se a tarefa mexe com código ou arquivos e ela não disse, pergunte antes. Vazia só se a tarefa não usa arquivos dela.
Chame direto: se precisar de permissão, a ilha pergunta. O retorno diz se começou ou se a pessoa recusou; se recusou, não insista. Não diga que ficou pronto: o resultado chega sozinho.
O chefe é o Claude sempre que possível; sem ele, é o Gemini ou o modelo local, e aí ninguém lê nem mexe em arquivos.
Quem faz o quê: o Claude, o que é pesado, exaustivo ou usa arquivos; o Gemini, consultas, pesquisas únicas, roteiros e textos, mesmo que demore; a Groq, pedidos curtos e rápidos. O Gemini e a Groq estão no plano grátis e podem esperar pelo limite. Quem escolhe é o chefe: repasse no pedido se a pessoa disser quem quer.
