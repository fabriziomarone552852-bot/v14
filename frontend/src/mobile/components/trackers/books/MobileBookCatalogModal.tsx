// src/mobile/components/trackers/books/MobileBookCatalogModal.tsx
import React, { useMemo, useState } from 'react';
import { ArrowUpDown, Filter } from 'lucide-react';
import { BackIcon, CheckCircleIcon, BookIcon } from '@/components/shared/utils/Icons';
import { SelectModalDialog } from '@/components/shared/form/SelectModalDialog';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { TrackerCard } from '@/components/trackers/shared/TrackerCard';
import { useBackHandler } from '@/utils/backButtonManager';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import type { Book, BookFilters, BookStatus } from '@/types/books';
import { MobileFullscreenModalShell } from '@/mobile/components/common/MobileFullscreenModalShell';

interface MobileBookCatalogModalProps {
  isOpen: boolean;
  onClose: () => void;
  books: Book[];
  onOpenBookDetail: (book: Book) => void;
}

const STATUS_FILTERS: { value: 'all' | BookStatus; label: string }[] = [
  { value: 'all', label: 'Tutti' },
  { value: 'reading', label: 'In lettura' },
  { value: 'to_read', label: 'Da leggere' },
  { value: 'read', label: 'Letti' },
  { value: 'on_hold', label: 'In pausa' },
  { value: 'dropped', label: 'Abbandonati' },
];

const SORT_OPTIONS: { value: BookFilters['sortBy']; label: string }[] = [
  { value: 'last_review_date', label: 'Data ultima recensione' },
  { value: 'added_desc', label: 'Ultimi aggiunti' },
  { value: 'title_asc', label: 'Titolo (A-Z)' },
  { value: 'rating_desc', label: 'Voto più alto' },
  { value: 'progress_desc', label: 'Avanzamento lettura' },
  { value: 'year_desc', label: 'Anno pubblicazione' },
];

