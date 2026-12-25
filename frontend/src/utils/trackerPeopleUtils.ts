import type {
  MediaCreditMember,
  PeopleFilterMode,
  TMDBPersonSearchItem,
} from '@/types/people';

const DEPARTMENT_LABELS_IT: Record<string, string> = {
  Acting: 'Attore / Attrice',
  Directing: 'Regia',
  Writing: 'Sceneggiatura',
  Production: 'Produzione',
  Creator: 'Creazione',
  Sound: 'Colonna Sonora',
  Camera: 'Fotografia',
  Editing: 'Montaggio',
  Art: 'Scenografia',
  'Visual Effects': 'Effetti Visivi',
  Costume: 'Costumi',
};

/**
 * Traduce il dipartimento TMDB principale di una persona in un'etichetta leggibile in italiano.
 */
export function formatPersonDepartment(department?: string | null): string | null {
  if (!department) return null;
  return DEPARTMENT_LABELS_IT[department] ?? department;
}

/**
 * Suddivide la stringa di ricerca persone separata da virgole in token unici ordinati.
 */
export function parsePeopleTokens(raw?: string | null): string[] {
  if (!raw || !raw.trim()) return [];
  const seen = new Set<string>();
  const tokens: string[] = [];

  for (const part of raw.split(',')) {
    const trimmed = part.trim();
    if (!trimmed) continue;
    const key = trimmed.toLowerCase();
    if (!seen.has(key)) {
      seen.add(key);
      tokens.push(trimmed);
    }
  }
  return tokens;
}

/**
 * Estrae il frammento di nome attualmente in digitazione dopo l'ultima virgola.
 * Restituisce '' se il testo termina con una virgola (pronto per iniziare il prossimo nome).
 */
export function getActivePersonToken(raw?: string | null): string {
  if (!raw) return '';
  const lastCommaIdx = raw.lastIndexOf(',');
  const segment = lastCommaIdx === -1 ? raw : raw.slice(lastCommaIdx + 1);
  return segment.trim();
}

/**
 * Sostituisce il segmento dopo l'ultima virgola con il nome scelto dall'autocompletamento
 * e prepara automaticamente la virgola per consentire la ricerca della persona successiva.
 */
export function applyPersonSuggestion(raw: string, selectedName: string): string {
  const cleanSelected = selectedName.trim();
  if (!cleanSelected) return raw;

  const lastCommaIdx = raw.lastIndexOf(',');
  const prefixRaw = lastCommaIdx === -1 ? '' : raw.slice(0, lastCommaIdx);
  const existingTokens = parsePeopleTokens(prefixRaw);
  const selectedLower = cleanSelected.toLowerCase();

  const merged = existingTokens.some((t) => t.toLowerCase() === selectedLower)
    ? existingTokens
    : [...existingTokens, cleanSelected];

  return `${merged.join(', ')}, `;
}

/**
 * Rimuove un singolo nominativo dalla lista separata da virgole preservando gli altri token.
 */
export function removePersonToken(raw: string, tokenToRemove: string): string {
  const targetLower = tokenToRemove.trim().toLowerCase();
  const remaining = parsePeopleTokens(raw).filter((token) => token.toLowerCase() !== targetLower);
  if (remaining.length === 0) return '';

  // Se c'era ancora un testo parziale in fondo non ancora chiuso, non lo perdiamo
  const endsWithComma = raw.trimEnd().endsWith(',');
  return endsWithComma ? `${remaining.join(', ')}, ` : remaining.join(', ');
}

/**
 * Verifica in RAM se un film o una serie locale soddisfa il filtro persone (AND / OR).
 * Confronta `credits_summary` ed eventuale fallback testuale `creatorsCsv`.
 */
export function matchesPeopleCreditsFilter(
  creditsSummary: MediaCreditMember[] | null | undefined,
  creatorsCsv: string | null | undefined,
  rawPeople?: string | null,
  mode: PeopleFilterMode = 'OR'
): boolean {
  const tokens = parsePeopleTokens(rawPeople);
  if (tokens.length === 0) return true;

  const namePool: string[] = [];
  const idPool = new Set<string>();

  if (Array.isArray(creditsSummary)) {
    for (const member of creditsSummary) {
      if (member.name) {
        namePool.push(member.name.trim().toLowerCase());
      }
      if (typeof member.id === 'number') {
        idPool.add(String(member.id));
      }
    }
  }

  if (creatorsCsv) {
    for (const creator of creatorsCsv.split(',')) {
      const cleaned = creator.trim().toLowerCase();
      if (cleaned) namePool.push(cleaned);
    }
  }

  if (namePool.length === 0 && idPool.size === 0) {
    return false;
  }

  const matchesSingleToken = (token: string): boolean => {
    const norm = token.toLowerCase();
    if (/^\d+$/.test(norm) && idPool.has(norm)) {
      return true;
    }
    return namePool.some((name) => name.includes(norm));
  };

  return mode === 'OR'
    ? tokens.some(matchesSingleToken)
    : tokens.every(matchesSingleToken);
}

