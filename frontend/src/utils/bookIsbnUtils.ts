// src/utils/bookIsbnUtils.ts
// Riconoscimento/validazione ISBN-10/13 (anche con trattini e spazi) e helper data/ora Europe/Rome.

export interface ParsedIsbnInfo {
  isIsbnLike: boolean;
  isValid: boolean;
  rawCleaned: string;
  isbn10: string | null;
  isbn13: string | null;
  errorMessage: string | null;
}

function isValidIsbn10(code: string): boolean {
  if (!/^\d{9}[\dX]$/.test(code)) return false;
  let sum = 0;
  for (let i = 0; i < 10; i += 1) {
    const ch = code[i];
    const digit = ch === 'X' ? 10 : Number(ch);
    sum += digit * (10 - i);
  }
  return sum % 11 === 0;
}

function isValidIsbn13(code: string): boolean {
  if (!/^\d{13}$/.test(code)) return false;
  if (!code.startsWith('978') && !code.startsWith('979')) return false;
  let sum = 0;
  for (let i = 0; i < 12; i += 1) {
    const digit = Number(code[i]);
    sum += i % 2 === 0 ? digit : digit * 3;
  }
  const check = (10 - (sum % 10)) % 10;
  return check === Number(code[12]);
}

export function isbn10ToIsbn13(isbn10: string): string | null {
  const cleaned = isbn10.replace(/[-\s]/g, '').toUpperCase();
  if (!isValidIsbn10(cleaned)) return null;
  const core = `978${cleaned.slice(0, 9)}`;
  let sum = 0;
  for (let i = 0; i < 12; i += 1) {
    const digit = Number(core[i]);
    sum += i % 2 === 0 ? digit : digit * 3;
  }
  const check = (10 - (sum % 10)) % 10;
  return `${core}${check}`;
}

/**
 * Analizza una stringa di ricerca per capire se l'utente sta inserendo un ISBN-10 o ISBN-13
 * (con o senza trattini e spazi, es. "978-88-452-9261-3" o "88 452 9261 4").
 */
export function parseIsbnInput(input: string): ParsedIsbnInfo {
  const trimmed = input.trim();
  if (!trimmed) {
    return {
      isIsbnLike: false,
      isValid: false,
      rawCleaned: '',
      isbn10: null,
      isbn13: null,
      errorMessage: null,
    };
  }

  const strippedPrefix = trimmed.replace(/^isbn(?:-?1[03])?[:\s]*/i, '');
  const looksNumeric = /^[\d\s-]+[xX]?$/.test(strippedPrefix);
  const cleaned = strippedPrefix.replace(/[\s-]/g, '').toUpperCase();

  if (!looksNumeric || (cleaned.length !== 10 && cleaned.length !== 13)) {
    const explicitPrefix = /^isbn/i.test(trimmed);
    if (explicitPrefix && cleaned.length >= 8) {
      return {
        isIsbnLike: true,
        isValid: false,
        rawCleaned: cleaned,
        isbn10: null,
        isbn13: null,
        errorMessage: 'Codice ISBN non valido: verifica che contenga 10 o 13 cifre corrette.',
      };
    }
    return {
      isIsbnLike: false,
      isValid: false,
      rawCleaned: cleaned,
      isbn10: null,
      isbn13: null,
      errorMessage: null,
    };
  }

  if (cleaned.length === 13) {
    const valid = isValidIsbn13(cleaned);
    return {
      isIsbnLike: true,
      isValid: valid,
      rawCleaned: cleaned,
      isbn10: null,
      isbn13: valid ? cleaned : null,
      errorMessage: valid ? null : 'ISBN-13 non valido: controlla la cifra finale di controllo.',
    };
  }

  const valid10 = isValidIsbn10(cleaned);
  return {
    isIsbnLike: true,
    isValid: valid10,
    rawCleaned: cleaned,
    isbn10: valid10 ? cleaned : null,
    isbn13: valid10 ? isbn10ToIsbn13(cleaned) : null,
    errorMessage: valid10 ? null : 'ISBN-10 non valido: controlla la cifra finale di controllo.',
  };
}

/**
 * Restituisce la data locale italiana (`YYYY-MM-DD`) in `Europe/Rome` per un istante `Date`.
 * Garantisce che una lettura offline registrata lunedì sera venga salvata con data lunedì italiano
 * anche se sincronizzata martedì.
 */
export function formatRomeDateIso(date: Date = new Date()): string {
  const formatter = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Europe/Rome',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  });
  return formatter.format(date);
}
