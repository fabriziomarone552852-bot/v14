// src/utils/ratingUtils.ts
import type {
  ReviewComment,
  SeriesSummary,
  TrackerReviewTagItem,
  UnifiedReviewData,
} from '@/types/trackers';
import type { Movie } from '@/types/movies';

/**
 * Converte un voto grezzo salvato nel DB (scala 1..10, dove 1 = 0.5 stelle)
 * nella scala UI canonica a stelle 0.5..5.0. Restituisce null se assente o <= 0.
 */
export const dbRatingToStars = (rawRating: number | null | undefined): number | null => {
  if (rawRating === null || rawRating === undefined) return null;
  const numeric = Number(rawRating);
  if (!Number.isFinite(numeric) || numeric <= 0) return null;
  return numeric / 2;
};

/**
 * Calcola la media in scala stelle (0.5..5.0) a partire dai log di qualsiasi tracker
 * (Film, Serie TV o nuovi tracker futuri), con eventuale fallback sul voto grezzo 1..10.
 */
export const calculateLogAverageStars = (
  logs?: ReadonlyArray<{ rating?: number | null }>,
  fallbackRawRating?: number | null
): number => {
  const validLogs = logs
    ? logs.filter((l) => l.rating !== null && l.rating !== undefined && Number(l.rating) > 0)
    : [];

  if (validLogs.length > 0) {
    const sum = validLogs.reduce((acc, l) => acc + (dbRatingToStars(l.rating) ?? 0), 0);
    return sum / validLogs.length;
  }

  return dbRatingToStars(fallbackRawRating) ?? 0;
};

/**
 * Calcola il rating medio di una serie TV partendo dai suoi log (scala 0.5..5.0).
 * Se non ci sono log validi, utilizza il rating base della serie.
 */
export const calculateSeriesRating = (
  s: Pick<SeriesSummary, 'logs'> & { rating?: number | null }
): number => {
  const validLogs = s.logs
    ? s.logs.filter((l) => l.rating !== null && l.rating !== undefined && Number(l.rating) > 0)
    : [];

  if (validLogs.length > 0) {
    return calculateLogAverageStars(validLogs);
  }

  if (s.rating !== undefined && s.rating !== null) {
    const r = Number(s.rating);
    return r > 5 ? r / 2 : r;
  }

  return 0;
};

/**
 * Calcola il rating medio personale di un film (scala 0.5..5.0) partendo dai suoi log,
 * con fallback sicuro su `my_rating` (che nel DB/API è in scala 1..10).
 */
export const calculateMovieRating = (m: Pick<Movie, 'logs' | 'my_rating'>): number => {
  return calculateLogAverageStars(m.logs, m.my_rating);
};

export const TRACKER_STAR_FILTER_OPTIONS = [
  { value: '5', label: '5⭐' },
  { value: '4', label: '4⭐' },
  { value: '3', label: '3⭐' },
  { value: '2', label: '2⭐' },
  { value: '1', label: '1⭐' },
  { value: 'unrated', label: '🚫' },
];

/**
 * Verifica se un voto in scala stelle (0..5) corrisponde ai bucket selezionati nei filtri.
 * Condivisa da tutti i tracker (Film, Serie TV e liste personali).
 */
export const matchesStarRatingBuckets = (
  starRating: number,
  activeRatings: readonly string[]
): boolean => {
  if (activeRatings.length === 0) return true;
  const r = Number(starRating.toFixed(1));
  if (activeRatings.includes('unrated') && r === 0) return true;
  if (activeRatings.includes('5') && r >= 4.9) return true;
  if (activeRatings.includes('4') && r >= 4.0 && r < 4.9) return true;
  if (activeRatings.includes('3') && r >= 3.0 && r < 4.0) return true;
  if (activeRatings.includes('2') && r >= 2.0 && r < 3.0) return true;
  if (activeRatings.includes('1') && r > 0 && r < 2.0) return true;
  return false;
};

