# Primeiros passos

## Escolher o cérebro

Sem um cérebro, o Jarvis fica em **modo eco**: ele só repete o que você escreve.

1. Clique no ícone perto do relógio do Windows. O painel abre.
2. Na aba **Guia**, escolha um cérebro e siga os passos.
3. Guarde a escolha, conforme o cérebro:
   - **Ollama:** na aba **Modelos**, ligue **Usar o modelo deste PC**.
   - **Groq:** cole a chave no cartão **Nuvem** e aperte **Salvar conexões**.
   - **Gemini:** cole a chave no cartão **Gemini**, aperte **Salvar o Gemini** e escolha **Gemini** em **Conversa**.
   - **Claude:** na ilha, aba **Conversa**, escolha **Claude** e aperte **Entrar**.

Na aba **Modelos**, **Testar o modelo** faz uma pergunta curta. A resposta aparece num aviso no painel e fica na aba **Registro**.

![Aba Modelos](../imagens/painel-modelos.png)

## O ícone perto do relógio

- **Um clique:** abre o painel. Fechar o painel (no X) não desliga o Jarvis.
- **Botão direito:** abrir o painel, abrir a ilha ou **Desligar o agente**.
- A cor no ícone mostra a ligação com o servidor: cinza, desconectado; âmbar, conectando; verde, conectado; azul, pensando. Sem servidor, cinza é normal.
- Abrir o Jarvis de novo não cria um segundo. Ele só mostra o painel.

## A ilha

É a pílula no alto da tela. Clique para abrir. Arraste para os lados para mudar de lugar. **Esc** fecha.

![Ilha com a conversa](../imagens/ilha-conversa.png)

| Aba | Para que serve |
|---|---|
| **Conversa** | Escrever para o Jarvis. A lista no alto escolhe quem responde. **Nova conversa** começa do zero. |
| **Tarefas** | Ver o que está sendo feito. Dá para pausar, retomar, cancelar ou passar na frente. |
| **Servidor** | Falar com outras pessoas, se você usa um servidor DizAI. |
| **Voz** | Ligar a voz, escolher o nome, a voz e o microfone. |

**Fixar** deixa a ilha aberta quando você clica fora. **Painel** abre o painel.

![Ilha com as tarefas](../imagens/ilha-tarefas.png)

Tarefas demoradas rodam enquanto você conversa. O resultado chega sozinho. Se você fechar o Jarvis, as que não terminaram voltam pausadas.

## Os pedidos de permissão

Antes de fazer algo que não dá para desfazer, o Jarvis pergunta. A ilha mostra o texto inteiro.

![Pedido de permissão](../imagens/ilha-pedido.png)

Leia e aperte **Permitir** ou **Negar**. Sem resposta, a ação é recusada. O pedido mostra quantos segundos faltam. Sem a ilha, a pergunta vem numa caixa do Windows.

## Deixar o Jarvis mexer no PC

Vem tudo desligado. No painel, aba **Permissões**:

![Aba Permissões](../imagens/painel-permissoes.png)

- **Permitir que o agente controle o PC:** abrir apps, teclado, mouse, documentos.
- **Permitir que o agente veja:** olhar a tela e ler arquivos das pastas que você liberar.

Quer parar o Jarvis no meio? Mexa o mouse, aperte uma tecla ou jogue o mouse num canto da tela.

## A voz

1. Abra a ilha, aba **Voz**.
2. Aperte **Baixar voz** (uns 530 MB, uma vez).
3. Aperte **Ligar voz**.

O nome que acorda já vem **Jarvis**. Para mudar, escreva outro em **Nome que acorda o agente** e aperte **Guardar**. Quem já usava uma versão antiga continua com o nome salvo. Se ele for "agente", troque: soa igual a "a gente".

![Aba Voz](../imagens/ilha-voz.png)

**Para chamar:** diga o nome no começo da frase. "Jarvis, que horas são?" Na conversa, não precisa repetir o nome.

**Para encerrar:** diga "tchau", "até mais" ou "valeu". Sem ninguém falar por 45 segundos, ele também volta a dormir.

**Para interromper:** fale por cima dele, ou diga "para".

**Para continuar o que ele falava:** diga "continua".

- **Ensinar o nome:** use se ele não acordar. Diga o nome 3 vezes.
- **Ensinar minha voz:** ele passa a atender só você, e não a TV. Frases bem curtas passam sempre. **Esquecer minha voz** apaga.
- **Vozes:** a **Faber** é a de fábrica. Funciona sem internet e não manda nada para fora. **Antonio**, **Francisca** e **Thalita** são mais naturais, mas o texto falado passa pela Microsoft.
- **Permissão por voz:** durante a conversa, ele lê o pedido. Responda "sim" ou "não".

## O modelo que dorme

Com o modelo do PC (Ollama), o Jarvis abre "dormindo" para não ocupar a placa de vídeo. Ele acorda quando você fala ou escreve, e leva uns 10 segundos. Volta a dormir depois de 10 minutos sem uso. Você muda esse tempo em **Modelos**, **Neste PC**.

Abriu um jogo? Ele libera a placa. A Groq ou o Gemini assumem, se houver chave.

[Voltar ao índice](README.md) · Próximo: [O que pedir](04-o-que-pedir.md)
