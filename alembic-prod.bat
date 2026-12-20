@echo off
echo [ERRORE] QNAP dismesso: in produzione le migrazioni le applica il container all'avvio (su Proxmox).
echo Per il database di test usare: alembic-test.bat
exit /b 1
