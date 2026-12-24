# Voz

O som do microfone nunca é gravado nem sai do PC. A escuta, a transcrição e a voz Faber rodam no processador. Só o **texto** falado sai, e só se você escolher uma voz do Edge.

```mermaid
flowchart LR
    mic["Microfone"] --> eco["Cancelamento de eco"]
    eco --> vad["Detector de fala"]
    vad --> id["Voice ID (se ensinado)"]
    id --> stt["Transcrição"]
    stt --> est{"Conversando?"}
    est -->|"não"| sent["Nome, comando exato ou nada"]
    est -->|"sim"| turno["Regras de vez"]
    sent -->|"chamou"| nucleo["Conversa"]
    turno --> nucleo
    nucleo --> fala["Fala, frase por frase"]
    fala -->|"referência"| eco
```

| Peça | Arquivo |
|---|---|
| Conversa por voz (acordar, interromper, dormir) | `voz/controlador.py` |
| Microfone, detector de fala, transcrição | `voz/escuta.py`, `voz/aparelhos.py` |
| Eco e Voice ID | `voz/eco.py`, `voz/identidade.py` |
| Vez de cada um, despedida, nome | `voz/turnos.py`, `voz/despedida.py`, `voz/nome.py` |
| Dormindo: comandos sem o nome e "Precisa de mim?" | `voz/sentinela.py`, `voz/olhos.py` |
| Falar | `voz/fala.py`, `voz/aovivo.py`, `voz/filtro.py` |
| Baixar os modelos, com SHA256 conferido | `voz/modelos.py` |

## Usar a voz

Na aba **Voz**, baixe os arquivos de voz (530 MB, uma vez, em `~/.dizai/voz`) e ligue. Diga o nome do agente para acordar, sozinho ou já com o pedido: "Jarvis, que horas são?". Depois disso, não precisa repetir o nome.

- **Conversando** e **Pensando** são estados separados na ilha. O agente pode continuar conversando enquanto trabalha ou parar de conversar e continuar o trabalho.
- **Dormir:** "tchau", "até mais" e outras despedidas, ou um "valeu" seco, fecham a conversa na hora, sem modelo. "Valeu, agora abre o Chrome" não fecha: é um pedido. Para acordar, chame pelo nome. As frases ficam em `voz/despedida.py`.
- Nos outros casos, o próprio agente decide quando a conversa acabou (skill `fim_de_conversa`), se despede e volta a dormir. Sem ninguém falar por 45 s, ela também fecha.
- O que você fala é sempre respondido em áudio, inclusive o resultado de uma tarefa pedida por voz. Para ouvir também a resposta do que você escreve (ao agente, ao Claude e à Groq), ligue **Responder em áudio o que eu escrevo**, na aba **Conversa**. Funciona até com o microfone desligado.
- **Interromper:** fale por cima do agente e ele para de falar e escuta você. A tarefa que estiver rodando continua, a não ser que você diga "para" com ele calado.
  Enquanto fala, ele olha o que o microfone ouve a cada 0,8 s. Quando quase todas as palavras estão no que ele mesmo
  está dizendo, é o eco da caixa de som, e ele continua. Depois do corte, a sua frase chega sem o pedaço do eco.
  "Para", "chega" ou o nome dele também interrompem. Com fone de ouvido não há eco nenhum.
