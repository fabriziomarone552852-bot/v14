// src/utils/bookEditionLabelUtils.ts
// Formattazione breve e ordinamento coerente delle edizioni per "Le mie edizioni" e "Nuova recensione".
import {
  getBookFormatLabel,
  type BookEditionDetailItem,
  type BookOwnershipItem,
} from '@/types/books';

export function formatBookEditionShortLabel(
  ed: Pick<BookEditionDetailItem, 'format' | 'publisher' | 'published_year'> | null | undefined,
  fallbackFormat?: string | null
): string {
  const fmt = getBookFormatLabel(ed?.format || fallbackFormat || 'paper');
  const parts: string[] = [fmt];
  const pub = ed?.publisher?.trim();
  if (pub) {
    parts.push(pub.length > 22 ? `${pub.slice(0, 21)}…` : pub);
  }
  if (ed?.published_year) {
    parts.push(String(ed.published_year));
  }
  return parts.join(' · ');
}

export interface BookReviewEditionOption {
  edition: BookEditionDetailItem;
  label: string;
  isOwned: boolean;
  isReading: boolean;
}

/**
 * Ordina le edizioni per il selettore di "Nuova Recensione":
 * 1) Edizioni possedute (con quella in lettura per prima se posseduta)
 * 2) Edizione attualmente in lettura (se non posseduta)
 * 3) Altre edizioni conosciute dell'Opera.
 */
export function buildBookReviewEditionOptions(
  editions: ReadonlyArray<BookEditionDetailItem>,
  ownerships: ReadonlyArray<BookOwnershipItem>,
  activeReadingEditionId: number | null | undefined
): BookReviewEditionOption[] {
  const ownedEditionIds = new Set<number>();
  for (const own of ownerships) {
    if (own.book_edition_id != null) ownedEditionIds.add(own.book_edition_id);
  }

  const mapped: BookReviewEditionOption[] = editions.map((edition) => ({
    edition,
    label: formatBookEditionShortLabel(edition),
    isOwned: ownedEditionIds.has(edition.id),
    isReading: activeReadingEditionId != null && edition.id === activeReadingEditionId,
  }));

  mapped.sort((a, b) => {
    const rank = (x: BookReviewEditionOption) => {
      if (x.isOwned && x.isReading) return 0;
      if (x.isOwned) return 1;
      if (x.isReading) return 2;
      return 3;
    };
    const diff = rank(a) - rank(b);
    if (diff !== 0) return diff;
    return a.edition.id - b.edition.id;
  });
  return mapped;
}

/**
 * Edizione preselezionata in "Nuova Recensione":
 * 1) L'edizione in lettura (se presente)
 * 2) Altrimenti l'unica edizione posseduta (se ce n'è esattamente 1 con `book_edition_id`)
 * 3) Altrimenti `null`.
 */
export function resolveDefaultReviewEditionId(
  editions: ReadonlyArray<BookEditionDetailItem>,
  ownerships: ReadonlyArray<BookOwnershipItem>,
  activeReadingEditionId: number | null | undefined
): number | null {
  if (activeReadingEditionId != null && editions.some((e) => e.id === activeReadingEditionId)) {
    return activeReadingEditionId;
  }
  const ownedEdIds = Array.from(
    new Set(ownerships.map((o) => o.book_edition_id).filter((id): id is number => id != null))
  );
  if (ownedEdIds.length === 1 && editions.some((e) => e.id === ownedEdIds[0])) {
    return ownedEdIds[0];
  }
  return null;
}
