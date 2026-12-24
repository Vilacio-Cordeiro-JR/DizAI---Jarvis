# Problemas comuns

Dica geral: a aba **Registro** do painel conta o que o Jarvis fez e o que deu errado.

## Instalar e abrir

| Sintoma | Causa | O que fazer |
|---|---|---|
| "Não achei um Python de 64 bits" | Não há um Python 3.11 a 3.14 de 64 bits | Instale o [Python](01-instalar.md#1-instalar-o-python) e marque **Add python.exe to PATH** |
| "Falta o agente.py" | Você abriu de dentro do .zip | Extraia a pasta inteira |
| "Não consegui preparar o Python do agente" | A pasta do Python está em uso ou incompleta | Desligue o Jarvis e abra de novo |
| "Falha ao instalar as dependências" | Sem internet, ou um pacote não instalou | Confira a internet e abra de novo |
| "O Jarvis parou por causa de um erro" | Um erro ao abrir | A janela diz onde está o registro, `dados\erro_ao_abrir.log`. Leia a última linha dele |
| Não acho o ícone | O Windows escondeu | Olhe na setinha **^** e arraste o ícone para fora |
| A ilha não aparece | Está desligada | Painel, **Geral**, **Mostrar a ilha** |
| "Falta o PySide6" | Um pacote não instalou | Feche e abra pelo ABRIR_AGENTE.bat |
| "A configuração salva está travada" | Outro programa prende o arquivo (o OneDrive, por exemplo) | Feche e abra o Jarvis |

## Conversa

| Sintoma | Causa | O que fazer |
|---|---|---|
| Ele só repete o que eu escrevo | Modo eco: não há cérebro | Siga a aba **Guia** |
| "O Ollama não respondeu" | O Ollama está fechado ou não instalado | Abra o Ollama |
| Demora na primeira resposta | O modelo estava dormindo | Espere uns 10 segundos |
| Ficou em pausa | Um jogo ou programa pesado usa a placa | Feche-o, ou ponha uma chave da Groq ou do Gemini |
| Não lembra de mim | Falta o modelo de busca | Instale o [EmbeddingGemma](02-contas-e-programas.md#busca-na-memória-embeddinggemma) |

## Voz

| Sintoma | Causa | O que fazer |
|---|---|---|
| Não acorda | O nome é outro, ou a transcrição não entende | Veja o nome na aba **Voz** (de fábrica, Jarvis) e use **Ensinar o nome**. No modo Ultron, diga "Ultron" |
| Ignora o que eu falo | A voz aprendida não bateu | **Esquecer minha voz** e ensine de novo |
| A voz ficou robótica | O Edge falhou ou a internet caiu: entrou a Faber | Espere um pouco ou confira a internet |
| "Não consegui falar" continua na tela | O aviso fica até religar | Desligue e ligue a voz |
| Troquei a caixa de som e ele não usa | A lista não se atualiza com o microfone aberto | Desligue e ligue a voz |

## Ações no PC

| Sintoma | Causa | O que fazer |
|---|---|---|
| "Não fiz" ao mexer no PC | Falta permissão | Ligue o controle (ou a visão) em **Permissões** |
| A ação foi recusada sozinha | O pedido venceu sem resposta | Peça de novo e responda na ilha |
| Ele parou no meio | Você mexeu no mouse ou no teclado | É de propósito. Peça de novo |
| Na nuvem ele não clica nem lê a tela | Só o modelo Local faz isso | Diga "volta pro local" |

## Apps

| Sintoma | Causa | O que fazer |
|---|---|---|
| Gmail recusa a senha | Precisa de senha de app | Veja [Gmail](02-contas-e-programas.md#gmail) |
| O Jarvis não vê os meus e-mails | A conta está fechada para ele | Libere nos **Ajustes** da conta |
| Login recusado no navegador da ilha | O site não aceita navegador embutido | Use o botão **Edge** |
| WhatsApp não avisa | O app está fechado ou sem login | Abra o **WhatsApp** e leia o código |
| Temperaturas vazias no monitor | Falta o LibreHardwareMonitor | Veja o [passo a passo](02-contas-e-programas.md#librehardwaremonitor) |
| FPS vazio ou "sem permissão" | Falta o PresentMon ou o grupo do Windows | Veja [PresentMon](02-contas-e-programas.md#presentmon-fps-dos-jogos) |
| Monitor ou relógio somem no jogo | Tela cheia exclusiva | Use tela cheia sem bordas |
| Vídeo sem som | Falta o FFmpeg | Veja [FFmpeg](02-contas-e-programas.md#ffmpeg) |
| Não cria imagem nem programa | Falta o Claude Code com conta | Veja [Claude Code](02-contas-e-programas.md#claude-code) |

[Voltar ao índice](README.md) · Próximo: [Comandos rápidos](09-atalhos-e-comandos.md)
