# Módulos: cada pasta e cada arquivo

Uma linha por arquivo. As skills têm a [tabela delas](skills.md#tabela-completa), e os testes, a [deles](testes.md#o-que-cada-arquivo-confere).

**Nesta página:** [Raiz](#raiz) · [controller](#controller) · [model](#model) · [voz](#voz) · [view](#view) · [ilha](#ilha) · [skills](#skills) · [ferramentas](#ferramentas) · [recursos](#recursos) · [docs](#docs)

## Raiz

| Arquivo | O que faz |
|---|---|
| `agente.py` | o começo: abre o painel, o ícone e a ilha. Um erro ao abrir vira `dados/erro_ao_abrir.log` e uma janela |
| `contexto_agente.py` | quem está falando agora, se o pedido vai para a nuvem, e as listas `DE_FORA`, `DE_VISAO` e `SO_LOCAL` |
| `dependencias.py` | confere e instala o que está em `requirements.txt`; só um essencial em falta impede de abrir |
| `requirements.txt` | a lista única dos pacotes, com os opcionais marcados |
| `env_exemplo.txt` | modelo do `.env`, para quem prefere não usar o painel |
| `ABRIR_AGENTE.bat` | prepara o Python do agente em `%USERPROFILE%\.dizai\python` e o abre |
| `CRIAR_ATALHO.bat` | cria o atalho **DizAI Jarvis** na área de trabalho |
| `CONECTAR_CLAUDE.bat` | liga ou desliga os avisos do Claude Code na ilha |
| `LICENCAS_DE_TERCEIROS.md` | o que é de outras pessoas, e as licenças (os textos em `licencas/`) |
| `README.md` | a página inicial |
| `CONTRIBUTING.md` | como contribuir |
| `SECURITY.md` | como avisar de uma falha |
| `CHANGELOG.md` | o que mudou |
| `.gitignore` | o que é da pessoa e nunca vai ao repositório |
| `.gitattributes` | o fim de linha de cada tipo de arquivo |

Criados no uso, e fora do repositório: `dados/`, `config_agente.json` e `.env`. Veja [Dados](dados.md).

## controller

Liga o resto. Pode importar de `model/`, `view/` e `voz/`; o contrário não.

| Arquivo | O que faz |
|---|---|
| `__init__.py` | vazio |
| `painel.py` | junta tudo: o agente, o ícone, a ilha e a janela do painel; as ações do painel e o que ele grava |
| `nucleo.py` | o núcleo: a fila da ilha e a do servidor, um pedido por vez em cada uma, e quando responder num chat |
| `controlador_ilha.py` | abre a ilha e os apps, trata os pedidos de permissão e o que cada janela manda |
| `ponte_local.py` | o canal em `127.0.0.1` com as janelas e os ganchos: chaves, papéis e listas de ações |
| `conversa.py` | a conversa da ilha com os três destinos, `local`, `groq` e `claude` |
| `instantaneo.py` | as frases curtas que viram ação sem modelo |
| `router.py` | escolhe quem faz cada tarefa e a executa |
| `assistente.py` | conta os avisos que chegam do Claude Code e espera a decisão |
| `cartoes.py` | os cartões do que ficou pronto; os botões só levam um número, e o caminho fica no agente |
| `escritorio.py` | a equipe de agentes: chefe, limites, cota e parada |
| `midia.py` | a criação de mídia: cartão, prévia, limite, final e relatório |
| `caixa_email.py` | o app E-mail |
| `caixa_github.py` | o app GitHub |
| `caixa_whatsapp.py` | o app WhatsApp: as mensagens que chegaram e os avisos |
| `caixa_navegador.py` | o navegador da ilha: só manda abrir um endereço |
| `monitor.py` | o monitor do PC: liga, escolhe o que aparece |
| `relogio.py` | o relógio: estilo, orbs, posição e personalidade |
| `conexao.py` | a ligação com o servidor de conversas (TCP, um JSON por linha) |
| `usuario_servidor.py` | a ligação da pessoa no servidor, com o nome dela |

## model

Dados e regras, sem janela.

| Arquivo | O que faz |
|---|---|
| `__init__.py` | vazio |
| `arquivo.py` | lê e grava JSON sem perder nada: cópia `.bak`, troca de uma vez, arquivo quebrado guardado |
| `configuracao.py` | `config_agente.json` e o padrão de cada chave |
| `segredos.py` | tira senhas, chaves, cartões e códigos do que vai para a nuvem |
| `texto.py` | comparar português sem acento; dias e meses |
| `tarefas.py` | a pilha de tarefas, por prioridade e destino |
| `avisos.py` | a fila do que chegou de fora e espera decisão |
| `guia.py` | a lista única das contas e programas de fora, usada pela aba Guia e pelo manual |

### model/ia

Os modelos de linguagem e a conversa.

| Arquivo | O que faz |
|---|---|
| `__init__.py` | vazio |
| `cerebro.py` | o ciclo da conversa: histórico por chat, ferramentas, checagens e repetição em caso de erro |
| `skills.py` | carrega, escolhe pelas palavras, liga, desliga e importa skills |
| `modelos.py` | qual modelo faz cada papel |
| `modelo_local.py` | o Ollama: cria o `qwen3.5-dizai`, carrega e descarrega |
| `repouso.py` | o stand-by do modelo local |
| `gemini.py` | o Gemini por papel, com a cota de cada modelo |
| `pesquisa.py` | a pergunta pontual com pesquisa na internet |
| `claude_local.py` | as sessões do Claude Code, os limites do plano e as regras `deny` |
| `equipe.py` | os papéis da equipe numa tarefa (gerente, pesquisador e outros) |
| `frase.py` | a frase que conta o que foi feito, no jeito da personalidade |
| `aovivo.py` | libera a resposta frase por frase, já conferida, para a voz |
| `dispensa.py` | o que o modo Ultron começa sem perguntar |

### model/lembrancas

O que ele sabe da pessoa, e quem ele é.

| Arquivo | O que faz |
|---|---|
| `__init__.py` | vazio |
| `memoria.py` | as lembranças e a busca por sentido (um RAG local), a da pessoa e a de código |
| `memoria_base.py` | os cinco blocos que vão em toda conversa |
| `memoria_curta.py` | a conversa em andamento e como vira lembrança |
| `personalidades.py` | quem o agente é, por estilo de relógio |
| `ultron.py` | o modo Ultron: o humor e as ofensas |
| `habitos.py` | como a pessoa já organiza o e-mail; só olha e conta |

### model/email

| Arquivo | O que faz |
|---|---|
| `__init__.py` | vazio |
| `correio.py` | as contas num lugar só, os números curtos dos e-mails, os rascunhos |
| `correio_base.py` | o que as ligações têm em comum: erros, HTTP e texto |
| `correio_imap.py` | Gmail, Yahoo, iCloud e outros, por IMAP e SMTP |
| `correio_microsoft.py` | Outlook e Microsoft 365, pela Microsoft Graph |
| `correio_jarvis.py` | a caixa própria num Worker do Cloudflare (o Worker não está neste repositório) |
| `cofre.py` | fecha senhas e tokens com o Windows (DPAPI) |
| `limpeza.py` | as regras de limpeza, a simulação, a limpeza e o desfazer |
| `categorias.py` | as categorias amplas, pelo domínio e pelo assunto |

### model/criacao

Imagem, vídeo e 3D.

| Arquivo | O que faz |
|---|---|
| `__init__.py` | vazio |
| `midia.py` | o tipo, o pedido, a estimativa, o limite e a pasta |
| `midia_claude.py` | a sessão do Claude só para uma criação, e a conta dos tokens |
| `midia_validar.py` | confere o SVG, o roteiro ou o modelo antes de desenhar |
| `midia_externa.py` | o encaixe de uma ferramenta de imagem de fora |

### model/apps

| Arquivo | O que faz |
|---|---|
| `__init__.py` | vazio |
| `agenda.py` | os eventos e as datas faladas |
| `feriados.py` | os feriados nacionais, calculados aqui |
| `github.py` | as notificações e os repositórios, com dois tokens |
| `navegador.py` | o Edge com um perfil só do Jarvis |

### model/pc

| Arquivo | O que faz |
|---|---|
| `__init__.py` | vazio |
| `sensores.py` | uso, memória, temperaturas e coolers |
| `fps.py` | os quadros por segundo, pelo PresentMon |
| `placa.py` | percebe um jogo ou programa pesado na placa de vídeo |

## voz

Escuta e fala.

| Arquivo | O que faz |
|---|---|
| `__init__.py` | o resumo da pasta |
| `controlador.py` | a conversa por voz: acorda, ouve, responde e volta a dormir |
| `escuta.py` | microfone, trechos com fala, texto |
| `fala.py` | texto em som, frase por frase; as vozes Faber e do Edge |
| `aovivo.py` | fala enquanto o modelo ainda escreve |
| `turnos.py` | de quem é a vez: esperar, continuar, corrigir, retomar |
| `sentinela.py` | o agente dormindo: decide só com regras |
| `nome.py` | se a frase chama o agente pelo nome |
| `despedida.py` | "tchau" e "valeu" fecham a conversa |
| `identidade.py` | o Voice ID: quem está falando |
| `eco.py` | tira do microfone a voz do próprio agente |
| `filtro.py` | a voz mais grave e metálica do Ultron |
| `olhos.py` | qual app e janela estão na frente |
| `aparelhos.py` | microfones e caixas de som |
| `modelos.py` | baixa e confere os modelos de voz |

## view

| Arquivo | O que faz |
|---|---|
| `__init__.py` | vazio |
| `bandeja.py` | o ícone ao lado do relógio e a garantia de um agente só |
| `marca.py` | onde está cada ícone, e o de cada janela |

## ilha

As janelas. Cada `.py` que abre janela roda em processo próprio e fala com o agente pela [ponte local](arquitetura.md#a-ponte-local).

| Arquivo | O que faz |
|---|---|
| `ilha.py` | a janela da ilha |
| `painel_janela.py` | a janela do painel |
| `app_janela.py` | a janela de um app |
| `janela_whatsapp.py` | a página oficial do WhatsApp Web, com perfil próprio |
| `janela_navegador.py` | o navegador com abas |
| `overlay_relogio.py` | o relógio |
| `orbs.py` | os pontinhos em volta do relógio |
| `brilhos.py` | a luz dos relógios Reator, Triângulo e Ultron |
| `overlay_monitor.py` | os números do PC por cima de tudo |
| `desenhar_midia.py` | desenha a imagem, o vídeo e o 3D em processo próprio |
| `midia_3d.py` | das formas aos triângulos, sem placa de vídeo |
| `gancho_claude.py` | o que o Claude Code chama ao pedir permissão, perguntar ou terminar. **Não mude de lugar:** o endereço dele fica em `~/.claude/settings.json` |
| `instalar_claude.py` | põe e tira esses ganchos, com cópia do arquivo de antes |
| `mcp_escritorio.py` | as ferramentas do chefe da equipe, por MCP |

`ilha/relogios/` tem os mostradores em SVG: `digital`, `romano`, `corrida`, `bicolor`, `mergulho`, `reator`, `triangulo` e `ultron`.

### ilha/telas

As telas, em QML. Elas só mostram o que o agente manda e pedem ações: não há regra de negócio nem segredo aqui.

| Arquivo | O que faz |
|---|---|
| `Ilha.qml` | a ilha inteira: a pílula, as abas e a moldura dos apps |
| `AbaTarefas.qml` | a aba Tarefas |
| `AbaVoz.qml` | a aba Voz |
| `AbaCalendario.qml` | o mês e o dia do calendário |
| `CalendarioForm.qml` | marcar ou mudar um compromisso |
| `Conversa.qml` | a lista de mensagens |
| `CartaoPedido.qml` | o cartão de permissão ou de pergunta |
| `CartaoResultado.qml` | o cartão do que ficou pronto |
| `MidiaPlayer.qml` | a janela da criação de mídia |
| `Ondas.qml` | as barrinhas da voz |
| `Painel.qml` | a janela do painel e as abas |
| `PaginaGuia.qml` | a aba Guia |
| `PaginaGeral.qml` | a aba Geral |
| `PaginaModelos.qml` | a aba Modelos |
| `PaginaSkills.qml` | a aba Skills |
| `PaginaMemoria.qml` | a aba Memória, com o grafo |
| `PaginaApps.qml` | a aba Apps |
| `PaginaMonitor.qml` | os ajustes do monitor |
| `PaginaRelogio.qml` | os ajustes do relógio |
| `PaginaPermissoes.qml` | a aba Permissões |
| `PaginaRegistro.qml` | a aba Registro |
| `AppCalendario.qml` | o app Calendário |
| `AppEmail.qml` | o app E-mail |
| `EmailLeitura.qml` | um e-mail aberto |
| `EmailEscrever.qml` | escrever e responder |
| `EmailLimpeza.qml` | regras, categorias e simulação |
| `EmailNovaConta.qml` | ligar uma conta |
| `EmailAjustes.qml` | o que o Jarvis pode fazer com a conta |
| `EmailRolagem.qml` | a rolagem que acompanha o Tab |
| `AppGithub.qml` | o app GitHub |
| `GithubAjustes.qml` | os tokens e as permissões |
| `AppWhatsapp.qml` | o app WhatsApp |
| `WhatsappPagina.qml` | a página oficial dentro dele |
| `WhatsappAjustes.qml` | ajustes, encerrar e apagar o login |
| `AppNavegador.qml` | o navegador |
| `NavegadorPagina.qml` | uma aba dele |
| `AppEscritorio.qml` | a sala da equipe |
| `Aviso.qml` | o resultado que aparece embaixo e some |
| `Botao.qml` | o botão |
| `Campo.qml` | o campo que cresce até 4 linhas |
| `CampoLinha.qml` | o campo de uma linha, com rótulo |
| `Cartao.qml` | o bloco de uma página |
| `Chave.qml` | o interruptor |
| `Rolagem.qml` | a área que rola |
| `Seletor.qml` | a lista suspensa |

## skills

Cada pasta é uma skill, com `skill.py`, `SKILL.md` ou os dois. Veja [Skills](skills.md). `skills/_comum/` não é uma skill: é o que várias usam.

| Arquivo | O que faz |
|---|---|
| `__init__.py` | vazio |
| `controle.py` | a segurança do controle do PC: permissão, cartão, registro, parada, pastas liberadas |
| `acesso.py` | fecha uma skill para quem fala pelo servidor |
| `janelas.py` | janelas, apps instalados e botões pelo nome |
| `app_claude.py` | escreve no app do Claude |
| `contas_email.py` | as contas liberadas para o Jarvis |
| `lembrancas.py` | guardar, procurar e esquecer, para `memoria` e `dev_rag` |
| `pastas.py` | acha a pasta do projeto e recusa as do sistema |
| `cidades.py` | a base de cidades sem internet |
| `rede.py` | o acesso ao Open-Meteo |
| `visao.py` | prepara imagens e pergunta ao modelo de visão |

Além disso, algumas skills levam outros arquivos:

| Arquivo | O que faz |
|---|---|
| `catalogo_ecc/catalogo.json` | o índice do catálogo, em português |
| `catalogo_ecc/textos.zip` | os textos originais do ecc |
| `codar/guias/FLUXO.md` | como o Claude trabalha numa tarefa de código |
| `codar/guias/indice.json` | qual guia serve para quê |
| `codar/guias/nossos/` | guias feitos aqui: QML, MAUI e Blazor, scripts do Windows, Cloudflare Workers |
| `codar/guias/ecc/` | guias do ecc, sem alteração |
| `documentos/pdf.py` | faz o PDF, em processo próprio |
| `midia/plugin/` | os guias que o Claude recebe para desenhar imagem, vídeo e 3D |
| `previsao_do_tempo/normais.py` | o clima típico de cada mês |

## ferramentas

| Arquivo | O que faz |
|---|---|
| `verificar_segredos.py` | confere se algo da pessoa iria junto numa publicação |
| `gerar_icones.py` | desenha a marca e grava `recursos/marca`. Só para quem muda a marca |
| `criar_atalho.ps1` | o que o `CRIAR_ATALHO.bat` roda |

O PresentMon, se você o usar, também vai nesta pasta. Ele não faz parte do repositório.

## recursos

`recursos/marca/`, tudo feito por `ferramentas/gerar_icones.py`:

| Arquivo | O que é |
|---|---|
| `logo.svg` | o símbolo |
| `logo.png` | o símbolo em 1024 pontos |
| `logo_nome.svg` | com o nome, para fundo claro |
| `logo_nome_escuro.svg` | com o nome, para fundo escuro |
| `banner.png` | 1280 por 640, para o README e a prévia do GitHub |
| `jarvis.ico` | o ícone do Jarvis e do atalho |
| `painel.ico` | o painel |
| `calendario.ico` | o calendário |
| `email.ico` | o e-mail |
| `github.ico` | o GitHub |
| `whatsapp.ico` | o WhatsApp |
| `navegador.ico` | o navegador |
| `escritorio.ico` | o Escritório |
| `monitor.ico` | o monitor |
| `bandeja_conectado.png` | o ícone da bandeja, conectado |
| `bandeja_conectando.png` | conectando |
| `bandeja_desconectado.png` | desconectado |
| `bandeja_pensando.png` | pensando |

## docs

| Pasta | Para quem |
|---|---|
| [docs/manual](../manual/README.md) | quem usa o Jarvis, sem precisar programar |
| `docs/projeto` | quem quer entender ou mudar o código |
| `docs/imagens` | as telas usadas nos dois, com dados inventados |

`.github/` tem os modelos de issue e de pull request.

[Voltar ao índice](README.md)
