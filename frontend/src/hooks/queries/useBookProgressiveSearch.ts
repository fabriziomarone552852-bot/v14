// src/hooks/queries/useBookProgressiveSearch.ts
// Ricerca progressiva Libri (`v15.10.0` Blocco 6B):
// - Fase 1: `/search/local` + `/search` (max 2 richieste contemporanee).
// - Fase 2: al massimo 1 chiamata `/search/complete` se `pending_sources` non è vuoto.
// - Stabilità visiva append-only: i gruppi già mostrati NON spariscono e NON cambiano posizione.
// - Cambiando testo o chiudendo la ricerca, le richieste vecchie si annullano (`AbortController`)
//   e risposte in ritardo non sovrascrivono mai la ricerca corrente.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { booksApi } from '@/api/booksApi';
import { parseIsbnInput, type ParsedIsbnInfo } from '@/utils/bookIsbnUtils';
import type {
  BookPaginatedSearch,
  BookSearchResult,
  BookSearchVisualGroup,
} from '@/types/books';

export interface ProgressiveBookSearchState {
  query: string;
  isbnInfo: ParsedIsbnInfo;
  groups: BookSearchVisualGroup[];
  results: BookSearchResult[];
  sourcesStatus: Record<string, string>;
  pendingSources: string[];
  unavailableSources: string[];
  localMatchesCount: number;
  canCreateManual: boolean;
  normalizedIsbn13: string | null;
  notice: string | null;
  isLoadingLocal: boolean;
  isLoadingExternal: boolean;
  isCompleting: boolean;
  error: string | null;
}

function itemIdentityKey(item: BookSearchResult): string {
  if (item.existing_work_id != null) {
    return `work:${item.existing_work_id}:${item.existing_edition_id ?? '0'}`;
  }
  return `${item.source}:${item.external_id}:${item.isbn_13 ?? ''}`;
}

function findMatchingGroupIndex(
  existingGroups: ReadonlyArray<BookSearchVisualGroup>,
  incomingGroup: BookSearchVisualGroup
): number {
  const byKey = existingGroups.findIndex((g) => g.group_key === incomingGroup.group_key);
  if (byKey >= 0) return byKey;

  if (incomingGroup.existing_vita_work_id != null) {
    const byWork = existingGroups.findIndex(
      (g) => g.existing_vita_work_id === incomingGroup.existing_vita_work_id
    );
    if (byWork >= 0) return byWork;
  }

  const incomingIsbns = new Set(
    incomingGroup.items.map((it) => it.isbn_13).filter((v): v is string => Boolean(v))
  );
  if (incomingIsbns.size > 0) {
    const byIsbn = existingGroups.findIndex((g) =>
      g.items.some((it) => Boolean(it.isbn_13 && incomingIsbns.has(it.isbn_13)))
    );
    if (byIsbn >= 0) return byIsbn;
  }

  return -1;
}

/**
 * Unisce in modo strettamente append-only i gruppi in arrivo su quelli già visibili:
 * - Nessun gruppo già presente sparisce né cambia indice.
 * - I nuovi item vengono accodati al primo gruppo corrispondente (senza duplicati)
 *   oppure aggiunti come nuovi gruppi in fondo.
 */
export function mergeProgressiveSearchGroups(
  currentGroups: ReadonlyArray<BookSearchVisualGroup>,
  incomingGroups: ReadonlyArray<BookSearchVisualGroup>
): BookSearchVisualGroup[] {
  if (incomingGroups.length === 0) return [...currentGroups];

  const nextGroups = currentGroups.map((g) => ({
    ...g,
    display_authors: [...g.display_authors],
    items: [...g.items],
  }));

  const seenItemKeys = new Set<string>();
  for (const grp of nextGroups) {
    for (const it of grp.items) {
      seenItemKeys.add(itemIdentityKey(it));
    }
  }

  for (const inc of incomingGroups) {
    const freshItems = inc.items.filter((it) => {
      const k = itemIdentityKey(it);
      if (seenItemKeys.has(k)) return false;
      seenItemKeys.add(k);
      return true;
    });
    if (freshItems.length === 0) continue;

    const targetIdx = findMatchingGroupIndex(nextGroups, inc);
    if (targetIdx >= 0) {
      const target = nextGroups[targetIdx];
      target.items.push(...freshItems);
      if (target.existing_vita_work_id == null && inc.existing_vita_work_id != null) {
        target.existing_vita_work_id = inc.existing_vita_work_id;
        target.in_vita_badge = inc.in_vita_badge ?? target.in_vita_badge;
      }
    } else {
      nextGroups.push({
        ...inc,
        display_authors: [...inc.display_authors],
        items: freshItems,
      });
    }
  }

  return nextGroups;
}

