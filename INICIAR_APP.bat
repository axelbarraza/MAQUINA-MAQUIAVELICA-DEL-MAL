@echo off
echo ===================================================
echo    🚀 INICIANDO LEADFINDER B2B - POR FAVOR ESPERE
echo ===================================================
echo.
echo 1. Iniciando Servidor...
start "" py main.py
echo.
echo 2. Esperando que el sistema arranque (5 segundos)...
timeout /t 5 /nobreak >nul
echo.
echo 3. Abriendo navegador...
start http://127.0.0.1:8000
echo.
echo ===================================================
echo    ✅ SISTEMA CORRIENDO
echo    NO CIERRE ESTA VENTANA NEGRA MIENTRAS DURE EL USO
echo ===================================================
pause
