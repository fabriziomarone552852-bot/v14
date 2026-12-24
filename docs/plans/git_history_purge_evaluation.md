# Valutazione & Piano: Rimozione di `backups/` e `smartagenda.keystore` dalla Cronologia Git

> **Stato**: Solo piano di valutazione tecnica e analisi dei rischi (**nessuna riscrittura della cronologia eseguita**).

---

## 1. Situazione Attuale nel Repository (`c:\Users\Fabrizio\Desktop\app\smart\v14`)

Dall'ispezione reale del repository e del remote GitHub (`origin: https://github.com/fabriziomarone552852-bot/v14.git`):

| Elemento tracciato | Peso su disco | Primo commit in cui compare | Ultima modifica | Contenuto / Rischio reale |
| :--- | :---: | :--- | :--- | :--- |
| **`backups/`** (`26` file: `24` in `backups/csv/...` + `2` in `backups/database/*.json.gz`) | `0,41 MB` | `8a04b49a` (`20/10/2026`) | `95b5ab69` (`02/11/2026`) | I 2 file `.json.gz` contengono `users.password_hash` (7 righe Argon2/bcrypt) e `user_google_auth.access_token` / `refresh_token` (3 righe Google Calendar di ott/nov 2026). |
| **`frontend/android/app/smartagenda.keystore`** (+ password in `frontend/android/app/build.gradle`) | `2,5 KB` | `befcde64` (`08/09/2026`) | `befcde64` (`08/09/2026`) | Certificato di firma di tutti gli APK Android installati sui telefoni (`INFRA-008`). **Non può essere cambiato** senza costringere a disinstallare e reinstallare l'app Android. |
| Dimensione totale `.git` | `202,25 MB` | — | — | Il peso di `backups/` + `keystore` è `< 0,25%` di `.git` (la riscrittura non serve per recuperare spazio, ma solo per igiene dei segreti storici). |
| Tag Git locali (`git show-ref --tags`) | `0` tag | — | — | Nessun tag locale presente oggi; presenti i branch `main`, `remotes/origin/main`, `remotes/origin/vecchio-storico2` e 2 branch locali d'archivio (`chore/disable-qnap-prod-configs`, `feat/v15-9-10-series-perf`). |

---

## 2. Differenza tra `git rm --cached` ( Sicuro, senza riscrivere la storia ) e `git filter-repo` ( Riscrittura della storia )

### Opzione A — Sgancio dall'indice futuro (`git rm --cached`) + Invalidazione dei 3 token Google *(Consigliata nel breve termine)*
- **Cosa fa**: rimuove `backups/` e (dopo il backup esterno `INFRA-008`) `smartagenda.keystore` da `HEAD` in poi **senza toccare i file sul tuo PC** e **senza riscrivere gli SHA dei commit passati**.
- **Perché copre già il 95% del rischio se il repo GitHub resta privato**:
  - Facendo cliccare *"Scollega"* → *"Collega Google Calendar"* ai 3 utenti presenti nei backup di ottobre/novembre (oppure revocando il vecchio accesso dalle impostazioni account Google), i 3 `refresh_token` contenuti nei `.json.gz` storici diventano **inutilizzabili** lato Google;
  - Gli hash `users.password_hash` sono Argon2/bcrypt non invertibili;
  - Nessun force-push distruttivo su GitHub, zero rischio di disallineare cloni o perdere riferimenti ai commit citati nei `CHANGELOG` e nei documenti in `docs/plans/`.

### Opzione B — Rimozione totale dalla cronologia Git con `git filter-repo` *(Da fare SOLO se il repo dovesse mai essere condiviso con terzi o reso pubblico)*
Lo strumento ufficiale moderno è **`git-filter-repo`** (`pip install git-filter-repo`; il vecchio `git filter-branch` è deprecato da Git).

---

## 3. Rischi ed Effetti Reali di `git filter-repo` (Tag, Branch e GitHub)

1. **Cambio di TUTTI gli hash SHA dei commit dal `08/09/2026` (`befcde64`) a oggi**:
   - Ogni commit successivo a `befcde64` riceve un nuovo SHA-1.
   - Tutti i riferimenti testuali agli hash scritti nei piani (`docs/plans/*.md`), nei messaggi di commit o nelle note (es. `925007a8`, `64db2f8d`, `1841b2bc`) non corrisponderanno più agli SHA della nuova storia.
2. **Effetti sui Tag e sulle Release di GitHub**:
   - Eventuali tag presenti su GitHub (`git ls-remote --tags origin`) che puntano a commit dal `08/09/2026` in poi vengono riscritti su nuovi SHA e richiedono `git push origin --force --tags`.
   - Se su GitHub esistono *GitHub Releases* associate a vecchi tag, dopo il force-push possono restare collegate ai vecchi commit "orfani" finché non vengono modificate o eliminate manualmente su GitHub.
