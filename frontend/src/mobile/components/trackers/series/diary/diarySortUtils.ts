// src/mobile/components/trackers/series/diary/diarySortUtils.ts
import type {
  TVSeries,
  SeriesSummary,
  DiarySeriesLite,
  DiaryEpisodeLite,
  TMDBEpisode,
} from '@/types/trackers';

export type DiarySeriesItemRef = DiarySeriesLite | SeriesSummary | TVSeries;
export type DiaryEpisodeItemRef = DiaryEpisodeLite | TMDBEpisode;

export interface DiaryEpisodeItem {
  series: DiarySeriesItemRef;
  episode: DiaryEpisodeItemRef;
  remainingAfter: number;
  lastActivityDate: Date;
  isNewRelease?: boolean;
}

export interface WatchedHistoryItem {
  logId: number;
  series: DiarySeriesItemRef;
  episode: DiaryEpisodeItemRef;
  watchedAt: string;
  watchedDateStr: string;
}

interface SeriesDayGroupStats {
  maxMs: number;
  minLogId: number;
}

interface IndexedHistoryItem {
  item: WatchedHistoryItem;
  localDay: string;
  timestampMs: number;
  groupKey: string;
}

const BARE_ISO_DATE_REGEX = /^\d{4}-\d{2}-\d{2}$/;

const ROME_ISO_DAY_FMT = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Europe/Rome',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

/**
 * Converte un timestamp ISO nel giorno di calendario `Europe/Rome` (`YYYY-MM-DD`),
 * garantendo parità 1:1 tra il ranking server Python (`ZoneInfo("Europe/Rome")`) e il client.
 */
export const toRomeIsoDate = (dateValue?: string | null): string => {
  if (!dateValue) return '';
  const trimmed = dateValue.trim();
  if (BARE_ISO_DATE_REGEX.test(trimmed)) return trimmed;
  const d = new Date(trimmed);
  if (Number.isNaN(d.getTime())) return '';
  return ROME_ISO_DAY_FMT.format(d);
};

/**
 * Deduplica in O(n) per `logId` prima dell'ordinamento (evita eventuali doppioni
 * ai confini del cursore se nel frattempo viene spuntato un episodio oggi su un giorno gigante).
 */
export const deduplicateWatchedHistoryByLogId = (
  items: WatchedHistoryItem[]
): WatchedHistoryItem[] => {
  if (items.length <= 1) return items;
  const seen = new Set<number>();
  const unique: WatchedHistoryItem[] = [];
  for (const it of items) {
    if (!seen.has(it.logId)) {
      seen.add(it.logId);
      unique.push(it);
    }
  }
  return unique;
};

/**
 * Ordina lo storico del Diario Serie TV dal più remoto (in alto) al più recente (in basso,
 * subito sopra "I prossimi da guardare") con criterio deterministico e transitivo:
 * 1. Giorno di calendario `Europe/Rome` crescente.
 * 2. A parità di giorno, serie raggruppate per ultimo orario registrato nella giornata
 *    (spareggio: ordine di inserimento `minLogId` e `tmdb_id`).
 * 3. All'interno della stessa serie nello stesso giorno, ordine sempre crescente per
 *    stagione ed episodio (es. E1050 più in alto, E1051 subito sotto).
 */