/**
 * Arrotonda un punteggio (in scala 0-5) a mezze stelle (0, 0.5, 1, ..., 5).
 */
export const roundRatingToHalfStar = (val: number): number => {
  const intPart = Math.floor(val);
  const frac = val - intPart;
  if (frac < 0.25) return intPart;
  if (frac > 0.75) return intPart + 1;
  return intPart + 0.5;
};

/**
 * Formatta un punteggio arrotondato al primo decimale (0..1 cifra dopo la virgola, es. "4", "4.2", "4.9").
 * Restituisce null se il valore non è valido o <= 0.
 */
export const formatRatingOneDecimal = (val: number | null | undefined): string | null => {
  if (typeof val !== 'number' || !Number.isFinite(val) || val <= 0) return null;
  const rounded = Math.round(val * 10) / 10;
  return rounded % 1 === 0 ? rounded.toFixed(0) : rounded.toFixed(1);
};

/**
 * Formatta un punteggio arrotondato per step di 0.5 (es. "4", "4.5", "5").
 * Restituisce null se il valore non è valido o <= 0.
 */
export const formatRatingHalfStep = (val: number | null | undefined): string | null => {
  if (typeof val !== 'number' || !Number.isFinite(val) || val <= 0) return null;
  const rounded = roundRatingToHalfStar(val);
  return rounded % 1 === 0 ? rounded.toFixed(0) : rounded.toFixed(1);
};

export interface EpisodePersonalRating {
  rating: number; // Valore in scala 0.5 - 5.0
  count: number;  // Numero di log/visioni con voto
}

/**
 * Calcola la media dei voti personali dell'utente per un singolo episodio (scala 0.5 - 5.0)
 * e restituisce sia il voto medio arrotondato a mezze stelle che il conteggio delle recensioni valutate.
 * Nel DB i rating dei log sono memorizzati su scala 1-10.
 */
export const getEpisodePersonalRating = (ep: { logs?: { rating?: number | null }[] }): EpisodePersonalRating | null => {
  const ratedLogs = (ep.logs || []).filter(
    (l): l is typeof l & { rating: number } => typeof l.rating === 'number' && l.rating > 0
  );
  if (ratedLogs.length === 0) return null;
  const sumStars = ratedLogs.reduce((acc, l) => acc + l.rating / 2, 0);
  const avgStars = sumStars / ratedLogs.length;
  return {
    rating: roundRatingToHalfStar(avgStars),
    count: ratedLogs.length,
  };
};

/**
 * Calcola il voto medio personale dell'episodio restituendo direttamente il numero (o null).
 */
export const getEpisodeAverageRating = (ep: { logs?: { rating?: number | null }[] }): number | null => {
  const res = getEpisodePersonalRating(ep);
  return res ? res.rating : null;
};

export interface SeasonPersonalRating {
  rating: number; // Valore in scala 0.5 - 5.0
  count: number;  // Numero di recensioni della stagione con voto
}

/**
 * Calcola la media dei voti personali dell'utente per una singola stagione (scala 0.5 - 5.0)
 * a partire dai season_logs della serie. Nel DB i rating sono memorizzati su scala 1-10.
 */
export const getSeasonPersonalRating = (
  seasonLogs: { season_number: number; rating?: number | null }[] | undefined,
  seasonNumber: number
): SeasonPersonalRating | null => {
  if (!seasonLogs || seasonLogs.length === 0) return null;
  const ratedLogs = seasonLogs.filter(
    (l): l is typeof l & { rating: number } =>
      l.season_number === seasonNumber && typeof l.rating === 'number' && l.rating > 0
  );
  if (ratedLogs.length === 0) return null;
  const sumStars = ratedLogs.reduce((acc, l) => acc + l.rating / 2, 0);
  const avgStars = sumStars / ratedLogs.length;
  return {
    rating: roundRatingToHalfStar(avgStars),
    count: ratedLogs.length,
  };
};

