// src/utils/bookCoverGuard.ts
// Guardia unica anti-segnaposto per copertine Libri (Google "image not available", Open Library 1x1,
// immagini rotte/vuote) e formattazione pulita titolo + sottotitolo sulla stessa riga (Blocco 7B-2-BIS).
import { normalizeBookSearchText } from './bookDisplayUtils';

const EDITION_PAREN_RE =
  /\s*\((?:[^)]*\b(?:illustrat[oaie]?|illustrazioni|edizione|ediz\.?|edition|enhanced|annotated|deluxe|special|collector'?s?|integrale|unabridged|abridged|audiolibro|audiobook|ebook|e-book|tascabile|brossura|copertina\s+rigida|hardcover|paperback|classici|omnibus|nuova\s+traduzione|nuova\s+edizione|riveduta|ampliata|italiana|a\s+colori)\b[^)]*)\)\s*$/i;

const EDITION_TRAIL_RE =
  /(?:\s*[.:—–-]\s+|\s+-\s+)(?:illustrat[oaie]?\b.*|illustrazioni\b.*|con\s+(?:le\s+)?illustrazioni\b.*|con\s+\d+\s+illustrazioni\b.*|(?:edizione|ediz\.?)\s+(?:illustrata|annotata|integrale|speciale|definitiva|critica|deluxe|nuova|riveduta|a\s+colori|italiana|numerata|limitata)\b.*|nuova\s+(?:edizione|traduzione)\b.*|enhanced\s+edition\b.*|annotated\s+edition\b.*|deluxe\s+edition\b.*|testo\s+integrale\b.*|a\s+cura\s+di\b.*|traduzione\s+di\b.*)$/i;

export function isKnownPlaceholderBookCoverUrl(url?: string | null): boolean {
  if (!url || !url.trim()) return true;
  const low = url.trim().toLowerCase();
  return (
    low.includes('no_cover') ||
    low.includes('nocover') ||
    low.includes('image_not_available') ||
    low.includes('placeholder') ||
    (low.includes('covers.openlibrary.org') && low.includes('/b/id/0-'))
  );
}

/**
 * Riconosce al volo un'immagine segnaposto già caricata nel DOM:
 * - Open Library / pixel trasparenti 1x1 o immagini microscopiche (< 30px)
 * - Google Books "image not available" (PNG 128x170 servito quando il volume non ha copertina)
 */
export function isPlaceholderBookImage(img: HTMLImageElement, src?: string | null): boolean {
  const w = img.naturalWidth;
  const h = img.naturalHeight;
  if (w <= 1 || h <= 1 || w < 30 || h < 30) {
    return true;
  }
  const lowSrc = (src || img.currentSrc || img.src || '').toLowerCase();
  if (
    (lowSrc.includes('books.google.') || lowSrc.includes('googleusercontent.com')) &&
    w === 128 &&
    h === 170
  ) {
    return true;
  }
  return false;
}

/**
 * Normalizza un titolo rimuovendo i soli descrittori di edizione (es. `(illustrato)`,
 * `. Illustrato dall'autore`, `(Enhanced Edition)`) per il riconoscimento tra gruppi e libreria.
 */
export function normalizeEditionGroupingTitleClient(title?: string | null): string {
  if (!title || !title.trim()) return '';
  let cur = title.trim();
  for (let i = 0; i < 3; i += 1) {
    const next = cur
      .replace(EDITION_PAREN_RE, '')
      .replace(EDITION_TRAIL_RE, '')
      .replace(/[.:;\-–—\s]+$/, '')
      .trim();
    if (!next || next === cur) break;
    cur = next;
  }
  return normalizeBookSearchText(cur)
    .replace(/[^a-z0-9\s]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

/**
 * Estrae le chiavi pulite di confronto del titolo (titolo ripulito, eventuale segmento dopo `<Saga> - 1. <Titolo>`,
 * e `originalTitle`) per riconoscere sempre lo stesso libro tra libreria, Saga, ricerca e Autore.
 */
export function extractBookTitleVariantsClient(
  title?: string | null,
  originalTitle?: string | null
): string[] {
  const out: string[] = [];
  const push = (raw?: string | null) => {
    const norm = normalizeEditionGroupingTitleClient(raw);
    if (norm && norm.length >= 2 && !out.includes(norm)) {
      out.push(norm);
    }
  };
  for (const raw of [title, originalTitle]) {
    if (!raw || !raw.trim()) continue;
    push(raw);
    const cleaned = raw.trim().replace(EDITION_PAREN_RE, '').replace(EDITION_TRAIL_RE, '').trim();
    const segMatch =
      cleaned.match(/\s+[-–—]\s+\d+(?:\.\d+)?\s*[.):-]?\s+(.{4,})$/) ||
      cleaned.match(/\s+[-–—]\s+(.{4,})$/) ||
      cleaned.match(/:\s+(?:\d+(?:\.\d+)?\s*[.):-]?\s+)?(.{4,})$/);
    if (segMatch && segMatch[1]) {
      push(segMatch[1]);
    }
  }
  return out;
}

/**
 * Combina titolo e sottotitolo sulla stessa linea (`"Lo Hobbit - Un viaggio inaspettato"`),
 * senza mai ripetere il sottotitolo se è già contenuto nel titolo.
 */
export function formatBookTitleWithSubtitle(
  title: string,
  subtitle?: string | null
): string {
  const cleanTitle = (title || '').trim();
  const cleanSub = (subtitle || '').trim();
  if (!cleanSub) return cleanTitle;
  const normTitle = normalizeBookSearchText(cleanTitle);
  const normSub = normalizeBookSearchText(cleanSub);
  if (!normSub || normTitle === normSub || normTitle.includes(normSub)) {
    return cleanTitle;
  }
  return `${cleanTitle} - ${cleanSub}`;
}
