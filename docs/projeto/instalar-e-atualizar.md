# Instalar, atualizar e publicar

O passo a passo para quem usa está no [manual](../manual/01-instalar.md). Aqui está o que acontece por dentro, e como publicar o código sem levar os seus dados.

## O que o ABRIR_AGENTE.bat faz

```mermaid
flowchart TD
    a["ABRIR_AGENTE.bat"] --> b{"O Python do agente existe?"}
    b -->|"não"| c{"Há um Python de 3.11 a 3.14, de 64 bits?"}
    c -->|"não"| d["Diz o que baixar e para"]
    c -->|"sim"| e["Cria o ambiente na pasta .dizai do usuário"]
    b -->|"sim"| f["dependencias.py"]
    e --> f
    f --> g{"Falta um pacote essencial?"}
    g -->|"sim, e não instalou"| h["Mostra o erro e para"]
    g -->|"não"| i["pythonw agente.py"]
```

- O ambiente fica em `%USERPROFILE%\.dizai\python`, um caminho curto de propósito: no Python da Microsoft Store, os arquivos do PySide6 passam do limite de 260 letras do Windows.
- `requirements.txt` é a lista única. Uma linha com `# opcional` não impede o agente de abrir. Um opcional que não instala é tentado de novo a cada abertura.
- O Python 3.15 ainda não serve: o `sherpa-onnx` 1.x não tem versão para ele.
- Um erro ao abrir vai para `dados/erro_ao_abrir.log`, sem as chaves, e uma janela mostra onde.

**À mão**, para mexer no código:

```bat
git clone <endereço deste repositório>
cd <a pasta criada>
ABRIR_AGENTE.bat
```

Para ver as mensagens no terminal, rode `%USERPROFILE%\.dizai\python\Scripts\python.exe agente.py` no lugar do `.bat`.

## Baixado depois

| O quê | Quando | Onde |
|---|---|---|
| Modelos de voz, uns 530 MB | ao apertar **Ligar voz** | `~/.dizai/voz`, com o SHA256 conferido |
| `qwen3.5:9b`, uns 7,6 GB, e `embeddinggemma` | você, com `ollama pull` | no Ollama |
| Claude Code, LibreHardwareMonitor, PresentMon | você, se quiser | veja [Contas e programas](../manual/02-contas-e-programas.md) |

## Atualizar

Com o Git: desligue o agente, `git pull`, abra de novo. `dados/`, `config_agente.json` e `.env` não estão no repositório e não são tocados. Um pacote novo em `requirements.txt` instala sozinho.

Com o .zip, siga [Atualizar](../manual/01-instalar.md#atualizar), no manual.

- Uma chave nova de configuração entra com o valor de fábrica, e as suas ficam como estavam.
- `ilha/gancho_claude.py` não muda de lugar: o caminho inteiro dele está em `~/.claude/settings.json`. Se você mudar a pasta do projeto, rode o `CONECTAR_CLAUDE.bat` outra vez.
- O atalho aponta para a pasta: mudou a pasta, rode o `CRIAR_ATALHO.bat`.

## Publicar sem levar segredos

Vai ao repositório só o código, com a memória e as personalidades de fábrica, que estão no próprio código (`model/lembrancas/memoria_base.py` e `personalidades.py`). O que você ensinou ao Jarvis fica em `dados/`, e o `.gitignore` o segura.

Antes de cada `git push`:

1. Veja o que vai: `git status` e `git diff --cached --stat`.
2. Rode o verificador, com o seu nome e o que mais for seu:

   ```bat
   python ferramentas\verificar_segredos.py --nome Ana --nome Silva
   ```

3. Só publique se ele disser que está limpo e sair com 0.

| Saída | Quer dizer |
|---|---|
| 0 | limpo |
| 1 | achou algo, ou não conseguiu ler um arquivo |
| 2 | não havia o que conferir |

Ele olha os arquivos que o Git guarda e os novos que o `.gitignore` não segura, e abre os `.zip`. Procura chaves, senhas, e-mails, caminhos do PC, os nomes que você passar e arquivos que nunca podem ir. Um segredo nunca aparece inteiro.

**Ele não vê:**

- os commits antigos. Uma chave que já entrou num commit continua lá: troque a chave no serviço;
- imagens. Olhe cada captura de tela antes de publicar;
- uma skill sua importada, que fica junto das do projeto em `skills/`. Veja se ela aparece no `git status`.

No GitHub, vale ligar **Secret scanning** e **Push protection**, em **Settings**, na parte de segurança.

O banner da prévia do link é posto à mão, em **Settings > General > Social preview**: use `recursos/marca/banner.png`.

[Voltar ao índice](README.md)
