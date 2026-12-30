// src/components/trackers/books/BookSearchResultsView.tsx
// Risultati ricerca progressiva Libri:
// Ordine fisso: (1) Nella tua libreria, (2) Già presente in Vita, (3) Risultati esterni (append-only).
import React, { useMemo } from 'react';
import { AlertCircle, BookPlus, Loader2, RefreshCw } from 'lucide-react';
import type { ProgressiveBookSearchState } from '@/hooks/queries/useBookProgressiveSearch';
import type { BookSearchResult, BookSearchVisualGroup, BookSummaryItem } from '@/types/books';
import {
  formatBookNativeProgress,
  getBookSourceHumanName,
  normalizeBookSearchText,
} from '@/utils/bookDisplayUtils';
import { getMediaStatusLabel } from '@/utils/mediaStatusTheme';
import { BookSearchGroupCard } from './BookSearchGroupCard';

export interface BookSearchResultsViewProps {
  query: string;
  searchState: ProgressiveBookSearchState;
  userBooks: ReadonlyArray<BookSummaryItem>;
  isAdding?: boolean;
  onOpenOwnedBook: (workId: number) => void;
  onPreviewItem: (item: BookSearchResult) => void;
  onAddItem: (group: BookSearchVisualGroup, selectedItem: BookSearchResult) => void;
  onOpenManualCreate: () => void;
  onRetry: () => void;
}

