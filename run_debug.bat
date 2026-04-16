@echo off
SETLOCAL EnableDelayedExpansion
title LeadFinder B2B - DEBUG MODE

REM Detectar Python
where py >nul 2>nul
if %errorlevel% equ 0 (
    set PYTHON_CMD=py
    goto :RUN
)

where python >nul 2>nul
if %errorlevel% equ 0 (
    set PYTHON_CMD=python
    goto :RUN
)

echo Error: No se encuentra python. Ejecuta fix_and_run.bat primero.
pause
exit /b

:RUN
echo Iniciando con !PYTHON_CMD!...
!PYTHON_CMD! main.py
echo.
echo La aplicacion se cerro. Revisa los errores arriba.
pause
