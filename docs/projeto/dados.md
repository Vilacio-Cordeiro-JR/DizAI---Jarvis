# Dados: o que é gravado, onde e como apagar

Tudo o que o Jarvis aprende e guarda fica em arquivos deste PC. Nada disso vai para o repositório: o [.gitignore](../../.gitignore) segura, e `ferramentas/verificar_segredos.py` confere.

Cada JSON gravado por `model/arquivo.py` pode ter ao lado uma cópia `.bak`, um `.quebrado` (se um dia não abriu) e, por instantes, um `.tmp`. **As cópias têm os mesmos dados.** Se for apagar um arquivo, apague também as cópias dele.

Para apagar qualquer um: desligue o agente pelo ícone, apague o arquivo e as cópias, e abra de novo. Ele recomeça do padrão.

## Na raiz

| Arquivo | O que tem | Particular? | Como apagar |
|---|---|---|---|
| `config_agente.json` | as escolhas do painel e as **chaves em texto puro** | sim | apague; as escolhas e chaves voltam ao padrão |
| `.env` | chaves, se você criou | sim | apague |

## Em `dados/`

| Arquivo | O que tem | Particular? | Como apagar por dentro do programa |
|---|---|---|---|
| `memoria.json` | lembranças e os vetores delas | sim | "esquece que...", ou aba **Memória** |
| `memoria_dev.json` | notas de código | sim | aba **Memória**, DEV RAG |
| `memoria_base.json` | os cinco blocos | sim | **Memória base**, "Voltar ao padrão" |
| `memoria_curta.json` | a conversa em andamento e as que esperam resumo | sim | **Nova conversa** encerra a atual; para sumir sem resumo, apague o arquivo |
| `personalidades.json` | personalidades criadas ou mudadas | talvez | **Memória base** |
| `agenda.json` | compromissos, em texto puro | sim | calendário, × |
| `anotacoes.json` | notas e lembretes | sim | "apaga a nota..." |
| `tarefas.json` | tarefas e os resultados | sim | aba **Tarefas**, limpar as terminadas |
| `avisos.json` | avisos do Claude Code e o "não me incomode" | sim | "ignora" |
| `contas_email.json` | contas; senhas fechadas pelo Windows | sim | Ajustes da conta, **Remover conta** |
| `cache_email.json` | remetente, data e assunto do que foi visto, fechado pelo Windows | sim | some ao remover a conta |
| `rascunhos_email.json` | rascunhos, **em texto puro** | sim | descarte cada um. Não some com a conta |
| `limpeza_email.json` | regras e remetentes aprendidos, em texto puro | sim | **O que aprendi com você** |
| `limpeza_feita.json` | registro para desfazer, fechado pelo Windows | sim | só o arquivo |
| `github.json` | tokens fechados pelo Windows e o acesso a cada repositório | sim | Ajustes do app, **Remover** |
| `midia_chaves.json` | chave da ferramenta de imagem de fora, fechada pelo Windows | sim | só o arquivo |
| `midia.json` | a criação em andamento | talvez | "cancela a mídia" |
| `localidade.json` | a sua cidade | sim | diga outra |
| `controle_pc.json` | permissões, usuários e pastas liberadas | sim | aba **Permissões** |
| `controle_pc.log`, `controle_pc.1.log` | o que o agente fez no PC, no máximo cerca de 1 MB | sim | só o arquivo |
| `cli.json` | os comandos liberados | não | só o arquivo |
| `avisos_claude.log` | os últimos avisos que chegaram do Claude Code | sim | só o arquivo |
| `erro_ao_abrir.log` | o último erro ao abrir, sem chaves | talvez | só o arquivo |
| `gemini_cota.json` | pedidos do dia por modelo | não | só o arquivo |
| `ponte_local.json` | porta e chave da ponte | só com o agente aberto | some ao fechar |
| `ilha_posicao.json`, `monitor.json`, `fps.json` | posição e estado das janelas | não | só o arquivo |
| `claude_ilha.json`, `claude_codigo.json`, `claude_escritorio_*.json` | configuração das sessões do Claude abertas pelo Jarvis. O `_mcp.json` do Escritório leva o segredo da equipe, enquanto ela trabalha | o `_mcp.json`, sim | só o arquivo |
| `capturas/` | as 30 últimas capturas de tela | sim | apague a pasta |
| `midias/` | fotos e vídeos baixados com a sua permissão | talvez | apague a pasta |
| `escritorio/` | rascunho das equipes | talvez | apague a pasta |
| `guias_codigo/` | guias seus e os ativados do catálogo | não | "desativa o guia..." ou apague |

## Fora da pasta do projeto

