@echo off
REM Assistant launcher. It finds the environment, creates it the first time,
REM installs the dependencies and opens the browser. Do not close this window
REM while using the program: the server runs here.
REM
REM The environment does NOT live inside this folder. It is several gigabytes
REM and this folder is often synced with OneDrive: leaving it here means
REM uploading thousands of files that regenerate themselves, and syncing also
REM locks files halfway through a write and breaks the install. It goes to
REM %LOCALAPPDATA%, for the same reason as the data and the models.
REM The messages shown to the user stay in Spanish, like the interface.
setlocal
cd /d "%~dp0"

set "ENTORNO=%LOCALAPPDATA%\asistente-estudio\entorno"

REM Environments from earlier installs, in case they already exist on this computer.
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

REM Streamlit runs headless (so it does not ask for an email the first time),
REM so we open the browser ourselves. The ten seconds give the server time to
REM start listening: if the tab opens earlier, it shows an error and has to be
REM reloaded by hand.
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
