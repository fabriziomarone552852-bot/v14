# Bozza Changelog Parcheggiata — v15.10.0 (Sezione Libri & Miglioramenti Grafici)

Questa bozza raccoglie integralmente tutte le voci pronte per il rilascio **`v15.10.0`** (temporaneamente parcheggiate mentre si rilascia l'hotfix `v15.9.6` con `ENABLE_BOOKS_TRACKER = false` in `frontend/src/config/featureFlags.ts`).

Per riattivare i Libri e tornare a `v15.10.0` dopo la pubblicazione di `v15.9.6`:
1. Impostare `ENABLE_BOOKS_TRACKER = true` in `frontend/src/config/featureFlags.ts`.
2. Aggiornare `"version": "15.10.0"` in `frontend/package.json`.
3. Inserire il blocco seguente in cima a `frontend/src/data/changelogs/v15.ts` (impostando `isLatest: false` su `v15.9.6`).
4. Ripristinare le note in `frontend/public/version.json`.

---

## Blocco Changelog `v15.10.0`

```typescript
  {
    id: 'v15.10.0',
    version: '15.10.0',
    date: 'Dicembre 2026',
    title: 'Nuova Sezione Libri nei Trackers & Miglioramenti Grafici',
    isLatest: true,
    published: false,
    highlights: [
      'Introdotta la nuova sezione completa Libri (/trackers/libri) su Desktop e Mobile allineata allo stile di Serie TV e Film: ricerca ibrida Apple Books IT + Google Books/Open Library con anteprima prima dell\'aggiunta, consigliati e inserimento manuale.',
      'Avanzamento lettura nativo in pagine o percentuale (%), sessioni giornaliere, 4 formati (Brossura, Copertina rigida, eBook, Audiolibro), diario recensioni a 6 viste con tag e citazioni, liste miste e statistiche dedicate.',
      'Impostato "Data ultima recensione" come ordinamento predefinito nei cataloghi Trackers e Liste Personali, aggiunti filtri liste per tipo di media e risolti diversi bug grafici su Mobile e Desktop.',
    ],
    features: [
      'Trackers — Sezione Libri (Desktop & Mobile): catalogo personale con 5 stati (Da leggere, In lettura, Letto, In pausa, Abbandonato), ricerca ibrida Apple Books IT + Google Books/Open Library (ISBN prioritario Google Books), arricchimento rapido in anteprima (copertine HD, pagine, editore, ISBN, uscita IT e generi italiani), inserimento manuale e vista Mobile a 3 slide circolari.',
      'Trackers — Libri Consigliati (Desktop & Mobile): colonna "Consigliati" nella Panoramica Desktop e carosello orizzontale su Mobile (cascata generi in anteprima con cache RAM e zero consumo crediti; Big Book API con cache DB 30 giorni dopo l\'aggiunta).',
      'Trackers — Progresso & Statistiche Libri: scheda dedicata "Lettura" con avanzamento in pagine o percentuale (%) e sessioni giornaliere, 4 formati, diario recensioni a 6 viste (incluso Inserimento Storico), tag recensioni, citazioni con pagina, estrazione casuale e statistiche filtrate per periodo.',
      'Trackers (Web & Mobile): nuovo ordinamento predefinito "Data ultima recensione" (prima voce del menu "Ordina per") nei cataloghi Serie TV, Film, Libri e Liste Personali, con fallback automatico alla data di aggiunta.',
    ],
    improvements: [
      'Trackers Condivisi: centralizzata la risoluzione URL copertine (trackerImageUtils.ts), uniformata la terminologia "Segna come posseduto" tra Film e Libri e filtrato il selettore liste personali per tipo di media.',
      'Dettaglio Libri (Desktop & Mobile): allineato lo stile a Film e Serie TV con emoji ✍️ prima dell\'autore, "Personalizza edizione" nel menu ⋮, dettagli edizione in sola lettura e rimozione tramite tasto quadrato ✓ sulla copertina.',
      'Arricchimento & Stabilità Ricerca Libri: sostituzione automatica dei generi inglesi generici ("Fiction") con generi italiani da Apple Books IT e protezioni anti-rate-limit (circuit-breaker e cache generi).',
    ],
    fixes: [
      'Ricerca Libri (Desktop & Mobile): cliccare un risultato apre ora l\'anteprima senza aggiungerlo automaticamente in libreria; risolta la collisione tra edizioni diverse dello stesso titolo (identificate per ISBN, ID esterno o copertina).',
      'Statistiche & Calendario Visioni Mobile (Film & Serie TV): eliminato il flash sulla pagina principale all\'apertura e chiusura del calendario dalle statistiche.',
      'Dashboard Film Mobile: il riquadro "Ultimo posseduto" resta ora vuoto se nessun film è marcato come posseduto (come su Desktop), rimuovendo il fallback sui film da vedere.',
      'Selettore Casuale Trackers & Stati Vuoti: rimosso il corsivo dall\'emoji "😢" e da tutte le icone/emoji in EmptyState.',
    ],
  },
```

## Note `version.json` per `v15.10.0`

```json
"notes": "Nuova sezione Libri nei Trackers (Desktop e Mobile), ordinamento predefinito per data ultima recensione nei cataloghi e bug fix"
```
