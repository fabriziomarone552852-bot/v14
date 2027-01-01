// src/utils/bookSearchDisplayUtils.ts
// Regole pure di ordinamento e filtro per i risultati di ricerca Libri (Blocco 7A-BIS / 7B-1 Parte 1):
// - Formati espliciti: se una fonte non indica il formato, il libro non viene scartato.
// - Edizione proposta dal "+": rispetta i formati scelti e preferisce l'italiano.
// - Pertinenza titolo + priorità italiana a parità di pertinenza (titoli stranieri cercati in originale restano in alto).
// - Riassunti, guide e "Analisi del libro" spostati in fondo usando SOLO titolo e sottotitolo.
import type {
  BookFormat,
  BookSearchResult,
  BookSearchVisualGroup,
  BookSummaryItem,
} from '@/types/books';
import {
  isKnownPlaceholderBookCoverUrl,
  normalizeEditionGroupingTitleClient,
} from './bookCoverGuard';
import { normalizeBookSearchText } from './bookDisplayUtils';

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

const STOPWORDS = new Set([
  'il', 'lo', 'la', 'i', 'gli', 'le', 'un', 'uno', 'una',
  'di', 'del', 'dello', 'della', 'dei', 'degli', 'delle', 'da', 'in', 'nel', 'nella', 'su', 'per', 'con', 'a', 'e', 'o',
  'the', 'of', 'and', 'in', 'to', 'a', 'an', 'for', 'on', 'with',
]);

/**
 * Restituisce il formato esplicito del libro se dichiarato dalla fonte;
 * restituisce `null` se la fonte non indica il formato (così non scartiamo il risultato).
 */
