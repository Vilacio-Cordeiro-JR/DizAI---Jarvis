<p align="center">
  <img src="recursos/marca/banner.png" alt="DizAI Jarvis. Fala, pensa e faz." width="820">
</p>

Um assistente em português que mora no seu Windows: você fala ou escreve, e ele responde, lembra e faz.

Ele roda com um modelo no próprio PC, com serviços da nuvem ou com os dois. Nada que mexe no computador ou sai em seu nome vem liberado: você liga o que quer, e ele pergunta antes.

<table>
  <tr>
    <td align="center"><img src="docs/imagens/ilha-conversa.png" alt="A ilha, com uma conversa" width="300"><br>A ilha, no alto da tela</td>
    <td align="center"><img src="docs/imagens/ilha-pedido.png" alt="Um pedido de permissão para enviar uma mensagem" width="300"><br>Ele pergunta antes, com o texto inteiro</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/imagens/painel-memoria.png" alt="A aba Memória do painel" width="420"><br>O que ele sabe de você, à vista</td>
    <td align="center"><img src="docs/imagens/relogio-estilos.png" alt="Os oito estilos do relógio" width="420"><br>O relógio, que mostra o que ele está fazendo</td>
  </tr>
</table>

As telas usam dados inventados.

## O que ele faz

- **Conversa por voz ou texto.** Acorda pelo nome, sabe esperar a sua vez e pode reconhecer a sua voz.
- **Lembra.** Guarda fatos e gostos neste PC. Você vê, muda e apaga tudo.
- **Usa o computador.** Abre e fecha apps, toca no Spotify, digita, clica, olha a tela e lê arquivos das pastas que você liberar.
- **Cuida do dia.** Agenda, lembretes, feriados e previsão do tempo.
- **E-mail, GitHub, WhatsApp, calendário e um navegador**, dentro da ilha ou em janelas próprias. Enviar um e-mail ou mudar algo no GitHub sempre pede o seu sim. No WhatsApp ele só avisa: quem escreve é você.
- **Trabalha em segundo plano.** Tarefas longas não param a conversa. Se você tem o Claude Code, ele programa, cria imagens, vídeos curtos e 3D, e monta uma equipe de agentes.
- **Mostra os números do PC.** Uso, temperaturas e FPS num canto da tela.

