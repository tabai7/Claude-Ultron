@echo off
rem Instala o Ultron na primeira vez e abre o programa nas seguintes.
cd /d "%~dp0"

if not exist "requirements.txt" goto sem_extrair

set python=py -3
py -3 --version >nul 2>nul
if errorlevel 1 set python=python

if not exist ".venv\pronto.txt" (
    echo Preparando o Ultron. So demora na primeira vez...
    %python% -c "import sys; sys.exit(sys.version_info < (3, 11) or sys.maxsize < 2**32)"
    if errorlevel 1 goto sem_python
    %python% -m venv .venv
    if errorlevel 1 goto erro
    ".venv\Scripts\python.exe" -m pip install --no-cache-dir -r requirements.txt
    if errorlevel 1 goto erro
    echo ok> ".venv\pronto.txt"
)

if not exist ".env" copy ".env.example" ".env" >nul
findstr /c:"=cole_sua_chave_aqui" ".env" >nul
if not errorlevel 1 (
    start "" notepad.exe ".env"
    echo Cole sua chave no Bloco de Notas e salve. Depois volte aqui.
    pause
)

set programa=tela.py
if "%1"=="terminal" set programa=terminal.py

rem O Windows le este bloco inteiro antes de comecar. Por isso, a atualizacao pode
rem trocar ate este arquivo enquanto ele roda.
(
    ".venv\Scripts\python.exe" atualizar.py
    ".venv\Scripts\python.exe" %programa%
    pause
    exit /b
)

:sem_extrair
echo Os arquivos ainda estao dentro do ZIP. Feche esta janela, clique no ZIP com o
echo botao direito, escolha "Extrair tudo" e abra o iniciar.bat da pasta nova.
pause
exit /b 1

:sem_python
echo Instale o Python 3.11 ou mais novo, de 64 bits: https://www.python.org/downloads/
pause
exit /b 1

:erro
echo A instalacao falhou. Copie a mensagem acima para pedir ajuda.
pause
exit /b 1
