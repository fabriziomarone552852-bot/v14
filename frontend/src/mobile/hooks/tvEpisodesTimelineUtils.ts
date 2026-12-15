// src/mobile/hooks/tvEpisodesTimelineUtils.ts
import type { UpcomingEpisode, SeriesSummary, TVSeries } from '@/types/trackers';

/**
 * Estrae la porzione data YYYY-MM-DD da una stringa data/ISO.
 */
export const getCleanAirDate = (dateVal?: string | null): string => {
  if (!dateVal) return '';
  return dateVal.substring(0, 10);
};

/**
 * Formatta un oggetto Date locale come stringa YYYY-MM-DD.
 */
export const formatLocalDateISO = (d: Date): string => {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
};

/**
 * Calcola la finestra iniziale della timeline (da 2 mesi fa a 3 mesi avanti).
 */
export const getInitialTimelineWindow = (): {
  startDateStr: string;
  endDateStr: string;
} => {
  const now = new Date();
  const currentYear = now.getFullYear();
  const currentMonth = now.getMonth();

  const start = new Date(currentYear, currentMonth - 2, 1);
  const end = new Date(currentYear, currentMonth + 4, 0);

  return {
    startDateStr: formatLocalDateISO(start),
    endDateStr: formatLocalDateISO(end),
  };
};

/**
 * Deduplica una lista di episodi per `episode_id` mantenendo la prima occorrenza.
 */
export const deduplicateUpcomingEpisodes = (
  list: UpcomingEpisode[]
): UpcomingEpisode[] => {
  const seen = new Set<number>();
  const result: UpcomingEpisode[] = [];
  for (const ep of list) {
    if (!seen.has(ep.episode_id)) {
      seen.add(ep.episode_id);
      result.push(ep);
    }
  }
  return result;
};

/**
 * Ordinamento cronologico crescente (dal passato più remoto in alto verso il presente/futuro in basso).
 * A parità di data: titolo serie alfabetico, stagione crescente, episodio crescente.
 */
export const sortUpcomingEpisodesAsc = (
  list: UpcomingEpisode[]
): UpcomingEpisode[] => {
  return deduplicateUpcomingEpisodes(list)
    .filter((ep) => (ep.season_number || 0) > 0)
    .sort((a, b) => {
    const dateA = getCleanAirDate(a.air_date);
    const dateB = getCleanAirDate(b.air_date);
    const dateCmp = dateA.localeCompare(dateB);
    if (dateCmp !== 0) return dateCmp;

    const titleCmp = (a.series_title || '').localeCompare(b.series_title || '');
    if (titleCmp !== 0) return titleCmp;
    if (a.season_number !== b.season_number) return a.season_number - b.season_number;
    return a.episode_number - b.episode_number;
  });
};

/**
 * Costruisce la mappa delle locandine personalizzate indicizzata per `tmdb_id`.
 */
export const buildCustomPosterMap = (
  series?: ReadonlyArray<SeriesSummary | TVSeries>
): Map<number, string> => {
  const map = new Map<number, string>();
  if (!series) return map;
  for (const s of series) {
    if (s.custom_poster_path) {
      map.set(s.tmdb_id, s.custom_poster_path);
    }
  }
  return map;
};
