@echo off
rem Cria (ou refaz) o atalho do Jarvis na area de trabalho, com o icone dele. Nao pede administrador e nao muda mais nada.
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ferramentas\criar_atalho.ps1"
set "CODIGO=%ERRORLEVEL%"
pause
exit /b %CODIGO%
