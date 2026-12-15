// src/mobile/hooks/useMobileTVTimelineData.ts
import { useRef, useEffect, useState, useMemo, useCallback } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useUpcomingEpisodes, fetchUpcomingEpisodes } from '@/hooks/queries/useTrackersQueries';
import { useTrackersMutations } from '@/hooks/mutations/useTrackersMutations';
import type { EpisodeLogMutationPayload } from '@/hooks/mutations/useEpisodeLogMutations';
import type { QuickWatchEpisodeTarget } from '../components/trackers/series/MobileQuickWatchEpisodeModal';
import type { UpcomingEpisode, SeriesSummary, TVSeries } from '@/types/trackers';
import {
  getCleanAirDate,
  formatLocalDateISO,
  getInitialTimelineWindow,
  sortUpcomingEpisodesAsc,
  buildCustomPosterMap,
} from './tvEpisodesTimelineUtils';

const MIN_INITIAL_PAST_EPISODES = 15;
const MIN_PREFETCH_FUTURE_EPISODES = 7;

export function useMobileTVTimelineData(series?: ReadonlyArray<SeriesSummary | TVSeries>) {
  const queryClient = useQueryClient();
  const { toggleEpisodeWatched, addEpisodeLog } = useTrackersMutations();

  const hasInitializedRef = useRef<boolean>(false);
  const isFetchingEarlierRef = useRef<boolean>(false);
  const isFetchingLaterRef = useRef<boolean>(false);
  const hasReachedStartOfHistoryRef = useRef<boolean>(false);
  const hasReachedEndOfFutureRef = useRef<boolean>(false);

  const [episodes, setEpisodes] = useState<UpcomingEpisode[]>([]);
  const [isInitializing, setIsInitializing] = useState<boolean>(true);
  const [isFetchingEarlier, setIsFetchingEarlier] = useState<boolean>(false);
  const [isFetchingLater, setIsFetchingLater] = useState<boolean>(false);
  const [hasReachedStartOfHistory, setHasReachedStartOfHistory] = useState<boolean>(false);
  const [hasReachedEndOfFuture, setHasReachedEndOfFuture] = useState<boolean>(false);
  const [quickWatchTarget, setQuickWatchTarget] = useState<QuickWatchEpisodeTarget | null>(null);

  const todayStr = useMemo(() => formatLocalDateISO(new Date()), []);
  const { startDateStr, endDateStr } = useMemo(() => getInitialTimelineWindow(), []);
  const customPosterMap = useMemo(() => buildCustomPosterMap(series), [series]);

  const {
    data: initialUpcomingData,
    isLoading: isInitialQueryLoading,
    isError,
    refetch,
  } = useUpcomingEpisodes(startDateStr, endDateStr);

  const hasFutureEpisodes = useMemo(
    () => episodes.some((ep) => getCleanAirDate(ep.air_date) >= todayStr),
    [episodes, todayStr]
  );

  const todayAnchorId = useMemo(() => {
    if (episodes.length === 0 || !hasFutureEpisodes) return null;
    const todayEp = episodes.find((ep) => getCleanAirDate(ep.air_date) === todayStr);
    if (todayEp) return todayEp.episode_id;
    const nextEp = episodes.find((ep) => getCleanAirDate(ep.air_date) > todayStr);
    return nextEp ? nextEp.episode_id : null;
  }, [episodes, todayStr, hasFutureEpisodes]);

  // Inizializzazione timeline con check illimitato verso futuro e passato oltre i 2-3 mesi
  useEffect(() => {
    if (initialUpcomingData === undefined || hasInitializedRef.current) return;
    let cancelled = false;

    const initializeTimeline = async () => {
      setIsInitializing(true);
      try {
        const hasFutureInInitial = initialUpcomingData.some(
          (ep) => (ep.season_number || 0) > 0 && getCleanAirDate(ep.air_date) >= todayStr
        );

        if (hasFutureInInitial) {
          if (!cancelled) {
            hasInitializedRef.current = true;
            setEpisodes(sortUpcomingEpisodesAsc(initialUpcomingData));
          }
          return;
        }

        const futureLater = await fetchUpcomingEpisodes({ afterDate: todayStr, limit: 10 });
        if (cancelled) return;

        if (futureLater && futureLater.length > 0) {
          hasInitializedRef.current = true;
          setEpisodes(sortUpcomingEpisodesAsc([...initialUpcomingData, ...futureLater]));
          return;
        }

        hasReachedEndOfFutureRef.current = true;
        setHasReachedEndOfFuture(true);

        if (initialUpcomingData.length > 0) {
          const sortedInitial = sortUpcomingEpisodesAsc(initialUpcomingData);
          if (sortedInitial.length < MIN_INITIAL_PAST_EPISODES && sortedInitial[0]?.air_date) {
            const earliestDate = getCleanAirDate(sortedInitial[0].air_date);
            const earlier = await fetchUpcomingEpisodes({ beforeDate: earliestDate, limit: 30 });
            if (cancelled) return;
            if (!earlier || earlier.length === 0) {
              hasReachedStartOfHistoryRef.current = true;
              setHasReachedStartOfHistory(true);
              hasInitializedRef.current = true;
              setEpisodes(sortedInitial);
            } else {
              hasInitializedRef.current = true;
              setEpisodes(sortUpcomingEpisodesAsc([...earlier, ...sortedInitial]));
            }
          } else {
            hasInitializedRef.current = true;
            setEpisodes(sortedInitial);
          }
        } else {
          const past = await fetchUpcomingEpisodes({ beforeDate: todayStr, limit: 30 });
          if (cancelled) return;
          if (past && past.length > 0) {
            hasInitializedRef.current = true;
            setEpisodes(sortUpcomingEpisodesAsc(past));
          } else {
            hasReachedStartOfHistoryRef.current = true;
            setHasReachedStartOfHistory(true);
            hasInitializedRef.current = true;
            setEpisodes([]);
          }
        }
      } catch {
        // Ignora errore transitorio di rete senza bloccare il loader
      } finally {
        if (!cancelled) {
          setIsInitializing(false);
        }
      }
    };

    void initializeTimeline();
    return () => {
      cancelled = true;
    };
  }, [initialUpcomingData, todayStr]);

  const fetchEarlier = useCallback(async () => {
    if (
      isFetchingEarlierRef.current ||
      hasReachedStartOfHistoryRef.current ||
      episodes.length === 0
    ) {
      return;
    }

    const oldestEp = episodes[0];
    if (!oldestEp?.air_date) {
      hasReachedStartOfHistoryRef.current = true;
      setHasReachedStartOfHistory(true);
      return;
    }

    isFetchingEarlierRef.current = true;
    setIsFetchingEarlier(true);

    try {
      const earlier = await fetchUpcomingEpisodes({
        beforeDate: getCleanAirDate(oldestEp.air_date),
        limit: 30,
      });
      if (!earlier || earlier.length === 0) {
        hasReachedStartOfHistoryRef.current = true;
        setHasReachedStartOfHistory(true);
      } else {
        const existingIds = new Set(episodes.map((e) => e.episode_id));
        const uniqueEarlier = earlier.filter((e) => !existingIds.has(e.episode_id));
        if (uniqueEarlier.length === 0) {
          hasReachedStartOfHistoryRef.current = true;
          setHasReachedStartOfHistory(true);
        } else {
          setEpisodes((prev) => sortUpcomingEpisodesAsc([...uniqueEarlier, ...prev]));
        }
      }
    } catch {
      // Ignora errore transitorio di rete
    } finally {
      isFetchingEarlierRef.current = false;
      setIsFetchingEarlier(false);
    }
  }, [episodes]);

  const fetchLater = useCallback(async () => {
    if (
      !hasFutureEpisodes ||
      isFetchingLaterRef.current ||
      hasReachedEndOfFutureRef.current ||
      episodes.length === 0
    ) {
      return;
    }

    const latestEp = episodes[episodes.length - 1];
    if (!latestEp?.air_date) {
      hasReachedEndOfFutureRef.current = true;
      setHasReachedEndOfFuture(true);
      return;
    }

    isFetchingLaterRef.current = true;
    setIsFetchingLater(true);

    try {
      const later = await fetchUpcomingEpisodes({
        afterDate: getCleanAirDate(latestEp.air_date),
        limit: 30,
      });
      if (!later || later.length === 0) {
        hasReachedEndOfFutureRef.current = true;
        setHasReachedEndOfFuture(true);
      } else {
        const existingIds = new Set(episodes.map((e) => e.episode_id));
        const uniqueLater = later.filter((e) => !existingIds.has(e.episode_id));
        if (uniqueLater.length === 0) {
          hasReachedEndOfFutureRef.current = true;
          setHasReachedEndOfFuture(true);
        } else {
          setEpisodes((prev) => sortUpcomingEpisodesAsc([...prev, ...uniqueLater]));
        }
      }
    } catch {
      // Ignora errore transitorio di rete
    } finally {
      isFetchingLaterRef.current = false;
      setIsFetchingLater(false);
    }
  }, [episodes, hasFutureEpisodes]);

  // Precarica altri episodi futuri se ce ne sono meno di 7 dopo l'ancora
  useEffect(() => {
    if (
      !hasFutureEpisodes ||
      isInitialQueryLoading ||
      isInitializing ||
      isFetchingEarlier ||
      isFetchingLater
    ) {
      return;
    }
    if (episodes.length === 0 || hasReachedEndOfFutureRef.current) return;

    const anchorIndex = episodes.findIndex((ep) => ep.episode_id === todayAnchorId);
    const futureCount = anchorIndex >= 0 ? episodes.length - anchorIndex : 0;

    if (futureCount < MIN_PREFETCH_FUTURE_EPISODES) {
      const timerId = setTimeout(() => {
        void fetchLater();
      }, 0);
      return () => clearTimeout(timerId);
    }
    return undefined;
  }, [
    hasFutureEpisodes,
    isInitialQueryLoading,
    isInitializing,
    isFetchingEarlier,
    isFetchingLater,
    episodes,
    todayAnchorId,
    fetchLater,
  ]);

  const handleToggleWatch = useCallback(
    (episode: UpcomingEpisode) => {
      // Se non ancora visto: apre la finestra rapida per segnare visto + voto/commento correlato
      if (!episode.is_watched) {
        setQuickWatchTarget({
          episodeId: episode.episode_id,
          seriesTitle: episode.series_title,
          seasonNumber: episode.season_number,
          episodeNumber: episode.episode_number,
          episodeTitle: episode.episode_title,
          backdropPath: episode.episode_still_path || episode.series_backdrop_path,
        });
        return;
      }

      // Se già visto: rimuove la visione in modo ottimistico (0ms)
      setEpisodes((prev) =>
        prev.map((ep) =>
          ep.episode_id === episode.episode_id ? { ...ep, is_watched: false } : ep
        )
      );

      queryClient.setQueriesData<UpcomingEpisode[]>(
        { queryKey: ['trackers', 'upcoming'] },
        (old) => {
          if (!old) return old;
          return old.map((ep) =>
            ep.episode_id === episode.episode_id ? { ...ep, is_watched: false } : ep
          );
        }
      );

      toggleEpisodeWatched(
        {
          episode_id: episode.episode_id,
          watched: false,
        },
        {
          onError: () => {
            setEpisodes((prev) =>
              prev.map((ep) =>
                ep.episode_id === episode.episode_id ? { ...ep, is_watched: true } : ep
              )
            );
            queryClient.invalidateQueries({ queryKey: ['trackers', 'upcoming'] });
          },
        }
      );
    },
    [queryClient, toggleEpisodeWatched]
  );

  const handleCloseQuickWatch = useCallback(() => {
    setQuickWatchTarget(null);
  }, []);

  const handleConfirmQuickWatch = useCallback(
    (payload: EpisodeLogMutationPayload) => {
      if (!quickWatchTarget) return;
      const targetEpisodeId = quickWatchTarget.episodeId;

      setEpisodes((prev) =>
        prev.map((ep) =>
          ep.episode_id === targetEpisodeId ? { ...ep, is_watched: true } : ep
        )
      );

      addEpisodeLog(
        { episode_id: targetEpisodeId, payload },
        {
          onError: () => {
            setEpisodes((prev) =>
              prev.map((ep) =>
                ep.episode_id === targetEpisodeId ? { ...ep, is_watched: false } : ep
              )
            );
          },
        }
      );
      setQuickWatchTarget(null);
    },
    [quickWatchTarget, addEpisodeLog]
  );

  const resetData = useCallback(() => {
    setEpisodes([]);
    setIsInitializing(true);
    setHasReachedStartOfHistory(false);
    setHasReachedEndOfFuture(false);
    setQuickWatchTarget(null);
    hasInitializedRef.current = false;
    hasReachedStartOfHistoryRef.current = false;
    hasReachedEndOfFutureRef.current = false;
    void refetch();
  }, [refetch]);

  return {
    episodes,
    todayStr,
    todayAnchorId,
    hasFutureEpisodes,
    hasReachedStartOfHistory,
    hasReachedEndOfFuture,
    isFetchingEarlier,
    isFetchingLater,
    isLoading: isInitialQueryLoading || (!isError && isInitializing),
    isError,
    customPosterMap,
    fetchEarlier,
    fetchLater,
    handleToggleWatch,
    quickWatchTarget,
    handleCloseQuickWatch,
    handleConfirmQuickWatch,
    resetData,
  };
}