function isAbortError(err: unknown): boolean {
  if (!err || typeof err !== 'object') return false;
  const name = 'name' in err ? String((err as { name?: unknown }).name) : '';
  const code = 'code' in err ? String((err as { code?: unknown }).code) : '';
  return name === 'AbortError' || name === 'CanceledError' || code === 'ERR_CANCELED';
}

function extractGroupsFromPage(page: BookPaginatedSearch): BookSearchVisualGroup[] {
  if (Array.isArray(page.groups) && page.groups.length > 0) {
    return page.groups;
  }
  return page.results.map((item) => ({
    group_key: item.visual_group_key || itemIdentityKey(item),
    display_title: item.title,
    display_authors: item.authors ?? [],
    existing_vita_work_id: item.existing_work_id ?? item.candidate_existing_work_id ?? null,
    in_vita_badge: item.in_vita_badge ?? null,
    items: [item],
  }));
}

export function createEmptyProgressiveSearchState(query = ''): ProgressiveBookSearchState {
  return {
    query,
    isbnInfo: parseIsbnInput(query),
    groups: [],
    results: [],
    sourcesStatus: {},
    pendingSources: [],
    unavailableSources: [],
    localMatchesCount: 0,
    canCreateManual: true,
    normalizedIsbn13: null,
    notice: null,
    isLoadingLocal: false,
    isLoadingExternal: false,
    isCompleting: false,
    error: null,
  };
}

export interface BookProgressiveSearchController {
  getState: () => ProgressiveBookSearchState;
  search: (rawQuery: string, lang?: string) => Promise<void>;
  cancel: () => void;
}

/**
 * Controller puro per la ricerca progressiva a 2 fasi (usato da `useBookProgressiveSearch` e testabile in Node).
 */
