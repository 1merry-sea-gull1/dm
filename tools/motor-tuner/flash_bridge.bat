@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

for %%I in ("%~dp0..\..") do set "REPO=%%~fI"
set "PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
    echo [ERROR] Python not found in .venv. Run run.bat first.
    exit /b 1
)

set "BRIDGE_ROOT="
for /d %%D in ("%REPO%\dm-mc02-master\*") do (
    if exist "%%D\CtrBoard-H7_USB\MDK-ARM\CtrBoard-H7_USB\CtrBoard-H7_USB.hex" set "BRIDGE_ROOT=%%D\CtrBoard-H7_USB"
)

if not defined BRIDGE_ROOT (
    echo [ERROR] Bridge firmware not found. Build it first.
    exit /b 1
)

set "HEX=%BRIDGE_ROOT%\MDK-ARM\CtrBoard-H7_USB\CtrBoard-H7_USB.hex"
echo [FLASH] %HEX%
"%PYTHON%" "%~dp0swd_config.py" flash "%HEX%"
if not errorlevel 1 exit /b 0

echo [FLASH] First attempt failed; retrying in a fresh process...
"%PYTHON%" "%~dp0swd_config.py" flash "%HEX%"
exit /b %ERRORLEVEL%
