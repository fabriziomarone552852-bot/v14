// src/mobile/components/trackers/series/diary/diarySortUtils.ts
import type { TVSeries, TMDBEpisode } from '@/types/trackers';
import { toLocalIsoDate } from '@/utils/reviewDateUtils';

export interface DiaryEpisodeItem {
  series: TVSeries;
  episode: TMDBEpisode;
  remainingAfter: number;
  lastActivityDate: Date;
  isNewRelease?: boolean;
}

export interface WatchedHistoryItem {
  logId: number;
  series: TVSeries;
  episode: TMDBEpisode;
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

/**
 * Ordina lo storico del Diario Serie TV dal più remoto (in alto) al più recente (in basso,
 * subito sopra "I prossimi da guardare") con criterio deterministico e transitivo:
 * 1. Giorno di calendario locale crescente.
 * 2. A parità di giorno, serie raggruppate per ultimo orario registrato nella giornata
 *    (spareggio: ordine di inserimento `minLogId` e `tmdb_id`).
 * 3. All'interno della stessa serie nello stesso giorno, ordine sempre crescente per
 *    stagione ed episodio (es. E1050 più in alto, E1051 subito sotto).
 */
export const sortDiaryWatchedHistory = (
  items: WatchedHistoryItem[]
): WatchedHistoryItem[] => {
  if (items.length <= 1) return [...items];

  const groupStats = new Map<string, SeriesDayGroupStats>();
  const indexed: IndexedHistoryItem[] = items.map((item) => {
    const localDay = toLocalIsoDate(item.watchedAt);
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
