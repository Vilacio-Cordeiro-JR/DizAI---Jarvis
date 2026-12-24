# Ilha, painel e apps

Cada janela é um processo só dela, que fala com o agente pela [ponte local](arquitetura.md#a-ponte-local). Se uma cair, o agente continua.

**Nesta página:** [Ilha](#a-ilha) · [Permitir ou negar](#permitir-ou-negar) · [Painel e ícone](#o-painel-e-o-ícone) · [Apps dentro da ilha](#apps-dentro-da-ilha) · [Calendário](#calendário) · [E-mail](#e-mail) · [GitHub](#github) · [WhatsApp](#whatsapp) · [Navegador](#navegador) · [Monitor do PC](#monitor-do-pc) · [Relógio](#relógio) · [Criar um app](#criar-um-app)

O [Escritório e a mídia](midia-e-escritorio.md) têm página própria.

## A ilha

A ilha é uma janelinha sempre no topo do monitor, aberta junto com o agente. Fechada, ela mostra o estado do agente. Ela se abre quando você clica nela, quando chega um resultado e quando alguém precisa da sua permissão. Arraste para os lados para mudar de lugar.

Quando você clica nela, abre um conjunto: o painel no alto, o calendário do relógio embaixo e os apps ao lado do calendário (clique para abrir, ou para ligar e desligar o monitor e o relógio). Fica à esquerda; em **Apps > Relógio > Configurar > Posição**, no painel, você passa para o centro ou a direita. O calendário fica aberto até a ilha fechar. Com o relógio desligado não há calendário, e os apps ficam embaixo do painel. Avisos e pedidos continuam aparecendo no alto, no centro.

| Aba | O que faz |
|---|---|
| **Conversa** | Conversa direta com o agente, a Groq ou o Claude, no modelo que você escolher na lista. Não passa pelo servidor e funciona com ele desligado. |
| **Tarefas** | O que está sendo feito, por quem, e o que espera. Clique numa tarefa para ver o resultado, passar na frente, pausar ou cancelar. |
| **Servidor** | Liga e desliga o agente no servidor. Você entra com o **seu** nome (diferente do nome do agente), lê e envia mensagens nos seus chats e cria conversas. Usa o endereço, a porta e a API key salvos no painel. |
| **Voz** | Liga a conversa por voz, escolhe o nome que acorda o agente e o microfone. |

**Fixar** mantém a ilha aberta quando você clica fora. **Painel** abre o painel. Esc fecha. Para não usar a ilha, desligue **Mostrar a ilha** na aba **Geral** do painel.

## Permitir ou negar

As ações perigosas do agente ([Controle do PC](skills.md#controle-do-pc-teclado-mouse-e-tela)) pedem permissão na ilha, com o texto completo do que será feito. Sem resposta em 60 s, a ação é recusada. Se a ilha estiver fechada, a pergunta aparece numa caixa do Windows. O pedido não rouba o foco do teclado, o **Permitir** só funciona depois de 0,7 s, para evitar clique sem querer, e o agente não usa o teclado nem o mouse enquanto houver um pedido aberto.

## O painel e o ícone

O painel tem o visual da ilha e oito abas: **Guia** (contas, chaves e programas, com o estado de cada um), **Geral** (ilha, servidor e chats), **Modelos**, **Skills**, **Memória** ([Memória](memoria.md)), **Apps** (abre os apps do agente, como o calendário, e liga e configura o monitor do PC e o relógio), **Permissões** (controle do PC, visão e pastas liberadas) e **Registro** (o que o agente fez).

- É outro processo (`ilha/painel_janela.py` e os `.qml`), que só existe enquanto a janela está aberta. Quem guarda e aplica tudo é `controller/painel.py`, no agente. A lista da aba Guia é `model/guia.py`, e o capítulo 2 do manual sai dela.
- As chaves de API não são enviadas para a janela. Ela só mostra **Guardada**. Para trocar, escreva a nova e salve.
- O agente não clica nem digita no painel, na ilha e nos apps, para não mudar as próprias permissões.

O agente fica num ícone ao lado do relógio, na mesma área do Wi-Fi. A cor da bolinha é o estado dele no servidor.

- **Clique:** abre o painel. O X fecha só a janela, e o agente continua ligado.
- **Botão direito:** abre o painel, abre a ilha ou **desliga o agente**.
- Abrir o `ABRIR_AGENTE.bat` de novo mostra o painel que já está ligado, em vez de abrir outro agente.
- O Windows costuma esconder ícones novos na setinha **^**. Arraste o ícone para fora dela para deixá-lo sempre à vista.

Está em `view/bandeja.py` e usa o `pystray`. Sem ele, o painel abre junto com o agente, e fechar a janela desliga tudo.

## Apps dentro da ilha

O e-mail, o GitHub, o WhatsApp, o calendário e o navegador abrem por cima do painel da ilha. Embaixo ficam a faixa do relógio e a caixa de apps. **Voltar**, ao lado, mostra o painel de novo e guarda o app como estava. **Alargar** dá mais espaço (o WhatsApp Web mostra a lista e a conversa lado a lado, e na largura normal a página encolhe). **Abrir em janela** solta o app numa janela comum, e **Fixar** impede que a ilha feche quando você clica fora.

- Para abrir sempre em janelas: aba **Apps** do painel, ou `"ilha": {"appsDentro": false}`. O Escritório continua na janela dele.
- Escondidos por 10 minutos, os apps se encerram, menos com algo pela metade (um e-mail, um token, um compromisso, uma página aberta no navegador). O WhatsApp continua, para avisar das mensagens.
- **Calendário:** **Marcar** abre o formulário no dia escolhido. Clicar num compromisso muda ou apaga. O dia e a hora valem como você fala ("amanhã", "3 da tarde"), e hora vazia é o dia todo.
- **Navegador** (`ilha/janela_navegador.py`): abas, endereço e busca, com o Chromium do PySide6-WebEngine. Os logins ficam em `~/.dizai/navegador_ilha`, separados dos do Edge do Jarvis. O agente só manda abrir um endereço, e não vê o que você visita. Alguns sites recusam o login num navegador embutido (o Google costuma recusar): nesses, use o botão **Edge**. Sem o WebEngine, ou com os apps em janelas, ele abre no Edge, como antes.
- Cada app segue no processo dele (`ilha/app_janela.py`): a ilha desenha a moldura e diz o lugar (`APP_ENCAIXE`), e a janela se encaixa ali. Se a ilha se fechar, o app que estava à vista vira uma janela comum.

## Calendário

- "Marca dentista amanhã às 3 da tarde", "reunião com o João na segunda às 10", "como está o meu dia?", "o que tenho
  na semana que vem?", "desmarca o dentista". O dia e a hora vão como a pessoa falou e `model/apps/agenda.py` faz a conta
  (hoje, amanhã, sexta, próxima quinta, 25/12, 25 de dezembro, dia 5, 15h, 3 da tarde, meio-dia).
- Quando você vê ou marca algo, o calendário se abre no dia certo em cima do **Relógio** (veja abaixo) e fecha sozinho. Com o
  relógio desligado, abre numa janela própria, como a Calculadora. A janela também abre pela aba **Apps** do painel ou se você
  pedir ("abre a janela do calendário"). Funciona com a ilha desligada. Dá para trocar de mês, clicar num dia e apagar um evento com o ×, que não pede confirmação.
- "Abre o calendário" abre o do relógio, na hora e sem o modelo. Perguntas ("o que tem nele?", "feriados de abril", "mês que vem",
  "meu próximo compromisso") são respondidas pelo que `verAgenda` lê: o mês, os feriados, os dias marcados e o próximo compromisso.
- Os lembretes da skill anotacoes aparecem junto, em laranja. "Me lembra amanhã às 9" agora vira evento, que avisa.
- Aviso: 15 minutos antes (ou o que for pedido), na ilha e em voz alta se a voz estiver ligada. Evento que passou com o
  agente fechado não é avisado atrasado. Se o horário bate com outro evento, o agente avisa ao marcar.
- Só quem está neste PC vê e muda a agenda. Quem fala pelo servidor recebe uma recusa.
- "Hoje à meia-noite" vira 00:00 de hoje, que já passou: diga "amanhã à meia-noite".
- Os eventos ficam em `dados/agenda.json`, neste PC.
- A janela é outro processo e só faz o que a ponte aceita dos apps: não responde a pedidos de permissão.

## E-mail

As suas contas de e-mail numa janela só, sem precisar de domínio. Abra em **Apps > E-mail**, no painel, ou diga "abre meus e-mails".

- **Contas:** Outlook, Gmail, Yahoo, iCloud, qualquer serviço com IMAP e SMTP, e a caixa própria no Cloudflare, para
  quem tem um domínio (o Worker, `email_worker`, ainda não vem no projeto). Dá para ver todas as caixas de entrada juntas ou uma por vez, buscar, responder, arquivar e mandar para a lixeira.
- **Pastas:** clique numa conta para ver todas as pastas e marcadores dela: Com estrela, Adiados, Enviados, Compras, Importantes, Rascunhos,
  Todos os e-mails, Spam, Lixeira e os que você criou, com os não lidos. Os e-mails continuam no serviço: o app busca 30 por vez.
  Para abrir na hora, o app mostra primeiro o que viu da última vez (quem, quando e assunto) e atualiza em seguida. Isso fica em
  `dados/cache_email.json`, fechado pelo Windows como as senhas, e some quando você remove a conta. O texto dos e-mails não vai para o disco.
  Os **Agendados** do Gmail não aparecem, porque o Google não os mostra a outros programas. Se faltar uma pasta do Gmail, marque
  **Mostrar no IMAP** nas configurações dele, em Marcadores. **Rascunhos do Jarvis** são os que ficam só neste PC.
- **Permissão:** cada conta começa fechada para o Jarvis. Você libera nos **Ajustes** da conta. Depois disso ele vê as pastas, lista, lê e escreve
  rascunhos quando você pede. Para enviar, marcar, arquivar ou mandar para a lixeira, ele mostra um cartão e espera o seu sim, toda vez.
  Ele não apaga nada de vez.
- **Nuvem:** o texto dos e-mails só vai para o Gemini ou a Groq se você ligar isso na conta. Sem ligar, eles só recebem remetente e assunto
  quando você pede a lista.
- **Senhas:** ficam em `dados/contas_email.json`, fechadas pelo Windows (DPAPI): só abrem neste PC e neste usuário.
- **Anexos:** vão para `Documentos\Jarvis\Anexos`. Os de tipo perigoso (programas e scripts) não são gravados. Os do Office com macros, como `.docm`, passam.
- Os e-mails aparecem como texto simples, sem imagens nem links ativos. Os rascunhos ficam neste PC, em `dados/rascunhos_email.json`.

**Gmail, Yahoo e iCloud:** pedem uma *senha de app*, e não a sua senha normal. O botão da tela **Adicionar conta** abre a página certa.
No Gmail, a verificação em duas etapas tem de estar ligada. Contas de empresa ou escola podem não ter essa opção.

**Outlook, Hotmail e Live:** a Microsoft não aceita mais senha em outros programas. É preciso registrar um aplicativo seu, uma vez só:

1. Entre em <https://entra.microsoft.com>. Desde 2024 a Microsoft exige um diretório para registrar aplicativos. Se a sua conta não tem um,
   ela manda criar uma conta do Azure, que pode pedir um cartão no cadastro.
2. **Registros de aplicativo > Novo registro**. Nome: Jarvis. Em tipos de conta, escolha a opção que junta **qualquer diretório e as
   contas pessoais da Microsoft**. Deixe o endereço de redirecionamento vazio.
3. Em **Autenticação**, ligue **Permitir fluxos de cliente público** e salve.
4. Copie o **ID do aplicativo (cliente)** e cole no app E-mail, em **Adicionar conta > Outlook**.
5. O app mostra um código. Digite-o na página da Microsoft e entre na sua conta. O mesmo ID serve para todas as suas contas.

**Limpeza** (`model/email/limpeza.py`, `skills/limpeza_email`, `ilha/telas/EmailLimpeza.qml`): regras que arrumam a caixa de entrada. Diga "limpa meus e-mails"
ou abra **E-mail > Limpeza**. As regras que já vêm:

| Regra | Vai para | Como reconhece |
|---|---|---|
| Verificação | `Verify` | códigos, confirmações de conta e troca de senha, pelo assunto |
| Universidade | `University` | remetentes `.edu` e `.edu.br`, e os que você puser |
| Alertas | `Alerts` | alertas de segurança e avisos, pelo assunto |
| Propaganda | `Ads`, e a lixeira a partir de 30 dias | a categoria Promoções do Gmail; nos outros, o link de descadastro |

- Vale a primeira que servir. Um recibo, uma fatura ou um pedido com número não é propaganda, mesmo com link de descadastro. **O resto fica na caixa de entrada**, e o que tem estrela também. Propaganda que já está em `Ads` vai para a
  lixeira quando completa o prazo.
- **Categorias** (`model/email/categorias.py`): diga "cria categorias para os meus e-mails" ou use **Sugerir categorias** na tela. Ele olha as caixas de
  entrada e conta o que caberia em até 11 categorias amplas: Finanças, Viagens, Pedidos e compras, Trabalho, Estudos, Saúde, Governo e
  documentos, Tecnologia, Redes sociais, Lazer e Newsletters. Só sugere as que têm 3 e-mails ou mais. Nada é criado antes da sua escolha. As
  escolhidas viram regras, iguais para todas as contas, e valem depois das outras. O e-mail de uma pessoa (Gmail, Hotmail...) fica na entrada.
  Remetentes que ele não conhece vão para o modelo **Local**, com o domínio e até 3 assuntos: nunca para a nuvem. Sem o modelo, eles ficam
  na entrada.
- **As suas pastas primeiro** (`model/lembrancas/habitos.py`): antes de sugerir, ele olha os 200 e-mails mais novos de cada pasta sua, em cada conta. Uma pasta
  como `Banco` serve de Finanças em vez de criar outra, e cada conta pode usar a sua. Se você guarda sempre o mesmo remetente na mesma
  pasta (3 vezes, ou 2 se for uma pessoa), ele sugere continuar assim.
- **O que ele aprende** fica em **O que aprendi com você**, na tela, ou pergunte "o que você aprendeu sobre os meus e-mails?". Um remetente que você
  tira da lista 2 vezes passa a ficar na entrada, e uma categoria que você recusa ou apaga não é mais sugerida. Desfazer também conta, se
  a limpeza era de até 5 remetentes. Nada do que ele aprende manda e-mails para a lixeira. Dá para esquecer um por um, ou desligar. Fica em
  `dados/limpeza_email.json`, só neste PC.
- **Mudar:** na tela, ou conversando: "propaganda agora com 60 dias", "e-mails da usp.br são da universidade", "nunca mexa nos da loja X".
- **Sempre em dois passos:** a simulação mostra a lista e não muda nada. Só depois do seu sim ele move, e só o que estava na lista. O Jarvis só
  limpa contas liberadas, e mostra um cartão toda vez.
- **Limpeza completa** (botão na tela, ou "faz uma limpeza completa no meu e-mail"): olha também todas as pastas, para reorganizar tudo com as regras de hoje, e
  mostra em grupos de onde sai e para onde vai. O que sairia de uma pasta que você mesmo fez vem desligado. Só não conta como sua a pasta que a
  limpeza criou, e as quatro primeiras (Ads, Verify, Alerts e University). Enviados, Rascunhos, Spam e Lixeira ficam de fora, e no Gmail também o que está arquivado sem
  marcador. No Gmail, o que você guardou numa pasta sua não vai para a lixeira por estar também na entrada. São até 20 mil e-mails por vez. Numa
  caixa muito grande leva minutos: dá para acompanhar e parar. Dela ele não aprende nada.
- **No Gmail**, antes de mandar algo para a lixeira, ele pergunta os marcadores de cada e-mail. Se está num marcador seu, ou se não deu para saber, o e-mail fica, e a prévia diz quantos.
- Um fim de endereço solto ("com.br", "gov.br") é recusado numa regra, porque pegaria quase tudo.
- **Desfazer** traz de volta a última limpeza. Nada é apagado de vez, mas o Gmail esvazia a lixeira sozinho depois de 30 dias.
- Quem escolhe são as regras, aqui no PC: ninguém abre o texto dos e-mails, só remetente, assunto e data. A caixa do domínio próprio não tem marcadores, então
  a limpeza não funciona nela.

## GitHub

As suas notificações e os seus repositórios, e o que o Jarvis pode fazer neles. Abra em **Apps > GitHub**, no painel, ou diga "abre o app do GitHub".

- **Dois tokens**, cada um opcional, porque o GitHub não mostra as notificações a um token fine-grained. O botão de **Ajustes** abre a página certa:
  - **Repositórios:** fine-grained (`github_pat_`), só nos repositórios que você marcar, com Contents, Issues e Pull requests em leitura e escrita. Vence
    em 90 dias. **Trocar token** guarda o novo sem mudar o que você liberou, se for da mesma conta.
  - **Notificações:** clássico (`ghp_`), só com o escopo `notifications`. Com qualquer outro escopo, o app recusa.
- **Acesso por repositório:** todos começam em **Fechado**. **Só ver** deixa o Jarvis ler arquivos, issues e PRs. **Ver e mexer** deixa também criar issue,
  comentar, salvar um arquivo (um commit), criar branch, abrir PR e fazer merge. Só você muda isso, e só na janela.
- **Cartão:** tudo o que muda um repositório mostra antes o texto inteiro ou o diff, e espera o seu sim, toda vez. Se o arquivo ou o PR mudar no meio, nada é feito.
- **O que ele não faz:** apagar, forçar push, e mexer em workflows, configurações, colaboradores ou segredos. Não existe função para isso.
- **Segredos:** um texto que parece ter senha, token ou chave não é enviado (`model/segredos.py`). Na dúvida ele recusa, até em código como `token = pegar_token()`.
- **Nuvem:** o Gemini e a Groq só leem arquivos, issues e PRs se você ligar isso nos Ajustes. Sem ligar, só veem nomes e títulos. Quem fala
  pelo servidor não usa o seu GitHub.
- Os tokens e as permissões ficam em `dados/github.json`, com os tokens fechados pelo Windows (DPAPI). **Remover** tira o token deste PC. Para ele deixar de valer, apague-o também no site do GitHub.
- Como o modelo deve usar as ferramentas está em `skills/github/SKILL.md`.

## WhatsApp

O WhatsApp Web oficial numa janela do Jarvis, como num navegador: você lê e escreve nela. O Jarvis só vê as notificações, para avisar.

- **Abrir:** "abre meu zap" ou o ícone WhatsApp na ilha. Na primeira vez, leia o QR com o celular (Aparelhos conectados).
- **Precisa do `PySide6-WebEngine`**, que o `ABRIR_AGENTE.bat` instala na próxima abertura: uns 175 MB, ou até 260 MB se o PySide6 também
  for atualizado. Sem ele, o resto do Jarvis funciona, e a janela diz o que falta.
- **Avisos:** "Mensagem de Ana." Várias da mesma pessoa viram um aviso só. Ele espera você sair do jogo ou da chamada na tela, não corta a
  fala e respeita o "não me incomode". O texto só é lido se você pedir: "o que ela disse?", "tem mensagem?", "resume as do grupo".
- **Pessoas importantes:** "a Ana é importante", "quem é importante?", ou em Ajustes. Ele avisa delas primeiro, e de novo em 30 segundos se
  insistirem (para os outros, em 2 minutos). "Só me avisa das importantes" cala o resto. "Ana" vale para "Ana Souza".
- **Fechar só esconde** a janela, para os avisos continuarem. Para parar: "fecha o zap", ou Ajustes, Encerrar.
- **Silenciar:** "silencia o zap por uma hora", "para de avisar da Ana" (vale até o Jarvis fechar).

O que ele não faz: não lê a página, não põe código nela, não escreve e não envia. Ele só conhece as notificações
que chegaram com a janela aberta, e só o começo das mensagens longas.

**Local Only.** Nomes e textos não vão para Claude, Gemini, Groq, tarefas, registro, memória nem disco. Com a conversa num modelo da nuvem, as
ferramentas não existem. As vozes do Edge passam pela Microsoft, e com elas ele diz só "Chegou mensagem no WhatsApp"; a Faber diz o nome e
lê o texto. A janela some das capturas de tela (e da transmissão da tela). O login fica em `~/.dizai/whatsapp`, fora do OneDrive;
**Sair e apagar o login deste PC** está nos Ajustes, e no celular é preciso tirar o PC de Aparelhos conectados.

**Risco:** a página é a oficial, mas o navegador é o do Qt, que se apresenta como Chrome, porque o WhatsApp Web recusa os que não conhece. O
WhatsApp só considera oficial o uso num navegador comum ou no app dele, e pode mostrar um alerta, parar de abrir ou restringir a conta.

Ajustes em `config_agente.json`, `"whatsapp"`: `avisos`, `voz`, `esconderAoFechar`, `proteger` (ligados), `iniciarJunto`, `soImportantes` (desligados)
e `importantes` (a lista de nomes, que fica nesse arquivo).

## Navegador

O navegador do Jarvis é o Edge que já vem no Windows, com um perfil só dele. Abra em **Apps > Navegador**, no painel, ou diga "abre a página do GitHub" ou
"abre o repositório casa no navegador". Os botões **Abrir** do app GitHub também usam este.

- **Logins separados:** ficam em `~/.dizai/navegador`, fora do OneDrive, e continuam lá depois de fechar. O Edge não entra sozinho com a conta do Windows nem
  sincroniza nada neste perfil. Para sair de tudo, feche o navegador e apague essa pasta.
- **O Jarvis só abre a página.** As skills não leem os nomes, não clicam e não escrevem nas janelas dele. A exceção é a imagem da tela: se você pedir para ele
  olhar a tela, o que estiver aparecendo vai junto.
- Por voz ou texto, só páginas do GitHub, e só para quem está neste PC, com o controle do PC ligado. Os outros sites continuam no seu navegador (`abrirSite`).
- Sem o Edge, a página abre no seu navegador, e ele avisa.

## Monitor do PC

Um MSI Afterburner dentro do agente: textos por cima de tudo, num canto da tela, com o uso e as temperaturas do PC e o FPS do
jogo. Como no Afterburner, cada grupo tem a sua cor (processador e RAM em azul, placa e VRAM em verde, FPS em rosa), os números
são laranja e o FPS e o frametime são brancos, com o gráfico do frametime embaixo.

- Liga e desliga na aba **Apps** do painel (chave do card **Monitor do PC**) ou por voz: "Jarvis, liga o monitor",
  "tira o monitor da tela". Em **Configurar** (dentro do painel) você escolhe item por item o que aparece, o canto da tela, o
  tamanho do texto e de quanto em quanto tempo atualiza. Cada item mostra quanto está marcando agora.
- Os textos não recebem clique nem teclado (os cliques passam para o que está atrás) e não aparecem na barra de tarefas.
  O monitor é outro processo, desenhado pelo Windows (sem OpenGL), que só redesenha quando um número muda: quase nada de
  processador e nada da placa de vídeo. Ele fecha junto com o agente e volta ligado se estava ligado.
- Em jogos, use a tela cheia **sem bordas** (borderless): na tela cheia exclusiva o Windows não deixa janela nenhuma por cima
  (o Afterburner consegue porque o RivaTuner se injeta no jogo, o que não fazemos).
- "Quanto está a temperatura do processador?", "a placa está esquentando?", "quanta RAM estou usando?": a skill
  `monitor_pc` lê os sensores na hora (`lerSensores`). Também liga e desliga o monitor e muda os itens.
- **Local Only**: esses números só vão para o modelo deste PC. Quando a conversa ou a tarefa vai para um modelo da nuvem,
  as ferramentas nem são oferecidas (`contexto_agente.SO_LOCAL`, em `model/ia/cerebro.py` e `controller/router.py`), e se forem
  chamadas recusam. Quem fala pelo servidor também não usa.

De onde vem cada número (sem instalar nada):

| Item | Fonte |
|---|---|
| Uso total e da thread mais usada, clock efetivo, RAM, tempo ativo/leitura/escrita do disco do C:, espaço, rede | contadores do Windows (os do Gerenciador de Tarefas) |
| Uso, temperatura, clock, consumo e cooler da placa, VRAM e clock da memória de vídeo | `nvml.dll`, que vem com o driver NVIDIA |
| Temperatura do SSD | a consulta de temperatura do próprio Windows, sem administrador |
| Temperatura (Tctl/pacote), hotspot, cada núcleo, voltagem e consumo do processador; coolers da placa-mãe; hotspot e temperatura da memória da placa; temperatura da RAM | **LibreHardwareMonitor** |

O Windows não entrega temperatura e voltagem do processador nem os coolers da placa-mãe sem um driver. Para eles, abra o
[LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) como administrador (ele instala o driver
PawnIO) e ligue **Options > Remote Web Server** com o endereço `127.0.0.1` e a porta `8085`. O agente lê
`http://127.0.0.1:8085/data.json`. Se o servidor estiver em outro endereço, troque em **Apps > Monitor do PC > Configurar >
Endereço dos sensores** e clique em **Salvar e testar**. O campo aceita só este PC ou um IP da rede de casa (10.x, 172.16-31.x,
192.168.x), nunca a internet. Num IP da rede, outros aparelhos da casa também veem os sensores. Sem ele, esses itens ficam vazios
(no monitor, a linha some).

Não dá para ler: o consumo **da fonte** (só fontes com USB, como as Corsair HXi/AXi, informam; sem isso o item "Consumo do PC"
soma processador e placa, e diz que é estimado) e a temperatura da RAM em DDR4 (só DDR5 tem sensor).

**FPS** (`model/pc/fps.py`): o FPS, o tempo de quadro e o gráfico do frametime do programa na janela da frente vêm do
[PresentMon](https://github.com/GameTechDev/PresentMon) da Intel (o programa de linha de comando `PresentMon-x.y.z-x64.exe`, em
`ferramentas\`). Ele só escuta os eventos que o Windows já registra a cada quadro (ETW): não injeta nada no jogo
e não instala driver nem serviço, então o anti-cheat não é afetado. Quem roda o PresentMon é o monitor na tela, só enquanto um
item de FPS está marcado; ele grava o FPS em `dados/fps.json` para o agente responder. Para funcionar sem administrador, o seu
usuário do Windows precisa estar no grupo **Usuários de log de desempenho** (Gerenciamento do computador > Usuários e grupos
locais > Grupos, ou `Add-LocalGroupMember -SID S-1-5-32-559 -Member $env:USERNAME` num PowerShell de administrador) e sair e
entrar de novo no Windows. Sem isso, a página do Monitor avisa "sem permissão" e o FPS fica sem leitura; o resto continua funcionando.

- As escolhas ficam em `config_agente.json` ("monitor"); o monitor lê `dados/monitor.json`.

## Relógio

Um relógio pequeno e fixo embaixo, à esquerda, no centro ou à direita, acima da barra de tarefas. Ele não recebe clique nem teclado (os cliques
passam para o que está atrás) e é uma segunda ilha: os orbs em volta mostram o que o agente está fazendo. O calendário dele
abre junto com a ilha do topo ([Ilha](#a-ilha)).

- **Apps > Relógio > Configurar**, no painel: oito estilos (Mergulho, Romano, Corrida, Digital, Bicolor, Reator, Triângulo e Ultron), três tamanhos, a posição, o ponteiro
  de segundos e a marca do próximo compromisso (um triângulo laranja na hora dele, até 12 h antes; no Digital, "PRÓX. 15:00").
- **Orbs**: em espera, só dão voltas em volta da caixa. Com o agente trabalhando, viram uma animação em cima do mostrador:

| Animação | Quando |
|---|---|
| Onda | ouvindo você, ou com a conversa por voz aberta |
| Órbitas | pensando |
| Globo | pesquisando, lendo ou vendo algo |
| Cubo | usando uma ferramenta ou o PC, ou com uma tarefa em andamento |
| Faixa | respondendo |
| Formas em âmbar | esperando a sua permissão |

- **Reator, Triângulo e Ultron** (`ilha/brilhos.py`): têm luz própria. Os orbs só dão voltas, e as peças do mostrador mostram o estado: respiram em espera, uma
  luz dá voltas pensando, duas varrem buscando, acendem uma a uma numa tarefa, piscam em âmbar esperando permissão e, falando, seguem o volume da voz.
- **Personalidade:** cada estilo guarda a sua, e o Ultron muda também a voz e a palavra que acorda. Veja [Personalidades e modo Ultron](memoria.md#personalidades-e-modo-ultron).
- **Núcleo por cima dos ponteiros** no Reator (a bolinha), no Triângulo (o triângulo do meio) e no Ultron (o capacete).
- **Calendário**: cresce a partir do relógio quando você pergunta da agenda ou marca algo (30 s; "fecha o calendário" fecha antes), com a ilha (até ela fechar) e sozinho 10 minutos antes de um
  compromisso ou lembrete (20 s, uma vez). Mostra o mês, os feriados nacionais, o próximo feriado e o que está marcado.
- **Cronômetro** (skill `cronometro`): "liga" mostra no zero, "dispara" começa a contar, "registra" anota o tempo sem parar e "para" para.
  Registrar e parar valem o tempo de quando você começou a falar. O ponteiro dos segundos vai às 12h e conta, com o tempo em números embaixo. No Corrida, a hora continua e quem conta são os
  mostradores pequenos: segundos à esquerda e minutos à direita (uma volta em 30 min). No Digital, o visor vira o de um Casio: ST,
  minutos, segundos e centésimos. Os orbs ficam em volta da caixa, sem cobrir a
  contagem. Pausado, fica parado no tempo; zerado, volta à hora depois de 5 min, ou com "fecha o cronômetro".
- É outro processo, desenhado pelo Windows (sem OpenGL). Com um jogo na placa de vídeo, os orbs param e ele só anda uma vez por segundo.
  Na tela cheia exclusiva o Windows não deixa nada por cima. Se o monitor do PC estiver no mesmo canto, fica em cima do relógio;
  com a ilha aberta deste lado, ele vai para o lado dela.
- As animações do agente trabalhando são do [thinking-orbs](https://github.com/Jakubantalik/thinking-orbs), de Jakub Antalik (MIT; a
  licença está em `ilha/orbs.py`). Um estilo novo é um `.svg` em `ilha/relogios/`, com as mesmas camadas, e uma linha em `ESTILOS`
  de `ilha/overlay_relogio.py` e de `controller/relogio.py`.
- As escolhas ficam em `config_agente.json` ("relogio").

## Criar um app

1. A tela: `ilha/telas/App<Nome>.qml`. Reaproveite `Botao`, `Campo`, `Chave`, `Seletor`, `Rolagem` e `Aviso`.
2. Uma linha em `APPS`, em `controller/painel.py`: nome, ícone, descrição e como abrir. A grade da ilha tem 3 colunas de 7.
3. Uma linha em `ACOES_POR_APP`, em `controller/ponte_local.py`, com o que a janela pode pedir. As ações começam com o nome do app, e a janela só recebe o que começa com ele.
4. Quem atende, em `controller/caixa_<nome>.py`, e os dados, em `model/apps/`.
5. O ícone, em `ferramentas/gerar_icones.py` e em `APPS` de `view/marca.py`.
6. A janela se abre com `env=ponte.ambiente("app", nome)`, que leva a chave dela. Quem usa `ControladorIlha._abrirApp` já tem isso.

[Voltar ao índice](README.md)
