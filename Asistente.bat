@echo off
REM Arranque del asistente. Crea el entorno virtual la primera vez, instala
REM las dependencias y abre el navegador. No cierres esta ventana mientras uses
REM el programa: aqui corre el servidor.
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Preparando el entorno por primera vez. Esto tarda unos minutos.
  python -m venv .venv || goto :sinpython
  .venv\Scripts\python.exe -m pip install --upgrade pip
  .venv\Scripts\python.exe -m pip install -r requirements.txt || goto :error
)

where ollama >nul 2>&1 || echo AVISO: no encuentro Ollama. La consulta no podra responder hasta instalarlo desde https://ollama.com
echo.
echo   Asistente de estudio. Abriendo el navegador...
echo   Para cerrarlo, cierra esta ventana.
echo.
.venv\Scripts\python.exe -m streamlit run interfaz\inicio.py
goto :fin

:sinpython
echo No encuentro Python. Instalalo desde https://www.python.org (version 3.11 o posterior)
pause
goto :fin

:error
echo Fallo la instalacion de las dependencias. Revisa el mensaje de arriba.
pause

:fin
endlocal
