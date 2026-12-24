# Instalar

## O que o PC precisa

- **Windows.** O Jarvis foi feito para o Windows.
- **Python de 64 bits**, da versão 3.11 à 3.14. É o programa que faz o Jarvis funcionar.
- **Internet** na primeira abertura, para baixar os pacotes.
- **Um cérebro:** Ollama, Groq, Gemini ou Claude. Veja [Contas e programas](02-contas-e-programas.md).
- Para o modelo que roda no próprio PC (Ollama): uma **placa de vídeo com 8 GB** e uns 7,6 GB livres no disco. Sem isso, use um serviço da nuvem.

Para a voz, são mais uns 530 MB, baixados uma vez.

## 1. Instalar o Python

1. Baixe o [Python 3.11.9](https://www.python.org/downloads/release/python-3119/), o arquivo "Windows installer (64-bit)".
2. No instalador, marque **Add python.exe to PATH**.
3. Termine a instalação.

Já tem um Python 3.11, 3.12, 3.13 ou 3.14 de 64 bits? Serve. O 3.15 não serve.

## 2. Baixar o Jarvis

1. Na página do projeto no GitHub, aperte **Code** e depois **Download ZIP**.
2. **Extraia o .zip inteiro** numa pasta. Não abra nada de dentro do .zip.

Escolha um lugar fixo. Se mudar a pasta depois, refaça o atalho.

## 3. Primeira abertura

1. Dê dois cliques em **ABRIR_AGENTE.bat**.
2. Uma janela preta aparece. Ela prepara um Python só para o Jarvis e instala os pacotes. Pode demorar. Não feche.
3. Quando terminar, a janela some e o Jarvis abre.

Se a internet cair, abra de novo. Ele instala o que faltou. Se só uma parte opcional falhar (voz, por exemplo), o Jarvis abre mesmo assim e avisa.

Na primeira vez você vai ver:

- um **ícone** perto do relógio do Windows (às vezes escondido na setinha **^**);
- a **ilha**, uma pílula escura no alto da tela;
- um **relógio** embaixo, à esquerda.

Clique no ícone para abrir o **painel**. Se ainda não houver um cérebro, ele abre na aba **Guia**. Siga o [capítulo 2](02-contas-e-programas.md).

## Criar o atalho

Dê dois cliques em **CRIAR_ATALHO.bat**. Ele cria o atalho **DizAI Jarvis** na área de trabalho, com o ícone do Jarvis. Não pede senha de administrador.

Rodar de novo só refaz o mesmo atalho.

## Atualizar

1. Desligue o Jarvis: botão direito no ícone, **Desligar o agente**.
2. Baixe a versão nova e extraia numa pasta nova.
3. Copie da pasta antiga para a nova:
   - a pasta **dados** (memórias, agenda, contas);
   - o arquivo **config_agente.json** (suas escolhas e chaves);
   - o arquivo **.env**, se você criou um;
   - o **PresentMon**, se pôs um na pasta **ferramentas**;
   - as **skills** que você importou, dentro de **skills**.
4. Abra o **ABRIR_AGENTE.bat** da pasta nova.
5. Rode o **CRIAR_ATALHO.bat** de novo.
6. Se você tinha ligado os avisos do Claude Code, rode o **CONECTAR_CLAUDE.bat** de novo.

Quem usa o Git pode só rodar `git pull` na pasta. Os seus dados ficam onde estão.

As senhas guardadas só abrem no mesmo usuário do mesmo Windows. Em outro PC, entre nas contas de novo.

## Desinstalar e apagar os dados

Faça nesta ordem.

1. **Se ligou os avisos do Claude Code**, abra a pasta do Jarvis, escreva `cmd` na barra do Explorador, aperte Enter e rode `CONECTAR_CLAUDE.bat --remover`. Faça isso antes de apagar a pasta.
2. Desligue o Jarvis pelo ícone.
3. Apague a **pasta do Jarvis**. Ela leva junto memórias, agenda, contas e chaves.
4. Apague a pasta **.dizai**, na sua pasta de usuário (escreva `%USERPROFILE%` na barra do Explorador). Ela tem o Python do Jarvis, a voz, a marca da sua voz e os logins do WhatsApp e do navegador.
5. Apague o atalho **DizAI Jarvis**.
6. Se quiser, apague o que ele criou: **Documentos\Jarvis**, **Imagens\Jarvis** e **Vídeos\Jarvis**. Antes, veja se há algo que você quer guardar.

Para fechar as portas nos serviços:

- GitHub: apague os tokens no site do GitHub.
- Gmail, Yahoo e iCloud: apague a senha de app na sua conta.
- WhatsApp: no celular, em **Aparelhos conectados**, desconecte o PC.
- O Ollama e os modelos dele se desinstalam à parte.

[Voltar ao índice](README.md) · Próximo: [Contas e programas](02-contas-e-programas.md)
