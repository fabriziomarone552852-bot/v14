// src/mobile/components/trackers/books/MobileBookSearchModal.tsx
import React, { useState } from 'react';
import { Plus, Search } from 'lucide-react';
import { BackIcon, BookIcon, LoadingIcon } from '@/components/shared/utils/Icons';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { LoadMoreButton } from '@/components/trackers/shared/LoadMoreButton';
import { useBackHandler } from '@/utils/backButtonManager';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import { useDebounce } from '@/hooks/useDebounce';
import { useInfiniteSearchBooks } from '@/hooks/queries/useBookQueries';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';
import {
  findMatchingTrackedBook,
  type Book,
  type BookDetailTarget,
  type BookSearchResult,
} from '@/types/books';
import { MobileFullscreenModalShell } from '@/mobile/components/common/MobileFullscreenModalShell';

interface MobileBookSearchModalProps {
  isOpen: boolean;
  onClose: () => void;
  books: Book[];
  onOpenBookDetail: (book: BookDetailTarget) => void;
  onAddExternalBook: (result: BookSearchResult, openAfter?: boolean) => Promise<Book | null | undefined>;
  onRemoveBook?: (book: Book) => void;
  onOpenManualCreate: () => void;
}

export const MobileBookSearchModal: React.FC<MobileBookSearchModalProps> = ({
  isOpen,
  onClose,
  books,
  onOpenBookDetail,
  onAddExternalBook,
  onRemoveBook,
  onOpenManualCreate,
}) => {
  const [query, setQuery] = useState('');
  const [mode, setMode] = useState<'online' | 'local'>('online');
  const [addingId, setAddingId] = useState<string | null>(null);
  const debounced = useDebounce(query, 350);
  const { handleScroll, scrollbarClass } = useFadeScrollbar();

  useBackHandler(
    isOpen,
    () => {
      onClose();
      return true;
    },
    20
  );

  const {
    data: pages,
    isLoading,
    hasNextPage,
    isFetchingNextPage,
    fetchNextPage,
  } = useInfiniteSearchBooks(debounced, isOpen && mode === 'online' && debounced.trim().length >= 2);

  const onlineResults = (pages?.pages || []).flatMap((p) => p.results || []);
  const localMatches = books.filter((b) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return [b.title, b.authors_text, b.series_name, b.isbn_13]
      .filter(Boolean)
      .join(' ')
      .toLowerCase()
      .includes(q);
  });

  if (!isOpen) return null;

  const findLocal = (res: BookSearchResult) => findMatchingTrackedBook(books, res);

  const handleToggleAdd = async (res: BookSearchResult) => {
    const existing = findLocal(res);
    if (existing) {
      onRemoveBook?.(existing);
      return;
    }
    setAddingId(res.external_id);
    try {
      await onAddExternalBook(res, false);
    } finally {
      setAddingId(null);
    }
  };

  return (
    <MobileFullscreenModalShell
      zIndexClass="z-[10015]"
      backgroundClassName="bg-gray-50"
      topSafeArea="child"
      bottomSafeArea="shell"
      horizontalSafeArea="child"
    >
      <div className="bg-white border-b border-gray-200 pt-safe-top pl-[calc(var(--vita-safe-left)+12px)] pr-[calc(var(--vita-safe-right)+12px)] pb-3 space-y-2.5 shrink-0">
        <div className="flex items-center gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-xl text-gray-600 hover:bg-gray-100 cursor-pointer shrink-0"
          >
            <BackIcon className="w-5 h-5" />
          </button>
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              autoFocus
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Cerca titolo, autore o ISBN..."
              className="w-full pl-9 pr-3 py-2 rounded-xl border border-gray-300 text-sm bg-gray-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <button
            type="button"
            onClick={() => {
              onClose();
              onOpenManualCreate();
            }}
            className="p-2 rounded-xl bg-blue-50 text-blue-600 font-bold cursor-pointer shrink-0"
            title="Aggiungi manualmente"
          >
            <Plus className="w-5 h-5" />
          </button>
        </div>

        {/* Toggle Online vs Libreria */}
        <div className="grid grid-cols-2 gap-1.5 bg-gray-100 p-1 rounded-xl">
          <button
            type="button"
            onClick={() => setMode('online')}
            className={`py-1.5 rounded-lg text-xs font-bold cursor-pointer transition-colors ${
              mode === 'online' ? 'bg-white text-blue-600 shadow-2xs' : 'text-gray-600'
            }`}
          >
            Cerca Online
          </button>
          <button
            type="button"
            onClick={() => setMode('local')}
            className={`py-1.5 rounded-lg text-xs font-bold cursor-pointer transition-colors ${
              mode === 'local' ? 'bg-white text-blue-600 shadow-2xs' : 'text-gray-600'
            }`}
          >
            Nella mia libreria ({books.length})
          </button>
        </div>
      </div>

      <div
        onScroll={handleScroll}
        className={`flex-1 overflow-y-auto pt-3 pb-10 pl-[calc(var(--vita-safe-left)+12px)] pr-[calc(var(--vita-safe-right)+12px)] space-y-2.5 ${scrollbarClass}`}
      >
        {mode === 'online' ? (
          debounced.trim().length < 2 ? (
            <EmptyState
              icon={<BookIcon className="w-10 h-10 opacity-40" />}
              message="Digita titolo, autore o codice ISBN per cercare online (oppure tocca + per inserirlo a mano)."
            />
          ) : isLoading ? (
            <div className="py-12 flex flex-col items-center gap-2 text-blue-600">
              <LoadingIcon className="w-8 h-8 animate-spin" />
              <span className="text-xs font-bold">Ricerca in corso...</span>
            </div>
          ) : onlineResults.length === 0 ? (
            <EmptyState
              icon={<BookIcon className="w-10 h-10 opacity-40" />}
              message="Nessun libro trovato. Prova un altro titolo/ISBN oppure usa + per crearlo manualmente."
            />
          ) : (
            <>
              {onlineResults.map((res) => {
                const existing = findLocal(res);
                const isBusy = addingId === res.external_id;
                return (
                  <div
                    key={`${res.source}-${res.external_id}`}
                    onClick={() => {
                      onClose();
                      onOpenBookDetail(existing || res);
                    }}
                    className="flex items-center gap-3 p-2.5 rounded-2xl bg-white border border-gray-200 shadow-2xs active:scale-[0.99] transition-transform cursor-pointer"
                  >
                    <div className="w-12 h-18 rounded-xl overflow-hidden bg-gray-100 shrink-0">
                      {res.cover_url ? (
                        <img src={res.cover_url} alt={res.title} className="w-full h-full object-cover" loading="lazy" />
                      ) : (
                        <div className="w-full h-full flex items-center justify-center text-gray-400">
                          <BookIcon className="w-5 h-5 opacity-40" />
                        </div>
                      )}
                    </div>
                    <div className="flex-1 min-w-0">
                      <h4 className="text-sm font-bold text-gray-900 line-clamp-2 leading-tight">
                        {res.title}
                      </h4>
                      {res.authors.length > 0 && (
                        <p className="text-xs text-gray-500 truncate mt-0.5">{res.authors.join(', ')}</p>
                      )}
                      <p className="text-[11px] text-gray-400 mt-0.5">
                        {[res.published_year, res.page_count ? `${res.page_count} pag.` : null]
                          .filter(Boolean)
                          .join(' • ')}
                      </p>
                    </div>
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={(e) => {
                        e.stopPropagation();
                        void handleToggleAdd(res);
                      }}
                      className={`w-9 h-9 rounded-xl flex items-center justify-center transition-all active:scale-95 shrink-0 cursor-pointer ${
                        existing
                          ? 'bg-blue-600 border-2 border-solid border-blue-600 text-white shadow-sm'
                          : 'bg-white border-2 border-dashed border-gray-300 text-gray-500 hover:border-blue-500 hover:text-blue-600'
                      }`}
                      title={existing ? 'Nella libreria (tocca per rimuovere)' : 'Aggiungi alla libreria'}
                    >
                      {isBusy ? (
                        <LoadingIcon className="w-4 h-4 animate-spin" />
                      ) : existing ? (
                        <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
                        </svg>
                      ) : (
                        <Plus className="w-5 h-5" />
                      )}
                    </button>
                  </div>
                );
              })}

              {hasNextPage && (
                <LoadMoreButton
                  hasMore={Boolean(hasNextPage)}
                  isLoading={isFetchingNextPage}
                  onLoadMore={() => void fetchNextPage()}
                />
              )}
            </>
          )
        ) : localMatches.length === 0 ? (
          <EmptyState
            icon={<BookIcon className="w-10 h-10 opacity-40" />}
            message="Nessun libro nella libreria. Passa a Cerca Online per aggiungere nuovi libri."
          />
        ) : (
          localMatches.map((b) => {
            const cover = resolveTrackerImageUrl(b.custom_poster_path || b.cover_url, 'w200');
            return (
              <div
                key={b.book_id}
                onClick={() => {
                  onClose();
                  onOpenBookDetail(b);
                }}
                className="flex items-center gap-3 p-2.5 rounded-2xl bg-white border border-gray-200 cursor-pointer"
              >
                <div className="w-11 h-16 rounded-lg overflow-hidden bg-gray-100 shrink-0">
                  {cover && <img src={cover} alt={b.title} className="w-full h-full object-cover" />}
                </div>
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-bold text-gray-900 truncate">{b.title}</p>
                  {b.authors_text && <p className="text-xs text-gray-500 truncate">{b.authors_text}</p>}
                </div>
              </div>
            );
          })
        )}
      </div>
    </MobileFullscreenModalShell>
  );
};
