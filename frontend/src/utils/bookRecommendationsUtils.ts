// src/utils/bookRecommendationsUtils.ts
import type { Book, BookRecommendationItem } from '@/types/books';

const normalizeTitle = (value?: string | null): string =>
  (value || '')
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]/g, '');

/**
 * Cerca in RAM se un libro consigliato è già presente nella libreria dell'utente.
 */
export function findTrackedBookForRecommendation(
  rec: BookRecommendationItem,
  allBooks: Book[]
): Book | undefined {
  if (rec.existing_book_id) {
    const byId = allBooks.find((b) => b.book_id === rec.existing_book_id);
    if (byId) return byId;
  }
  if (rec.google_books_id) {
    const byGb = allBooks.find((b) => b.google_books_id === rec.google_books_id);
    if (byGb) return byGb;
  }
  if (rec.isbn_13) {
    const byIsbn = allBooks.find((b) => b.isbn_13 === rec.isbn_13);
    if (byIsbn) return byIsbn;
  }
  const normRec = normalizeTitle(rec.title);
  if (normRec) {
    return allBooks.find(
      (b) => normalizeTitle(b.title) === normRec || normalizeTitle(b.original_title) === normRec
    );
  }
  return undefined;
}
