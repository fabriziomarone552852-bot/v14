// src/components/trackers/shared/stats/calendarDayGrouping.ts

/**
 * Soglia unica oltre la quale il modale di dettaglio del giorno nel Calendario
 * Visioni raggruppa gli episodi per serie (espandibili al tocco).
 * Con <= 25 elementi resta l'elenco piatto normale.
 */
export const CALENDAR_DAY_GROUP_THRESHOLD = 25;

export interface CalendarDayGroupableItem {
  id: string | number;
  title: string;
  subtitle?: string | null;
  posterPath?: string | null;
  rating?: number | null;
  platformName?: string | null;
  notes?: string | null;
  badgeText?: string | null;
  typeFallbackLabel?: string;
  seriesId?: number;
  seasonNumber?: number;
}

export interface CalendarDaySeriesGroup<T extends CalendarDayGroupableItem> {
  groupKey: string;
  seriesTitle: string;
  posterPath: string | null;
  episodeCount: number;
  episodeCountLabel: string;
  seasonRangeLabel: string | null;
  episodes: T[];
}

const SUBTITLE_SEASON_RE = /^S(\d+)E\d+/i;

export function extractItemSeasonNumber(item: CalendarDayGroupableItem): number | null {
  if (typeof item.seasonNumber === 'number' && Number.isFinite(item.seasonNumber)) {
    return item.seasonNumber > 0 ? item.seasonNumber : null;
  }
  if (typeof item.subtitle === 'string') {
    const match = SUBTITLE_SEASON_RE.exec(item.subtitle.trim());
    if (match) {
      const parsed = Number.parseInt(match[1], 10);
      return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
    }
  }
  return null;
}

export function formatSeasonRangeLabel(seasons: ReadonlyArray<number>): string | null {
  const positive = Array.from(new Set(seasons.filter((s) => s > 0))).sort((a, b) => a - b);
  if (positive.length === 0) return null;
  const first = `S${String(positive[0]).padStart(2, '0')}`;
  if (positive.length === 1) return first;
  const last = `S${String(positive[positive.length - 1]).padStart(2, '0')}`;
  return `${first}–${last}`;
}

export function formatEpisodeCountLabel(count: number): string {
  return count === 1 ? '1 episodio' : `${count} episodi`;
}

export function shouldGroupCalendarDayItems(
  items: ReadonlyArray<CalendarDayGroupableItem>
): boolean {
  return items.length > CALENDAR_DAY_GROUP_THRESHOLD;
}

export function buildCalendarDaySeriesGroups<T extends CalendarDayGroupableItem>(
  items: ReadonlyArray<T>
): CalendarDaySeriesGroup<T>[] {
  const byKey = new Map<
    string,
    {
      groupKey: string;
      seriesTitle: string;
      posterPath: string | null;
      seasons: number[];
      episodes: T[];
    }
  >();

  for (const item of items) {
    const groupKey =
      item.seriesId !== undefined
        ? `series-${item.seriesId}`
        : `title-${item.title.trim().toLowerCase()}`;

    let entry = byKey.get(groupKey);
    if (!entry) {
      entry = {
        groupKey,
        seriesTitle: item.title,
        posterPath: item.posterPath ?? null,
        seasons: [],
        episodes: [],
      };
      byKey.set(groupKey, entry);
    } else if (!entry.posterPath && item.posterPath) {
      entry.posterPath = item.posterPath;
    }

    const season = extractItemSeasonNumber(item);
    if (season !== null) {
      entry.seasons.push(season);
    }
    entry.episodes.push(item);
  }

  return Array.from(byKey.values()).map((g) => ({
    groupKey: g.groupKey,
    seriesTitle: g.seriesTitle,
    posterPath: g.posterPath,
    episodeCount: g.episodes.length,
    episodeCountLabel: formatEpisodeCountLabel(g.episodes.length),
    seasonRangeLabel: formatSeasonRangeLabel(g.seasons),
    episodes: g.episodes,
  }));
}

export function toggleExpandedGroupKey(
  prev: ReadonlySet<string>,
  groupKey: string
): Set<string> {
  const next = new Set(prev);
  if (next.has(groupKey)) {
    next.delete(groupKey);
  } else {
    next.add(groupKey);
  }
  return next;
}
