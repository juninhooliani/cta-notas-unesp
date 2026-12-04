@echo off
rem Abre o Notas CTA no Windows, sem instalar nada no sistema.
rem Usa a pasta "python" que vem junto. Se ela faltar, baixa o Python oficial
rem (python.org) para ela, conferindo o SHA-256. Nao pede senha de administrador.
rem   Abrir-Windows.bat /preparar   so deixa o Python pronto, sem abrir o programa.
setlocal
cd /d "%~dp0"
set "NOTASCTA_PORTATIL=1"
rem Um PowerShell mais novo que abriu este arquivo deixa uma configuracao que quebra o do Windows.
set "PSModulePath="
set "PYTHON_VERSAO=3.14.10"
set "PYTHON_SHA256=90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159"

rem Arquivo baixado de um ZIP fica "bloqueado" e o Windows pergunta de novo a cada programa.
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath '%~dp0' -Recurse -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue" >nul 2>&1

if exist "python\python.exe" goto pronto

echo Python nao encontrado. Baixando o Python oficial (so na primeira vez, cerca de 10 MB)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; $zip = Join-Path $env:TEMP 'notascta-python.zip'; Invoke-WebRequest -UseBasicParsing -Uri ('https://www.python.org/ftp/python/' + $env:PYTHON_VERSAO + '/python-' + $env:PYTHON_VERSAO + '-embed-amd64.zip') -OutFile $zip; if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $env:PYTHON_SHA256) { Remove-Item $zip; throw 'O Python baixado nao confere com o esperado. Nada foi instalado.' }; if (Test-Path python) { Remove-Item python -Recurse -Force }; Expand-Archive $zip -DestinationPath python; Remove-Item $zip } catch { Write-Host $_.Exception.Message; exit 1 }"
if errorlevel 1 goto falha
if not exist "python\python.exe" goto falha

:pronto
if /i "%~1"=="/preparar" (
  echo Python pronto.
  exit /b 0
)
"python\python.exe" -B "app\iniciar.py"
if errorlevel 1 pause
exit /b %errorlevel%

:falha
echo.
echo Nao foi possivel preparar o Python. Confira a internet e abra este arquivo de novo.
if /i not "%~1"=="/preparar" pause
exit /b 1