export const sortDiaryWatchedHistory = (
  items: WatchedHistoryItem[]
): WatchedHistoryItem[] => {
  const deduped = deduplicateWatchedHistoryByLogId(items);
  if (deduped.length <= 1) return [...deduped];

  const groupStats = new Map<string, SeriesDayGroupStats>();
  const indexed: IndexedHistoryItem[] = deduped.map((item) => {
    const localDay = toRomeIsoDate(item.watchedAt);
    const parsedMs = new Date(item.watchedAt).getTime();
    const timestampMs = Number.isNaN(parsedMs) ? 0 : parsedMs;
    const groupKey = `${localDay}::${item.series.tmdb_id}`;

    const prev = groupStats.get(groupKey);
    if (!prev) {
      groupStats.set(groupKey, { maxMs: timestampMs, minLogId: item.logId });
    } else {
      if (timestampMs > prev.maxMs) prev.maxMs = timestampMs;
      if (item.logId < prev.minLogId) prev.minLogId = item.logId;
    }

    return { item, localDay, timestampMs, groupKey };
  });

  indexed.sort((a, b) => {
    const dayCmp = a.localDay.localeCompare(b.localDay);
    if (dayCmp !== 0) return dayCmp;

    const groupA = groupStats.get(a.groupKey)!;
    const groupB = groupStats.get(b.groupKey)!;

    if (groupA.maxMs !== groupB.maxMs) return groupA.maxMs - groupB.maxMs;
    if (groupA.minLogId !== groupB.minLogId) return groupA.minLogId - groupB.minLogId;
    if (a.item.series.tmdb_id !== b.item.series.tmdb_id) {
      return a.item.series.tmdb_id - b.item.series.tmdb_id;
    }

    if (a.item.episode.season_number !== b.item.episode.season_number) {
      return a.item.episode.season_number - b.item.episode.season_number;
    }
    if (a.item.episode.episode_number !== b.item.episode.episode_number) {
      return a.item.episode.episode_number - b.item.episode.episode_number;
    }
    if (a.timestampMs !== b.timestampMs) return a.timestampMs - b.timestampMs;
    return a.item.logId - b.item.logId;
  });

  return indexed.map((entry) => entry.item);
};

const getEpisodeAirDateMs = (airDate?: string | null): number | null => {
  if (!airDate) return null;
  const trimmed = airDate.trim();
  if (!trimmed) return null;

  const parsed = /^\d{4}-\d{2}-\d{2}/.test(trimmed)
    ? new Date(`${trimmed.slice(0, 10)}T00:00:00`)
    : new Date(trimmed);

  const ms = parsed.getTime();
  return Number.isNaN(ms) ? null : ms;
};

const UPCOMING_ONLY_SERIES_STATUSES = new Set([
  'returning series',
  'in production',
  'planned',
  'pilot',
]);

export const isEpisodeAvailableToWatch = (
  episode: { air_date?: string | null },
  series: { first_air_date?: string | null; tmdb_status?: string | null },
  todayStr: string
): boolean => {
  const rawAirDate = episode.air_date?.trim();
  if (rawAirDate && /^\d{4}-\d{2}-\d{2}/.test(rawAirDate)) {
    return rawAirDate.slice(0, 10) <= todayStr;
  }

  const seriesFirstAir = series.first_air_date?.trim();
  if (seriesFirstAir && /^\d{4}-\d{2}-\d{2}/.test(seriesFirstAir)) {
    if (seriesFirstAir.slice(0, 10) > todayStr) {
      return false;
    }
  }

  const status = (series.tmdb_status || '').trim().toLowerCase();
  if (UPCOMING_ONLY_SERIES_STATUSES.has(status)) {
    return false;
  }

  return true;
};

export const sortDiaryOnHoldItems = (
  items: DiaryEpisodeItem[]
): DiaryEpisodeItem[] => {
  if (items.length <= 1) return [...items];

  return [...items].sort((a, b) => {
    const aAirMs = getEpisodeAirDateMs(a.episode.air_date);
    const bAirMs = getEpisodeAirDateMs(b.episode.air_date);

    if (aAirMs !== null && bAirMs !== null) {
      if (bAirMs !== aAirMs) return bAirMs - aAirMs;
    } else if (aAirMs !== null) {
      return -1;
    } else if (bAirMs !== null) {
      return 1;
    }

    const activityDiff = b.lastActivityDate.getTime() - a.lastActivityDate.getTime();
    if (activityDiff !== 0) return activityDiff;

    const bCreated = 'created_at' in b.series ? b.series.created_at : undefined;
    const aCreated = 'created_at' in a.series ? a.series.created_at : undefined;

    const bFallback = new Date(
      b.series.updated_at || b.series.added_at || bCreated || 0
    ).getTime();
    const aFallback = new Date(
      a.series.updated_at || a.series.added_at || aCreated || 0
    ).getTime();
    if (bFallback !== aFallback) return bFallback - aFallback;

    return (b.series.tmdb_id || 0) - (a.series.tmdb_id || 0);
  });
};
