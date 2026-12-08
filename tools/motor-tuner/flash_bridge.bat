@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

for %%I in ("%~dp0..\..") do set "REPO=%%~fI"
set "PYOCD=%~dp0.venv\Scripts\pyocd.exe"
if not exist "%PYOCD%" (
    echo [ERROR] pyocd not found in .venv. Run run.bat first.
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
"%PYOCD%" flash -W -t stm32h723xx --erase sector "%HEX%"
if errorlevel 1 exit /b 1

"%PYOCD%" reset -W -t stm32h723xx
exit /b %ERRORLEVEL%
