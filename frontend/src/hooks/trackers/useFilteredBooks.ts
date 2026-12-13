// src/hooks/trackers/useFilteredBooks.ts
import { useMemo } from 'react';
import type { Book, BookFilters } from '@/types/books';
import type { MediaList } from '@/types/trackers';
import { matchesGenreFilterRule } from '@/utils/trackerFilterUtils';

function getLatestBookReviewTimestamp(book: Book): number {
  let latest = 0;
  for (const log of book.logs || []) {
    const raw = log.finished_at || log.updated_at || log.created_at;
    if (!raw) continue;
    const ts = new Date(raw).getTime();
    if (!Number.isNaN(ts) && ts > latest) latest = ts;
  }
  if (latest > 0) return latest;
  const fallback = book.added_at || book.updated_at;
  return fallback ? new Date(fallback).getTime() || 0 : 0;
}

export function useFilteredBooks(
  books: Book[] | undefined,
  filters: BookFilters,
  activeTab: 'all' | 'reading' | 'to_read' | 'read' | 'paused_dropped',
  mediaLists: MediaList[] | undefined
): Book[] {
  return useMemo(() => {
    if (!books || books.length === 0) return [];

    let listBookIds: Set<number> | null = null;
    if (filters.listId !== null && mediaLists) {
      const targetList = mediaLists.find((l) => l.id === filters.listId);
      listBookIds = new Set(
        (targetList?.items || [])
          .filter((it) => it.media_type === 'book' || Boolean(it.book_id))
          .map((it) => it.book_id ?? it.book?.id ?? 0)
          .filter((id) => id > 0)
      );
    }

    const q = filters.keyword.trim().toLowerCase();

    const filtered = books.filter((book) => {
      // Tab stato rapido
      if (activeTab === 'reading' && book.status !== 'reading') return false;
      if (activeTab === 'to_read' && book.status !== 'to_read') return false;
      if (activeTab === 'read' && book.status !== 'read') return false;
      if (activeTab === 'paused_dropped' && book.status !== 'on_hold' && book.status !== 'dropped') {
        return false;
      }

      // Filtro stato nel modale
      if (filters.status !== 'all' && book.status !== filters.status) return false;

      // Filtro lista personale
      if (listBookIds && !listBookIds.has(book.book_id)) return false;

      // Ricerca testuale locale
      if (q && !filters.globalSearch) {
        const hay = [
          book.title,
          book.subtitle,
          book.authors_text,
          ...(book.authors || []),
          book.series_name,
          book.publisher,
          book.isbn_13,
          book.isbn_10,
          book.genres,
        ]
          .filter(Boolean)
          .join(' ')
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }

      // Generi (3 stati include/exclude)
      if (!matchesGenreFilterRule(book.genres || '', filters.genres)) return false;

      // Autori
      if (filters.authors.length > 0) {
        const lowerAuthors = (book.authors || []).map((a) => a.toLowerCase());
        const matchAuthor = filters.authors.some((fa) => lowerAuthors.includes(fa.toLowerCase()));
        if (!matchAuthor) return false;
      }

      // Formati di lettura
      if (filters.formats.length > 0) {
        const hasFormat =
          (book.preferred_format && filters.formats.includes(book.preferred_format as BookFilters['formats'][number])) ||
          (book.logs || []).some(
            (l) => l.reading_format && filters.formats.includes(l.reading_format as BookFilters['formats'][number])
          );
        if (!hasFormat) return false;
      }

      // Anni pubblicazione
      if (filters.years.length > 0) {
        if (!book.published_year || !filters.years.includes(String(book.published_year))) return false;
      }

      return true;
    });

    return [...filtered].sort((a, b) => {
      switch (filters.sortBy) {
        case 'title_asc':
          return a.title.localeCompare(b.title, 'it');
        case 'rating_desc':
          return (b.my_rating ?? 0) - (a.my_rating ?? 0) || a.title.localeCompare(b.title, 'it');
        case 'year_desc':
          return (b.published_year ?? 0) - (a.published_year ?? 0);
        case 'pages_desc':
          return (b.effective_page_count ?? b.page_count ?? 0) - (a.effective_page_count ?? a.page_count ?? 0);
        case 'progress_desc':
          return (b.progress_percent ?? 0) - (a.progress_percent ?? 0);
        case 'added_desc':
          return (
            new Date(b.added_at || 0).getTime() - new Date(a.added_at || 0).getTime()
          );
        case 'last_review_date':
        default:
          return getLatestBookReviewTimestamp(b) - getLatestBookReviewTimestamp(a);
      }
    });
  }, [books, filters, activeTab, mediaLists]);
}
