# Testes

São 66 arquivos de teste, com o `unittest` do Python. Nenhum usa a internet, uma conta ou uma chave de verdade: os serviços são falsos, e o que grava usa uma pasta temporária.

## Rodar

No Windows, na pasta do projeto, com o Python que o `ABRIR_AGENTE.bat` preparou. No `cmd`:

```bat
set PY=%USERPROFILE%\.dizai\python\Scripts\python.exe
%PY% testes\test_skills.py
%PY% testes\test_skills.py -v TesteSkills
for %f in (testes\test_*.py) do %PY% %f
```

Os nomes depois do arquivo são de classe (`TesteX`) ou de teste (`TesteX.test_y`). Rode cada arquivo sozinho, e não com `unittest discover`: alguns trocam módulos por falsos, e um atrapalharia o outro.

No Linux, para o que não depende do Windows:

```bash
QT_QPA_PLATFORM=offscreen PYTHONUTF8=1 python testes/test_ilha.py
```

- `QT_QPA_PLATFORM=offscreen` desenha as janelas sem uma tela.
- `CAPTURAS=<pasta>` guarda as imagens das telas nos testes que as desenham, como `test_guia.py`, `test_cartao.py` e `test_midia.py`.
- Faltou um pacote opcional? O teste dele é pulado, e o motivo aparece.

## O que muda fora do Windows

Alguns testes só rodam no Windows e são pulados. Conferido em 24/12/2026, no Linux: `test_escritorio.py` (`test_montar`) falha porque `C:/` não é uma pasta ali, e `test_skills_documentos.py` (`test_pdf_de_verdade`) falha porque o texto lido de volta do PDF vem com tabulações no lugar dos espaços.

## O que os testes não veem

- O Windows de verdade: barra de tarefas, bandeja, atalho, ganchos de teclado, o Spotify e o app do Claude.
- Os modelos: se a frase saiu boa, ou se o modelo pequeno escolheu a ferramenta certa.
- O microfone e o alto-falante.
- Os serviços: Gmail, Outlook, GitHub, Groq e Gemini podem mudar sem os falsos saberem.

Depois de mexer nisso, abra o Jarvis e veja.

## Os falsos

- `testes/claude_falso.py`: faz o papel do programa `claude`, com a mesma entrada e saída.
- `testes/claude_midia_falso.py`: o mesmo, numa criação de mídia.

## Escrever um teste

- Um arquivo por assunto, com uma linha no começo que diz o que ele confere. Junte ao que já existe antes de criar outro.
- Corrigiu um defeito? O teste novo tem de falhar no código de antes.
- Nada de esperar com `sleep` um tempo fixo: espere a condição, com um limite.
- Nomes e dados inventados: Ana, Bia, `exemplo.com`.

## O que cada arquivo confere

### Conversa, modelos e tarefas

| Arquivo | Confere |
|---|---|
| `test_turno.py` | um turno: ferramenta repetida, "disse que fez" sem fazer, erro no meio |
| `test_contexto_curto.py` | falas curtas que dependem da anterior ("e amanhã?", "repete") |
| `test_conversa.py` | a conversa por turnos: esperar, "uhum", continuar, corrigir, retomar |
| `test_frase.py` | as respostas naturais, e as prontas quando o modelo não pode |
| `test_modelos.py` | a escolha de modelo por papel |
| `test_modelo_local.py` | o cuidado com o Ollama, com um de mentira |
| `test_gemini.py` | a cota, a volta para o modelo local e o router |
| `test_equipe.py` | os papéis da equipe e as ferramentas de cada um |
| `test_tarefas.py` | a pilha de tarefas e quem as faz |
| `test_codar.py` | a pasta, os guias, a tarefa e a permissão |
| `test_dispensa.py` | o que o modo Ultron não pergunta, e o que continua perguntando |
| `test_robustez.py` | o que não pode acontecer: fila que morre, resposta trocada, dado que vaza ou se perde |
| `test_assistente.py` | a fila de avisos, o que é importante e quando chamar |

### Memória e personalidades

| Arquivo | Confere |
|---|---|
| `test_memoria.py` | as lembranças e a busca, com um modelo de mentira |
| `test_memoria_base.py` | os blocos que vão sempre, e o que só vai ao modelo local |
| `test_memoria_curta.py` | a conversa que vira lembrança, e o que a nuvem pode ver |
| `test_dev_rag.py` | a memória de código |
| `test_personalidades.py` | guardar, editar, apagar e qual vale agora |
| `test_personalidades_telas.py` | as telas das personalidades |
| `test_ultron.py` | o modo Ultron: humor, voz, lembranças marcadas e luz |
| `test_ultron_afronta.py` | o Ultron desrespeitado |

