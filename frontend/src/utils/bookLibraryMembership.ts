// src/utils/bookLibraryMembership.ts
// Unica fonte di verità (Blocco 7B-3-BIS Punto 1) per sapere se un libro è nella libreria utente
// tra Griglia ricerca, Scheda Libro, Consigliati, Scheda Autore e Saga, anche durante un'aggiunta in corso.
import { useSyncExternalStore } from 'react';
import type {
  BookSearchResult,
  BookSearchVisualGroup,
  BookSummaryItem,
  BookWorkAddRequest,
} from '@/types/books';
import { findMatchingUserBookForGroup } from './bookSearchDisplayUtils';
import { extractBookTitleVariantsClient } from './bookCoverGuard';

function normalizeLookupText(raw: string): string {
  return raw
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}

export interface BookMembershipLookupRef {
  workId?: number | null;
  group?: BookSearchVisualGroup | null;
  item?: Partial<BookSearchResult> | null;
  title?: string | null;
  originalTitle?: string | null;
  authors?: ReadonlyArray<string> | null;
  isbn13?: string | null;
  appleTrackId?: string | null;
  googleBooksId?: string | null;
  openlibraryEditionKey?: string | null;
  openlibraryWorkId?: string | null;
  openLibraryWorkId?: string | null;
}

const tempToRealWorkId = new Map<number, number>();
let registryVersion = 0;
const listeners = new Set<() => void>();

function emitRegistryChange(): void {
  registryVersion += 1;
  listeners.forEach((fn) => fn());
}

function subscribeRegistry(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function getRegistrySnapshot(): number {
  return registryVersion;
}

export function useBookLibraryRegistryVersion(): number {
  return useSyncExternalStore(subscribeRegistry, getRegistrySnapshot, getRegistrySnapshot);
}

export function resolveAliasedBookWorkId(workId: number | null | undefined): number | null {
  if (workId == null || !Number.isFinite(workId) || workId === 0) return null;
  if (workId < 0) {
    return tempToRealWorkId.get(workId) ?? workId;
  }
  return workId;
}

export function recordResolvedBookAdd(tempWorkId: number, realWorkId: number): void {
  if (tempWorkId < 0 && realWorkId > 0) {
    tempToRealWorkId.set(tempWorkId, realWorkId);
    emitRegistryChange();
  }
}

export function clearPendingBookAddAlias(tempWorkId: number): void {
  if (tempToRealWorkId.delete(tempWorkId)) {
    emitRegistryChange();
  }
}

export function clearRemovedBookAliases(workId: number): void {
  let changed = false;
  for (const [tmp, real] of tempToRealWorkId.entries()) {
    if (tmp === workId || real === workId) {
      tempToRealWorkId.delete(tmp);
      changed = true;
    }
  }
  if (changed) emitRegistryChange();
}

export function resetBookLibraryRegistryForTests(): void {
  tempToRealWorkId.clear();
  emitRegistryChange();
}

export function isBookPendingAdd(book: BookSummaryItem | null | undefined): boolean {
  return Boolean(book && book.work_id < 0);
}

function buildTitleAuthorKeys(
  title?: string | null,
  originalTitle?: string | null,
  authors?: ReadonlyArray<string> | null
): string[] {
  const variants = extractBookTitleVariantsClient(title, originalTitle);
  if (variants.length === 0) return [];
  const firstAuthor = authors && authors.length > 0 ? authors[0] : '';
  const normA = normalizeLookupText(firstAuthor)
    .replace(/[^a-z0-9\s]/g, ' ')
    .trim();
  const surname = normA ? normA.split(/\s+/).pop() || '' : '';
  if (!surname) return [];
  return variants.map((v) => `${v}|${surname}`);
}

export function findBookSummaryMatch(
  userBooks: ReadonlyArray<BookSummaryItem>,
  ref: BookMembershipLookupRef
): BookSummaryItem | null {
  if (userBooks.length === 0) return null;

  // 1) Match diretto per work_id (risolvendo eventuali alias tempWorkId -> realWorkId)
  const resolvedId = resolveAliasedBookWorkId(ref.workId);
  if (resolvedId != null) {
    const byId = userBooks.find((b) => b.work_id === resolvedId);
    if (byId) return byId;
  }
  if (ref.workId != null && ref.workId !== resolvedId) {
    const byRaw = userBooks.find((b) => b.work_id === ref.workId);
    if (byRaw) return byRaw;
  }

  // 2) Match per gruppo ricerca (copre tutte le edizioni, ISBN e ID sorgente del gruppo)
  if (ref.group) {
    const byGroup = findMatchingUserBookForGroup(ref.group, userBooks);
    if (byGroup) return byGroup;
  }

  // 3) Match per identificativi forti (ISBN-13, Apple, Google, Open Library)
  const isbn = ref.isbn13 ?? ref.item?.isbn_13 ?? null;
  const apple = ref.appleTrackId ?? ref.item?.apple_track_id ?? null;
  const google = ref.googleBooksId ?? ref.item?.google_books_id ?? null;
  const olEd = ref.openlibraryEditionKey ?? ref.item?.openlibrary_edition_key ?? null;
  const olWork = ref.openlibraryWorkId ?? ref.openLibraryWorkId ?? ref.item?.openlibrary_work_id ?? null;
  const itemWorkId = resolveAliasedBookWorkId(ref.item?.existing_work_id ?? null);

  if (itemWorkId != null) {
    const hit = userBooks.find((b) => b.work_id === itemWorkId);
    if (hit) return hit;
  }

  for (const b of userBooks) {
    if (isbn && b.isbn_13 && b.isbn_13 === isbn) return b;
    if (apple && b.apple_track_id && b.apple_track_id === apple) return b;
    if (google && b.google_books_id && b.google_books_id === google) return b;
    if (olEd && b.openlibrary_edition_key && b.openlibrary_edition_key === olEd) return b;
    if (olWork && b.openlibrary_work_id && b.openlibrary_work_id === olWork) return b;
  }

  // 4) Match per titolo ripulito (inclusi suffissi editoriali, sottotitoli e titolo originale) + cognome autore
  const targetTitle = ref.title ?? ref.item?.title ?? ref.group?.display_title ?? null;
  const targetOrigTitle = ref.originalTitle ?? null;
  const targetAuthors = ref.authors ?? ref.item?.authors ?? ref.group?.display_authors ?? null;
  const targetKeys = new Set(buildTitleAuthorKeys(targetTitle, targetOrigTitle, targetAuthors));
  if (targetKeys.size > 0) {
    for (const b of userBooks) {
      const bKeys = buildTitleAuthorKeys(b.title, null, b.authors);
      if (bKeys.some((k) => targetKeys.has(k))) {
        return b;
      }
    }
  }

  return null;
}

export function buildGroupLookupFromPayload(payload: BookWorkAddRequest): BookMembershipLookupRef {
  return {
    workId: payload.existing_work_id ?? null,
    title: payload.external_data?.title ?? null,
    authors: payload.external_data?.authors ?? null,
    isbn13: payload.external_data?.isbn_13 ?? null,
    appleTrackId: payload.external_data?.apple_track_id ?? null,
    googleBooksId: payload.external_data?.google_books_id ?? null,
    openlibraryEditionKey: payload.external_data?.openlibrary_edition_key ?? null,
    openlibraryWorkId: payload.external_data?.openlibrary_work_id ?? null,
  };
}
