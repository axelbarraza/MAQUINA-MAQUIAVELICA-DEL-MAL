@echo off
echo ============================================
echo    CORRIGIENDO LEADFINDER B2B
echo ============================================
echo.

cd /d "C:\Users\chaco\OneDrive\Escritorio\LeadFinder-B2B"

echo 1. Instalando Jinja2 (necesario para templates)...
python -m pip install jinja2 --user

echo 2. Instalando dependencias faltantes...
python -m pip install python-multipart pydantic --user

echo 3. Verificando instalación...
python -c "import jinja2; print('✅ Jinja2 instalado')"
python -c "import fastapi; print('✅ FastAPI instalado')"

echo.
echo ✅ Problema resuelto
echo.
echo Ejecutando la aplicación...
echo Abre: http://localhost:8000
echo.
python main.py
pause