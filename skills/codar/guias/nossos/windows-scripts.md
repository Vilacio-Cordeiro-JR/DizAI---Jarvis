# Scripts de Windows: .bat e PowerShell

## .bat
- Sem acentos no `.bat`, ou com `chcp 65001 >nul`. Final de linha CRLF.
- Caminhos sempre entre aspas e a partir de `%~dp0`: a pasta atual pode ser qualquer uma. `cd /d "%~dp0"` troca também de disco.
- Dentro de `if (...)` e `for (...)`, `%VAR%` tem o valor de antes do bloco. Use `setlocal EnableDelayedExpansion` e `!VAR!`. Nesse modo, `!` em caminhos e textos some.
- `if errorlevel 1` quer dizer "1 ou mais". Termine com `exit /b <código>`.
- Deixe o `.bat` pequeno, chamando um `.ps1`: `powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0x.ps1"`.

## PowerShell
- O Windows traz o **5.1**, não o 7. No 5.1 não há `&&`, `||`, `??`, ternário nem `-Parallel`.
- `.ps1` com acentos: UTF-8 **com BOM**, ou o 5.1 lê errado. Para gravar um texto sem BOM no 5.1: `[IO.File]::WriteAllText(...)`.
- `$ErrorActionPreference = "Stop"` não vale para programas externos. Depois deles, veja `$LASTEXITCODE`. Com `2>&1`, a saída de erro deles pode virar exceção.
- `-LiteralPath` para caminhos com `[` ou `]`. Monte com `Join-Path`.
- Uma lista com um item só vira o próprio item: use `@(...)` antes de `.Count`.
- Ao chamar um programa, passe os argumentos num array (`& $exe @args`). Nunca `Invoke-Expression` com texto de fora.

## Instaladores e scripts que mudam arquivos
- Confira tudo antes de tocar em algo: programa fechado, arquivos iguais aos esperados (SHA256), espaço e permissão.
- Faça backup, aplique, teste e, se falhar, volte tudo, inclusive apagando o que era novo.
- Rodar duas vezes não pode estragar nada. Não peça administrador sem precisar.
- `Remove-Item -Recurse` só em caminho montado pelo próprio script e conferido: uma variável vazia apaga a pasta errada.
- Na pasta do OneDrive, um arquivo pode estar travado ou só na nuvem: trate a falha de cópia.
