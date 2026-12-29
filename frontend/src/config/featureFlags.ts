// src/config/featureFlags.ts

/**
 * Interruttore di rilascio ufficiale della sezione Libri nei Trackers (Desktop & Mobile).
 * Resta tassativamente `false` nei Blocchi 1..8B della v15.10.0 e verrà portato a `true`
 * esclusivamente nel Blocco 9 finale dopo il collaudo completo.
 */
export const BOOKS_RELEASE_ENABLED = false;

export interface BooksFeatureFlagEnv {
  DEV: boolean;
  PROD: boolean;
  VITE_DEV_PREVIEW_BOOKS?: string;
}

/**
 * Funzione pura per verificare l'attivazione della sezione Libri:
 * - In qualsiasi build di pubblicazione (`PROD === true` o `DEV === false`) ignora
 *   sempre `VITE_DEV_PREVIEW_BOOKS` e restituisce esclusivamente `releaseEnabled`.
 * - In solo sviluppo locale (`vite dev` su PC: `DEV === true && !PROD`), consente
 *   l'anteprima esplicita impostando `VITE_DEV_PREVIEW_BOOKS=true`.
 */
export function resolveBooksTrackerEnabled(
  releaseEnabled: boolean,
  env: BooksFeatureFlagEnv
): boolean {
  if (releaseEnabled) {
    return true;
  }
  return Boolean(env.DEV && !env.PROD && env.VITE_DEV_PREVIEW_BOOKS === 'true');
}

/**
 * Feature flag effettivo usato da rotte, menu e switcher (Desktop & Mobile).
 * In `vite build` e `vite build --mode mobile`, Vite sostituisce staticamente
 * `import.meta.env.DEV` con `false` e `import.meta.env.PROD` con `true`, rimuovendo
 * a compile-time l'anteprima locale dal bundle pubblicato.
 */
export const ENABLE_BOOKS_TRACKER: boolean =
  BOOKS_RELEASE_ENABLED ||
  (import.meta.env.DEV &&
    !import.meta.env.PROD &&
    import.meta.env.VITE_DEV_PREVIEW_BOOKS === 'true');
