@echo off
echo [ERRORE] Script disattivato: in produzione su Proxmox le migrazioni le applica esclusivamente il container backend al deploy (deploy_proxmox.sh).
echo Nessuna password di produzione e' salvata nei file .bat o .ini del repository.
echo Per il database di test usare: alembic-test.bat
exit /b 1
