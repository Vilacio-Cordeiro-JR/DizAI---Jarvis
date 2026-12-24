---
name: objeto3d
description: Monta um objeto 3D com formas prontas em JSON, no arquivo modelo.json.
---
Escreva modelo.json. Um programa faz as faces, grava OBJ, MTL e PNG e um giro em MP4. y é para cima; 1 é uma unidade qualquer.

{"fundo":"#1a1f2b","cores":{"madeira":"#9a6a3a"},"pecas":[
 {"forma":"cilindro","raio":1.2,"altura":0.12,"pos":[0,1,0],"cor":"madeira"},
 {"forma":"cilindro","raio":0.07,"altura":1,"pos":[0.8,0.5,0],"cor":"madeira","repete":{"n":4,"giro":[0,90,0]}}]}

Formas, com o centro em pos: caixa tam[x,y,z]; esfera raio; cilindro raio altura raio2 (o de cima: 0 faz um cone); toro raio tubo (deitado);
torno perfil[[raio,altura],...] de baixo para cima, para vasos, copos e garrafas; extrusao pontos[[x,y],...] altura (espessura em z); malha
v[[x,y,z],...] f[[i,j,k],...] contando de 0, só se nenhuma outra servir.
Todas aceitam pos, giro[x,y,z] em graus, escala[x,y,z], cor (#rrggbb ou nome de cores) e repete{n,passo[x,y,z],giro[x,y,z]}: cópias em fila ou em
volta do centro. Encoste as peças, sem deixar uma flutuando nem atravessar muito a outra.

fase previa: a silhueta com poucas peças, até 2 KB. fase final: no mesmo arquivo, com Edit, acrescente detalhes e cores, até 7 KB.
Se pedirem OBJ escrito à mão, use modelo.obj e modelo.mtl no lugar do modelo.json.