export const getSeasonAverageRating = (
  seasonLogs: { season_number: number; rating?: number | null }[] | undefined,
  seasonNumber: number
): number | null => {
  const res = getSeasonPersonalRating(seasonLogs, seasonNumber);
  return res ? res.rating : null;
};

export interface BaseFriendReviewInput {
  friend_id: string | number;
  friend_name: string;
  friend_avatar?: string | null;
  rating?: number | null;
  notes?: string | null;
}

export interface AggregatedFriendReviewer {
  id: string | number;
  name: string;
  avatar?: string | null;
  ratings: number[];
  average: number | null;
}

/**
 * Raggruppa i log delle recensioni degli amici per friend_id, calcola
 * la media in scala 1-5 e applica l'arrotondamento ai quarti/mezzi di stella (DRY).
 * Utilizzato uniformemente da SeriesReviewTab, EpisodeDetailView e MovieReviewTab.
 */
export const aggregateFriendsReviews = <T extends BaseFriendReviewInput>(
  logs: T[]
): AggregatedFriendReviewer[] => {
  const userMap: Record<
    string,
    { id: string | number; name: string; avatar?: string | null; ratings: number[]; hasReviewText: boolean }
  > = {};

  logs.forEach((log) => {
    const fId = String(log.friend_id);
    if (!userMap[fId]) {
      userMap[fId] = {
        id: log.friend_id,
        name: log.friend_name,
        avatar: log.friend_avatar,
        ratings: [],
        hasReviewText: false,
      };
    }
    if (typeof log.rating === 'number' && log.rating > 0) {
      userMap[fId].ratings.push(log.rating / 2);
    }
    if (log.notes && log.notes.trim().length > 0) {
      userMap[fId].hasReviewText = true;
    }
  });

  return Object.values(userMap)
    .map((u) => {
      const avg = u.ratings.length > 0 ? u.ratings.reduce((a, b) => a + b, 0) / u.ratings.length : null;
      let roundedAvg = avg;
      if (avg !== null) {
        const fractional = avg - Math.floor(avg);
        roundedAvg = Math.floor(avg);
        if (fractional >= 0.25 && fractional <= 0.75) roundedAvg += 0.5;
        else if (fractional > 0.75) roundedAvg += 1.0;
      }
      return {
        id: u.id,
        name: u.name,
        avatar: u.avatar,
        ratings: u.ratings,
        average: roundedAvg,
      };
    })
    .filter((u) => u.average !== null || u.ratings.length > 0 || userMap[String(u.id)]?.hasReviewText);
};

const areCommentListsEqual = (
  a: ReviewComment[] | undefined,
  b: ReviewComment[] | undefined
): boolean => {
  const listA = a || [];
  const listB = b || [];
  if (listA === listB) return true;
  if (listA.length !== listB.length) return false;
  return listA.every(
    (item, idx) =>
      String(item.id) === String(listB[idx].id) && item.text === listB[idx].text
  );
};

const areTagListsEqual = (
  a: TrackerReviewTagItem[] | undefined,
  b: TrackerReviewTagItem[] | undefined
): boolean => {
  const listA = a || [];
  const listB = b || [];
  if (listA === listB) return true;
  if (listA.length !== listB.length) return false;
  return listA.every(
    (item, idx) =>
      item.id === listB[idx].id && item.category_name === listB[idx].category_name
  );
};

/**
 * Aggiorna commenti e tag sulla recensione selezionata solo se sono cambiati,
 * evitando nuovi riferimenti e loop di re-rendering in useEffect.
 */
export const syncSelectedReviewExtras = (
  prev: UnifiedReviewData | null,
  nextComments: ReviewComment[] | undefined,
  nextTags: TrackerReviewTagItem[] | undefined
): UnifiedReviewData | null => {
  if (!prev) return null;
  if (
    areCommentListsEqual(prev.comments, nextComments) &&
    areTagListsEqual(prev.tags, nextTags)
  ) {
    return prev;
  }
  return {
    ...prev,
    comments: nextComments || [],
    tags: nextTags || [],
  };
};
