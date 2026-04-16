@echo off
SETLOCAL EnableDelayedExpansion
title REPARANDO LEADFINDER B2B

echo =================================================
echo   BUSCANDO PYTHON...
echo =================================================

REM 1. Intentar detectar 'py' (Python Launcher, comun en Windows)
where py >nul 2>nul
if %errorlevel% equ 0 (
    set PYTHON_CMD=py
    goto :FOUND
)

REM 2. Intentar detectar 'python' standard
where python >nul 2>nul
if %errorlevel% equ 0 (
    set PYTHON_CMD=python
    goto :FOUND
)

:ERROR
cls
color 4f
echo ===============================================================
echo ERROR CRITICO: NO SE ENCONTRO PYTHON
echo ===============================================================
echo Windows no reconoce el comando 'python' ni 'py'.
echo.
echo SOLUCION:
echo 1. Ve a https://www.python.org/downloads/
echo 2. Descarga e instala la ultima version.
echo 3. IMPORTANTE: En el instalador, marca la casilla:
echo    "[X] Add Python to PATH" (Agregar Python al PATH)
echo.
pause
exit /b

:FOUND
color 0a
echo [OK] Python encontrado: !PYTHON_CMD!

echo.
echo =================================================
echo   [1/3] ACTUALIZANDO PIP
echo =================================================
!PYTHON_CMD! -m pip install --upgrade pip

echo.
echo =================================================
echo   [2/3] INSTALANDO DEPENDENCIAS (DuckDuckGo, etc)
echo =================================================
!PYTHON_CMD! -m pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Hubo un problema instalando las librerias.
    echo Asegurate de tener internet y permisos.
    pause
    exit /b
)

echo.
echo =================================================
echo   [3/3] INICIANDO SISTEMA...
echo =================================================
!PYTHON_CMD! main.py

pause
