# O que mudou

## Primeira versão pública

### O que ela tem

- **Conversa** pela ilha, por texto ou voz, com um modelo deste PC (Ollama), da nuvem (Groq ou outro compatível com a OpenAI, Gemini) ou com o Claude Code.
- **Voz:** ouve e fala em português neste PC, acorda pelo nome, reconhece quem fala e conversa por turnos. Vozes da Microsoft, se você quiser.
- **Memória** neste PC: lembranças com busca por sentido, memória base, conversas que viram lembrança, memória de código e personalidades.
- **38 skills:** apps e controle do PC, visão, documentos, agenda, clima, Spotify, linha de comando, código e outras.
- **Apps:** calendário, e-mail, GitHub, WhatsApp, navegador, Escritório, relógio e monitor do PC.
- **Tarefas** em segundo plano, com escolha de quem faz, criação de imagem, vídeo e 3D, e equipes de agentes.
- **Painel** com oito abas. A **Guia** leva às contas e aos programas de fora.
- Logo e ícones, atalho na área de trabalho, [manual](docs/manual/README.md) e [documentação do projeto](docs/projeto/README.md).

### Revisão antes de publicar

**Segurança e privacidade**

- Cada janela entra na ponte local com uma chave própria, que vale uma vez, e só faz as ações do papel dela.
- As sessões do Claude Code abertas pelo Jarvis não leem nem mudam os dados e as chaves dele com as próprias ferramentas.
- Quem fala pelo servidor não alcança mais a agenda e as notas.
- Senhas e códigos não vão mais para as vozes da Microsoft, e um pedido de permissão lido por elas não traz destinatário, assunto nem texto.
- O registro do controle do PC tem limite de tamanho e guarda só o número de letras do que foi digitado.
- `cli`: comandos que mudavam algo ou liam fora da pasta sem perguntar agora perguntam.
- `lerArquivo` não abre mais os dados do próprio Jarvis.
- Anexos e downloads com nome disfarçado de programa são recusados.
- Um verificador de segredos para rodar antes de publicar, e um `.gitignore` que segura tudo o que é da pessoa.

**Dados que se perdiam**

- No Gmail, a limpeza não manda para a lixeira o que está num marcador da pessoa.
- As personalidades de cada relógio se perdiam a cada abertura.
- Uma skill antiga sumia quando a importação da nova falhava no meio.
- Um arquivo salvo no Bloco de Notas contava como quebrado e era trocado pela cópia.
- Campos em edição não se apagam mais quando chegam dados novos.

**O que travava ou calava**

- Erros que paravam para sempre a fila de tarefas, a conversa, a fala ou a leitura do servidor.
- Pausar e retomar depressa misturava duas execuções de uma tarefa.
- O modelo local ficava na placa de vídeo depois de trocar para a nuvem.
- Um erro ao abrir não aparecia: agora há um registro e uma janela.
- Um endereço ou porta vazio no `.env` impedia de abrir.

**Correções menores**

- Datas faladas: "dia 31", "29/02", "1º" e "12 da noite".
- "Aumenta o volume em 10" punha o volume em 10%.
- "Tchau" por cima de uma resposta calava a despedida.
- Placa NVIDIA que parava de responder não voltava ao monitor.

**Organização**

- `model/` dividido por assunto, e as telas em `ilha/telas/`.
- Uma lista única de dependências, com os opcionais separados. Python do 3.11 ao 3.14.
- As licenças de terceiros reunidas num lugar.

O que ainda falta está em [Rumo](docs/projeto/rumo.md) e nos [limites conhecidos](docs/projeto/seguranca.md#limites-conhecidos).
