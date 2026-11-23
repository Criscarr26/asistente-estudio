@echo off
REM Arranque del asistente. Busca el entorno, lo crea la primera vez, instala
REM las dependencias y abre el navegador. No cierres esta ventana mientras uses
REM el programa: aqui corre el servidor.
REM
REM El entorno NO vive dentro de esta carpeta. Son varios gigabytes y esta
REM carpeta suele estar sincronizada con OneDrive: dejarlo aqui significa subir
REM a la nube miles de archivos que se regeneran solos, y ademas la sincronizacion
REM bloquea archivos a media escritura y rompe la instalacion. Va a
REM %LOCALAPPDATA%, por el mismo motivo que los datos y los modelos.
setlocal
cd /d "%~dp0"

set "ENTORNO=%LOCALAPPDATA%\asistente-estudio\entorno"

REM Entornos de instalaciones anteriores, por si ya existen en este equipo.
if exist "%USERPROFILE%\.venvs\asistente\Scripts\python.exe" (
  set "ENTORNO=%USERPROFILE%\.venvs\asistente"
) else if exist ".venv\Scripts\python.exe" (
  set "ENTORNO=.venv"
)

set "PY=%ENTORNO%\Scripts\python.exe"

if not exist "%PY%" (
  echo Preparando el entorno por primera vez. Esto tarda unos minutos.
  python -m venv "%ENTORNO%" || goto :sinpython
  "%PY%" -m pip install --upgrade pip
  "%PY%" -m pip install -r requirements.txt || goto :error
)

where ollama >nul 2>&1 || echo AVISO: no encuentro Ollama. La consulta no podra responder hasta instalarlo desde https://ollama.com
echo.
echo   Asistente de estudio. Abriendo el navegador...
echo   Entorno: %ENTORNO%
echo   Para cerrarlo, cierra esta ventana.
echo.

REM Streamlit corre sin cabecera (asi no pregunta el correo la primera vez), de
REM modo que el navegador lo abrimos nosotros. Los diez segundos son para que
REM el servidor este escuchando: si se abre antes, la pestana sale con error y
REM hay que recargarla a mano.
start "" /min cmd /c "ping -n 11 127.0.0.1 >nul & explorer http://localhost:8501"

"%PY%" -m streamlit run interfaz\inicio.py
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
