# Bozza Changelog Parcheggiata — v15.10.0 (Sezione Libri)

Questa bozza raccoglie tutte le voci pronte per il rilascio **`v15.10.0`** (temporaneamente parcheggiate mentre si rilascia l'hotfix `v15.9.5` con `ENABLE_BOOKS_TRACKER = false` in `frontend/src/config/featureFlags.ts`).

Per riattivare i Libri e aprire `v15.10.0` dopo la pubblicazione di `v15.9.5`:
1. Impostare `ENABLE_BOOKS_TRACKER = true` in `frontend/src/config/featureFlags.ts`.
2. Aggiornare `"version": "15.10.0"` in `frontend/package.json`.
3. Inserire il blocco seguente in cima a `frontend/src/data/changelogs/v15.ts` (impostando `isLatest: false` su `v15.9.5`).
4. Ripristinare le note in `frontend/public/version.json`.

---

## Blocco Changelog `v15.10.0`

```typescript
  {
    id: 'v15.10.0',
    version: '15.10.0',
    date: 'Dicembre 2026',
    title: 'Nuova Sezione Libri nei Trackers & Ordinamento Cataloghi',
    isLatest: true,
    published: false,
    highlights: [
      'Introdotta la nuova sezione completa Libri (/trackers/libri) su Desktop e Mobile: ricerca ibrida Apple Books IT (copertine HD e trame in italiano immediate) con integrazione Google Books e fallback Open Library, arricchimento in anteprima prima dell\'aggiunta e inserimento manuale.',
      'Avanzamento lettura nativo per pagine o percentuale (%) senza obbligo pagine per Audiolibri, sessioni giornaliere per calendario e streak, 4 formati (Brossura, Copertina rigida, eBook, Audiolibro), diario recensioni con tag media, citazioni con pagina, liste miste e statistiche dedicate.',
      'Impostato "Data ultima recensione" come ordinamento predefinito (e prima voce nel selettore) nei cataloghi Serie TV, Film, Libri e Liste Personali su Web e Mobile.',
    ],
    features: [
      'Trackers — Sezione Libri (Desktop & Mobile): catalogo personale con 5 stati (Da leggere, In lettura, Letto, In pausa, Abbandonato), ricerca ibrida Apple Books IT + Google Books/Open Library (ISBN prioritario Google Books), arricchimento rapido in anteprima (copertine HD, pagine, editore, ISBN e data di uscita italiana), inserimento manuale e vista Mobile a 3 slide circolari.',
      'Trackers — Libri Consigliati (Desktop & Mobile): nuova colonna destra "Consigliati" nella Panoramica Desktop e carosello orizzontale su Mobile; prima dell\'aggiunta mostra titoli ordinati a cascata per combinazioni di generi in comune (zero consumo crediti), mentre dopo l\'aggiunta passa a Big Book API con cache persistente su DB (30 giorni) e fallback automatico per generi.',
      'Trackers — Progresso & Statistiche Libri: tracciamento avanzamento in pagine o percentuale (%) con sessioni giornaliere leggere, 4 formati di lettura, diario letture/riletture (incluso Inserimento Storico), tag recensioni, citazioni con numero pagina, liste miste, estrazione casuale "Cosa leggere oggi?" e statistiche filtrate per periodo.',
      'Trackers (Web & Mobile): nuovo ordinamento predefinito "Data ultima recensione" (prima voce del menu "Ordina per") nei cataloghi Serie TV, Film, Libri e Liste Personali, con fallback automatico alla data di aggiunta in lista per i titoli privi di recensione.',
    ],
    improvements: [
      'Trackers Condivisi: centralizzata la risoluzione URL copertine (trackerImageUtils.ts) per supportare trasparentemente URL esterni HD, upload locali e percorsi TMDB in tutti i componenti condivisi.',
      'Trackers (Web & Mobile): nei filtri e nella ricerca di Film, Serie TV e Libri compaiono ora esclusivamente le liste personali che contengono almeno un elemento del relativo gruppo, nascondendo le liste con 0 elementi di quel tipo.',
    ],
    fixes: [],
  },
```

## Note `version.json` per `v15.10.0`

```json
"notes": "Nuova sezione Libri nei Trackers (Desktop e Mobile), ordinamento predefinito per data ultima recensione nei cataloghi e filtro liste personali per tipo di media."
```
