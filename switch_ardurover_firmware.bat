@echo off
setlocal
chcp 65001 >nul

set "RC=0"
set "HOLD="
set "NOPAUSE="

if "%~1"=="" set "HOLD=1"
echo %* | findstr /i /c:"-NoPause" >nul 2>nul && set "NOPAUSE=1"

python -B "%~dp0docs\tools\switch_ardurover_firmware.py" %*
set "RC=%ERRORLEVEL%"

if not "%RC%"=="0" (
    echo.
    echo [ERROR] switch_ardurover_firmware exited with code %RC%
    set "HOLD=1"
)

if defined NOPAUSE goto :done
if not defined HOLD goto :done
echo.
pause

:done
endlocal & exit /b %RC%
