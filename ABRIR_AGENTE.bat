@echo off
rem Abre o Jarvis. Na primeira vez, prepara o Python dele e instala o que esta em requirements.txt.
rem O agente usa um Python so dele, em %USERPROFILE%\.dizai\python. A pasta e curta de proposito: no Python da
rem Microsoft Store, os arquivos do PySide6 passam do limite de 260 letras do Windows e a ilha nao abre.
setlocal
cd /d "%~dp0"
if not exist agente.py goto semArquivos
set "AMBIENTE=%USERPROFILE%\.dizai\python"
set "PY=%AMBIENTE%\Scripts\python.exe"
rem sem o pip, a preparacao parou no meio (janela fechada, falta de luz): prepara de novo
"%PY%" -c "import pip" >nul 2>nul
if not errorlevel 1 goto pronto

rem Testa cada Python de verdade: num PC sem Python, o "python" do Windows so abre a Microsoft Store.
rem De 3.11 a 3.14, de 64 bits: e para eles que os pacotes tem versao pronta.
set "SERVE=import sys; sys.exit(not ((3, 11) <= sys.version_info[:2] <= (3, 14) and sys.maxsize > 2**32))"
set "BASE="
for %%P in ("python" "py -3" "py -3.14" "py -3.13" "py -3.12" "py -3.11") do if not defined BASE call :testar %%~P
if not defined BASE goto semPython
echo Preparando o Python do agente (so na primeira vez)...
call %BASE% -m venv --clear "%AMBIENTE%"
if errorlevel 1 goto semAmbiente

:pronto
rem A voz, a ilha e outros sao opcionais: sem eles, o agente abre e avisa.
"%PY%" dependencias.py
if errorlevel 1 goto semPacotes
start "" "%AMBIENTE%\Scripts\pythonw.exe" agente.py
exit /b 0

:testar
call %* -c "%SERVE%" >nul 2>nul
if not errorlevel 1 set "BASE=%*"
exit /b 0

:semArquivos
echo Falta o agente.py. Se voce baixou um .zip, extraia a pasta inteira antes de abrir.
goto erro

:semPython
echo Nao achei um Python de 64 bits, da versao 3.11 a 3.14.
echo Baixe o 3.11.9, "Windows installer (64-bit)", em https://www.python.org/downloads/release/python-3119/
echo Marque "Add python.exe to PATH" no instalador e abra de novo.
goto erro

:semAmbiente
echo Nao consegui preparar o Python do agente em "%AMBIENTE%".
echo Feche o agente, se estiver aberto, e tente de novo.
goto erro

:semPacotes
echo Falha ao instalar as dependencias. Veja os avisos acima.

:erro
pause
exit /b 1
