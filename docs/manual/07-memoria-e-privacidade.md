# Memória e privacidade

## O que ele lembra

- **Lembranças:** frases curtas sobre você. Entram quando você pede ou quando uma conversa acaba.
- **Memória base:** cinco blocos que vão em toda conversa (quem ele é, como trabalha, quem é você, o seu foco, o seu jeito).
- **DEV RAG:** notas sobre como você programa.

Para a busca das lembranças funcionar, precisa do [EmbeddingGemma](02-contas-e-programas.md#busca-na-memória-embeddinggemma). Sem ele, o Jarvis conversa, mas não usa as lembranças.

## Ver, mudar e apagar

Painel, aba **Memória**.

![A memória como um mapa](../imagens/painel-memoria.png)

- Cada ponto é uma lembrança. Clique para ler, editar ou **Esquecer**.
- Marque **Particular** no que não deve ir para a nuvem.
- **Memória base:** leia e mude os blocos. **Voltar ao padrão** desfaz.
- **Aprender com as conversas:** desligue para ele não guardar nada sozinho.
- Ou diga "esquece que...".

Confira as lembranças delicadas. O Jarvis marca como particular o que fala de saúde, família, dinheiro, documentos, senhas ou endereço, mas pode errar.

Cópias de segurança: cada arquivo tem uma cópia `.bak`. O que você manda esquecer sai da cópia também. Um arquivo `.quebrado` fica até você apagar.

## O que fica no PC

Tudo fica na pasta do Jarvis, em **dados**: lembranças, conversa em andamento, agenda, notas, tarefas, avisos, rascunhos, permissões e registros.

| Onde | O que tem |
|---|---|
| `config_agente.json` | Escolhas e **chaves da nuvem, do Gemini e do servidor, sem proteção** |
| `.env` (se você criou) | Chaves, sem proteção |
| `dados\contas_email.json`, `dados\github.json` | Senhas e tokens, protegidos pelo Windows |
| `dados\agenda.json`, `dados\anotacoes.json`, `dados\rascunhos_email.json` | Texto comum, sem proteção |
| `dados\controle_pc.log` | O que o Jarvis fez no PC: comandos, endereços e nomes de janelas. Do que ele digitou, só o número de letras. Cerca de 1 MB no máximo, com o `controle_pc.1.log` |
| `dados\capturas` | As últimas 30 capturas de tela |
| `.dizai` (na sua pasta de usuário) | Voz, a marca da sua voz e os logins do WhatsApp e do navegador |

**Não mande** `config_agente.json`, a cópia `.bak`, o `.env`, a pasta **dados** nem a pasta **.dizai** para ninguém.

## O que vai para a nuvem, e quando

Com o modelo do PC (Ollama) e a voz Faber, a conversa não sai do computador.

| Quando | O que sai | Para quem |
|---|---|---|
| Conversa ou tarefa na Groq ou no Gemini | As mensagens, as lembranças não particulares, os blocos "quem ele é" e "como trabalha", a hora, títulos de tarefas e avisos, o nome do app da frente e o que as skills respondem | Groq ou Google |
| Pesquisa na internet | A pergunta | Groq |
| Claude | O que você pede e os arquivos que ele abrir na pasta do trabalho | Anthropic |
| Voz Antonio, Francisca ou Thalita | O texto falado. De um pedido de permissão, só o tipo ("mandar um e-mail"), sem o texto da mensagem | Microsoft |
| Visão escolhida na nuvem | As imagens | O serviço escolhido |
| Tempo e cidades | Nome ou coordenadas da cidade | Open-Meteo |
| E-mail, GitHub | Os pedidos da sua conta | O seu provedor, o GitHub |
| Música | O nome procurado | Spotify |
| Servidor DizAI, se ligado | As respostas dos chats | O servidor |

Antes de ir para a nuvem, o Jarvis troca senhas, chaves, cartões e códigos por um aviso. Não é perfeito: uma senha que é uma palavra comum pode passar. O que você escreve **direto para o Claude** na ilha passa pelo mesmo filtro.

No plano grátis do Gemini, o Google usa o que recebe para melhorar os produtos dele.

**Nunca vão para a nuvem:** WhatsApp, sensores do PC, lembranças particulares e a parte particular da memória base. O som do microfone também não sai.

A tela e os arquivos vão para a nuvem em três casos: você escolhe a nuvem para a **Visão**; você liga a visão sem o modelo deste PC (o principal é da nuvem); ou pede ao Claude que trabalhe numa pasta.

## Se outras pessoas usam o agente pelo servidor

Quem conversa pelo servidor **não chega** às suas notas, à sua agenda nem aos seus e-mails: o Jarvis recusa. Controle do PC só para os nomes que você puser em **Permissões**. Vazio quer dizer ninguém. Não ligue o servidor para gente em quem você não confia.

## Apagar de vez

- Uma conta de e-mail: **Ajustes** da conta, **Remover conta**.
- GitHub: **Remover** nos ajustes, e apague o token no site.
- WhatsApp: **Sair e apagar o login deste PC**.
- Voz: **Esquecer minha voz**.
- Tudo: [desinstalar](01-instalar.md#desinstalar-e-apagar-os-dados).

[Voltar ao índice](README.md) · Próximo: [Problemas comuns](08-problemas-comuns.md)
