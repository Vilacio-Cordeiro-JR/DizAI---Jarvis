@echo off
rem Liga o Claude Code a ilha (pergunta antes de mudar). Para desligar:  CONECTAR_CLAUDE.bat --remover
setlocal
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
rem o Python do agente, que fica gravado nas configuracoes do Claude Code. O do PC e so a reserva: pode nem existir
set "PY=%USERPROFILE%\.dizai\python\Scripts\python.exe"
"%PY%" -c "pass" >nul 2>nul
if errorlevel 1 set "PY=python"
"%PY%" -c "pass" >nul 2>nul
if errorlevel 1 goto semPython
"%PY%" ilha\instalar_claude.py %*
pause
exit /b 0

:semPython
echo O Python do agente ainda nao existe. Abra o ABRIR_AGENTE.bat uma vez e tente de novo.
pause
exit /b 1