/**
 * Separa i nominativi gia' confermati come chip (prima dell'ultima virgola)
 * dal testo libero attualmente in digitazione (dopo l'ultima virgola).
 */
export function splitCommittedAndDraftPeople(raw?: string | null): {
  committedChips: string[];
  draftText: string;
} {
  if (!raw) {
    return { committedChips: [], draftText: '' };
  }
  const lastCommaIdx = raw.lastIndexOf(',');
  if (lastCommaIdx === -1) {
    return { committedChips: [], draftText: raw };
  }
  const committedChips = parsePeopleTokens(raw.slice(0, lastCommaIdx));
  const draftText = raw.slice(lastCommaIdx + 1).replace(/^\s+/, '');
  return { committedChips, draftText };
}

/**
 * Ricostruisce la stringa CSV `filters.people` a partire dai chip confermati e dal testo in digitazione:
 * - se ci sono chip e `draft` e' vuoto, mantiene la virgola finale (`"Nome 1, Nome 2, "`) cosi' i chip restano tali;
 * - se ci sono chip e `draft` non e' vuoto, produce `"Nome 1, Nome 2, draft"`;
 * - se non ci sono chip, restituisce semplicemente `draft`.
 */
export function buildPeopleFilterValue(chips: ReadonlyArray<string>, draft: string): string {
  const uniqueChips = parsePeopleTokens(chips.join(', '));
  const cleanDraft = draft.replace(/^\s+/, '');
  if (uniqueChips.length === 0) {
    return cleanDraft;
  }
  if (cleanDraft.length > 0) {
    return `${uniqueChips.join(', ')}, ${cleanDraft}`;
  }
  return `${uniqueChips.join(', ')}, `;
}

/**
 * Formatta un'etichetta sintetica per badge/header quando è attivo un filtro persone.
 */
export function formatPeopleFilterSummary(rawPeople?: string | null, mode: PeopleFilterMode = 'OR'): string {
  const tokens = parsePeopleTokens(rawPeople);
  if (tokens.length === 0) return '';
  if (tokens.length === 1) return tokens[0];
  return tokens.join(mode === 'OR' ? ' o ' : ' + ');
}

export interface PeopleKeyHandlerState {
  key: string;
  draftText: string;
  committedChips: ReadonlyArray<string>;
  suggestions: ReadonlyArray<TMDBPersonSearchItem>;
  isDropdownVisible: boolean;
  highlightedIndex: number;
}

export type PeopleKeyHandlerAction =
  | { type: 'noop' }
  | { type: 'remove_chip'; chip: string; preventDefault: true }
  | { type: 'close_dropdown'; stopPropagation: boolean }
  | { type: 'highlight'; nextIndex: number; openDropdown: boolean; preventDefault: true }
  | { type: 'select_suggestion'; person: TMDBPersonSearchItem; preventDefault: true }
  | { type: 'commit_draft'; token: string; preventDefault: true }
  | { type: 'submit_search'; preventDefault: true };

/**
 * Macchina a stati pura per la gestione tastiera di `PeopleAutocompleteInput`
 * (`Backspace`, `ArrowDown`, `ArrowUp`, `Enter`, `Escape`).
 */
export function resolvePeopleInputKeyAction(
  state: PeopleKeyHandlerState
): PeopleKeyHandlerAction {
  const activeToken = state.draftText.trim();

  if (state.key === 'Backspace') {
    if (state.draftText === '' && state.committedChips.length > 0) {
      return {
        type: 'remove_chip',
        chip: state.committedChips[state.committedChips.length - 1],
        preventDefault: true,
      };
    }
    return { type: 'noop' };
  }

  if (state.key === 'Escape') {
    return {
      type: 'close_dropdown',
      stopPropagation: state.isDropdownVisible,
    };
  }

  if (state.key === 'ArrowDown') {
    if (state.suggestions.length === 0) return { type: 'noop' };
    const nextIndex =
      state.highlightedIndex < state.suggestions.length - 1 ? state.highlightedIndex + 1 : 0;
    return {
      type: 'highlight',
      nextIndex,
      openDropdown: true,
      preventDefault: true,
    };
  }

  if (state.key === 'ArrowUp') {
    if (state.suggestions.length === 0) return { type: 'noop' };
    const nextIndex =
      state.highlightedIndex > 0 ? state.highlightedIndex - 1 : state.suggestions.length - 1;
    return {
      type: 'highlight',
      nextIndex,
      openDropdown: true,
      preventDefault: true,
    };
  }

  if (state.key === 'Enter') {
    if (
      state.isDropdownVisible &&
      state.highlightedIndex >= 0 &&
      state.highlightedIndex < state.suggestions.length
    ) {
      return {
        type: 'select_suggestion',
        person: state.suggestions[state.highlightedIndex],
        preventDefault: true,
      };
    }
    if (activeToken.length > 0) {
      return {
        type: 'commit_draft',
        token: activeToken,
        preventDefault: true,
      };
    }
    return {
      type: 'submit_search',
      preventDefault: true,
    };
  }

  return { type: 'noop' };
}
