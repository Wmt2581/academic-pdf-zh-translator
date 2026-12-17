@echo off
setlocal
set "PYTHONUTF8=1"
set "RUNNER="
set "ARGS="
if defined PDFZH_PYTHON if exist "%PDFZH_PYTHON%" set "RUNNER=%PDFZH_PYTHON%"
if not defined RUNNER if defined VIRTUAL_ENV if exist "%VIRTUAL_ENV%\Scripts\python.exe" set "RUNNER=%VIRTUAL_ENV%\Scripts\python.exe"
if not defined RUNNER for %%P in (py.exe) do if not "%%~$PATH:P"=="" (
  set "RUNNER=%%~$PATH:P"
  set "ARGS=-3"
)
if not defined RUNNER for %%P in (pdftoppm.exe) do if not "%%~$PATH:P"=="" for %%Q in ("%%~$PATH:P") do if exist "%%~dpQ..\..\..\..\python\python.exe" set "RUNNER=%%~dpQ..\..\..\..\python\python.exe"
if not defined RUNNER for %%P in (python.exe) do if not "%%~$PATH:P"=="" if /i not "%%~$PATH:P"=="%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe" set "RUNNER=%%~$PATH:P"
if not defined RUNNER (
  echo Python 3.11+ not found. Set PDFZH_PYTHON to a Python executable and retry.
  if not "%~1"=="--no-pause" pause
  exit /b 1
)
"%RUNNER%" %ARGS% "%~dp0tools\portable.py" build --archives --out "%~dp0dist"
if errorlevel 1 (
  echo Build stopped. Check Python and the output directory.
  if not "%~1"=="--no-pause" pause
  exit /b 1
)
echo Import files are in "%~dp0dist\imports"
if not "%~1"=="--no-pause" pause
exit /b 0
