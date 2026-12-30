// src/utils/bookDisplayUtils.ts
// Funzioni pure di formattazione, normalizzazione, ordinamento ricerca e filtri locali per i Libri (Blocco 7A-BIS).
import type {
  BookFormat,
  BookSearchResult,
  BookSearchVisualGroup,
  BookStatus,
  BookSummaryItem,
} from '@/types/books';
import type { BookYearlyGoalResponse } from '@/types/bookStats';
import type { GenreFilterRule } from '@/utils/trackerFilterUtils';
import { EMPTY_GENRE_FILTER, isGenreFilterActive, matchesGenreFilterRule } from '@/utils/trackerFilterUtils';

export type BookLibraryTabId = 'all' | 'reading' | 'to_read' | 'read';
export type BookSortBy =
  | 'last_review_desc'
  | 'added_desc'
  | 'title_asc'
  | 'rating_desc'
  | 'progress_desc'
  | 'pages_desc';

export interface BookLibraryFilters {
  keyword: string;
  globalSearch: boolean;
  statuses: BookStatus[];
  formats: BookFormat[];
  obtainedFilter: 'all' | 'obtained' | 'not_obtained';
  genres: GenreFilterRule;
  languages: string[];
  sagas: string[];
  listIds: number[];
  sortBy: BookSortBy;
}

export const DEFAULT_BOOK_LIBRARY_FILTERS: BookLibraryFilters = {
  keyword: '',
  globalSearch: false,
  statuses: [],
  formats: [],
  obtainedFilter: 'all',
  genres: EMPTY_GENRE_FILTER,
  languages: [],
  sagas: [],
  listIds: [],
  sortBy: 'last_review_desc',
};

const LANGUAGE_LABELS: Record<string, string> = {
  it: 'Italiano',
  en: 'Inglese',
  fr: 'Francese',
  es: 'Spagnolo',
  de: 'Tedesco',
  pt: 'Portoghese',
  ja: 'Giapponese',
  la: 'Latino',
};

const SOURCE_LABELS: Record<string, string> = {
  apple_books: 'Apple Books',
  google_books: 'Google Books',
  open_library: 'Open Library',
  local: 'Catalogo Vita',
  vita_local: 'Catalogo Vita',
  manual: 'Inserimento manuale',
};

const STUDY_GUIDE_TITLE_PATTERNS: ReadonlyArray<RegExp> = [
  /\banalisi\s+del\s+libro\b/i,
  /\briassunto\b/i,
  /\briassunto\s+e\s+analisi\b/i,
  /\bguida\s+alla\s+lettura\b/i,
  /\bguida\s+allo\s+studio\b/i,
  /\bguida\s+(?:al|alla|allo|ai|alle|a)\b/i,
  /\bguida\s+critica\b/i,
  /\bscheda\s+di\s+lettura\b/i,
  /\bcommento\s+e\s+analisi\b/i,
  /\bsintesi\s+e\s+analisi\b/i,
  /\bappunti\s+su\b/i,
  /\bstudy\s+guide\b/i,
  /\breading\s+guide\b/i,
  /\bbook\s+summary\b/i,
  /\bsummary\s*(?:&|and)\s*analysis\b/i,
  /\bchapter\s+summary\b/i,
  /\bkey\s+takeaways\b/i,
  /\bquick\s+read\b/i,
  /\(\s*(?:analisi|riassunto|guida|summary|study\s+guide)[^)]*\)/i,
];

/** Normalizza un testo per la ricerca istantanea ignorando accenti e maiuscole. */
export function normalizeBookSearchText(value: string): string {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();
}

/**
 * Riconosce riassunti, guide alla lettura e "Analisi del libro" usando regole semplici e verificabili
 * SOLO su titolo e sottotitolo (mai sull'autore).
 */
export function isBookStudyGuideOrSummary(
  title: string,
  subtitle?: string | null
): boolean {
  const combined = normalizeBookSearchText(`${title} ${subtitle || ''}`);
  if (!combined) return false;
  return STUDY_GUIDE_TITLE_PATTERNS.some((rx) => rx.test(combined));
}

export function pickPreferredEdition(items: ReadonlyArray<BookSearchResult>): BookSearchResult {
  const italian = items.find((it) => (it.language || '').toLowerCase().startsWith('it'));
  if (italian) return italian;
  return items[0];
}

export function pickGroupCoverUrl(group: BookSearchVisualGroup): string | null {
  const preferred = pickPreferredEdition(group.items);
  if (preferred?.cover_url || preferred?.runtime_cover_url) {
    return preferred.cover_url || preferred.runtime_cover_url;
  }
  const withCover = group.items.find((it) => Boolean(it.cover_url || it.runtime_cover_url));
  return withCover?.cover_url || withCover?.runtime_cover_url || null;
}

