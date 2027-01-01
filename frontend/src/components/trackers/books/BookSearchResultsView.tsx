// src/components/trackers/books/BookSearchResultsView.tsx
// Risultati ricerca Libri allineati 1:1 ai Film:
// - Stessa griglia 2/3/4/5 colonne e stesso componente TMDBMediaCard (una copertina per libro/gruppo).
// - Nessun titolo di sezione: ordine fisso (miei libri -> già in Vita -> esterni reali -> riassunti/guide).
// - Stabilità append-only: i risultati in ritardo (/search/complete) si accodano in fondo senza spostare le copertine visibili.
// - Nessuna riga "Fonti: ..." o link manuale fisso a fine risultati.
// - Solo se la ricerca è completata, online e con ZERO risultati, mostra al centro un messaggio breve + inserimento manuale.
import React, { useMemo, useRef } from 'react';
import { AlertCircle, Plus, RefreshCw } from 'lucide-react';
import { TMDBMediaCard } from '@/components/trackers/shared/TMDBMediaCard';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { BookIcon } from '@/components/shared/utils/Icons';
import { useNetworkStore } from '@/offline/networkManager';
import type { ProgressiveBookSearchState } from '@/hooks/queries/useBookProgressiveSearch';
import type { BookFormat, BookSearchVisualGroup, BookSummaryItem } from '@/types/books';
import {
  findMatchingUserBookForGroup,
  getExplicitBookFormat,
  groupMatchesSelectedFormats,
  isBookCollectionOrBoxset,
  isBookComicOrAdaptation,
  isBookStudyGuideOrSummary,
  normalizeBookSearchText,
  pickGroupCoverCandidates,
  pickPreferredEdition,
  queryExplicitlyRequestsCollectionOrComic,
  sortSearchGroupsByRelevanceAndLanguage,
} from '@/utils/bookDisplayUtils';

export interface BookSearchResultsViewProps {
  query: string;
  searchState: ProgressiveBookSearchState;
  userBooks: ReadonlyArray<BookSummaryItem>;
  selectedFormats: ReadonlyArray<BookFormat>;
  onOpenOwnedBook: (workId: number) => void;
  onPreviewGroup: (group: BookSearchVisualGroup) => void;
  onQuickAddGroup: (group: BookSearchVisualGroup) => void;
  onOpenManualCreate: () => void;
  onRetry: () => void;
}

export type OrderedBookSearchCard =
  | { kind: 'owned'; key: string; book: BookSummaryItem }
  | { kind: 'group'; key: string; group: BookSearchVisualGroup; matchedOwned: BookSummaryItem | null };

function isGroupStudyGuide(
  group: BookSearchVisualGroup,
  selectedFormats: ReadonlyArray<BookFormat>
): boolean {
  const primary = pickPreferredEdition(group.items, selectedFormats);
  return isBookStudyGuideOrSummary(group.display_title, primary?.subtitle);
}

function isGroupCollectionOrComic(
  group: BookSearchVisualGroup,
  selectedFormats: ReadonlyArray<BookFormat>
): boolean {
  const primary = pickPreferredEdition(group.items, selectedFormats);
  return (
    isBookCollectionOrBoxset(group.display_title, primary?.subtitle) ||
    isBookComicOrAdaptation(group.display_title, primary?.subtitle)
  );
}

/**
 * Ordina i risultati in una griglia unica senza titoli di sezione:
 * 1) miei libri che corrispondono alla query;
 * 2) libri già presenti in Vita (pertinenza titolo -> edizione italiana -> ordine originale);
 * 3) libri esterni reali (pertinenza titolo -> edizione italiana -> ordine originale);
 * 4) riassunti, guide e "Analisi del libro" in fondo (mai eliminati).
 * Se `previousKeysOrder` è fornito, le card già visibili mantengono la posizione esatta.
 */
