@echo off
REM Load saved image tarballs from dist\ and start the full stack with
REM docker compose (no rebuild).
REM
REM Usage:
REM   docker-load.bat                 (load dist\*.tar then `docker compose up -d`)
REM   docker-load.bat dist            (explicit dist dir)
REM
REM Requires: images saved by save-image.bat in dist\.
setlocal enabledelayedexpansion

set "SCRIPT_DIR=%~dp0"
set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"

set "DIST_DIR=%~1"
if "%DIST_DIR%"=="" set "DIST_DIR=%DIST_DIR%"
if "%DIST_DIR%"=="" set "DIST_DIR=dist"

set "DIST_PATH=%SCRIPT_DIR%\%DIST_DIR%"

if not exist "%DIST_PATH%" (
    echo ERROR: %DIST_PATH% not found. Run save-image.bat first. >&2
    exit /b 1
)

pushd "%SCRIPT_DIR%"

echo ==^> Loading image tarballs from %DIST_PATH%
set "FOUND="
for %%F in ("%DIST_PATH%\*.tar") do (
    echo     docker load -i %%F
    docker load -i "%%F" || goto :error
    set "FOUND=1"
)

if not defined FOUND (
    echo ERROR: no .tar images in %DIST_PATH%. Run save-image.bat first. >&2
    goto :error
)

echo.
echo ==^> Starting docker compose (no rebuild)
docker compose up -d --no-build || goto :error

echo.
echo ==^> Running. Check health:
echo     docker compose ps
echo     curl http://127.0.0.1:5000/health
echo.
echo Web UI: http://127.0.0.1:5000
echo Stop:   docker compose down        (also removes volumes: docker compose down -v)

popd
endlocal
exit /b 0

:error
echo.
echo ERROR: docker load / compose failed. >&2
popd
endlocal
exit /b 1