### Voz

| Arquivo | Confere |
|---|---|
| `test_voz.py` | a conversa por voz e o Claude na ilha, sem microfone nem internet |
| `test_sempre_ouvindo.py` | o agente dormindo: comandos sem modelo e "Precisa de mim?" |
| `test_palavra_que_acorda.py` | a palavra que acorda muda com a personalidade |
| `test_permissao_voz.py` | responder por voz a um pedido de permissão |

### Janelas

| Arquivo | Confere |
|---|---|
| `test_ilha.py` | a ponte local, a conversa, as permissões, o gancho do Claude e o instalador |
| `test_telas_vivas.py` | o que a pessoa escreve não se perde quando chegam dados novos |
| `test_cartao.py` | o cartão do que ficou pronto |
| `test_apps_na_ilha.py` | os apps por cima do painel da ilha |
| `test_bandeja.py` | o ícone, o painel e um agente só |
| `test_icones.py` | os arquivos de ícone e o que acontece quando faltam |
| `test_guia.py` | a aba Guia: a lista, os links e o estado de cada serviço |
| `test_relogio.py` | o relógio, os orbs e a página dele |
| `test_nucleo_relogio.py` | a ordem do desenho no Reator, no Triângulo e no Ultron |
| `test_preview_relogio.py` | as miniaturas dos estilos |
| `test_monitor.py` | os sensores, o monitor na tela e a skill |

### Apps, mídia e Escritório

| Arquivo | Confere |
|---|---|
| `test_calendario.py` | datas faladas, eventos, conflito, aviso e a janela |
| `test_correio.py` | as contas de e-mail, o app e a ponte dele, com serviços falsos |
| `test_email_estreito.py` | o app E-mail na largura da ilha |
| `test_limpeza.py` | a limpeza, com uma caixa falsa |
| `test_github.py` | o GitHub, o app e a skill, com um serviço falso |
| `test_github_estreito.py` | o app GitHub na largura da ilha |
| `test_whatsapp.py` | o WhatsApp, com uma página falsa servida em 127.0.0.1 |
| `test_navegador.py` | o navegador do Jarvis, com um lançador falso |
| `test_navegador_ilha.py` | o navegador da ilha, com o Chromium de verdade e um site de mentira |
| `test_midia.py` | o pedido, o limite, a conferência, o desenho e a janela |
| `test_escritorio.py` | o cartão, os limites, o MCP, a cota e a sala |

### Skills

| Arquivo | Confere |
|---|---|
| `test_skills.py` | carregar, ligar, desligar e importar |
| `test_skills_contrato.py` | o que o modelo lê bate com o que o código faz |
| `test_skills_basicas.py` | as básicas, com a rede simulada |
| `test_skills_apps.py` | `aplicativos` e `navegar`, com janelas falsas |
| `test_skills_pc.py` | `teclado`, `mouse` e `tela`, com um pyautogui falso |
| `test_skills_visao.py` | `visao`, com um modelo falso |
| `test_skills_email.py` | `email`, com contas falsas |
| `test_skills_documentos.py` | `documentos`: o PDF é feito de verdade numa pasta temporária |
| `test_skills_spotify.py` | `spotify`, com uma janela falsa |
| `test_skill_cli.py` | `cli`: nenhum comando roda de verdade |
| `test_claude_app.py` | `claude_app`: a caixa certa, sem apagar o que a pessoa escreveu |
| `test_catalogo_ecc.py` | o catálogo de guias |

### Projeto e segurança

| Arquivo | Confere |
|---|---|
| `test_abertura.py` | o que não pode impedir o agente de abrir, e o que a pessoa vê se ele não abre |
| `test_dependencias.py` | `requirements.txt` é a lista única, e só um essencial impede de abrir |
| `test_arquivo.py` | nada do que está guardado some |
| `test_segredos.py` | o que é segredo não sai deste PC, e o que só parece passa |
| `test_verificar_segredos.py` | o verificador acha o que não pode ser publicado |
| `test_organizacao.py` | todo módulo importa, os dados ficam na raiz e toda tela citada existe |
| `test_docs.py` | links, imagens e âncoras da documentação |

[Voltar ao índice](README.md)
