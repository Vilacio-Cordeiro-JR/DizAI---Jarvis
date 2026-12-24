# CRIAR ATALHO — o atalho "DizAI Jarvis" na área de trabalho, com o ícone de recursos\marca. Chamado por CRIAR_ATALHO.bat.
# Rodar de novo só refaz o mesmo atalho. Se a pasta do agente mudar de lugar, rode outra vez.

$ErrorActionPreference = "Stop"
try {
    [Console]::OutputEncoding = [Text.Encoding]::UTF8
} catch { }          # sem console: os textos saem como der

try {
    $agente = Split-Path -Parent $PSScriptRoot
    $abrir = Join-Path $agente "ABRIR_AGENTE.bat"
    $icone = Join-Path $agente "recursos\marca\jarvis.ico"
    if (-not (Test-Path -LiteralPath $abrir)) {
        throw "não achei $abrir"
    }
    $mesa = [Environment]::GetFolderPath("Desktop")          # segue o OneDrive, se a área de trabalho estiver nele
    if (-not $mesa -or -not (Test-Path -LiteralPath $mesa)) {
        throw "o Windows não disse onde fica a área de trabalho"
    }
    $lugar = Join-Path $mesa "DizAI Jarvis.lnk"
    $shell = New-Object -ComObject WScript.Shell
    $atalho = $shell.CreateShortcut($lugar)
    $atalho.TargetPath = $abrir
    $atalho.WorkingDirectory = $agente
    $atalho.WindowStyle = 7                                  # a janela preta do .bat abre minimizada
    $atalho.Description = "Abre o DizAI - Jarvis"
    if (Test-Path -LiteralPath $icone) {
        $atalho.IconLocation = "$icone,0"
    } else {
        Write-Host "Aviso: não achei $icone. O atalho fica com o ícone comum."
    }
    $atalho.Save()
    # o WScript.Shell troca por "?" as letras que o Windows desta língua não tem: confere em vez de deixar um atalho quebrado
    if ($shell.CreateShortcut($lugar).TargetPath -ne $abrir) {
        Remove-Item -LiteralPath $lugar
        throw "o caminho da pasta tem letras que o atalho não aceita: $agente"
    }
    Write-Host "Pronto: $lugar"
    exit 0
} catch {
    Write-Host "Não consegui criar o atalho: $($_.Exception.Message)"
    exit 1
}