export function createBookProgressiveSearchController(
  onChange?: (state: ProgressiveBookSearchState) => void
): BookProgressiveSearchController {
  let state: ProgressiveBookSearchState = createEmptyProgressiveSearchState('');
  let activeController: AbortController | null = null;
  let requestSeq = 0;

  const commit = (updater: (prev: ProgressiveBookSearchState) => ProgressiveBookSearchState) => {
    const next = updater(state);
    state = {
      ...next,
      results: next.groups.flatMap((g) => g.items),
    };
    onChange?.(state);
  };

  const cancel = () => {
    requestSeq += 1;
    if (activeController) {
      activeController.abort();
      activeController = null;
    }
    commit((prev) => ({
      ...prev,
      isLoadingLocal: false,
      isLoadingExternal: false,
      isCompleting: false,
    }));
  };

  const search = async (rawQuery: string, lang = 'it'): Promise<void> => {
    cancel();

    const trimmed = rawQuery.trim();
    const isbnInfo = parseIsbnInput(trimmed);

    if (trimmed.length < 2) {
      commit(() => createEmptyProgressiveSearchState(trimmed));
      return;
    }

    if (isbnInfo.isIsbnLike && !isbnInfo.isValid) {
      commit(() => ({
        ...createEmptyProgressiveSearchState(trimmed),
        isbnInfo,
        error: isbnInfo.errorMessage ?? 'ISBN non valido.',
      }));
      return;
    }

    const effectiveQuery = isbnInfo.isValid && isbnInfo.isbn13 ? isbnInfo.isbn13 : trimmed;
    const seq = ++requestSeq;
    const controller = new AbortController();
    activeController = controller;
    const isCurrent = () => requestSeq === seq && !controller.signal.aborted;

    commit(() => ({
      ...createEmptyProgressiveSearchState(trimmed),
      isbnInfo,
      normalizedIsbn13: isbnInfo.isbn13,
      isLoadingLocal: true,
      isLoadingExternal: true,
    }));

    const localPromise = booksApi
      .searchLocal(effectiveQuery, { page: 1, signal: controller.signal })
      .then((localPage) => {
        if (!isCurrent()) return;
        commit((prev) => ({
          ...prev,
          groups: mergeProgressiveSearchGroups(prev.groups, extractGroupsFromPage(localPage)),
          localMatchesCount: localPage.local_matches_count,
          sourcesStatus: { ...prev.sourcesStatus, ...localPage.sources_status },
          normalizedIsbn13: localPage.normalized_isbn_13 ?? prev.normalizedIsbn13,
        }));
      })
      .catch((err: unknown) => {
        if (!isCurrent() || isAbortError(err)) return;
      })
      .finally(() => {
        if (isCurrent()) {
          commit((prev) => ({ ...prev, isLoadingLocal: false }));
        }
      });

    const externalPromise = booksApi
      .searchExternal(effectiveQuery, { page: 1, lang, signal: controller.signal })
      .then(async (extPage) => {
        if (!isCurrent()) return;
        commit((prev) => ({
          ...prev,
          groups: mergeProgressiveSearchGroups(prev.groups, extractGroupsFromPage(extPage)),
          sourcesStatus: { ...prev.sourcesStatus, ...extPage.sources_status },
          pendingSources: extPage.pending_sources,
          unavailableSources: extPage.unavailable_sources,
          canCreateManual: extPage.can_create_manual,
          localMatchesCount: Math.max(prev.localMatchesCount, extPage.local_matches_count),
          normalizedIsbn13: extPage.normalized_isbn_13 ?? prev.normalizedIsbn13,
          notice: extPage.notice ?? prev.notice,
          isLoadingExternal: false,
        }));

        if (extPage.pending_sources.length > 0 && isCurrent()) {
          commit((prev) => ({ ...prev, isCompleting: true }));
          try {
            const completed = await booksApi.completePendingSearch(
              effectiveQuery,
              extPage.pending_sources,
              { page: 1, lang, signal: controller.signal }
            );
            if (!isCurrent()) return;
            commit((prev) => ({
              ...prev,
              groups: mergeProgressiveSearchGroups(prev.groups, extractGroupsFromPage(completed)),
              sourcesStatus: { ...prev.sourcesStatus, ...completed.sources_status },
              pendingSources: completed.pending_sources,
              unavailableSources: Array.from(
                new Set([...prev.unavailableSources, ...completed.unavailable_sources])
              ),
              notice: completed.notice ?? prev.notice,
            }));
          } catch (completeErr: unknown) {
            if (!isCurrent() || isAbortError(completeErr)) return;
            commit((prev) => ({
              ...prev,
              unavailableSources: Array.from(
                new Set([...prev.unavailableSources, ...extPage.pending_sources])
              ),
              pendingSources: [],
            }));
          } finally {
            if (isCurrent()) {
              commit((prev) => ({ ...prev, isCompleting: false }));
            }
          }
        }
      })
      .catch((err: unknown) => {
        if (!isCurrent() || isAbortError(err)) return;
        commit((prev) => ({
          ...prev,
          isLoadingExternal: false,
          error: err instanceof Error ? err.message : 'Errore durante la ricerca libri.',
        }));
      });

    await Promise.allSettled([localPromise, externalPromise]);
  };

  return {
    getState: () => state,
    search,
    cancel,
  };
}

export interface UseBookProgressiveSearchOptions {
  enabled?: boolean;
  lang?: string;
  debounceMs?: number;
}

export function useBookProgressiveSearch(
  rawQuery: string,
  options?: UseBookProgressiveSearchOptions
): ProgressiveBookSearchState & { cancel: () => void; retry: () => void } {
  const enabled = options?.enabled ?? true;
  const lang = options?.lang ?? 'it';
  const debounceMs = options?.debounceMs ?? 250;

  const [state, setState] = useState<ProgressiveBookSearchState>(() =>
    createEmptyProgressiveSearchState(rawQuery.trim())
  );
  const [runNonce, setRunNonce] = useState(0);

  const controllerRef = useRef<BookProgressiveSearchController | null>(null);
  if (!controllerRef.current) {
    controllerRef.current = createBookProgressiveSearchController(setState);
  }

  const cancel = useCallback(() => {
    controllerRef.current?.cancel();
  }, []);

  const retry = useCallback(() => {
    setRunNonce((n) => n + 1);
  }, []);

  useEffect(() => {
    if (!enabled) {
      controllerRef.current?.cancel();
      setState(createEmptyProgressiveSearchState(''));
      return;
    }

    const timer = setTimeout(() => {
      void controllerRef.current?.search(rawQuery, lang);
    }, debounceMs);

    return () => {
      clearTimeout(timer);
      controllerRef.current?.cancel();
    };
  }, [enabled, rawQuery, lang, debounceMs, runNonce]);

  return useMemo(
    () => ({
      ...state,
      cancel,
      retry,
    }),
    [state, cancel, retry]
  );
}