export function buildOrderedBookSearchCards(
  query: string,
  groups: ReadonlyArray<BookSearchVisualGroup>,
  userBooks: ReadonlyArray<BookSummaryItem>,
  selectedFormats: ReadonlyArray<BookFormat>,
  previousKeysOrder?: ReadonlyArray<string>
): OrderedBookSearchCard[] {
  const prevKeySet = new Set(previousKeysOrder ?? []);
  const normQuery = normalizeBookSearchText(query);
  const ownedMatches: OrderedBookSearchCard[] = [];
  const usedOwnedWorkIds = new Set<number>();

  // Prima individua quali libri utente corrispondono a un gruppo già presente nei risultati di ricerca:
  // se la card `grp:...` era già mostrata (o esiste), aggiorniamo lei sul posto (`+` -> `✓`) senza duplicarla!
  const matchedBookByGroupKey = new Map<string, BookSummaryItem>();
  const workIdsClaimedByExistingGroups = new Set<number>();
  for (const grp of groups) {
    if (!groupMatchesSelectedFormats(grp, selectedFormats)) continue;
    const hit = findMatchingUserBookForGroup(grp, userBooks);
    if (hit) {
      matchedBookByGroupKey.set(grp.group_key, hit);
      if (prevKeySet.has(`grp:${grp.group_key}`)) {
        workIdsClaimedByExistingGroups.add(hit.work_id);
      }
    }
  }

  if (normQuery) {
    for (const book of userBooks) {
      if (workIdsClaimedByExistingGroups.has(book.work_id)) continue;
      if (selectedFormats.length > 0) {
        const explicitFmt = getExplicitBookFormat(book.preferred_format || book.edition_format);
        if (explicitFmt !== null && !selectedFormats.includes(explicitFmt)) {
          continue;
        }
      }
      const hay = normalizeBookSearchText(`${book.title} ${book.authors.join(' ')}`);
      if (hay.includes(normQuery)) {
        usedOwnedWorkIds.add(book.work_id);
        ownedMatches.push({ kind: 'owned', key: `owned:${book.work_id}`, book });
      }
    }
  }

  type GroupCardEntry = Extract<OrderedBookSearchCard, { kind: 'group' }>;
  const inVitaReal: GroupCardEntry[] = [];
  const inVitaSecondary: GroupCardEntry[] = [];
  const inVitaGuides: GroupCardEntry[] = [];
  const externalReal: GroupCardEntry[] = [];
  const externalSecondary: GroupCardEntry[] = [];
  const externalGuides: GroupCardEntry[] = [];
  const keepCollectionsPrimary = queryExplicitlyRequestsCollectionOrComic(query);

  for (const grp of groups) {
    if (!groupMatchesSelectedFormats(grp, selectedFormats)) continue;

    const matchedOwned = matchedBookByGroupKey.get(grp.group_key) ?? null;

    if (matchedOwned && usedOwnedWorkIds.has(matchedOwned.work_id)) {
      continue;
    }

    const card: GroupCardEntry = {
      kind: 'group',
      key: `grp:${grp.group_key}`,
      group: grp,
      matchedOwned,
    };

    const isGuide = isGroupStudyGuide(grp, selectedFormats);
    const isSecondary =
      !isGuide && !keepCollectionsPrimary && isGroupCollectionOrComic(grp, selectedFormats);
    if (matchedOwned) {
      usedOwnedWorkIds.add(matchedOwned.work_id);
      ownedMatches.push(card);
    } else if (grp.existing_vita_work_id != null) {
      if (isGuide) inVitaGuides.push(card);
      else if (isSecondary) inVitaSecondary.push(card);
      else inVitaReal.push(card);
    } else {
      if (isGuide) externalGuides.push(card);
      else if (isSecondary) externalSecondary.push(card);
      else externalReal.push(card);
    }
  }

  const freshOrdered: OrderedBookSearchCard[] = [
    ...ownedMatches,
    ...sortSearchGroupsByRelevanceAndLanguage(inVitaReal, query),
    ...sortSearchGroupsByRelevanceAndLanguage(externalReal, query),
    ...sortSearchGroupsByRelevanceAndLanguage(inVitaSecondary, query),
    ...sortSearchGroupsByRelevanceAndLanguage(externalSecondary, query),
    ...sortSearchGroupsByRelevanceAndLanguage(inVitaGuides, query),
    ...sortSearchGroupsByRelevanceAndLanguage(externalGuides, query),
  ];

  if (!previousKeysOrder || previousKeysOrder.length === 0) {
    return freshOrdered;
  }

  const byKey = new Map<string, OrderedBookSearchCard>();
  for (const card of freshOrdered) byKey.set(card.key, card);

  const pinned: OrderedBookSearchCard[] = [];
  const pinnedKeys = new Set<string>();
  for (const prevKey of previousKeysOrder) {
    const found = byKey.get(prevKey);
    if (found) {
      pinned.push(found);
      pinnedKeys.add(prevKey);
    }
  }

  const newlyArrived = freshOrdered.filter((c) => !pinnedKeys.has(c.key));
  return [...pinned, ...newlyArrived];
}

