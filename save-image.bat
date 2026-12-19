@echo off
REM Build the app image and Redis, then save all images as tarballs in dist\
REM for offline distribution / `docker load`.
REM
REM Usage:
REM   save-image.bat                 (tag: latest, app image name: translator)
REM   save-image.bat 1.2.3           (tag)
REM   save-image.bat 1.2.3 myapp     (tag + app image name)
setlocal enabledelayedexpansion

set "TAG=%~1"
if "%TAG%"=="" set "TAG=%TAG%"
if "%TAG%"=="" set "TAG=latest"

set "IMAGE_NAME=%~2"
if "%IMAGE_NAME%"=="" set "IMAGE_NAME=%IMAGE_NAME%"
if "%IMAGE_NAME%"=="" set "IMAGE_NAME=translator"

set "DIST_DIR=%DIST_DIR%"
if "%DIST_DIR%"=="" set "DIST_DIR=dist"

set "REDIS_IMAGE=%REDIS_IMAGE%"
if "%REDIS_IMAGE%"=="" set "REDIS_IMAGE=redis:7-alpine"

set "APP_IMAGE=%IMAGE_NAME%:%TAG%"
set "SCRIPT_DIR=%~dp0"
set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"

if not exist "%SCRIPT_DIR%\%DIST_DIR%" mkdir "%SCRIPT_DIR%\%DIST_DIR%"
pushd "%SCRIPT_DIR%"

echo ==^> Building %APP_IMAGE% from Dockerfile
docker build -t "%APP_IMAGE%" . || goto :error

echo ==^> Ensuring %REDIS_IMAGE% is available
docker pull "%REDIS_IMAGE%" >nul 2>&1

set "APP_TAR=%SCRIPT_DIR%\%DIST_DIR%\%IMAGE_NAME%-%TAG%.tar"
set "REDIS_TAR=%SCRIPT_DIR%\%DIST_DIR%\redis-7-alpine.tar"

echo ==^> Saving %APP_IMAGE% -^> %APP_TAR%
docker save -o "%APP_TAR%" "%APP_IMAGE%" || goto :error

echo ==^> Saving %REDIS_IMAGE% -^> %REDIS_TAR%
docker save -o "%REDIS_TAR%" "%REDIS_IMAGE%" || goto :error

echo.
echo Saved images to %SCRIPT_DIR%\%DIST_DIR%:
dir "%SCRIPT_DIR%\%DIST_DIR%"
echo.
echo Load + run with:  docker-load.bat

popd
endlocal
exit /b 0

:error
echo.
echo ERROR: image build/save failed. >&2
popd
endlocal
exit /b 1
