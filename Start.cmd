@echo off
setlocal
pushd "%~dp0" || exit /b 1
where python.exe >nul 2>&1
if errorlevel 1 (
    echo Python 3.9 or newer is required.
    pause
    exit /b 1
)
python server.py %*
set "transit_exit=%ERRORLEVEL%"
if not "%transit_exit%"=="0" pause
popd
exit /b %transit_exit%