export const BookSearchResultsView: React.FC<BookSearchResultsViewProps> = ({
  query,
  searchState,
  userBooks,
  isAdding = false,
  onOpenOwnedBook,
  onPreviewItem,
  onAddItem,
  onOpenManualCreate,
  onRetry,
}) => {
  const ownedWorkIdSet = useMemo(() => new Set(userBooks.map((b) => b.work_id)), [userBooks]);

  // 1) Risultati immediati nella libreria personale (0ms, accent-insensitive)
  const localUserMatches = useMemo(() => {
    const norm = normalizeBookSearchText(query);
    if (!norm) return [];
    return userBooks.filter((b) => {
      const hay = normalizeBookSearchText(`${b.title} ${b.authors.join(' ')}`);
      return hay.includes(norm);
    });
  }, [query, userBooks]);

  // 2) "Già presente in Vita" (non ancora nella libreria personale) e 3) Risultati esterni
  const { inVitaGroups, externalGroups } = useMemo(() => {
    const inVita: BookSearchVisualGroup[] = [];
    const external: BookSearchVisualGroup[] = [];

    for (const grp of searchState.groups) {
      if (grp.existing_vita_work_id != null && ownedWorkIdSet.has(grp.existing_vita_work_id)) {
        // Già mostrato nella sezione 1 "Nella tua libreria"
        continue;
      }
      if (grp.existing_vita_work_id != null) {
        inVita.push(grp);
      } else {
        external.push(grp);
      }
    }
    return { inVitaGroups: inVita, externalGroups: external };
  }, [searchState.groups, ownedWorkIdSet]);

  const isAnyLoading =
    searchState.isLoadingLocal || searchState.isLoadingExternal || searchState.isCompleting;
  const totalVisible = localUserMatches.length + inVitaGroups.length + externalGroups.length;

  return (
    <div className="space-y-5 pb-4">
      {/* Errore ISBN non valido o errore di ricerca */}
      {searchState.error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-3 flex items-center justify-between gap-3 text-sm text-red-700"
        >
          <div className="flex items-center gap-2 min-w-0">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{searchState.error}</span>
          </div>
          {!searchState.isbnInfo.isIsbnLike && (
            <button
              type="button"
              onClick={onRetry}
              className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-red-200 text-xs font-bold text-red-700 hover:bg-red-100 cursor-pointer"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Riprova
            </button>
          )}
        </div>
      )}

      {/* Banner fonti lente / in completamento / non disponibili */}
      {(searchState.isCompleting || searchState.unavailableSources.length > 0 || searchState.notice) && (
        <div className="rounded-xl border border-amber-200 bg-amber-50/80 px-3 py-2 text-xs text-amber-900 space-y-1">
          {searchState.isCompleting && searchState.pendingSources.length > 0 && (
            <div className="flex items-center gap-2 font-medium">
              <Loader2 className="w-3.5 h-3.5 animate-spin text-amber-700" />
              <span>
                Sto completando i risultati da{' '}
                {searchState.pendingSources.map(getBookSourceHumanName).join(', ')}...
              </span>
            </div>
          )}
          {searchState.unavailableSources.length > 0 && (
            <div>
              Alcune fonti non hanno risposto:{' '}
              <strong>{searchState.unavailableSources.map(getBookSourceHumanName).join(', ')}</strong>.
              Mostro i risultati disponibili.
            </div>
          )}
          {searchState.notice && <div>{searchState.notice}</div>}
        </div>
      )}

      {/* SEZIONE 1: NELLA TUA LIBRERIA */}
      {localUserMatches.length > 0 && (
        <section aria-label="Nella tua libreria" className="space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-extrabold uppercase tracking-wider text-emerald-700">
              Nella tua libreria
            </h3>
            <span className="text-xs font-semibold text-emerald-600">{localUserMatches.length}</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {localUserMatches.map((book) => (
              <button
                key={book.work_id}
                type="button"
                onClick={() => onOpenOwnedBook(book.work_id)}
                className="flex items-center gap-3 p-2.5 rounded-xl border border-emerald-200 bg-emerald-50/40 hover:bg-emerald-50 text-left transition-colors cursor-pointer"
              >
                <div className="w-10 h-14 shrink-0 rounded-md overflow-hidden bg-slate-800 flex items-center justify-center text-white text-[9px] font-bold p-1 text-center">
                  {book.cover_url ? (
                    <img src={book.cover_url} alt={book.title} className="w-full h-full object-cover" />
                  ) : (
                    <span className="line-clamp-3">{book.title}</span>
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-bold text-gray-900 truncate">{book.title}</div>
                  {book.authors.length > 0 && (
                    <div className="text-xs text-gray-600 truncate">{book.authors.join(', ')}</div>
                  )}
                  <div className="mt-1 flex items-center gap-2 text-[11px]">
                    <span className="px-1.5 py-0.5 rounded bg-white border border-emerald-200 text-emerald-700 font-semibold">
                      {getMediaStatusLabel(book.status, null, 'books')}
                    </span>
                    {formatBookNativeProgress(book) && (
                      <span className="text-gray-500">{formatBookNativeProgress(book)}</span>
                    )}
                  </div>
                </div>
              </button>
            ))}
          </div>
        </section>
      )}

      {/* SEZIONE 2: GIÀ PRESENTE IN VITA */}
      {inVitaGroups.length > 0 && (
        <section aria-label="Già presente in Vita" className="space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-extrabold uppercase tracking-wider text-indigo-700">
              Già presente in Vita
            </h3>
            <span className="text-xs font-semibold text-indigo-600">{inVitaGroups.length}</span>
          </div>
          <div className="space-y-2.5">
            {inVitaGroups.map((grp) => (
              <BookSearchGroupCard
                key={grp.group_key}
                group={grp}
                isAdding={isAdding}
                onPreview={onPreviewItem}
                onAdd={onAddItem}
              />
            ))}
          </div>
        </section>
      )}

      {/* SEZIONE 3: RISULTATI ESTERNI */}
      {externalGroups.length > 0 && (
        <section aria-label="Risultati esterni" className="space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-extrabold uppercase tracking-wider text-gray-500">
              Risultati esterni
            </h3>
            <span className="text-xs font-semibold text-gray-400">{externalGroups.length}</span>
          </div>
          <div className="space-y-2.5">
            {externalGroups.map((grp) => (
              <BookSearchGroupCard
                key={grp.group_key}
                group={grp}
                isAdding={isAdding}
                onPreview={onPreviewItem}
                onAdd={onAddItem}
              />
            ))}
          </div>
        </section>
      )}

      {/* Indicatore caricamento non invasivo in sovraimpressione/coda */}
      {isAnyLoading && (
        <div className="flex items-center justify-center gap-2 py-3 text-xs font-medium text-blue-600">
          <Loader2 className="w-4 h-4 animate-spin" />
          <span>
            {searchState.isLoadingLocal && totalVisible === 0
              ? 'Ricerca in Vita e nei cataloghi...'
              : 'Caricamento risultati esterni...'}
          </span>
        </div>
      )}

      {/* Nessun risultato / Inserimento manuale */}
      {!isAnyLoading && totalVisible === 0 && !searchState.error && (
        <div className="rounded-xl border border-dashed border-gray-300 bg-gray-50/70 p-6 text-center space-y-3">
          <p className="text-sm font-semibold text-gray-700">
            Nessun libro trovato per “{query}”.
          </p>
          <p className="text-xs text-gray-500">
            Puoi aggiungerlo comunque a mano indicando titolo e autore.
          </p>
          <button
            type="button"
            onClick={onOpenManualCreate}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold shadow-xs cursor-pointer"
          >
            <BookPlus className="w-4 h-4" />
            Inserisci libro manualmente
          </button>
        </div>
      )}

      {/* Footer rapido inserimento manuale quando ci sono già risultati */}
      {totalVisible > 0 && (
        <div className="pt-2 border-t border-gray-100 flex items-center justify-between text-xs text-gray-500">
          <span>Non trovi l’edizione giusta?</span>
          <button
            type="button"
            onClick={onOpenManualCreate}
            className="inline-flex items-center gap-1 font-bold text-blue-600 hover:text-blue-800 cursor-pointer"
          >
            <BookPlus className="w-3.5 h-3.5" />
            Inserisci manualmente
          </button>
        </div>
      )}
    </div>
  );
};

export default BookSearchResultsView;
