@echo off
setlocal

echo === Vita - TEST (DB persistente Proxmox PG17: test-smart) ===
set "PROJECT_ROOT=%~dp0"
set "APP_ENV=test"
set "VITE_API_BASE_URL=http://localhost:8014"
set "VITE_DEV_PREVIEW_BOOKS=true"

echo Controllo porte 8014 e 5173...
powershell -NoProfile -ExecutionPolicy Bypass -File "%PROJECT_ROOT%scripts\test_dev_ports.ps1" -Action preflight -ProjectRoot "%PROJECT_ROOT%"
if errorlevel 1 (
    echo.
    echo Avvio annullato: libera la porta indicata sopra e riprova.
    pause
    exit /b 1
)

echo Backend: APP_ENV=%APP_ENV%
echo Frontend: VITE_API_BASE_URL=%VITE_API_BASE_URL%
echo Anteprima Libri (solo dev locale): VITE_DEV_PREVIEW_BOOKS=%VITE_DEV_PREVIEW_BOOKS%
echo.

for /f "usebackq delims=" %%P in (`powershell -NoProfile -ExecutionPolicy Bypass -Command "$p = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c','set APP_ENV=test && uv run uvicorn backend.main:app --reload --port 8014' -WorkingDirectory '%PROJECT_ROOT%' -PassThru; Write-Output $p.Id"`) do set "BACKEND_PID=%%P"
echo Backend avviato (PID=%BACKEND_PID%) su http://localhost:8014

pushd "%PROJECT_ROOT%frontend"
call npm run dev
set "FRONTEND_EXIT=%ERRORLEVEL%"
popd

echo.
echo Arresto server di test Vita...
powershell -NoProfile -ExecutionPolicy Bypass -File "%PROJECT_ROOT%scripts\test_dev_ports.ps1" -Action cleanup -ProjectRoot "%PROJECT_ROOT%" -BackendPid %BACKEND_PID%

exit /b %FRONTEND_EXIT%