export const BookSearchResultsView: React.FC<BookSearchResultsViewProps> = ({
  query,
  searchState,
  userBooks,
  selectedFormats,
  onOpenOwnedBook,
  onPreviewGroup,
  onQuickAddGroup,
  onOpenManualCreate,
  onRetry,
}) => {
  const isStoreOnline = useNetworkStore((s) => s.isOnline !== false);
  const isOnline =
    isStoreOnline && (typeof navigator === 'undefined' || navigator.onLine !== false);
  const stableOrderRef = useRef<{ queryKey: string; keys: string[] }>({
    queryKey: '',
    keys: [],
  });

  const formatsKey = selectedFormats.join(',');
  const currentQueryKey = `${normalizeBookSearchText(query)}|${formatsKey}`;

  const orderedCards = useMemo(() => {
    const prevKeys =
      stableOrderRef.current.queryKey === currentQueryKey ? stableOrderRef.current.keys : [];
    const nextCards = buildOrderedBookSearchCards(
      query,
      searchState.groups,
      userBooks,
      selectedFormats,
      prevKeys
    );
    stableOrderRef.current = {
      queryKey: currentQueryKey,
      keys: nextCards.map((c) => c.key),
    };
    return nextCards;
  }, [currentQueryKey, query, searchState.groups, userBooks, selectedFormats]);

  const isLoading = searchState.isLoadingLocal || searchState.isLoadingExternal;
  const isStillWaitingSources =
    isLoading || searchState.isCompleting || searchState.pendingSources.length > 0;
  const hasVisibleCards = orderedCards.length > 0;

  if (searchState.error && !hasVisibleCards) {
    return (
      <div className="py-10 flex flex-col items-center justify-center gap-3 text-center">
        <div
          role="alert"
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-red-50 border border-red-200 text-sm text-red-700 font-medium"
        >
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{searchState.error}</span>
        </div>
        {!searchState.isbnInfo.isIsbnLike && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-white border border-gray-200 text-xs font-bold text-gray-700 hover:bg-gray-50 cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Riprova
          </button>
        )}
      </div>
    );
  }

  // Solo a ricerca completamente conclusa, con rete attiva e zero risultati: messaggio breve centrato + inserimento manuale
  if (!isStillWaitingSources && !hasVisibleCards) {
    return (
      <div className="py-14 flex flex-col items-center justify-center gap-3 text-center">
        <EmptyState
          message={
            isOnline
              ? `Nessun libro trovato per "${query}".`
              : 'Sei offline: impossibile completare la ricerca online.'
          }
          icon={<BookIcon className="w-12 h-12 opacity-20" />}
        />
        {isOnline && (
          <button
            type="button"
            onClick={onOpenManualCreate}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold shadow-xs transition-colors cursor-pointer"
          >
            <Plus className="w-4 h-4" />
            Inserisci manualmente
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-x-4 gap-y-6 content-start">
        {orderedCards.map((entry) => {
          if (entry.kind === 'owned') {
            return (
              <TMDBMediaCard
                key={entry.key}
                id={entry.book.work_id}
                title={entry.book.title}
                posterPath={entry.book.cover_url}
                isTracked={true}
                status={entry.book.status}
                externalStatus="Book"
                onCardClick={() => onOpenOwnedBook(entry.book.work_id)}
                onAddClick={(e) => {
                  e.stopPropagation();
                  onOpenOwnedBook(entry.book.work_id);
                }}
              />
            );
          }

          const { group, matchedOwned } = entry;
          const coverCandidates = pickGroupCoverCandidates(group, selectedFormats);
          const coverUrl = matchedOwned?.cover_url || coverCandidates[0] || null;
          const fallbackCovers = matchedOwned?.cover_url
            ? coverCandidates.filter((u) => u !== matchedOwned.cover_url)
            : coverCandidates.slice(1);

          return (
            <TMDBMediaCard
              key={entry.key}
              id={group.group_key}
              title={group.display_title}
              posterPath={coverUrl}
              fallbackPosterUrls={fallbackCovers}
              isTracked={Boolean(matchedOwned)}
              status={matchedOwned?.status}
              externalStatus="Book"
              onCardClick={() =>
                matchedOwned && matchedOwned.work_id > 0
                  ? onOpenOwnedBook(matchedOwned.work_id)
                  : onPreviewGroup(group)
              }
              onAddClick={(e) => {
                e.stopPropagation();
                if (!matchedOwned) {
                  onQuickAddGroup(group);
                }
              }}
            />
          );
        })}
      </div>
    </div>
  );
};

export default BookSearchResultsView;