export const MobileBookCatalogModal: React.FC<MobileBookCatalogModalProps> = ({
  isOpen,
  onClose,
  books,
  onOpenBookDetail,
}) => {
  const [statusFilter, setStatusFilter] = useState<'all' | BookStatus>('all');
  const [sortBy, setSortBy] = useState<BookFilters['sortBy']>('last_review_date');
  const [search, setSearch] = useState('');
  const { handleScroll, scrollbarClass } = useFadeScrollbar();
  const [isStatusModalOpen, setIsStatusModalOpen] = useState(false);
  const [isSortModalOpen, setIsSortModalOpen] = useState(false);

  useBackHandler(
    isOpen && !isStatusModalOpen && !isSortModalOpen,
    () => {
      onClose();
      return true;
    },
    15
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return [...books]
      .filter((b) => {
        if (statusFilter !== 'all' && b.status !== statusFilter) return false;
        if (q) {
          const hay = [b.title, b.authors_text, b.series_name, b.genres].filter(Boolean).join(' ').toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      })
      .sort((a, b) => {
        if (sortBy === 'title_asc') return a.title.localeCompare(b.title, 'it');
        if (sortBy === 'rating_desc') return (b.my_rating ?? 0) - (a.my_rating ?? 0);
        if (sortBy === 'progress_desc') return (b.progress_percent ?? 0) - (a.progress_percent ?? 0);
        if (sortBy === 'year_desc') return (b.published_year ?? 0) - (a.published_year ?? 0);
        if (sortBy === 'added_desc') {
          return new Date(b.added_at || 0).getTime() - new Date(a.added_at || 0).getTime();
        }
        const getReviewTs = (book: Book) => {
          const latest = (book.logs || []).reduce((max, l) => {
            const raw = l.finished_at || l.updated_at || l.created_at;
            const t = raw ? new Date(raw).getTime() : 0;
            return t > max ? t : max;
          }, 0);
          return latest || new Date(book.added_at || 0).getTime();
        };
        return getReviewTs(b) - getReviewTs(a);
      });
  }, [books, statusFilter, sortBy, search]);

  if (!isOpen) return null;

  const activeStatusLabel = STATUS_FILTERS.find((s) => s.value === statusFilter)?.label || 'Tutti';

  return (
    <MobileFullscreenModalShell
      zIndexClass="z-[10010]"
      backgroundClassName="bg-gray-50"
      topSafeArea="child"
      bottomSafeArea="shell"
      horizontalSafeArea="child"
    >
      {/* Header */}
      <div className="bg-white border-b border-gray-200 pt-safe-top pl-[calc(var(--vita-safe-left)+12px)] pr-[calc(var(--vita-safe-right)+12px)] pb-2.5 space-y-2 shrink-0">
        <div className="flex items-center justify-between gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-xl text-gray-600 hover:bg-gray-100 cursor-pointer"
          >
            <BackIcon className="w-5 h-5" />
          </button>
          <h2 className="text-base font-black text-gray-900">
            Catalogo Libri ({filtered.length})
          </h2>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setIsStatusModalOpen(true)}
              className={`px-2.5 py-1.5 rounded-xl text-xs font-bold flex items-center gap-1 border cursor-pointer ${
                statusFilter !== 'all'
                  ? 'bg-blue-600 text-white border-blue-600'
                  : 'bg-gray-50 text-gray-700 border-gray-200'
              }`}
            >
              <Filter className="w-3.5 h-3.5" />
              <span>{activeStatusLabel}</span>
            </button>
            <button
              type="button"
              onClick={() => setIsSortModalOpen(true)}
              className="p-2 rounded-xl bg-gray-50 border border-gray-200 text-gray-700 cursor-pointer"
              title="Ordina"
            >
              <ArrowUpDown className="w-4 h-4" />
            </button>
          </div>
        </div>

        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Filtra per titolo, autore o saga..."
          className="w-full px-3.5 py-2 rounded-xl border border-gray-200 bg-gray-50 text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
      </div>

      {/* Griglia */}
      <div
        onScroll={handleScroll}
        className={`flex-1 overflow-y-auto pt-3 pb-10 pl-[calc(var(--vita-safe-left)+12px)] pr-[calc(var(--vita-safe-right)+12px)] ${scrollbarClass}`}
      >
        {filtered.length === 0 ? (
          <EmptyState
            icon={<BookIcon className="w-10 h-10 opacity-40" />}
            message="Nessun libro trovato. Prova a cambiare stato o ricerca."
          />
        ) : (
          <div className="grid grid-cols-3 gap-2.5">
            {filtered.map((book) => (
              <TrackerCard
                key={book.book_id}
                id={book.book_id}
                title={book.title}
                subtitle={book.authors_text || undefined}
                posterPath={book.cover_url}
                customPosterPath={book.custom_poster_path}
                status={book.status}
                progressPercent={book.status === 'reading' ? book.progress_percent : null}
                onClick={() => onOpenBookDetail(book)}
              />
            ))}
          </div>
        )}
      </div>

      {/* Modali Centrali Selettori (Regola d'Oro Mobile UI) */}
      <SelectModalDialog
        isOpen={isStatusModalOpen}
        onClose={() => setIsStatusModalOpen(false)}
        title="Filtra per stato"
        zIndex={10040}
      >
        <div className="divide-y divide-gray-100">
          {STATUS_FILTERS.map((opt) => {
            const active = statusFilter === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => {
                  setStatusFilter(opt.value);
                  setIsStatusModalOpen(false);
                }}
                className={`w-full flex items-center justify-between px-4 py-3 text-sm font-bold cursor-pointer ${
                  active ? 'text-blue-600 bg-blue-50/60' : 'text-gray-700'
                }`}
              >
                <span>{opt.label}</span>
                {active && <CheckCircleIcon className="w-5 h-5 text-blue-600" />}
              </button>
            );
          })}
        </div>
      </SelectModalDialog>

      <SelectModalDialog
        isOpen={isSortModalOpen}
        onClose={() => setIsSortModalOpen(false)}
        title="Ordina libri per"
        zIndex={10040}
      >
        <div className="divide-y divide-gray-100">
          {SORT_OPTIONS.map((opt) => {
            const active = sortBy === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => {
                  setSortBy(opt.value);
                  setIsSortModalOpen(false);
                }}
                className={`w-full flex items-center justify-between px-4 py-3 text-sm font-bold cursor-pointer ${
                  active ? 'text-blue-600 bg-blue-50/60' : 'text-gray-700'
                }`}
              >
                <span>{opt.label}</span>
                {active && <CheckCircleIcon className="w-5 h-5 text-blue-600" />}
              </button>
            );
          })}
        </div>
      </SelectModalDialog>
    </MobileFullscreenModalShell>
  );
};
