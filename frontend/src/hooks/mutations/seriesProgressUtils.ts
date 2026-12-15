// src/hooks/mutations/seriesProgressUtils.ts
import type { DiarySectionType, TMDBEpisode } from '@/types/trackers';
import {
  isEpisodeAvailableToWatch,
  toRomeIsoDate,
} from '@/mobile/components/trackers/series/diary/diarySortUtils';

const DEFAULT_EPISODE_RUNTIME = 45;
const THIRTY_DAYS_MS = 30 * 24 * 60 * 60 * 1000;

export interface SeriesProgressMetaInput {
  tmdb_id: number;
  tmdb_status?: string | null;
  first_air_date?: string | null;
  tracking_status: string;
  is_rewatching?: boolean;
  added_at?: string | null;
  updated_at?: string | null;
}

export interface EpisodeProgressLiteInput {
  id: number;
  season_number: number;
  episode_number: number;
  air_date?: string | null;
  runtime?: number | null;
  watch_count: number;
  last_watched_at?: string | null;
}

export interface ComputedDiaryPlacement {
  section: DiarySectionType;
  episode_id: number;
  remaining_after: number;
  last_activity_at: string;
  is_new_release: boolean;
}

export interface ComputedSeriesProgress {
  status: string;
  episodes_total: number;
  episodes_aired: number;
  episodes_watched: number;
  watched_minutes: number;
  last_watched_at: string | null;
  next_episode_id: number | null;
  diary: ComputedDiaryPlacement | null;
}

function parseRomeMidnightUtcMs(isoDate: string): number {
  // Costruisce l'istante della mezzanotte Europe/Rome per `YYYY-MM-DD`
  const [y, m, d] = isoDate.slice(0, 10).split('-').map(Number);
  const approxUtc = Date.UTC(y, m - 1, d, 0, 0, 0);
  const romeStr = new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Europe/Rome',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
  }).format(new Date(approxUtc));
  const [datePart, timePart] = romeStr.split(' ');
  const [ry, rm, rd] = datePart.split('-').map(Number);
  const [rh, rmin, rs] = timePart.split(':').map(Number);
  const asUtc = Date.UTC(ry, rm - 1, rd, rh, rmin, rs);
  const offsetMs = asUtc - approxUtc;
  return approxUtc - offsetMs;
}

export function extractLatestLogWatchedAt(ep: TMDBEpisode): string | null {
  let bestMs = -1;
  let bestIso: string | null = null;
  for (const log of ep.logs || []) {
    if (!log.watched_at) continue;
    const ms = new Date(log.watched_at).getTime();
    if (!Number.isNaN(ms) && ms > bestMs) {
      bestMs = ms;
      bestIso = log.watched_at;
    }
  }
  return bestIso;
}

/**
 * Calcolo puro in TypeScript speculare 1:1 a `compute_series_progress` in
 * `backend/domains/trackers/series_progress.py` (verificato dalla fixture JSON condivisa).
 * Usato per l'aggiornamento ottimistico a 0ms quando `series-detail` è presente in RAM.
 */
