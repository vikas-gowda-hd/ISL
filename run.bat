@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
set PYTHONUTF8=1
set OPENBLAS_NUM_THREADS=1
set OMP_NUM_THREADS=1
if exist ".venv\Scripts\python.exe" goto ready
py -3.12 -m venv .venv
if not errorlevel 1 goto ready
python -c "import sys; sys.exit(sys.version_info[:2] != (3,12))"
if not errorlevel 1 (
  python -m venv .venv
  if not errorlevel 1 goto ready
)
uv venv --python 3.12 --seed .venv
if errorlevel 1 goto failed
:ready
set "PY=.venv\Scripts\python.exe"
"%PY%" scripts\ready.py
if errorlevel 1 (
  "%PY%" -m pip install -r requirements.txt
  if errorlevel 1 goto failed
  "%PY%" scripts\ready.py
  if errorlevel 1 goto failed
)
set "MODE=app"
set "PORT=8501"
set "WEB_PORT=8000"
set "EXTRA="
:parse_args
if "%~1"=="" goto dispatch
if /I "%~1"=="--offline" (
  set ORBIT_OFFLINE=1
  shift
  goto parse_args
)
if /I "%~1"=="--test" (
  set "MODE=test"
  shift
  goto parse_args
)
if /I "%~1"=="--benchmark" (
  set "MODE=benchmark"
  shift
  goto parse_args
)
if /I "%~1"=="--web" (
  set "MODE=web"
  shift
  goto parse_args
)
if /I "%~1"=="--port" (
  if "%~2"=="" (
    echo Missing value for --port
    goto failed
  )
  set "WEB_PORT=%~2"
  shift
  shift
  goto parse_args
)
set "ARG=%~1"
if /I "!ARG:~0,7!"=="--port=" (
  set "WEB_PORT=!ARG:~7!"
  shift
  goto parse_args
)
if /I "%~1"=="--server.port" (
  if "%~2"=="" (
    echo Missing value for --server.port
    goto failed
  )
  set "PORT=%~2"
  set "EXTRA=!EXTRA! --server.port %~2"
  shift
  shift
  goto parse_args
)
set "ARG=%~1"
if /I "!ARG:~0,14!"=="--server.port=" (
  set "PORT=!ARG:~14!"
)
set "EXTRA=!EXTRA! %~1"
shift
goto parse_args
:dispatch
if "%MODE%"=="test" goto tests
if "%MODE%"=="benchmark" goto benchmark
if "%MODE%"=="web" goto web
echo Open http://127.0.0.1:%PORT% in a browser
"%PY%" -m streamlit run app.py --server.address 127.0.0.1 --server.headless false %EXTRA%
if errorlevel 1 goto failed
exit /b 0
:web
"%PY%" -c "import fastapi, uvicorn, websockets" >nul 2>&1
if errorlevel 1 (
  "%PY%" -m pip install -r requirements-api.txt
  if errorlevel 1 goto failed
)
if not exist "web\node_modules" (
  call npm --prefix web install
  if errorlevel 1 goto failed
)
if not exist "web\dist\index.html" (
  call npm --prefix web run build
  if errorlevel 1 goto failed
)
echo Open http://127.0.0.1:%WEB_PORT% in a browser
"%PY%" -m uvicorn api.server:app --host 127.0.0.1 --port %WEB_PORT% %EXTRA%
if errorlevel 1 goto failed
exit /b 0
:tests
"%PY%" -m pytest -q %EXTRA%
exit /b %errorlevel%
:benchmark
"%PY%" benchmark.py %EXTRA%
exit /b %errorlevel%
:failed
echo Check the error above. Use Python 3.12 and an internet connection on first setup.
pause
exit /b 1
