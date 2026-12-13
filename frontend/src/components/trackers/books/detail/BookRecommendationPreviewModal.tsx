// src/components/trackers/books/detail/BookRecommendationPreviewModal.tsx
import React, { useMemo, useState } from 'react';
import { BookOpen, Check, Loader2, Plus, Sparkles } from 'lucide-react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { useResolveBookPreview } from '@/hooks/queries/useBookQueries';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';
import type {
  Book,
  BookRecommendationItem,
  BookSearchResult,
  BookStatus,
} from '@/types/books';

interface BookRecommendationPreviewModalProps {
  isOpen: boolean;
  onClose: () => void;
  recommendation: BookRecommendationItem | null;
  onAddBook: (result: BookSearchResult, status: BookStatus) => Promise<Book | null | undefined>;
  onOpenAddedBook: (book: Book) => void;
  zIndexClass?: string;
}

const QUICK_STATUS_OPTIONS: { value: BookStatus; label: string }[] = [
  { value: 'to_read', label: 'Da leggere' },
  { value: 'reading', label: 'In lettura' },
  { value: 'read', label: 'Letto' },
];

export const BookRecommendationPreviewModal: React.FC<BookRecommendationPreviewModalProps> = ({
  isOpen,
  onClose,
  recommendation,
  onAddBook,
  onOpenAddedBook,
  zIndexClass = 'z-[10060]',
}) => {
  const [selectedStatus, setSelectedStatus] = useState<BookStatus>('to_read');
  const [isAdding, setIsAdding] = useState(false);
  const [addedBook, setAddedBook] = useState<Book | null>(null);

  const { data: resolved, isLoading: isResolving } = useResolveBookPreview(
    recommendation,
    isOpen && Boolean(recommendation)
  );

  // Merge hydrated Google Books metadata with the recommendation fallback fields
  const merged = useMemo<BookSearchResult | null>(() => {
    if (!recommendation) return null;
    if (resolved) {
      return {
        ...resolved,
        cover_url: resolved.cover_url || recommendation.cover_url || null,
        subtitle: resolved.subtitle || recommendation.subtitle || null,
      };
    }
    return {
      external_id: recommendation.google_books_id || recommendation.id,
      google_books_id: recommendation.google_books_id || null,
      open_library_key: recommendation.open_library_key || null,
      isbn_10: recommendation.isbn_10 || null,
      isbn_13: recommendation.isbn_13 || null,
      source: recommendation.source === 'big_book_api' ? 'google_books' : recommendation.source,
      title: recommendation.title,
      subtitle: recommendation.subtitle || null,
      authors: recommendation.authors || [],
      overview: recommendation.overview || null,
      publisher: recommendation.publisher || null,
      published_date: recommendation.published_date || null,
      published_year: recommendation.published_year || null,
      page_count: recommendation.page_count || null,
      language: recommendation.language || null,
      genres: recommendation.genres || null,
      cover_url: recommendation.cover_url || null,
      average_rating: recommendation.average_rating || null,
      existing_book_id: recommendation.existing_book_id || null,
    };
  }, [recommendation, resolved]);

  if (!isOpen || !merged) return null;

  const coverUrl = resolveTrackerImageUrl(merged.cover_url, 'w500');
  const genresList = (merged.genres || '')
    .split(',')
    .map((g) => g.trim())
    .filter(Boolean)
    .slice(0, 4);

  const handleAdd = async () => {
    if (isAdding) return;
    setIsAdding(true);
    try {
      const created = await onAddBook(merged, selectedStatus);
      if (created) {
        setAddedBook(created);
      }
    } finally {
      setIsAdding(false);
    }
  };

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={() => {
        setAddedBook(null);
        onClose();
      }}
      title="Anteprima Libro Consigliato"
      maxWidthClass="max-w-xl"
      zIndexClass={zIndexClass}
    >
      <div className="flex flex-col gap-4">
        {/* Intestazione: Copertina + Titolo + Metadati */}
        <div className="flex gap-4 items-start">
          <div className="w-24 sm:w-28 aspect-[2/3] rounded-xl overflow-hidden bg-gray-100 border border-gray-200 shadow-sm shrink-0">
            {coverUrl ? (
              <img src={coverUrl} alt={merged.title} className="w-full h-full object-cover" />
            ) : (
              <div className="w-full h-full flex items-center justify-center text-gray-400">
                <BookOpen className="w-7 h-7" />
              </div>
            )}
          </div>

          <div className="flex-1 min-w-0 flex flex-col gap-1.5">
            <span className="inline-flex items-center gap-1 text-[10px] font-extrabold uppercase tracking-wider text-blue-600">
              <Sparkles className="w-3 h-3" />
              <span>Consigliato</span>
            </span>

            <h3 className="text-lg font-extrabold text-gray-900 leading-tight">{merged.title}</h3>
            {merged.subtitle && (
              <p className="text-xs italic text-gray-500 leading-snug">{merged.subtitle}</p>
            )}

            {merged.authors.length > 0 && (
              <p className="text-xs font-semibold text-gray-700">
                {merged.authors.join(', ')}
              </p>
            )}

            <div className="flex items-center gap-2 flex-wrap text-[11px] font-medium text-gray-500 mt-0.5">
              {merged.published_year && <span>{merged.published_year}</span>}
              {merged.page_count ? (
                <span>
                  {merged.published_year ? '• ' : ''}
                  {merged.page_count} pag.
                </span>
              ) : null}
              {merged.publisher && (
                <span className="truncate max-w-[180px]">
                  {(merged.published_year || merged.page_count) ? '• ' : ''}
                  {merged.publisher}
                </span>
              )}
            </div>

            {genresList.length > 0 && (
              <div className="flex flex-wrap gap-1 mt-1">
                {genresList.map((g) => (
                  <span
                    key={g}
                    className="px-2 py-0.5 rounded-full bg-gray-100 border border-gray-200/80 text-[10px] font-bold text-gray-600"
                  >
                    {g}
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Trama */}
        <div className="max-h-48 overflow-y-auto modal-scrollbar rounded-xl bg-gray-50 border border-gray-200/70 p-3.5 text-sm text-gray-700 leading-relaxed">
          {isResolving && !merged.overview ? (
            <div className="space-y-2 animate-pulse">
              <div className="h-3.5 bg-gray-200 rounded w-full" />
              <div className="h-3.5 bg-gray-200 rounded w-11/12" />
              <div className="h-3.5 bg-gray-200 rounded w-4/5" />
            </div>
          ) : merged.overview ? (
            <p className="whitespace-pre-line">{merged.overview}</p>
          ) : (
            <p className="italic text-xs text-gray-400">
              Nessuna trama disponibile per questo libro.
            </p>
          )}
        </div>

        {/* Azioni: Aggiungi alla libreria o Apri scheda */}
        {addedBook ? (
          <div className="flex items-center justify-between gap-3 pt-1">
            <span className="inline-flex items-center gap-1.5 text-xs font-bold text-emerald-700">
              <Check className="w-4 h-4" />
              Aggiunto alla tua libreria!
            </span>
            <button
              type="button"
              onClick={() => {
                const target = addedBook;
                setAddedBook(null);
                onClose();
                onOpenAddedBook(target);
              }}
              className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold shadow-xs cursor-pointer transition-colors"
            >
              Apri scheda libro
            </button>
          </div>
        ) : (
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-1">
            <div className="flex items-center gap-1.5 flex-wrap">
              {QUICK_STATUS_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setSelectedStatus(opt.value)}
                  className={`px-2.5 py-1.5 rounded-full text-[11px] font-bold border transition-all cursor-pointer ${
                    selectedStatus === opt.value
                      ? 'bg-blue-600 text-white border-blue-600 shadow-2xs'
                      : 'bg-white text-gray-600 border-gray-200 hover:border-blue-300'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <button
              type="button"
              disabled={isAdding || isResolving}
              onClick={handleAdd}
              className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-xs font-bold shadow-xs cursor-pointer transition-colors shrink-0"
            >
              {isAdding ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  <span>Aggiunta...</span>
                </>
              ) : (
                <>
                  <Plus className="w-3.5 h-3.5" />
                  <span>Aggiungi alla libreria</span>
                </>
              )}
            </button>
          </div>
        )}
      </div>
    </BaseModal>
  );
};