export function computeSeriesProgressPure(
  meta: SeriesProgressMetaInput,
  episodes: readonly EpisodeProgressLiteInput[],
  nowIso?: string
): ComputedSeriesProgress {
  const effectiveNowMs = nowIso ? new Date(nowIso).getTime() : Date.now();
  const effectiveNowIso = new Date(effectiveNowMs).toISOString();
  const todayRome = toRomeIsoDate(effectiveNowIso);
  const thirtyDaysAgoMs = effectiveNowMs - THIRTY_DAYS_MS;

  const regularEps = [...episodes]
    .filter((e) => (e.season_number || 0) > 0)
    .sort((a, b) =>
      a.season_number !== b.season_number
        ? a.season_number - b.season_number
        : a.episode_number - b.episode_number
    );

  const episodesTotal = regularEps.length;
  const availableEps = regularEps.filter((e) =>
    isEpisodeAvailableToWatch(e, meta, todayRome)
  );
  const episodesAired = availableEps.length;
  const availableIds = new Set(availableEps.map((e) => e.id));

  let episodesWatched = 0;
  let watchedAired = 0;
  let watchedMinutes = 0;
  let latestWatchedMs = -1;
  let latestWatchedIso: string | null = null;
  let nextEpisodeId: number | null = null;

  for (const ep of regularEps) {
    const wc = ep.watch_count || 0;
    if (wc > 0) {
      episodesWatched += 1;
      if (availableIds.has(ep.id)) watchedAired += 1;
      const rt = ep.runtime && ep.runtime > 0 ? ep.runtime : DEFAULT_EPISODE_RUNTIME;
      watchedMinutes += wc * rt;
    } else if (nextEpisodeId === null) {
      nextEpisodeId = ep.id;
    }
    if (ep.last_watched_at) {
      const ms = new Date(ep.last_watched_at).getTime();
      if (!Number.isNaN(ms) && ms > latestWatchedMs) {
        latestWatchedMs = ms;
        latestWatchedIso = new Date(ms).toISOString().replace('.000Z', 'Z');
      }
    }
  }

  for (const ep of episodes) {
    if ((ep.season_number || 0) <= 0 && (ep.watch_count || 0) > 0) {
      const rt = ep.runtime && ep.runtime > 0 ? ep.runtime : DEFAULT_EPISODE_RUNTIME;
      watchedMinutes += (ep.watch_count || 0) * rt;
      if (ep.last_watched_at) {
        const ms = new Date(ep.last_watched_at).getTime();
        if (!Number.isNaN(ms) && ms > latestWatchedMs) {
          latestWatchedMs = ms;
          latestWatchedIso = new Date(ms).toISOString().replace('.000Z', 'Z');
        }
      }
    }
  }

  let status: string;
  if (meta.tracking_status === 'dropped') {
    status = 'dropped';
  } else if (episodesWatched === 0) {
    status = 'to_watch';
  } else if (episodesAired > 0 && watchedAired >= episodesAired) {
    status = 'watched';
  } else {
    status = 'watching';
  }

  let diary: ComputedDiaryPlacement | null = null;
  if (meta.tracking_status !== 'dropped' && regularEps.length > 0 && availableEps.length > 0) {
    const addedMs = meta.added_at ? new Date(meta.added_at).getTime() : effectiveNowMs;
    const updatedMs = meta.updated_at ? new Date(meta.updated_at).getTime() : addedMs;

    if (episodesWatched === 0 && !meta.is_rewatching) {
      diary = {
        section: 'unstarted',
        episode_id: availableEps[0].id,
        remaining_after: availableEps.length - 1,
        last_activity_at: new Date(addedMs).toISOString(),
        is_new_release: false,
      };
    } else if (meta.is_rewatching) {
      const counts = availableEps.map((e) => e.watch_count || 0);
      const maxWc = Math.max(0, ...counts);
      const minWc = Math.min(...counts);
      const targetCycle = maxWc === minWc ? maxWc + 1 : maxWc;
      const nextRewatchEp = availableEps.find((e) => (e.watch_count || 0) < targetCycle);
      if (nextRewatchEp) {
        const remaining = availableEps.filter((e) => (e.watch_count || 0) < targetCycle).length;
        const actMs = latestWatchedMs >= 0 ? latestWatchedMs : updatedMs;
        diary = {
          section: actMs >= thirtyDaysAgoMs ? 'next' : 'on_hold',
          episode_id: nextRewatchEp.id,
          remaining_after: remaining - 1,
          last_activity_at: new Date(actMs).toISOString(),
          is_new_release: false,
        };
      }
    } else {
      const nextUnwatched = availableEps.find((e) => (e.watch_count || 0) === 0);
      if (nextUnwatched) {
        const remaining = availableEps.filter((e) => (e.watch_count || 0) === 0).length;
        const airRaw = nextUnwatched.air_date?.trim();
        const isAiredDated = Boolean(
          airRaw && /^\d{4}-\d{2}-\d{2}/.test(airRaw) && airRaw.slice(0, 10) <= todayRome
        );

        if (latestWatchedMs >= 0 && isAiredDated && airRaw) {
          const epAirMs = parseRomeMidnightUtcMs(airRaw.slice(0, 10));
          const isWatchedRecently = latestWatchedMs >= thirtyDaysAgoMs;
          const isNewReleaseRecent = epAirMs >= thirtyDaysAgoMs;
          const inNext = isWatchedRecently || isNewReleaseRecent;
          diary = {
            section: inNext ? 'next' : 'on_hold',
            episode_id: nextUnwatched.id,
            remaining_after: remaining - 1,
            last_activity_at: new Date(
              isWatchedRecently ? latestWatchedMs : epAirMs
            ).toISOString(),
            is_new_release: !isWatchedRecently && isNewReleaseRecent,
          };
        } else if (latestWatchedMs >= 0) {
          diary = {
            section: latestWatchedMs >= thirtyDaysAgoMs ? 'next' : 'on_hold',
            episode_id: nextUnwatched.id,
            remaining_after: remaining - 1,
            last_activity_at: new Date(latestWatchedMs).toISOString(),
            is_new_release: false,
          };
        } else {
          diary = {
            section: 'on_hold',
            episode_id: nextUnwatched.id,
            remaining_after: remaining - 1,
            last_activity_at: new Date(0).toISOString(),
            is_new_release: false,
          };
        }
      }
    }
  }

  return {
    status,
    episodes_total: episodesTotal,
    episodes_aired: episodesAired,
    episodes_watched: episodesWatched,
    watched_minutes: watchedMinutes,
    last_watched_at: latestWatchedIso,
    next_episode_id: nextEpisodeId,
    diary,
  };
}