export function formatAudioMinutes(minutes: number | null | undefined): string {
  if (typeof minutes !== 'number' || !Number.isFinite(minutes) || minutes <= 0) {
    return '0m';
  }
  const rounded = Math.round(minutes);
  const hours = Math.floor(rounded / 60);
  const rem = rounded % 60;
  if (hours > 0 && rem > 0) return `${hours}h ${rem}m`;
  if (hours > 0) return `${hours}h`;
  return `${rem}m`;
}

export function getBookEffectiveFormat(book: BookSummaryItem): BookFormat {
  const raw = book.preferred_format || book.edition_format || 'paper';
  if (raw === 'ebook' || raw === 'audiobook' || raw === 'paper') return raw;
  return 'paper';
}

export function formatBookNativeProgress(book: BookSummaryItem): string | null {
  const fmt = getBookEffectiveFormat(book);
  const pct = Number.isFinite(book.progress_percent) ? Math.round(book.progress_percent) : 0;

  if (book.status === 'to_read') {
    if (fmt === 'audiobook' && book.effective_total_minutes) {
      return formatAudioMinutes(book.effective_total_minutes);
    }
    if (book.effective_total_pages) {
      return `${book.effective_total_pages} pag.`;
    }
    return null;
  }

  if (fmt === 'audiobook' || book.progress_unit === 'minutes') {
    const cur = formatAudioMinutes(book.current_minutes);
    if (book.effective_total_minutes && book.effective_total_minutes > 0) {
      return `${pct}% · ${cur} / ${formatAudioMinutes(book.effective_total_minutes)}`;
    }
    return book.current_minutes > 0 ? `${pct}% · ${cur}` : `${pct}%`;
  }

  if (book.progress_unit === 'percent' && !book.effective_total_pages) {
    return `${pct}%`;
  }

  if (book.effective_total_pages && book.effective_total_pages > 0) {
    return `${pct}% · ${book.current_page}/${book.effective_total_pages} pag.`;
  }

  if (book.current_page > 0) {
    return `${book.current_page} pag.`;
  }

  return pct > 0 ? `${pct}%` : null;
}

