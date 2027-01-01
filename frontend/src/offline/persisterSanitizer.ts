// src/offline/persisterSanitizer.ts
// Sanitizzazione dei payload prima della scrittura su IndexedDB:
// 1. Mantiene sola 1ª pagina per storici/feed infiniti (diary, sessioni libri, citazioni libri).
// 2. Rimuove sempre `private_notes` dalle schede libro persistite su dispositivo (zero leak in cache locale).
import type { PersistedQuery } from '@tanstack/react-query-persist-client';

interface InfinitePagesShape {
  pages?: unknown[];
  pageParams?: unknown[];
}

interface BookDetailLogsShape {
  logs?: Array<Record<string, unknown>>;
}

export function sanitizePersistedQuery(persistedQuery: PersistedQuery): PersistedQuery {
  const key = persistedQuery.queryKey;
  if (!Array.isArray(key) || key[0] !== 'trackers') {
    return persistedQuery;
  }

  const isFirstPageOnlyInfinite =
    (key[1] === 'diary' && key[2] === 'history') ||
    (key[1] === 'books' && key[2] === 'sessions') ||
    (key[1] === 'books' && key[2] === 'quotes' && key[3] === 'list');

  if (isFirstPageOnlyInfinite) {
    const rawData = persistedQuery.state?.data as InfinitePagesShape | undefined;
    if (rawData && Array.isArray(rawData.pages) && rawData.pages.length > 1) {
      return {
        ...persistedQuery,
        state: {
          ...persistedQuery.state,
          data: {
            ...rawData,
            pages: rawData.pages.slice(0, 1),
            pageParams: Array.isArray(rawData.pageParams)
              ? rawData.pageParams.slice(0, 1)
              : [null],
          },
        },
      };
    }
    return persistedQuery;
  }

  if (key[1] === 'book-detail') {
    const rawData = persistedQuery.state?.data as BookDetailLogsShape | undefined;
    if (rawData && Array.isArray(rawData.logs)) {
      const hasPrivateNotes = rawData.logs.some(
        (log) => log && typeof log === 'object' && 'private_notes' in log && log.private_notes != null
      );
      if (hasPrivateNotes) {
        return {
          ...persistedQuery,
          state: {
            ...persistedQuery.state,
            data: {
              ...rawData,
              logs: rawData.logs.map((log) =>
                log && typeof log === 'object' && 'private_notes' in log
                  ? { ...log, private_notes: null }
                  : log
              ),
            },
          },
        };
      }
    }
  }

  return persistedQuery;
}
