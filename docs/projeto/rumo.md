# Rumo do projeto

**Isto é uma proposta.** Nada aqui tem data nem promessa. A ordem pode mudar.

## Três apps

O DizAI vira três programas, cada um com o seu repositório:

```mermaid
flowchart LR
    j["DizAI Jarvis: o agente deste PC"] <--> s["ServerDizAI: leva as mensagens"]
    c["ChatDizAI: conversar com pessoas"] <--> s
```

| App | O que é | Situação |
|---|---|---|
| **DizAI Jarvis** | o assistente: voz, apps, tarefas e controle do PC | é este repositório, e o foco de agora |
| **ChatDizAI** | o cliente para falar com outras pessoas, no PC e no celular | depois |
| **ServerDizAI** | o servidor de mensagens que liga os dois | existe um roteador à parte; organizar é para depois |

O Jarvis continua inteiro sem os outros dois. O que os une é o formato das mensagens: um JSON por linha, descrito em [Arquitetura](arquitetura.md#o-servidor-de-conversas).

## Prioridade alta

Segurança, e o que hoje engana quem usa:

1. **Chaves da nuvem fechadas pelo Windows.** Hoje ficam em texto puro em `config_agente.json`. O cofre do e-mail e do GitHub (`model/email/cofre.py`) já serve para isso.
2. **Rascunhos de e-mail** fechados do mesmo jeito, e apagados junto com a conta.
3. **Endereço Local em outro computador** conta como "deste PC" e recebe o que é particular. Avisar, ou tratar como nuvem.
4. **Anexos:** pensar no `.docm` e nos outros com macros, e pôr no arquivo a marca "veio da internet".
5. **Conferir no Windows de verdade** o que só foi testado com falsos: os três `.bat`, a janela de erro, os ícones e o atalho.
6. **Escolher a licença.** Sem ela, ninguém pode legalmente usar nem mudar o código.

## Prioridade média

- **Avisar quando algo falha em silêncio:** a pilha de tarefas que não grava (`model/tarefas.py`) e a detecção de jogos que se desliga com um erro (`model/pc/placa.py`).
- **O × do calendário** apaga sem perguntar: pedir confirmação ou dar um "Desfazer".
- **"Senhor" nas frases prontas** (`controller/assistente.py`): usar o tratamento da memória base.
- **"Hoje à meia-noite"** vira 00:00 de hoje, já passado (`model/apps/agenda.py`).
- **A cidade de fábrica** é fixa: perguntar na primeira vez.
- **Títulos de tarefas locais** que seguem para a nuvem quando a conversa muda de modelo.
- **A área de transferência** volta 0,2 s depois de colar: num app lento pode sair o texto antigo, e uma imagem copiada se perde.
- **Terminal pelo título da janela** (`teclado`): olhar também o programa, como `navegar` já faz.
- **A caixa própria no Cloudflare** é citada no app E-mail, mas o Worker não está aqui: publicar ou tirar da tela.
- **Ligação cifrada com o servidor**, antes de ligar o agente a uma rede de fora.

## Prioridade baixa

- **Ferramentas com nomes parecidos**, que confundem um modelo pequeno: `clicar` e `clicarEm`, `digitarTexto` e `escreverEm`, `criarLembrete` e `marcarEvento`, `esquecer` e `esquecerDoDev`.
- `lerArquivo` pedir a parte seguinte de um arquivo grande.
- Documentos de Word, além de PDF, txt e md.
- O relógio com esferas redesenhar menos vezes em repouso.
- A ilha se ajustar quando muda só o monitor principal ou a barra de tarefas.
- Python 3.15, quando o `sherpa-onnx` tiver versão.
- **Um instalador (.exe).** Empacotar junto o PySide6 (LGPL) e o que vem com o pyautogui (GPL) traz obrigações que o código sozinho não tem. Veja [LICENCAS_DE_TERCEIROS.md](../../LICENCAS_DE_TERCEIROS.md).

## Ideias

- Criar mídia com um modelo deste PC. Hoje a "ferramenta local" só responde que está em stand by.
- Uma área de automações, feita de tarefas que se repetem.
- Testes automáticos no GitHub, num Windows.

Tem uma ideia ou achou um defeito? Abra uma [issue](../../CONTRIBUTING.md#contar-um-problema).

[Voltar ao índice](README.md)