São 38 skills, e dá para [criar a sua](docs/projeto/skills.md#criar-uma-skill) com um arquivo Python.

Experimente dizer: "que horas são em Tóquio?", "marca dentista sexta às 15h", "lembra que eu gosto de rock", "abre a calculadora", "o que você sabe de mim?". Há mais em [O que pedir](docs/manual/04-o-que-pedir.md).

## Começo rápido

1. Instale o [Python 3.11.9 de 64 bits](https://www.python.org/downloads/release/python-3119/) e marque **Add python.exe to PATH**. Do 3.11 ao 3.14 também servem.
2. Baixe este projeto em **Code > Download ZIP** e extraia a pasta inteira.
3. Dê dois cliques em **ABRIR_AGENTE.bat**. Na primeira vez ele instala o que precisa, e demora.
4. Clique no ícone perto do relógio do Windows. A aba **Guia** do painel leva você a ligar um cérebro.

Para o cérebro, escolha um:

| Cérebro | Custa | O que pede |
|---|---|---|
| [Ollama](https://ollama.com), no seu PC | nada | uma placa de vídeo com 8 GB e uns 7,6 GB no disco |
| [Groq](https://console.groq.com) | tem plano grátis | uma chave |
| [Gemini](https://aistudio.google.com) | tem plano grátis | uma chave |
| [Claude Code](https://claude.com/claude-code) | plano pago | o programa instalado e a sua conta |

O **CRIAR_ATALHO.bat** põe o ícone na área de trabalho. O passo a passo, com atualizar e desinstalar, está em [Instalar](docs/manual/01-instalar.md).

## E-mail

Abra o painel, aba **Apps**, **E-mail**, e aperte **Adicionar conta**. O passo a passo de cada serviço, inclusive o registro que o Outlook pede, está em [Contas e programas](docs/manual/02-contas-e-programas.md#gmail).

## Requisitos

- Windows. Partes do código rodam no Linux, só para os testes.
- Python de 64 bits, do 3.11 ao 3.14.
- Internet na primeira abertura.
- Para a voz: um microfone e mais uns 530 MB.

## Privacidade

- **Fica no PC:** memórias, agenda, notas e contas. O som do microfone não é gravado nem sai daqui.
- **Sai do PC** o texto da conversa, só se você escolher um modelo da nuvem. Antes, um filtro tira senhas e chaves. Ele ajuda, mas não é perfeito.
- **Nunca vão à nuvem para conversar:** as lembranças marcadas como particulares, os sensores e as mensagens do WhatsApp. A tela, só se você ligar a visão e ela for da nuvem (escolhida, ou porque o modelo principal é da nuvem).
- **Não há telemetria** nem servidor do projeto.
- **Ponto fraco conhecido:** as chaves da nuvem ficam em texto puro em `config_agente.json`. Não compartilhe esse arquivo.

A lista completa, com os limites, está em [Segurança](docs/projeto/seguranca.md).

## Documentação

| Quero | Leia |
|---|---|
| usar o Jarvis | [Manual](docs/manual/README.md) |
| resolver um problema | [Problemas comuns](docs/manual/08-problemas-comuns.md) |
| entender o código | [Arquitetura](docs/projeto/arquitetura.md) e [Módulos](docs/projeto/modulos.md) |
| criar uma skill | [Skills](docs/projeto/skills.md) |
| saber o que é gravado e como apagar | [Dados](docs/projeto/dados.md) |
| ajudar | [Contribuir](CONTRIBUTING.md) |
| avisar de uma falha de segurança | [SECURITY.md](SECURITY.md) |
| ver o que mudou | [CHANGELOG.md](CHANGELOG.md) |

O índice de tudo está em [docs/projeto](docs/projeto/README.md).

## Estrutura

```
agente.py             o começo
ABRIR_AGENTE.bat      prepara e abre
controller/           liga tudo: conversa, tarefas, janelas, painel
model/                dados e regras
  ia/                   modelos de linguagem e skills
  lembrancas/           memória e personalidades
  email/  apps/         contas, agenda, GitHub, navegador
  criacao/  pc/         mídia; sensores, FPS e placa
voz/                  escuta e fala
ilha/                 as janelas, cada uma num processo
  telas/                as telas, em QML
view/                 o ícone ao lado do relógio
skills/               uma pasta por skill
testes/               os testes
ferramentas/          verificar segredos, gerar ícones, criar atalho
recursos/             logo e ícones
docs/                 manual, projeto e imagens
```

O que é seu fica em `dados/` e `config_agente.json`, criados no uso e fora do repositório.

## Testes

Cada arquivo roda sozinho, sem internet e sem conta:

```bat
%USERPROFILE%\.dizai\python\Scripts\python.exe testes\test_skills.py
```

Veja [Testes](docs/projeto/testes.md).

## Rumo

O DizAI vai virar três apps: **DizAI Jarvis** (este), **ChatDizAI**, para falar com outras pessoas, e **ServerDizAI**, o servidor de mensagens. O foco agora é o Jarvis. A proposta de próximos passos está em [Rumo](docs/projeto/rumo.md).

## Avisos

Este é um projeto pessoal. Não tem ligação com Marvel, Disney, Meta, Google, GitHub, Microsoft, Spotify ou Anthropic, nem apoio delas. Os nomes e as marcas são dos donos.

O Jarvis usa modelos de IA, e eles erram. Leia o cartão antes de permitir.

## Licença

Ainda não definida: todos os direitos reservados até o autor escolher. O que é de outras pessoas está em [LICENCAS_DE_TERCEIROS.md](LICENCAS_DE_TERCEIROS.md).
