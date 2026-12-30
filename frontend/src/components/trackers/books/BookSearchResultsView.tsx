// src/components/trackers/books/BookSearchResultsView.tsx
// Risultati ricerca Libri allineati 1:1 ai Film:
// - Stessa griglia 2/3/4/5 colonne e stesso componente TMDBMediaCard (una copertina per libro/gruppo).
// - Nessun titolo di sezione: ordine fisso (miei libri -> già in Vita -> esterni reali -> riassunti/guide).
// - Stabilità append-only: i risultati in ritardo (/search/complete) si accodano in fondo senza spostare le copertine visibili.
// - Attribuzione fonti in una riga discreta in fondo ai risultati + inserimento manuale discreto in fondo / stato vuoto.
import React, { useMemo, useRef } from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';
import { TMDBMediaCard } from '@/components/trackers/shared/TMDBMediaCard';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { BookIcon } from '@/components/shared/utils/Icons';
import type { ProgressiveBookSearchState } from '@/hooks/queries/useBookProgressiveSearch';
import type { BookFormat, BookSearchVisualGroup, BookSummaryItem } from '@/types/books';
import {
  getExplicitBookFormat,
  getBookSourceAttribution,
  getBookSourceHumanName,
  groupMatchesSelectedFormats,
  isBookStudyGuideOrSummary,
  normalizeBookSearchText,
  pickGroupCoverUrl,
  pickPreferredEdition,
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

/**
 * Ordina i risultati in una griglia unica senza titoli di sezione:
 * 1) miei libri che corrispondono alla query;
 * 2) libri già presenti in Vita (ordinati per pertinenza titolo -> edizione italiana -> ordine originale);
 * 3) libri esterni reali (pertinenza titolo -> edizione italiana -> ordine originale);
 * 4) riassunti, guide e "Analisi del libro" in fondo (mai eliminati).
 * Se `previousKeysOrder` è fornito, le card già visibili mantengono la posizione esatta
 * e i nuovi arrivi si accodano in fondo senza spostare nulla.
 */
export function buildOrderedBookSearchCards(
  query: string,
  groups: ReadonlyArray<BookSearchVisualGroup>,
  userBooks: ReadonlyArray<BookSummaryItem>,
  selectedFormats: ReadonlyArray<BookFormat>,
  previousKeysOrder?: ReadonlyArray<string>
): OrderedBookSearchCard[] {
  const ownedByWorkId = new Map<number, BookSummaryItem>();
  for (const b of userBooks) ownedByWorkId.set(b.work_id, b);

  const normQuery = normalizeBookSearchText(query);
  const ownedMatches: OrderedBookSearchCard[] = [];
  const usedOwnedWorkIds = new Set<number>();

  if (normQuery) {
    for (const book of userBooks) {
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
  const inVitaGuides: GroupCardEntry[] = [];
  const externalReal: GroupCardEntry[] = [];
  const externalGuides: GroupCardEntry[] = [];

  for (const grp of groups) {
    if (!groupMatchesSelectedFormats(grp, selectedFormats)) continue;

    const matchedOwned =
      grp.existing_vita_work_id != null ? ownedByWorkId.get(grp.existing_vita_work_id) ?? null : null;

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
    if (matchedOwned) {
      ownedMatches.push(card);
    } else if (grp.existing_vita_work_id != null) {
      if (isGuide) inVitaGuides.push(card);
      else inVitaReal.push(card);
    } else {
      if (isGuide) externalGuides.push(card);
      else externalReal.push(card);
    }
  }

  const freshOrdered: OrderedBookSearchCard[] = [
    ...ownedMatches,
    ...sortSearchGroupsByRelevanceAndLanguage(inVitaReal, query),
    ...sortSearchGroupsByRelevanceAndLanguage(externalReal, query),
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

  // Fonti presenti nei risultati per la singola riga di attribuzione in fondo
  const footerAttributions = useMemo(() => {
    const seen = new Set<string>();
    const list: Array<{ key: string; label: string; url: string }> = [];
    for (const grp of searchState.groups) {
      for (const item of grp.items) {
        if (!item.source || seen.has(item.source)) continue;
        const attr = getBookSourceAttribution(item.source, null);
        if (attr?.url) {
          seen.add(item.source);
          list.push({ key: item.source, label: attr.label, url: attr.url });
        }
      }
    }
    return list;
  }, [searchState.groups]);

  const isLoading = searchState.isLoadingLocal || searchState.isLoadingExternal;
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

  if (!isLoading && !searchState.isCompleting && !hasVisibleCards) {
    return (
      <div className="py-12 flex flex-col items-center justify-center gap-3">
        <EmptyState
          message={`Nessun libro trovato per "${query}"`}
          icon={<BookIcon className="w-12 h-12 opacity-20" />}
        />
        <button
          type="button"
          onClick={onOpenManualCreate}
          className="text-xs font-bold text-blue-600 hover:text-blue-800 hover:underline cursor-pointer"
        >
          Non trovi il libro? Inseriscilo manualmente
        </button>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-5">
      {/* Griglia identica a MovieLibrary / TVSeriesLibrary */}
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
          const coverUrl = matchedOwned?.cover_url || pickGroupCoverUrl(group, selectedFormats);

          return (
            <TMDBMediaCard
              key={entry.key}
              id={group.group_key}
              title={group.display_title}
              posterPath={coverUrl}
              isTracked={Boolean(matchedOwned)}
              status={matchedOwned?.status}
              externalStatus="Book"
              onCardClick={() =>
                matchedOwned ? onOpenOwnedBook(matchedOwned.work_id) : onPreviewGroup(group)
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

      {/* Footer discreto (senza mai spostare la griglia sopra): stato fonti, attribuzione, manuale */}
      <div className="pt-3 border-t border-gray-100 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-[11px] text-gray-400">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          {searchState.isCompleting && searchState.pendingSources.length > 0 && (
            <span className="text-blue-500 font-medium">
              Completamento da {searchState.pendingSources.map(getBookSourceHumanName).join(', ')}...
            </span>
          )}
          {searchState.unavailableSources.length > 0 && (
            <span>
              Non disponibili:{' '}
              {searchState.unavailableSources.map(getBookSourceHumanName).join(', ')}
            </span>
          )}
          {footerAttributions.length > 0 && (
            <span className="inline-flex flex-wrap items-center gap-x-2">
              <span>Fonti:</span>
              {footerAttributions.map((attr, idx) => (
                <React.Fragment key={attr.key}>
                  {idx > 0 && <span>·</span>}
                  <a
                    href={attr.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="hover:text-blue-600 hover:underline transition-colors"
                  >
                    {attr.label}
                  </a>
                </React.Fragment>
              ))}
            </span>
          )}
        </div>

        <button
          type="button"
          onClick={onOpenManualCreate}
          className="text-left sm:text-right font-semibold text-gray-500 hover:text-blue-600 hover:underline transition-colors cursor-pointer shrink-0"
        >
          Non trovi il libro? Inseriscilo manualmente
        </button>
      </div>
    </div>
  );
};

export default BookSearchResultsView;
