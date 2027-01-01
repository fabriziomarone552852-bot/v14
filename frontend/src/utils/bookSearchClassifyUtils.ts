// src/utils/bookSearchClassifyUtils.ts
// Regole pure (solo titolo e sottotitolo, mai sull'autore) per distinguere:
// - riassunti / guide alla lettura / "Analisi del libro"
// - raccolte / cofanetti / trilogie / omnibus
// - adattamenti a fumetti / graphic novel / manga
// - numeri di pagine sospetti / fuori scala rispetto alle altre edizioni del gruppo.
import type { BookFormat, BookSearchResult } from '@/types/books';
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

const BOXSET_OR_COLLECTION_PATTERNS: ReadonlyArray<RegExp> = [
  /\btrilog[iy]a?\b/i,
  /\bquadrilog[iy]a?\b/i,
  /\btetralog[iy]a?\b/i,
  /\bpentalog[iy]a?\b/i,
  /\bcofanetto\b/i,
  /\bbox\s*set\b/i,
  /\bomnibus\b/i,
  /\b(?:serie|saga|ciclo|raccolta|opera)\s+completa\b/i,
  /\bcomplete\s+(?:series|collection|trilogy|set|works)\b/i,
  /\btutti\s+i\s+(?:libri|romanzi|volumi)\b/i,
  /\b(?:libri|volumi|books?|vol\.?)\s+\d+\s*[-–]\s*\d+\b/i,
  /\b\d+\s+in\s+1\b/i,
];

const COMIC_OR_ADAPTATION_PATTERNS: ReadonlyArray<RegExp> = [
  /\bromanzo\s+a\s+fumetti\b/i,
  /\ba\s+fumetti\b/i,
  /\bgraphic\s+novel\b/i,
  /\bcomic\s+book\b/i,
  /\bmanga\b/i,
];

export function getExplicitBookFormat(raw?: string | null): BookFormat | null {
  if (!raw) return null;
  const norm = raw.trim().toLowerCase();
  if (norm === 'paper' || norm === 'ebook' || norm === 'audiobook') {
    return norm;
  }
  return null;
}

export function isBookStudyGuideOrSummary(
  title: string,
  subtitle?: string | null
): boolean {
  const combined = normalizeBookSearchText(`${title} ${subtitle || ''}`);
  if (!combined) return false;
  return STUDY_GUIDE_TITLE_PATTERNS.some((rx) => rx.test(combined));
}

export function isBookCollectionOrBoxset(
  title: string,
  subtitle?: string | null
): boolean {
  const combined = normalizeBookSearchText(`${title} ${subtitle || ''}`);
  if (!combined) return false;
  return BOXSET_OR_COLLECTION_PATTERNS.some((rx) => rx.test(combined));
}

export function isBookComicOrAdaptation(
  title: string,
  subtitle?: string | null
): boolean {
  const combined = normalizeBookSearchText(`${title} ${subtitle || ''}`);
  if (!combined) return false;
  return COMIC_OR_ADAPTATION_PATTERNS.some((rx) => rx.test(combined));
}

export function queryExplicitlyRequestsCollectionOrComic(query: string): boolean {
  const norm = normalizeBookSearchText(query);
  if (!norm) return false;
  return (
    BOXSET_OR_COLLECTION_PATTERNS.some((rx) => rx.test(norm)) ||
    COMIC_OR_ADAPTATION_PATTERNS.some((rx) => rx.test(norm))
  );
}

/**
 * Individua indici di edizioni con numero di pagine sospetto/fuori scala rispetto alle altre
 * edizioni del gruppo (es. cofanetto da 1831 pag. accanto a edizioni da 400 pag.) senza alterare i dati.
 */
export function computeOutlierPageIndicesClient(
  items: ReadonlyArray<BookSearchResult>
): Set<number> {
  const valid: Array<{ idx: number; pages: number }> = [];
  items.forEach((it, idx) => {
    const fmt = getExplicitBookFormat(it.format);
    const pc = Number(it.page_count ?? 0);
    if (fmt !== 'audiobook' && Number.isFinite(pc) && pc > 0) {
      valid.push({ idx, pages: pc });
    }
  });
  const outliers = new Set<number>();
  if (valid.length < 2) return outliers;
  const sorted = [...valid].sort((a, b) => a.pages - b.pages);
  if (sorted.length === 2) {
    const low = sorted[0].pages;
    const high = sorted[1].pages;
    if ((high >= 900 && high >= low * 1.8) || high >= low * 2.3) {
      outliers.add(sorted[1].idx);
    }
    return outliers;
  }
  const mid = sorted[Math.floor(sorted.length / 2)].pages;
  for (const entry of valid) {
    if (
      (entry.pages >= 600 && entry.pages >= mid * 1.9) ||
      entry.pages >= mid * 2.2 ||
      (mid >= 120 && entry.pages <= mid * 0.35)
    ) {
      outliers.add(entry.idx);
    }
  }
  return outliers;
}