- **Cancelamento de eco** (`voz/eco.py`): o que a caixa de som toca vai como referência para o AEC3 do WebRTC
  ([pywebrtc-audio](https://pypi.org/project/pywebrtc-audio/)), que tira a voz do agente do microfone antes do detector
  de fala, junto com um filtro de ruído e de graves. Num teste com a voz real, o eco caiu de -25 dB para -63 dB e a
  frase dita por cima saiu inteira. O filtro de texto acima continua como segunda barreira. Sem o pacote, o som passa direto.
- A transcrição e a fala rodam neste PC, e o som não é gravado. Antes do nome, tudo o que foi ouvido é descartado. Durante a conversa, o texto vai para o modelo escolhido para a conversa.
- Senhas, chaves e códigos numa resposta saem sempre pela Faber. As mensagens do WhatsApp nunca são lidas pelo Edge. Ao ler um pedido de permissão com uma voz do Edge, ele não diz destinatário, assunto nem texto.
- Só quem está neste PC abre a conversa. Pelo servidor, ninguém consegue ligar o microfone. Um pedido de permissão que chega durante a conversa por voz pode ser respondido com "sim" ou "não"; fora dela, é na ilha.
- "Jarvis" falado à brasileira ("Djárvis") foi reconhecido nos testes com voz sintética. Se o agente não acordar com a sua voz, clique em **Ensinar o nome** e diga o nome 3 vezes.
- "Agente" soa igual a "a gente". Prefira um nome próprio, que pode ser diferente do nome no servidor.
- **Só a sua voz (Voice ID):** com a voz ligada, clique em **Ensinar minha voz** e leia as 3 frases que aparecem. Daí em
  diante o agente ignora a TV, outras pessoas e a própria voz, inclusive para interromper. Frases curtas ("sim", "para")
  passam sempre. O modelo (WeSpeaker ResNet34, CC BY 4.0, 26 MB) é baixado no primeiro clique, e a marca da sua voz fica
  só em `~/.dizai/voz/minha_voz.npy`. **Esquecer minha voz** apaga a marca. Se o agente passar a ignorar você, o log
  mostra a nota de cada fala ignorada; ajuste `"voz": {"limiteDaVoz": 0.45}` em `config_agente.json` para um pouco
  abaixo dela. Ideia do OpenUltron, feita com o próprio sherpa-onnx.
- **Microfone que cai** (desconectado, suspensão, driver): a voz tenta voltar sozinha, com esperas de 3 s até 30 s,
  enquanto estiver ligada. **Desligar voz** para as tentativas.

- **Voz do agente:** a **Faber** (Piper) é a de fábrica e roda neste PC. Antonio, Francisca e Thalita são vozes do Microsoft Edge,
  pelo [edge-tts](https://github.com/rany2/edge-tts). Soam mais naturais, mas precisam de internet, e o texto falado passa pela
  Microsoft. Se o Edge falhar ou demorar mais de 8 s numa frase, ela sai com a Faber, a única voz local, e as
  próximas também por 1 minuto; o registro avisa. A escolha fica na aba **Voz** da ilha ou em **Geral**, no painel.
  Enquanto uma frase toca, a próxima já está sendo gerada.

## Sempre ouvindo, sem modelo

Com a voz ligada, o agente ouve o tempo todo, mas dormindo não chama modelo nenhum: a escuta e a transcrição já rodavam
na CPU para achar o nome, e as regras abaixo são só texto. A placa de vídeo e a nuvem só entram quando ele acorda.

- **Comandos sem o nome:** os [comandos instantâneos](conversa-e-modelos.md#comandos-instantâneos-sem-o-modelo) ("aumenta o volume", "toca Legião Urbana",
  "abre o Spotify", "volume em 30") rodam direto, sem acordar, e sem falar nada por cima da música (só a hora e os
  erros são ditos). Isso só vale com o **Voice ID** ensinado e com a sua voz reconhecida: frases curtas demais para julgar
  ("pausa") e outras vozes precisam do nome. Sem o Voice ID, diga o nome antes ou depois: "Jarvis, aumenta o volume" ou
  "abre o Spotify, Jarvis". Também assim ele faz e continua dormindo. "Mais alto" e "de novo" valem sem o nome por 20 s
  depois de um comando.
- **"Precisa de mim?":** quando parece que você falou com ele sem dizer o nome, ele pergunta isso e espera 12 s.
  "Sim" (ou "sim, abre o navegador e...") acorda o modelo com o seu pedido; qualquer outra coisa, ou o silêncio, e ele
  volta a dormir. A cada "não" ele espera mais antes de perguntar de novo (2 min, 4, 8, até 30). Ele junta sinais e só
  pergunta com dois: o nome no meio da frase ("o Jarvis travou") vale 2; um começo parecido com o nome, uma frase com
  cara de pedido ("me lembra de...") ou estar logo depois de uma conversa (90 s) valem 1. Sem o Voice ID, só pergunta se
  um dos sinais for o nome, porque a TV também faz pedidos.
- **O que ele vê da tela:** só o app e o título da janela da frente, que o Windows já sabe. Sem foto, sem ler texto da
  tela, sem modelo. Com uma chamada na frente (Discord, Teams, Zoom, Meet, WhatsApp...) ele não roda comando sem o nome
  e não pergunta nada. Acordado, a janela vai junto da sua mensagem para ele entender "fecha isso" ou "pausa o vídeo": o
  título só para o modelo deste PC e sem senhas; para um modelo da nuvem vai só o nome do app. Ver a imagem da tela continua sendo a skill `visao`, só quando você pede.
- **Avisos:** como antes, o assistente acorda para contar um aviso importante. Depois de um comando sem modelo ele não puxa
  o assunto dos avisos.
- Dormindo, o que não vira comando nem pergunta é descartado na hora: não vai para o log, a ilha, a memória nem o modelo.

Usa [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) com o Silero VAD, o Parakeet TDT 0.6B v3 da NVIDIA (CC BY 4.0) e a voz Faber do Piper.

**Para desligar:** em `config_agente.json`, dentro de `"voz"`, ponha `false` em `semNome` (comandos sem o nome), `perguntarSeEraComigo` (a pergunta "foi comigo?") ou `verJanela` (o app da frente junto da mensagem).

## Conversa por turnos

Na conversa por voz, o agente decide pelo texto quando é a vez dele, sem chamar modelo (`voz/turnos.py`). A voz continua a mesma.

- **Quando responder:** uma frase completa ("Que horas são?") é atendida com 0,5 s de silêncio. Se ela para no meio ("Abre o...", "me lembra de ligar para"), ele espera até uns 2 s pelo resto. O que mexe no PC, envia algo ou responde sim ou não continua com 1,1 s, e a dúvida também.
- **Continuar:** "...e o Chrome também", até 3 s depois, junta com o que você acabou de dizer e vira um pedido só. O que já foi feito não se repete.
- **"Uhum", "sei", "entendi"** enquanto ele fala não o interrompem. Se ele acabou de fazer uma pergunta, contam como resposta.
- **"Espera"** cala na hora, e o modelo para de escrever. **"Continua"** retoma da frase em que parou.
- **"Não, eu quis dizer domingo"** abandona a resposta e refaz o pedido corrigido.
- **Outro assunto por cima** ("E o trânsito?"): ele responde ao novo, sabendo o que faltou dizer.
- **Fala por frase:** a primeira frase sai enquanto o modelo ainda escreve as outras (`model/ia/aovivo.py` e `voz/aovivo.py`). Cada frase passa antes pelas mesmas proteções da resposta inteira. A ilha mostra a resposta quando ela termina. Com o Gemini, com o Claude ou num serviço sem stream, ele fala só no fim, como antes.

Tudo se ajusta em `config_agente.json`, em `"voz"` (tempos em segundos; feche e abra o agente depois de mudar):

| Chave | Padrão | O que faz |
|---|---|---|
| `esperaPeloTexto` | `true` | Escolhe a espera pelo texto. Desligada, espera sempre 1,1 s |
| `esperaFrase`, `esperaNoMeio`, `esperaAcao` | `0.5`, `2.2`, `1.1` | Silêncio depois de uma frase completa, parada no meio, e que age |
| `juntarContinuacao`, `janelaContinuacao` | `true`, `3.0` | Junta a continuação, até tantos segundos depois |
| `entenderCorrecao`, `janelaCorrecao` | `true`, `20.0` | Refaz o pedido corrigido |
| `ignorarUhum` | `true` | "Uhum" não corta a fala |
| `guardarOndeParou` | `true` | "Continua" retoma de onde parou |
| `falarPorFrase` | `true` | Fala enquanto o modelo escreve |

Se ele responder antes de você terminar, aumente `esperaFrase` para 0.7. Se demorar demais, diminua.

## Limites

- Ele fala no máximo 700 letras de uma resposta. O resto fica escrito na ilha.
- Uma frase de mais de 30 s é transcrita em partes.
- O Voice ID não julga falas com menos de 0,8 s: elas passam.
- Trocar a caixa de som com o microfone aberto não refaz a lista de aparelhos: desligue e ligue a voz.
- Um pedido ao Edge que ficou no ar pode segurar o fechamento do agente por uns 8 s (suspeita, sem prova).

[Voltar ao índice](README.md)
