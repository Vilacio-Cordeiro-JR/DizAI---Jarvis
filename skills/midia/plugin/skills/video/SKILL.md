---
name: video
description: Escreve o roteiro de um vídeo animado curto em JSON, no arquivo roteiro.json.
---
Escreva roteiro.json. Um programa desenha os quadros e grava o MP4. Não há foto nem filmagem: é animação de formas e textos.

{"fundo":"#101a33",
 "pecas":{"sol":"<circle r='90' fill='#ffcf6b'/>","morro":"<path d='M0 720 L0 520 Q400 380 1280 540 L1280 720Z' fill='#2b3d6b'/>"},
 "cenas":[{"seg":3,"entra":"fade","fundo":"#101a33","camadas":[
  {"peca":"sol","x":950,"y":[600,220],"de":0,"ate":2.5},{"peca":"morro"},
  {"texto":"Bom dia","x":640,"y":120,"tam":72,"cor":"#ffffff","negrito":true,"opacidade":[0,1],"de":0.5,"ate":1.5}]}],
 "narracao":[{"em":0.5,"fala":"Bom dia."}]}

- pecas: pedaços de SVG (g path rect circle ellipse line polygon text, degradês em defs). Sem clipPath, filter, image, style ou endereços.
  Desenhe cada peça que se move em volta de 0,0: x e y dizem onde esse ponto fica, e ela gira e cresce em torno dele. Cenário parado: nas
  coordenadas do quadro, sem x nem y.
- camadas, de trás para a frente: peca, svg (usado uma vez) ou texto, com x y escala giro (graus) opacidade. Cada um é um número, [começo, fim] entre os
  segundos de e ate da cena, ou marcas [[segundo, valor], ...]. curva: suave, linear ou salto. No texto: tam cor negrito alinha larg.
- entra: corte, fade ou desliza. Até 12 cenas e 14 camadas por cena. A soma dos seg é a duração pedida. narracao só se o pedido disser sim: frases curtas.

Uma ideia por cena, movimento em algo sempre, texto por pelo menos 2 s, a mesma paleta do começo ao fim.
fase previa: todas as cenas, com peças simples, até 5 KB. fase final: no mesmo arquivo, com Edit, melhore as peças e os movimentos, até 14 KB.