3. **Effetti specifici su GitHub (`fabriziomarone552852-bot/v14.git`)**:
   - **Force-push obbligatorio**: richiede `git push origin --force --all` (disabilitando temporaneamente l'eventuale protezione force-push sul branch `main` nelle impostazioni GitHub, per poi riattivarla subito dopo).
   - **Cache interna di GitHub (aspetto spesso sottovalutato)**: anche dopo il force-push, **GitHub non cancella subito i vecchi blob dal proprio storage** se qualcuno conosce l'URL diretto del vecchio commit SHA o se quel commit era parte di una vecchia Pull Request. Per spurgare davvero la cache lato GitHub su un repo esistente occorre attendere il ciclo di garbage collection di GitHub (o aprire ticket a GitHub Support), **oppure** creare un nuovo repository privato pulito su GitHub, fare push della sola storia ripulita lì ed eliminare il vecchio repo su GitHub.
   - **Altre copie clonate**: qualunque altro clone esistente (su un secondo PC o server) non potrà più fare `git pull` normale; andrà riclonato da zero o riallineato con `git fetch origin && git reset --hard origin/main`.
4. **Rischio operativo critico sul Keystore (`smartagenda.keystore`)**:
   - `git filter-repo --invert-paths --path frontend/android/app/smartagenda.keystore` **elimina il file anche dalla working directory** quando riscrive i branch!
   - Se venisse lanciato senza aver prima copiato `smartagenda.keystore` **fuori** dalla cartella `v14`, il certificato di firma dell'APK andrebbe **perso per sempre** (impossibile aggiornare l'app sui telefoni).

---

## 4. Procedura Eventuale Passo-Passo (con Rete di Salvataggio Totale)

Se e quando deciderai di eseguire davvero la pulizia storica, l'ordine sicuro obbligatorio è:

### Passo 0 — Backup Totale Esterno (`100%` reversibile) + Cassaforte Keystore (`INFRA-008`)
Fuori da `c:\Users\Fabrizio\Desktop\app\smart\v14` (es. in `c:\Users\Fabrizio\Desktop\app\smart\backup_git_pre_purge\`):
1. Copiare `frontend\android\app\smartagenda.keystore` e `backups\` in una cartella esterna sicura + password manager (verificando l'impronta SHA-256 del keystore).
2. Creare sia un **clone `--mirror`** sia un **file `.bundle` singolo** dell'intero repository prima di toccare un solo byte:
   ```powershell
   mkdir C:\Users\Fabrizio\Desktop\app\smart\backup_git_pre_purge
   git clone --mirror https://github.com/fabriziomarone552852-bot/v14.git C:\Users\Fabrizio\Desktop\app\smart\backup_git_pre_purge\v14-mirror.git
   git -C C:\Users\Fabrizio\Desktop\app\smart\v14 bundle create C:\Users\Fabrizio\Desktop\app\smart\backup_git_pre_purge\v14-full.bundle --all
   git -C C:\Users\Fabrizio\Desktop\app\smart\v14 bundle verify C:\Users\Fabrizio\Desktop\app\smart\backup_git_pre_purge\v14-full.bundle
   ```

### Passo 1 — Completare prima `INFRA-008` su `HEAD`
- Estrarre `storePassword` / `keyPassword` da `frontend/android/app/build.gradle` in `frontend/android/keystore.properties` (ignorato da `.gitignore`), così `HEAD` compila l'APK leggendo il keystore da file locale non tracciato.

### Passo 2 — Esecuzione di `git filter-repo` su un clone fresco di lavoro (mai direttamente sull'unica cartella)
```powershell
git clone C:\Users\Fabrizio\Desktop\app\smart\backup_git_pre_purge\v14-mirror.git C:\Users\Fabrizio\Desktop\app\smart\v14-cleaned
cd C:\Users\Fabrizio\Desktop\app\smart\v14-cleaned
python -m pip install git-filter-repo
git filter-repo --invert-paths --path backups/ --path frontend/android/app/smartagenda.keystore
```
- Verificare nel clone pulito che `git log --all -- backups/ frontend/android/app/smartagenda.keystore` dia **`0` commit**, ricopiare localmente `smartagenda.keystore` + `keystore.properties` (ignorati da `.gitignore`) e verificare `.\build_apk.ps1` / `pytest` / `npm run build`.
- Solo se tutto è verde: ricollegare `origin` e fare `git push origin --force --all` e `git push origin --force --tags`.

---

## 5. Come Tornare Indietro al 100% (Rollback Istantaneo)

Grazie al clone `--mirror` e al `.bundle` salvati al **Passo 0** fuori dal progetto:
- **In locale** (se qualcosa non convince prima del push): basta cancellare la cartella di prova `v14-cleaned`; la cartella principale `v14` non è stata nemmeno toccata.
- **Anche DOPO il force-push su GitHub**: un singolo comando dal backup `--mirror` ripristina su GitHub **tutti i commit, tutti i branch e tutti i tag originali con gli identici SHA-1 bit-per-bit** in meno di 15 secondi:
  ```powershell
  git -C C:\Users\Fabrizio\Desktop\app\smart\backup_git_pre_purge\v14-mirror.git push --mirror https://github.com/fabriziomarone552852-bot/v14.git
  ```
