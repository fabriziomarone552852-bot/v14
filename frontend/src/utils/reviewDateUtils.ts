// src/utils/reviewDateUtils.ts

const BARE_ISO_DATE_REGEX = /^\d{4}-\d{2}-\d{2}$/;

/**
 * Converte una stringa ISO/timestamp nella data di calendario locale (YYYY-MM-DD).
 * Evita slittamenti di giorno attorno alla mezzanotte causati da `.split('T')[0]` su timestamp UTC.
 */
export const toLocalIsoDate = (dateValue?: string | null): string => {
  if (!dateValue) return '';
  if (BARE_ISO_DATE_REGEX.test(dateValue)) {
    return dateValue;
  }
  const d = new Date(dateValue);
  if (Number.isNaN(d.getTime())) return '';
  const yyyy = d.getFullYear();
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
};

export interface ResolveEpisodeWatchedAtParams {
  isEditing: boolean;
  reviewDate: string;
  initialReviewDate: string;
  todayIsoDate: string;
}

export type EpisodeWatchedAtDecision =
  | { includeField: false }
  | { includeField: true; value: string | null };

/**
 * Determina il campo `watched_at` da inviare al salvataggio di un log/recensione episodio:
 * - In modifica senza cambio giorno -> omette il campo (data/orario originali cristallizzati).
 * - In modifica con rimozione data -> `null` ("Visto nel passato").
 * - In modifica con cambio giorno esplicito -> invia `YYYY-MM-DD` (il server salva alle 00:00 UTC).
 * - In nuova recensione su Oggi -> invia timestamp attuale ISO (cristallizzato subito).
 * - In nuova recensione su data passata -> invia `YYYY-MM-DD` (00:00 UTC).
 */
export const resolveEpisodeWatchedAtOnSave = ({
  isEditing,
  reviewDate,
  initialReviewDate,
  todayIsoDate,
}: ResolveEpisodeWatchedAtParams): EpisodeWatchedAtDecision => {
  if (isEditing) {
    if (reviewDate === initialReviewDate) {
      return { includeField: false };
    }
    if (!reviewDate) {
      return { includeField: true, value: null };
    }
    return { includeField: true, value: reviewDate };
  }

  if (!reviewDate) {
    return { includeField: true, value: null };
  }
  if (reviewDate === todayIsoDate) {
    return { includeField: true, value: new Date().toISOString() };
  }
  return { includeField: true, value: reviewDate };
};

export type ReviewWatchedAtDecision = EpisodeWatchedAtDecision;
export const resolveReviewWatchedAtOnSave = resolveEpisodeWatchedAtOnSave;