export function getExplicitBookFormat(raw?: string | null): BookFormat | null {
  if (!raw) return null;
  const norm = raw.trim().toLowerCase();
  if (norm === 'paper' || norm === 'ebook' || norm === 'audiobook') {
    return norm;
  }
  return null;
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

export function isItalianLanguage(lang?: string | null): boolean {
  return (lang || '').trim().toLowerCase().startsWith('it');
}

export function groupHasItalianEdition(group: BookSearchVisualGroup): boolean {
  return group.items.some((it) => isItalianLanguage(it.language));
}

export function groupMatchesSelectedFormats(
  group: BookSearchVisualGroup,
  selectedFormats: ReadonlyArray<BookFormat>
): boolean {
  if (selectedFormats.length === 0) return true;
  return group.items.some((it) => {
    const explicit = getExplicitBookFormat(it.format);
    // Se una fonte non indica il formato, non scartare il libro
    return explicit === null || selectedFormats.includes(explicit);
  });
}

type SearchEditionWithOptionalDuration = BookSearchResult & {
  audio_duration_minutes?: number | null;
};

function getEditionCompletenessTuple(
  it: BookSearchResult,
  originalIndex: number
): [number, number, number, number, number, number] {
  const ext = it as SearchEditionWithOptionalDuration;
  const fmt = getExplicitBookFormat(it.format);
  const hasLength =
    fmt === 'audiobook'
      ? Number(ext.audio_duration_minutes ?? 0) > 0
      : Number(it.page_count ?? 0) > 0;
  // Priorità Blocco 7B-3-BIS Punto 2: carta con pagine (3) > eBook con pagine (2) > altro con lunghezza (1) > senza pagine (0)
  const formatLengthTier = hasLength
    ? fmt === 'paper'
      ? 3
      : fmt === 'ebook'
      ? 2
      : 1
    : 0;
  const hasPublisher = it.publisher && it.publisher.trim().length > 0 ? 1 : 0;
  const hasIsbn =
    (it.isbn_13 && it.isbn_13.trim().length > 0) || (it.isbn_10 && it.isbn_10.trim().length > 0)
      ? 1
      : 0;
  const isPaper = fmt === 'paper' ? 1 : 0;
  const hasCover = it.cover_url || it.runtime_cover_url ? 1 : 0;
  return [formatLengthTier, hasPublisher, hasIsbn, isPaper, hasCover, -originalIndex];
}

function pickMostCompleteEdition(pool: ReadonlyArray<BookSearchResult>): BookSearchResult {
  let bestIdx = 0;
  let bestTuple = getEditionCompletenessTuple(pool[0], 0);
  for (let i = 1; i < pool.length; i += 1) {
    const cur = getEditionCompletenessTuple(pool[i], i);
    for (let k = 0; k < cur.length; k += 1) {
      if (cur[k] > bestTuple[k]) {
        bestIdx = i;
        bestTuple = cur;
        break;
      }
      if (cur[k] < bestTuple[k]) {
        break;
      }
    }
  }
  return pool[bestIdx];
}

/**
 * Sceglie l'edizione proposta dal "+" e usata come copertina del gruppo:
 * 1) Rispetta l'eventuale filtro di formato attivo (se nessuna corrisponde, fallback su formato ignoto o tutto).
 * 2) Tra le edizioni italiane (se presenti) sceglie la più completa: pagine/durata > editore > ISBN > carta.
 *    Se nessuna edizione italiana ha le pagine, vince comunque un'edizione italiana.
 */
export function pickPreferredEdition(
  items: ReadonlyArray<BookSearchResult>,
  preferredFormats: ReadonlyArray<BookFormat> = []
): BookSearchResult {
  let workingPool: ReadonlyArray<BookSearchResult> = items;
  if (preferredFormats.length > 0) {
    const exactFormatPool = items.filter((it) => {
      const f = getExplicitBookFormat(it.format);
      return f !== null && preferredFormats.includes(f);
    });
    if (exactFormatPool.length > 0) {
      workingPool = exactFormatPool;
    } else {
      const unknownFormatPool = items.filter((it) => getExplicitBookFormat(it.format) === null);
      if (unknownFormatPool.length > 0) {
        workingPool = unknownFormatPool;
      }
    }
  }
  const italianPool = workingPool.filter((it) => isItalianLanguage(it.language));
  const candidatePool = italianPool.length > 0 ? italianPool : workingPool;
  return pickMostCompleteEdition(candidatePool);
}

export function pickGroupCoverCandidates(
  group: BookSearchVisualGroup,
  preferredFormats: ReadonlyArray<BookFormat> = []
): string[] {
  const out: string[] = [];
  const pushValid = (url?: string | null) => {
    if (!url || isKnownPlaceholderBookCoverUrl(url) || out.includes(url)) return;
    out.push(url);
  };
  const preferred = pickPreferredEdition(group.items, preferredFormats);
  if (preferred) {
    pushValid(preferred.cover_url);
    pushValid(preferred.runtime_cover_url);
  }
  // Fallback prioritario: altre edizioni italiane della stessa Opera (non Google prima di Google)
  const italianItems = group.items.filter((it) => isItalianLanguage(it.language));
  for (const it of italianItems) {
    if (it.cover_url) pushValid(it.cover_url);
  }
  for (const it of italianItems) {
    if (it.runtime_cover_url) pushValid(it.runtime_cover_url);
  }
  for (const it of group.items) {
    if (it.cover_url) pushValid(it.cover_url);
    if (it.runtime_cover_url) pushValid(it.runtime_cover_url);
  }
  return out;
}

export function pickGroupCoverUrl(
  group: BookSearchVisualGroup,
  preferredFormats: ReadonlyArray<BookFormat> = []
): string | null {
  return pickGroupCoverCandidates(group, preferredFormats)[0] ?? null;
}

/**
 * Sceglie la migliore trama in italiano tra tutte le edizioni del gruppo (la trama appartiene all'Opera).
 */
export function pickGroupBestOverview(group: BookSearchVisualGroup): {
  overview: string | null;
  source: string | null;
} {
  const candidates = group.items
    .filter((it) => Boolean(it.overview && it.overview.trim().length >= 20))
    .sort((a, b) => {
      const aIt = isItalianLanguage(a.language) ? 1 : 0;
      const bIt = isItalianLanguage(b.language) ? 1 : 0;
      if (aIt !== bIt) return bIt - aIt;
      const aNonGoogle = a.overview_source !== 'google_books' ? 1 : 0;
      const bNonGoogle = b.overview_source !== 'google_books' ? 1 : 0;
      if (aNonGoogle !== bNonGoogle) return bNonGoogle - aNonGoogle;
      return (b.overview?.length ?? 0) - (a.overview?.length ?? 0);
    });
  const best = candidates[0];
  return best ? { overview: best.overview, source: best.overview_source ?? best.source } : { overview: null, source: null };
}

/**
 * Riconosce se un gruppo di ricerca corrisponde a un libro già presente nella libreria dell'utente:
 * funziona anche quando il server ha appena assegnato un nuovo work_id o riusato un'Opera esistente,
 * e copre TUTTE le edizioni del gruppo (work_id, ISBN-13, ID fonte, titolo pulito + cognome autore).
 */
export function findMatchingUserBookForGroup(
  group: BookSearchVisualGroup,
  userBooks: ReadonlyArray<BookSummaryItem>
): BookSummaryItem | null {
  if (userBooks.length === 0) return null;
  const byWorkId = new Map<number, BookSummaryItem>();
  const byIsbn = new Map<string, BookSummaryItem>();
  const byApple = new Map<string, BookSummaryItem>();
  const byGoogle = new Map<string, BookSummaryItem>();
  const byOlEd = new Map<string, BookSummaryItem>();
  const byOlWork = new Map<string, BookSummaryItem>();

  for (const b of userBooks) {
    byWorkId.set(b.work_id, b);
    if (b.isbn_13) byIsbn.set(b.isbn_13, b);
    if (b.apple_track_id) byApple.set(b.apple_track_id, b);
    if (b.google_books_id) byGoogle.set(b.google_books_id, b);
    if (b.openlibrary_edition_key) byOlEd.set(b.openlibrary_edition_key, b);
    if (b.openlibrary_work_id) byOlWork.set(b.openlibrary_work_id, b);
  }

  if (group.existing_vita_work_id != null) {
    const hit = byWorkId.get(group.existing_vita_work_id);
    if (hit) return hit;
  }
  for (const it of group.items) {
    if (it.existing_work_id != null && byWorkId.has(it.existing_work_id)) {
      return byWorkId.get(it.existing_work_id) ?? null;
    }
    if (it.isbn_13 && byIsbn.has(it.isbn_13)) return byIsbn.get(it.isbn_13) ?? null;
    if (it.apple_track_id && byApple.has(it.apple_track_id)) return byApple.get(it.apple_track_id) ?? null;
    if (it.google_books_id && byGoogle.has(it.google_books_id)) return byGoogle.get(it.google_books_id) ?? null;
    if (it.openlibrary_edition_key && byOlEd.has(it.openlibrary_edition_key)) {
      return byOlEd.get(it.openlibrary_edition_key) ?? null;
    }
    if (it.openlibrary_work_id && byOlWork.has(it.openlibrary_work_id)) {
      return byOlWork.get(it.openlibrary_work_id) ?? null;
    }
  }

  const grpTitle = normalizeEditionGroupingTitleClient(group.display_title);
  const grpAuth = normalizeBookSearchText(group.display_authors[0] || '');
  const grpSurname = grpAuth.split(' ').filter(Boolean).pop() || '';
  if (grpTitle && grpSurname.length >= 3) {
    for (const b of userBooks) {
      if (normalizeEditionGroupingTitleClient(b.title) !== grpTitle) continue;
      const bAuth = normalizeBookSearchText(b.authors[0] || '');
      const bSurname = bAuth.split(' ').filter(Boolean).pop() || '';
      if (bSurname && bSurname === grpSurname) return b;
    }
  }
  return null;
}

function cleanTitleForMatch(raw: string): string {
  return normalizeBookSearchText(raw)
    .replace(/["'“”‘’«»()[\]:;!?.,\-–—/]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function extractSignificantTokens(cleanText: string): string[] {
  const words = cleanText.split(' ').filter((w) => w.length >= 2);
  const significant = words.filter((w) => !STOPWORDS.has(w));
  return significant.length > 0 ? significant : words;
}

/**
 * Calcola la pertinenza del titolo rispetto alla query (0..3):
 * - 3: titolo identico alla query (es. "Il nome della rosa" o "Project Hail Mary" cercato in originale)
 * - 2: il titolo inizia con la query (es. "Lo Hobbit: Un viaggio inaspettato")
 * - 1: il titolo contiene la query oppure tutte le parole significative della query
 * - 0: altri risultati correlati
 */
export function getBookTitleRelevanceTier(title: string, query: string): number {
  const cleanQ = cleanTitleForMatch(query);
  const cleanT = cleanTitleForMatch(title);
  if (!cleanQ || !cleanT) return 0;

  if (cleanT === cleanQ) return 3;
  if (cleanT.startsWith(`${cleanQ} `)) return 2;

  const qTokens = extractSignificantTokens(cleanQ);
  if (qTokens.length === 0) return 0;
  const titleWords = new Set(cleanT.split(' '));
  const matchedTokens = qTokens.filter((tok) => titleWords.has(tok) || cleanT.includes(tok));

  if (cleanT.includes(cleanQ) || matchedTokens.length === qTokens.length) {
    return 1;
  }
  return 0;
}

/**
 * Ordina un elenco di gruppi esterni (o già in Vita):
 * 1) pertinenza del titolo decrescente (così un titolo straniero cercato in originale resta in alto);
 * 2) a parità di pertinenza, prima i libri con almeno un'edizione italiana;
 * 3) a parità di entrambi, mantiene l'ordine relativo originale del provider.
 */
export function sortSearchGroupsByRelevanceAndLanguage<T extends { group: BookSearchVisualGroup }>(
  entries: ReadonlyArray<T>,
  query: string
): T[] {
  if (entries.length <= 1) return [...entries];
  return entries
    .map((entry, idx) => ({
      entry,
      idx,
      tier: getBookTitleRelevanceTier(entry.group.display_title, query),
      hasAuthorOrCover:
        entry.group.display_authors.length > 0 ||
        entry.group.items.some((it) => Boolean(it.cover_url || it.runtime_cover_url)),
      hasItalian: groupHasItalianEdition(entry.group),
    }))
    .sort((a, b) => {
      if (b.tier !== a.tier) return b.tier - a.tier;
      if (a.hasAuthorOrCover !== b.hasAuthorOrCover) return a.hasAuthorOrCover ? -1 : 1;
      if (a.hasItalian !== b.hasItalian) return a.hasItalian ? -1 : 1;
      return a.idx - b.idx;
    })
    .map((wrapped) => wrapped.entry);
}
