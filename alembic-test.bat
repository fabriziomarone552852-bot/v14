@echo off
setlocal

set "APP_ENV=test"
echo === Alembic TEST (test-smart su Proxmox PG17 - utente vita_test) ===
echo APP_ENV=%APP_ENV%
echo.

if "%~1"=="" (
    echo Uso: alembic-test.bat ^<command^>
    echo Esempi:
    echo   alembic-test.bat current
    echo   alembic-test.bat upgrade head
    echo   alembic-test.bat revision --autogenerate -m "descrizione"
    exit /b 1
)

if exist .venv\Scripts\python.exe (
    .venv\Scripts\python.exe -m backend.scripts.verify_test_env_cli
) else (
    python -m backend.scripts.verify_test_env_cli
)
if errorlevel 1 (
    echo.
    echo [BLOCCATO] Verifica di sicurezza su test-smart / vita_test fallita.
    exit /b 1
)

if exist .venv\Scripts\alembic.exe (
    .venv\Scripts\alembic.exe %*
) else (
    python -m alembic %*
)
exit /b %ERRORLEVEL%
