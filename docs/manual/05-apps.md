# Apps

Abra pelo painel, aba **Apps**, ou pela ilha. Eles aparecem em cima do painel da ilha. **Voltar** esconde o app. **Alargar** dá mais espaço. **Abrir em janela** solta o app numa janela comum.

Prefere sempre janelas? Desligue **Abrir os apps dentro da ilha**. O Escritório sempre abre em janela própria.

![Aba Apps](../imagens/painel-apps.png)

## E-mail

![App E-mail](../imagens/app-email.png)

1. Aperte **Adicionar conta**, escolha o serviço, preencha e aperte **Ligar conta**. Como pegar a senha está no [capítulo 2](02-contas-e-programas.md#gmail).
2. Para o Jarvis poder usar a conta, abra os **Ajustes** dela e ligue **O Jarvis pode usar esta conta**. **Toda conta começa fechada para ele.**
3. Para um modelo da nuvem ler o texto dos e-mails, ligue também **Modelos da nuvem podem ler o texto**. Vem desligado.

Ele lista, lê, procura e escreve rascunhos. Para enviar, arquivar, marcar ou mandar para a lixeira, mostra um cartão toda vez. Ele não apaga de vez.

### Limpeza

Diga "limpa meus e-mails" ou abra **Limpeza**. Regras de fábrica: códigos de verificação, universidade, alertas e propaganda (vai para a lixeira depois de 30 dias).

- **Primeiro ele só mostra a lista.** Nada muda. Na tela, o botão é **Simular**.
- Só depois do seu sim ele move.
- E-mail com estrela fica. Você pode dizer "nunca mexa nos da loja X".
- **Desfazer a última** traz de volta a última limpeza. O Gmail esvazia a lixeira sozinho depois de 30 dias.
- A **limpeza completa** olha todas as pastas. O que sairia de pastas suas vem desligado.
- A caixa do domínio próprio não tem limpeza.

## GitHub

Para quem guarda projetos no GitHub. Em **Ajustes**, cole um ou os dois tokens (chaves de acesso). Veja o [capítulo 2](02-contas-e-programas.md#github).

Cada repositório começa **Fechado**. **Só ver** deixa ler. **Ver e mexer** deixa criar issue, comentar, salvar arquivo, criar branch, abrir PR e fazer merge. Tudo o que muda mostra um cartão. O Jarvis não apaga nada.

## WhatsApp

1. Abra **WhatsApp**.
2. No celular, em **Aparelhos conectados**, leia o código da tela.

O Jarvis avisa quem escreveu. Ele **não escreve nem envia**: isso é com você.

- "A Bia é importante": ele avisa dela primeiro.
- "Silencia o zap" ou "para de avisar da Bia".
- "Tem mensagem?" lê o que chegou. Só o começo das mensagens longas, e só com o app aberto.
- As mensagens só vão para o modelo deste PC. Com um modelo da nuvem, ele não lê nem silencia: só abre a janela.
- O WhatsApp não considera oficial o navegador do Jarvis. Ele pode mostrar um alerta ou restringir a conta.
- Para sair: nos ajustes, **Sair e apagar o login deste PC**. No celular, tire o PC dos aparelhos.

## Calendário

Abra em **Apps > Calendário**. Dizer "abre o calendário" mostra o calendário no relógio. Com o relógio desligado, abre a janela. Para o app, peça "abre o app do calendário". **Marcar** cria um compromisso no dia escolhido. Clique num compromisso para mudar. O **×** apaga na hora, sem perguntar.

Com o relógio ligado, o calendário aparece em cima dele. Mostra os feriados nacionais e abre sozinho 10 minutos antes de um compromisso.

## Navegador

Um navegador só do Jarvis, com logins separados dos seus. Ele só **abre** páginas. Não lê, não clica e não escreve nelas.

- Alguns sites recusam o login no navegador da ilha. Aí use o botão **Edge**.
- Se o Jarvis olhar a tela, o que aparece nele vai junto.

## Escritório

Uma equipe para uma tarefa: um chefe divide e até 3 agentes fazem. Diga "monta uma equipe para..." ou "abre o escritório".

A ilha mostra um cartão com a tarefa, a pasta e os limites. Sem o seu sim, nada começa. Depois, cada edição e comando pede permissão. **Parar tudo** cancela.

Para ler ou mexer em arquivos, precisa do Claude Code. Desligue o Escritório em **Painel > Apps**.

## Monitor do PC

Números por cima de tudo, num canto da tela: uso, temperatura, memória, disco, rede e FPS.

Ligue em **Painel > Apps > Monitor do PC**. Em **Configurar**, escolha o que aparece, o canto e o tamanho.

- Temperatura e voltagem do processador e coolers: precisa do [LibreHardwareMonitor](02-contas-e-programas.md#librehardwaremonitor).
- FPS: precisa do [PresentMon](02-contas-e-programas.md#presentmon-fps-dos-jogos).
- Uso e temperatura da placa: só NVIDIA.
- Em jogos, use tela cheia sem bordas.

Esses números nunca vão para a nuvem.

## Mídia: imagem, vídeo e 3D

Diga "cria um logo de café" ou "faz um vídeo de bom dia". Precisa do [Claude Code](02-contas-e-programas.md#claude-code), que é pago.

1. O Jarvis mostra a estimativa e pede o seu sim.
2. Sai uma **prévia**.
3. Você aprova a versão final, pede mudança, para ou cancela.

Há um limite de gasto. Ao passar dele, a ilha pergunta se acaba logo ou continua. Os arquivos vão para a pasta **Jarvis**, em Imagens e em Vídeos. Sem o FFmpeg, o vídeo sai sem narração.

[Voltar ao índice](README.md) · Próximo: [Relógio e personalidades](06-relogio-e-personalidades.md)