| Onde | O que tem | Como apagar |
|---|---|---|
| `~/.dizai/python` | o Python do agente e os pacotes | apague; o `ABRIR_AGENTE.bat` refaz |
| `~/.dizai/voz` | modelos de voz (uns 530 MB) e `minha_voz.npy` | **Esquecer minha voz**, ou apague a pasta |
| `~/.dizai/whatsapp` | o login do WhatsApp Web | Ajustes, **Sair e apagar o login deste PC**, e tire o PC no celular |
| `~/.dizai/navegador`, `~/.dizai/navegador_ilha` | logins dos dois navegadores | feche o navegador e apague a pasta |
| `~/.claude/settings.json` | os ganchos, só se você ligou os avisos. Antes, uma cópia `settings.antes-da-ilha-*.json` | `CONECTAR_CLAUDE.bat --remover` |
| `Documentos\Jarvis` | documentos e anexos | à mão |
| `Imagens\Jarvis`, `Vídeos\Jarvis` | mídia criada | à mão |
| Pasta Downloads | o que você baixou pelo WhatsApp ou pelo navegador da ilha | à mão |
| Pasta temporária | `erro_ao_abrir.log`, só se `dados/` não aceitou | à mão |

`~` é a sua pasta de usuário (`%USERPROFILE%`). As conversas com o Claude Code ficam também com o próprio Claude Code, em `~/.claude`.

Apagar tudo de uma vez está em [Desinstalar](../manual/01-instalar.md#desinstalar-e-apagar-os-dados), no manual.

## `config_agente.json`, chave por chave

O padrão de cada uma está em `PADRAO`, em `model/configuracao.py`. O arquivo só precisa ter o que muda. **Uma chave que não está no `PADRAO` é ignorada ao abrir.** Mude com o agente fechado.

| Grupo | O que guarda | Detalhes |
|---|---|---|
| `servidor` | `host`, `porta` (9060), `nome`, `apiKey`, `grupo` (`mencao` ou `todas`) | [Servidor](arquitetura.md#o-servidor-de-conversas) |
| `llm` | `modo` (`nuvem` ou `local`) e, para cada um, `url`, `chave`, `modelo`, `modeloVisao` | [Nuvem ou Local](conversa-e-modelos.md#nuvem-local-ou-eco) |
| `modelos` | quem faz cada papel | [Quem faz o quê](conversa-e-modelos.md#quem-faz-o-quê) |
| `gemini` | `chave`, `router`, `orquestrador`, `complexo` | [Gemini](conversa-e-modelos.md#gemini-a-nuvem-grátis-do-google) |
| `router` | `forte`, `claude`, `limiteClaude`, `agentes`, `aceitarTarefas`, `equipe` | [Tarefas](conversa-e-modelos.md#equipe-de-subagentes-numa-tarefa) |
| `repouso`, `jogos` | `minutos` até o modelo dormir; `pausar` e `ignorar` | [Stand-by](conversa-e-modelos.md#stand-by) |
| `memoria` | `aprender`, `fimMinutos` | [Memória](memoria.md) |
| `voz` | ligada, nome, microfone, voz, ritmo e a vez de cada um | [Voz](voz.md#conversa-por-turnos) |
| `ilha` | `ativa`, `usuario`, `conectarServidor`, `appsDentro`, `appsLargos` | [Ilha](apps.md#a-ilha) |
| `claude` | `pasta` em que ele trabalha | [Claude](conversa-e-modelos.md#conversar-com-o-claude-e-ver-os-limites) |
| `monitor`, `relogio` | o que aparece e onde | [Monitor](apps.md#monitor-do-pc), [Relógio](apps.md#relógio) |
| `escritorio`, `midia` | ligar, limites de gasto, ferramenta de fora | [Mídia e Escritório](midia-e-escritorio.md) |
| `whatsapp` | avisos, voz, proteger, importantes | [WhatsApp](apps.md#whatsapp) |
| `skillsDesligadas` | as desligadas no painel | [Skills](skills.md) |
| `papeis` | versão dos papéis; não mexa | |

O ritmo da voz Faber também fica em `voz`: `velocidade` (1.12), `pausaFrases` (0.15 s), `entonacao` (0.667) e `variacaoRitmo` (0.8).

No `.env` valem `API_URL`, `API_KEY`, `MODELO`, `MODELO_VISAO`, `GEMINI_API_KEY`, `GEMINI_MODEL_ROUTER`, `GEMINI_MODEL_ORCHESTRATOR`, `GEMINI_MODEL_COMPLEX`, `SERVIDOR_HOST`, `SERVIDOR_PORTA`, `AGENTE_NOME` e `SERVIDOR_API_KEY`, enquanto o painel não tiver outra coisa salva. `DIZAI_VOZ` muda a pasta dos modelos de voz.

[Voltar ao índice](README.md)
