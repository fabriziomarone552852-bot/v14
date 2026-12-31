// src/utils/bookSearchDisplayUtils.ts
// Regole pure di ordinamento e filtro per i risultati di ricerca Libri (Blocco 7A-BIS / 7B-1 Parte 1):
// - Formati espliciti: se una fonte non indica il formato, il libro non viene scartato.
// - Edizione proposta dal "+": rispetta i formati scelti e preferisce l'italiano.
// - Pertinenza titolo + priorità italiana a parità di pertinenza (titoli stranieri cercati in originale restano in alto).
// - Riassunti, guide e "Analisi del libro" spostati in fondo usando SOLO titolo e sottotitolo.
import type { BookFormat, BookSearchResult, BookSearchVisualGroup } from '@/types/books';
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
        ? 1
        : 0
      : Number(it.page_count ?? 0) > 0
      ? 1
      : 0;
  const hasPublisher = it.publisher && it.publisher.trim().length > 0 ? 1 : 0;
  const hasIsbn =
    (it.isbn_13 && it.isbn_13.trim().length > 0) || (it.isbn_10 && it.isbn_10.trim().length > 0)
      ? 1
      : 0;
  const isPaper = fmt === 'paper' ? 1 : 0;
  const hasCover = it.cover_url || it.runtime_cover_url ? 1 : 0;
  return [hasLength, hasPublisher, hasIsbn, isPaper, hasCover, -originalIndex];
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

export function pickGroupCoverUrl(
  group: BookSearchVisualGroup,
  preferredFormats: ReadonlyArray<BookFormat> = []
): string | null {
  const preferred = pickPreferredEdition(group.items, preferredFormats);
  if (preferred?.cover_url || preferred?.runtime_cover_url) {
    return preferred.cover_url || preferred.runtime_cover_url;
  }
  const withCover = group.items.find((it) => Boolean(it.cover_url || it.runtime_cover_url));
  return withCover?.cover_url || withCover?.runtime_cover_url || null;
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
      hasItalian: groupHasItalianEdition(entry.group),
    }))
    .sort((a, b) => {
      if (b.tier !== a.tier) return b.tier - a.tier;
      if (a.hasItalian !== b.hasItalian) return a.hasItalian ? -1 : 1;
      return a.idx - b.idx;
    })
    .map((wrapped) => wrapped.entry);
}
