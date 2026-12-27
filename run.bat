@echo off
setlocal
cd /d "%~dp0"
if errorlevel 1 exit /b 1
chcp 65001 >nul 2>nul
title TG Chat Manager

set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto :install_deps
set "PY=venv\Scripts\python.exe"
if exist "%PY%" goto :install_deps

where python >nul 2>nul
if errorlevel 1 goto :no_python

echo [TG Chat Manager] Sozdayu venv...
python -m venv venv
if errorlevel 1 goto :venv_fail

:install_deps
"%PY%" -m pip --disable-pip-version-check install --quiet -r requirements.txt
if errorlevel 1 goto :deps_fail

:run
if /i "%~1"=="cli" goto :run_cli
echo [TG Chat Manager] GUI...
"%PY%" script.py
goto :check_exit

:run_cli
echo [TG Chat Manager] CLI...
"%PY%" script.py --cli %2 %3 %4 %5
goto :check_exit

:check_exit
if errorlevel 1 goto :app_fail
goto :end

:no_python
echo [ERROR] Python not found in PATH.
echo Install Python 3.10+ from https://python.org
pause
exit /b 1

:venv_fail
echo [ERROR] Failed to create venv.
pause
exit /b 1

:deps_fail
echo [ERROR] Failed to install dependencies.
pause
exit /b 1

:app_fail
echo.
echo [TG Chat Manager] Exit code: %errorlevel%
pause
exit /b 1

:end
exit /b 0
