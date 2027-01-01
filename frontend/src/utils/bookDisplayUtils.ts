// src/utils/bookDisplayUtils.ts
// Funzioni pure di formattazione, normalizzazione, ordinamento ricerca e filtri locali per i Libri (Blocco 7A-BIS).
import type {
  BookFormat,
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
  authorFilter?: string;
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
  authorFilter: '',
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
  ru: 'Russo',
  nl: 'Olandese',
  pl: 'Polacco',
  zh: 'Cinese',
  ar: 'Arabo',
  la: 'Latino',
};

const LANGUAGE_CODES_3: Record<string, string> = {
  it: 'ITA',
  ita: 'ITA',
  en: 'ENG',
  eng: 'ENG',
  fr: 'FRA',
  fra: 'FRA',
  fre: 'FRA',
  es: 'SPA',
  spa: 'SPA',
  de: 'DEU',
  deu: 'DEU',
  ger: 'DEU',
  pt: 'POR',
  por: 'POR',
  ja: 'JPN',
  jpn: 'JPN',
  ru: 'RUS',
  rus: 'RUS',
  nl: 'NLD',
  nld: 'NLD',
  pl: 'POL',
  pol: 'POL',
  zh: 'ZHO',
  zho: 'ZHO',
  ar: 'ARA',
  ara: 'ARA',
  la: 'LAT',
  lat: 'LAT',
};

const SOURCE_LABELS: Record<string, string> = {
  apple_books: 'Apple Books', google_books: 'Google Books', open_library: 'Open Library',
  wikidata: 'Wikidata', wikipedia_it: 'Wikipedia (IT)', wikimedia_commons: 'Wikimedia Commons',
  local: 'Catalogo Vita', vita_local: 'Catalogo Vita', manual: 'Inserimento manuale',
};

export {
  computeOutlierPageIndicesClient,
  findMatchingUserBookForGroup,
  getExplicitBookFormat,
  getBookTitleRelevanceTier,
  groupHasItalianEdition,
  groupMatchesSelectedFormats,
  isBookCollectionOrBoxset,
  isBookComicOrAdaptation,
  isBookStudyGuideOrSummary,
  isItalianLanguage,
  pickGroupBestOverview,
  pickGroupCoverCandidates,
  pickGroupCoverUrl,
  pickPreferredEdition,
  queryExplicitlyRequestsCollectionOrComic,
  sortSearchGroupsByRelevanceAndLanguage,
} from './bookSearchDisplayUtils';

/** Normalizza un testo per la ricerca istantanea ignorando accenti e maiuscole. */
export function normalizeBookSearchText(value: string): string {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();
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

/** Restituisce il codice lingua a 3 lettere (es. ITA, ENG, FRA) o null se mancante. */
export function getBookLanguageCode3(lang: string | null | undefined): string | null {
  if (!lang || !lang.trim()) return null;
  const clean = lang.trim().toLowerCase().split(/[-_]/)[0];
  if (!clean) return null;
  if (LANGUAGE_CODES_3[clean]) return LANGUAGE_CODES_3[clean];
  return clean.slice(0, 3).toUpperCase();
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
    Boolean(filters.authorFilter?.trim()) ||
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
    Boolean(filters.authorFilter?.trim()) ||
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

    if (filters.authorFilter?.trim()) {
      const normAuthor = normalizeBookSearchText(filters.authorFilter);
      const bookAuthors = normalizeBookSearchText(book.authors.join(' '));
      if (!bookAuthors.includes(normAuthor)) return false;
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
