// src/utils/trackerImageUtils.ts
import { resolveImageUrl } from './imageUtils';

export type TMDBImageSize = 'w92' | 'w185' | 'w200' | 'w300' | 'w500' | 'w780' | 'w1280' | 'original';

/**
 * Risolve in modo universale l'URL di copertina/locandina per qualsiasi Tracker
 * (Serie TV, Film, Libri e futuri tracker):
 * - URL assoluti (`http://`, `https://`, `data:`, `blob:`): restituiti intatti (es. Open Library, Apple Books, Google Books).
 * - Percorsi server locali (`/uploads/...`): risolti tramite `resolveImageUrl` (Web + Capacitor/Tailscale).
 * - Percorsi TMDB (`/abc123.jpg`): prefissati con `https://image.tmdb.org/t/p/${tmdbSize}`.
 */
export function resolveTrackerImageUrl(
  path?: string | null,
  tmdbSize: TMDBImageSize = 'w500'
): string | null {
  if (!path || typeof path !== 'string') return null;
  const clean = path.trim();
  if (!clean) return null;

  if (
    clean.startsWith('http://') ||
    clean.startsWith('https://') ||
    clean.startsWith('data:') ||
    clean.startsWith('blob:')
  ) {
    return clean;
  }

  if (clean.startsWith('/uploads') || clean.startsWith('uploads/')) {
    return resolveImageUrl(clean.startsWith('/') ? clean : `/${clean}`, '');
  }

  if (clean.startsWith('/')) {
    return `https://image.tmdb.org/t/p/${tmdbSize}${clean}`;
  }

  return resolveImageUrl(clean, '');
}
