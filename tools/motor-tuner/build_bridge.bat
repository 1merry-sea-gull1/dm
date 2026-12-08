@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

for %%I in ("%~dp0..\..") do set "REPO=%%~fI"
set "UV4=D:\singlechip\keil5_software\UV4\UV4.exe"
if defined KEIL_UV4 set "UV4=%KEIL_UV4%"

set "BRIDGE_ROOT="
for /d %%D in ("%REPO%\dm-mc02-master\*") do (
    if exist "%%D\CtrBoard-H7_USB\MDK-ARM\CtrBoard-H7_USB.uvprojx" set "BRIDGE_ROOT=%%D\CtrBoard-H7_USB"
)

if not defined BRIDGE_ROOT (
    echo [ERROR] Bridge project not found.
    exit /b 1
)
if not exist "%UV4%" (
    echo [ERROR] Keil UV4 not found: %UV4%
    exit /b 1
)

set "PROJECT=%BRIDGE_ROOT%\MDK-ARM\CtrBoard-H7_USB.uvprojx"
set "LOG=%BRIDGE_ROOT%\MDK-ARM\bridge-app-build.log"

echo [BUILD] %PROJECT%
start "" /wait "%UV4%" -b "%PROJECT%" -j0 -o "%LOG%"
set "RESULT=%ERRORLEVEL%"

if exist "%LOG%" type "%LOG%"
exit /b %RESULT%
