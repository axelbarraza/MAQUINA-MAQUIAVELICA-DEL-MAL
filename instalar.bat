@echo off
chcp 65001 >nul
echo ============================================
echo    INSTALADOR LEADFINDER B2B
echo ============================================
echo.

:: Verificar Python
echo Verificando Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo ❌ Python no encontrado. Usando 'py'...
    py --version >nul 2>&1
    if errorlevel 1 (
        echo ❌ ERROR: Python no está instalado
        echo Por favor instala Python desde: https://www.python.org/downloads/
        pause
        exit /b 1
    )
    set PYTHON_CMD=py
) else (
    set PYTHON_CMD=python
)

echo ✅ Python encontrado
echo.

:: Instalar dependencias
echo Instalando dependencias...
echo 1. FastAPI y Uvicorn...
%PYTHON_CMD% -m pip install fastapi uvicorn --user

echo 2. Dependencias de web scraping...
%PYTHON_CMD% -m pip install aiohttp beautifulsoup4 fake-useragent --user

echo 3. Selenium (para scraper real)...
%PYTHON_CMD% -m pip install selenium webdriver-manager --user

echo.
echo ✅ Todas las dependencias instaladas
echo.

:: Verificar instalación
echo Verificando instalación...
%PYTHON_CMD% -c "import fastapi; print('✅ FastAPI instalado')"
%PYTHON_CMD% -c "import aiohttp; print('✅ aiohttp instalado')"
%PYTHON_CMD% -c "import selenium; print('✅ selenium instalado')"

echo.
echo ============================================
echo    ¡INSTALACIÓN COMPLETADA!
echo ============================================
echo.
echo Para ejecutar la aplicación:
echo 1. Ejecuta: %PYTHON_CMD% main.py
echo 2. Abre navegador en: http://localhost:8000
echo.
echo Credenciales: admin / admin123
echo.
pause