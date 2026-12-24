---
name: imagem
description: Desenha uma ilustração, logo ou cartaz em SVG, no arquivo arte.svg.
---
Escreva arte.svg: um SVG com viewBox igual ao tamanho pedido. Um programa o transforma em PNG.

Aceito: svg g defs path rect circle ellipse line polyline polygon text tspan linearGradient radialGradient stop use mask pattern.
Recusado: clipPath, filter, symbol, image, style, script, animação e qualquer endereço ou arquivo de fora. Cores nos atributos. Fonte: "Segoe UI".
Para recortar, use mask. Para sombra e brilho, degradê com transparência.

Desenho: um ponto focal, 3 a 5 cores que combinam, fundo com degradê, formas grandes antes das pequenas, folga nas bordas. Texto só se pedido, com
a grafia exata e grande o bastante para ler. Repita com use e coordenadas inteiras, para o arquivo ficar curto.

fase previa: só composição, cores e formas principais, até 4 KB. fase final: no mesmo arquivo, com Edit, acrescente luz, sombra, textura e detalhes, até 12 KB.
