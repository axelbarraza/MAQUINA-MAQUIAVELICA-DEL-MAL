@echo off
echo ============================================
echo    LIMPIANDO CACHE DE LEADFINDER B2B
echo ============================================
echo.

taskkill /F /IM chrome.exe /T >nul 2>&1
taskkill /F /IM chromedriver.exe /T >nul 2>&1

echo 1. Borrando carpeta de cache aislada...
if exist "C:\Users\chaco\LeadFinder_Cache" (
    rmdir /s /q "C:\Users\chaco\LeadFinder_Cache"
    echo ✅ Cache borrada correctamente.
) else (
    echo ℹ️ No se encontro la carpeta de cache.
)

echo.
echo 2. Recreando estructura...
mkdir "C:\Users\chaco\LeadFinder_Cache"

echo.
echo ✅ Limpieza completada. Ya puedes iniciar la app.
echo.
pause