/** Converte il voto backend (1..10) in stelle su base 5 formattate all'italiana (es. "4,5"). */
export function formatBookStarsFromRating(rating: number | null | undefined): string | null {
  if (typeof rating !== 'number' || !Number.isFinite(rating) || rating <= 0) return null;
  const stars = Math.round((rating / 2) * 10) / 10;
  return stars.toLocaleString('it-IT', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}

export function getBookLanguageLabel(lang: string | null | undefined): string {
  if (!lang) return 'Sconosciuta';
  const norm = lang.trim().toLowerCase().slice(0, 2);
  return LANGUAGE_LABELS[norm] || lang.toUpperCase();
}

export function getBookSourceHumanName(source: string | null | undefined): string {
  if (!source) return 'Fonte esterna';
  return SOURCE_LABELS[source] || source;
}

export interface BookSourceAttribution {
  label: string;
  url: string | null;
}

export function getBookSourceAttribution(
  source: string | null | undefined,
  sourceUrl?: string | null
): BookSourceAttribution | null {
  if (source === 'apple_books') {
    return { label: 'Vedi su Apple Books', url: sourceUrl || 'https://books.apple.com' };
  }
  if (source === 'open_library') {
    return { label: 'Vedi su Open Library', url: sourceUrl || 'https://openlibrary.org' };
  }
  if (source === 'google_books') {
    return { label: 'Powered by Google', url: sourceUrl || 'https://books.google.com' };
  }
  return null;
}

/** Restituisce la data odierna YYYY-MM-DD nel fuso Europe/Rome. */
export function getTodayRomeDateString(): string {
  try {
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone: 'Europe/Rome',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).formatToParts(new Date());
    const y = parts.find((p) => p.type === 'year')?.value;
    const m = parts.find((p) => p.type === 'month')?.value;
    const d = parts.find((p) => p.type === 'day')?.value;
    if (y && m && d) return `${y}-${m}-${d}`;
  } catch {
    // fallback locale
  }
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export interface BookGoalHeaderDisplay {
  displayText: string;
  percent: number;
}

/**
 * Formatta il valore obiettivo nella stessa singola riga e stessa altezza della testata Film:
 * - Non configurato: "Imposta obiettivo" (mai "0/0", nessuna terza riga)
 * - Solo libri: "8/15"
 * - Solo pagine: "2.400/5.000 pag."
 * - Entrambi: "8/15 · 2.400/5.000 pag." (compatta nella stessa riga)
 */
export function formatBookGoalHeader(goal: BookYearlyGoalResponse | undefined): BookGoalHeaderDisplay {
  if (!goal || !goal.is_configured || goal.status === 'not_set') {
    return { displayText: 'Imposta obiettivo', percent: 0 };
  }

  const booksPart =
    goal.books_target != null ? `${goal.books_current}/${goal.books_target}` : `${goal.books_current}`;
  const pagesPart =
    goal.pages_target != null
      ? `${goal.pages_current.toLocaleString('it-IT')}/${goal.pages_target.toLocaleString('it-IT')} pag.`
      : `${goal.pages_current.toLocaleString('it-IT')} pag.`;

  if (goal.mode === 'pages') {
    return { displayText: pagesPart, percent: Math.round(goal.pages_percentage ?? 0) };
  }

  if (goal.mode === 'both') {
    const pBooks = goal.books_target != null ? goal.books_percentage ?? 0 : null;
    const pPages = goal.pages_target != null ? goal.pages_percentage ?? 0 : null;
    const pct =
      pBooks != null && pPages != null
        ? Math.round((pBooks + pPages) / 2)
        : Math.round(pBooks ?? pPages ?? 0);
    return { displayText: `${booksPart} · ${pagesPart}`, percent: pct };
  }

  return { displayText: booksPart, percent: Math.round(goal.books_percentage ?? 0) };
}

export function hasActiveBookFilters(filters: BookLibraryFilters): boolean {
  return (
    filters.globalSearch ||
    filters.statuses.length > 0 ||
    filters.formats.length > 0 ||
    filters.obtainedFilter !== 'all' ||
    isGenreFilterActive(filters.genres) ||
    filters.languages.length > 0 ||
    filters.sagas.length > 0 ||
    filters.listIds.length > 0 ||
    filters.sortBy !== 'last_review_desc'
  );
}

/**
 * Stessa regola di MovieLibrary/TVSeriesLibrary:
 * i filtri puramente personali (liste, saghe, solo posseduti, stati nel modale) mantengono
 * la ricerca confinata alla libreria personale invece di aprire la ricerca esterna.
 */
export function hasPersonalOnlyBookFilter(filters: BookLibraryFilters): boolean {
  return (
    filters.listIds.length > 0 ||
    filters.sagas.length > 0 ||
    filters.statuses.length > 0 ||
    filters.obtainedFilter === 'obtained'
  );
}

export function filterAndSortBooks(
  books: ReadonlyArray<BookSummaryItem>,
  filters: BookLibraryFilters,
  activeTab: BookLibraryTabId,
  allowedWorkIdsByLists: ReadonlySet<number> | null
): BookSummaryItem[] {
  const normQuery = normalizeBookSearchText(filters.keyword);

  const filtered = books.filter((book) => {
    if (activeTab !== 'all' && book.status !== activeTab) {
      return false;
    }
    if (filters.statuses.length > 0 && !filters.statuses.includes(book.status as BookStatus)) {
      return false;
    }
    if (filters.formats.length > 0) {
      const fmt = getBookEffectiveFormat(book);
      if (!filters.formats.includes(fmt)) return false;
    }
    if (filters.obtainedFilter === 'obtained' && !book.is_obtained) return false;
    if (filters.obtainedFilter === 'not_obtained' && book.is_obtained) return false;

    if (isGenreFilterActive(filters.genres)) {
      if (!matchesGenreFilterRule(book.genres || '', filters.genres)) return false;
    }

    if (filters.languages.length > 0) {
      const lang = (book.edition_language || '').trim().toLowerCase().slice(0, 2) || 'unknown';
      if (!filters.languages.includes(lang)) return false;
    }

    if (filters.sagas.length > 0) {
      const bookSagaNames = book.sagas.map((s) => s.saga_name);
      if (!filters.sagas.some((sel) => bookSagaNames.includes(sel))) return false;
    }

    if (allowedWorkIdsByLists !== null && !allowedWorkIdsByLists.has(book.work_id)) {
      return false;
    }

    if (normQuery) {
      const haystack = normalizeBookSearchText(`${book.title} ${book.authors.join(' ')}`);
      if (!haystack.includes(normQuery)) return false;
    }

    return true;
  });

  const sorted = [...filtered];
  sorted.sort((a, b) => {
    switch (filters.sortBy) {
      case 'title_asc':
        return a.title.localeCompare(b.title, 'it');
      case 'added_desc':
        return new Date(b.added_at || 0).getTime() - new Date(a.added_at || 0).getTime();
      case 'rating_desc':
        return (b.my_rating ?? -1) - (a.my_rating ?? -1) || a.title.localeCompare(b.title, 'it');
      case 'progress_desc':
        return (b.progress_percent ?? 0) - (a.progress_percent ?? 0) || a.title.localeCompare(b.title, 'it');
      case 'pages_desc':
        return (b.effective_total_pages ?? 0) - (a.effective_total_pages ?? 0) || a.title.localeCompare(b.title, 'it');
      case 'last_review_desc':
      default: {
        const aTime = new Date(a.last_finished_rome_date || a.updated_at || a.added_at || 0).getTime();
        const bTime = new Date(b.last_finished_rome_date || b.updated_at || b.added_at || 0).getTime();
        return bTime - aTime || a.title.localeCompare(b.title, 'it');
      }
    }
  });

  return sorted;
}
