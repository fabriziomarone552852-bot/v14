// src/mobile/components/trackers/series/diary/hooks/useMobileTVDiaryLogic.ts
import { useMemo, useState, useCallback } from 'react';
import type { TMDBEpisode } from '@/types/trackers';
import { useDiaryHistory, useDiaryNext } from '@/hooks/queries/useTrackersQueries';
import { useTrackersMutations } from '@/hooks/mutations/useTrackersMutations';
import type { EpisodeLogMutationPayload } from '@/hooks/mutations/useEpisodeLogMutations';
import {
  buildSeriesQuickWatchTarget,
  type SeriesQuickWatchTarget,
} from '../../MobileQuickWatchEpisodeModal';
import {
  sortDiaryWatchedHistory,
  type DiaryEpisodeItem,
  type DiaryEpisodeItemRef,
  type DiarySeriesItemRef,
  type WatchedHistoryItem,
} from '../diarySortUtils';

export type { DiaryEpisodeItem, WatchedHistoryItem } from '../diarySortUtils';
export type DiaryQuickWatchTarget = SeriesQuickWatchTarget;

const buildDiaryQuickWatchTarget = (
  targetSeries: DiarySeriesItemRef,
  targetEpisode: DiaryEpisodeItemRef,
  enableRewatchSeriesOnSave = false
): DiaryQuickWatchTarget =>
  buildSeriesQuickWatchTarget(
    targetSeries.title,
    targetSeries.tmdb_id,
    targetSeries.backdrop_path,
    targetEpisode as TMDBEpisode,
    enableRewatchSeriesOnSave
  );

const IT_DAY_MONTH_FMT = new Intl.DateTimeFormat('it-IT', {
  day: 'numeric',
  month: 'short',
});

const IT_DAY_MONTH_YEAR_FMT = new Intl.DateTimeFormat('it-IT', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
});

export function formatDiaryWatchedDate(dateStr: string): string {
  try {
    const d = new Date(dateStr);
    if (isNaN(d.getTime())) return dateStr;
    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const watchDay = new Date(d.getFullYear(), d.getMonth(), d.getDate());
    const diffDays = Math.round((today.getTime() - watchDay.getTime()) / (1000 * 60 * 60 * 24));

    if (diffDays === 0) return 'oggi';
    if (diffDays === 1) return 'ieri';
    if (diffDays === 2) return "l'altro ieri";

    return d.getFullYear() !== now.getFullYear()
      ? IT_DAY_MONTH_YEAR_FMT.format(d)
      : IT_DAY_MONTH_FMT.format(d);
  } catch {
    return dateStr;
  }
}

export const useMobileTVDiaryLogic = () => {
  const { addEpisodeLog, updateSeries } = useTrackersMutations();
  const diaryNextQuery = useDiaryNext();
  const diaryHistoryQuery = useDiaryHistory();

  const [rewatchConfirmTarget, setRewatchConfirmTarget] = useState<{
    series: DiarySeriesItemRef;
    episode: DiaryEpisodeItemRef;
  } | null>(null);

  const [quickWatchTarget, setQuickWatchTarget] = useState<DiaryQuickWatchTarget | null>(null);

  const { nextToWatch, onHold, unstarted } = useMemo(() => {
    const cards = diaryNextQuery.data;
    if (!cards || cards.length === 0) {
      return {
        nextToWatch: [] as DiaryEpisodeItem[],
        onHold: [] as DiaryEpisodeItem[],
        unstarted: [] as DiaryEpisodeItem[],
      };
    }

    const nextList: DiaryEpisodeItem[] = [];
    const onHoldList: DiaryEpisodeItem[] = [];
    const unstartedList: DiaryEpisodeItem[] = [];

    for (const c of cards) {
      const item: DiaryEpisodeItem = {
        series: c.series,
        episode: c.episode,
        remainingAfter: c.remaining_after,
        lastActivityDate: c.last_activity_at ? new Date(c.last_activity_at) : new Date(0),
        isNewRelease: c.is_new_release,
      };
      if (c.section === 'next') nextList.push(item);
      else if (c.section === 'on_hold') onHoldList.push(item);
      else unstartedList.push(item);
    }

    return {
      nextToWatch: nextList,
      onHold: onHoldList,
      unstarted: unstartedList,
    };
  }, [diaryNextQuery.data]);

  const watchedHistory = useMemo<WatchedHistoryItem[]>(() => {
    const pages = diaryHistoryQuery.data?.pages;
    if (!pages || pages.length === 0) return [];

    const rawItems: WatchedHistoryItem[] = [];
    for (const page of pages) {
      for (const it of page.items) {
        rawItems.push({
          logId: it.log_id,
          series: it.series,
          episode: it.episode,
          watchedAt: it.watched_at,
          watchedDateStr: '',
        });
      }
    }

    // `sortDiaryWatchedHistory` deduplica per `logId` in O(n) e ordina dal più vecchio al più recente
    const sorted = sortDiaryWatchedHistory(rawItems);
    return sorted.map((it) => ({
      ...it,
      watchedDateStr: formatDiaryWatchedDate(it.watchedAt),
    }));
  }, [diaryHistoryQuery.data]);

  const handleToggleWatch = useCallback(
    (targetSeries: DiarySeriesItemRef, targetEpisode: DiaryEpisodeItemRef) => {
      const isAlreadyWatched = (targetEpisode.watch_count || 0) > 0;

      if (isAlreadyWatched && !targetSeries.is_rewatching) {
        setRewatchConfirmTarget({
          series: targetSeries,
          episode: targetEpisode,
        });
        return;
      }

      setQuickWatchTarget(buildDiaryQuickWatchTarget(targetSeries, targetEpisode));
    },
    []
  );

  const handleConfirmSingleWatch = useCallback(() => {
    if (!rewatchConfirmTarget) return;
    setQuickWatchTarget(
      buildDiaryQuickWatchTarget(rewatchConfirmTarget.series, rewatchConfirmTarget.episode, false)
    );
    setRewatchConfirmTarget(null);
  }, [rewatchConfirmTarget]);

  const handleConfirmRewatchSeries = useCallback(() => {
    if (!rewatchConfirmTarget) return;
    setQuickWatchTarget(
      buildDiaryQuickWatchTarget(rewatchConfirmTarget.series, rewatchConfirmTarget.episode, true)
    );
    setRewatchConfirmTarget(null);
  }, [rewatchConfirmTarget]);

  const handleCloseQuickWatch = useCallback(() => {
    setQuickWatchTarget(null);
  }, []);

  const handleConfirmQuickWatch = useCallback(
    (payload: EpisodeLogMutationPayload) => {
      if (!quickWatchTarget) return;
      addEpisodeLog({
        episode_id: quickWatchTarget.episodeId,
        seriesTmdbId: quickWatchTarget.seriesTmdbId,
        payload,
      });
      if (quickWatchTarget.enableRewatchSeriesOnSave) {
        updateSeries({
          id: quickWatchTarget.seriesTmdbId,
          updates: { is_rewatching: true },
        });
      }
      setQuickWatchTarget(null);
    },
    [quickWatchTarget, addEpisodeLog, updateSeries]
  );

  const handleLoadOlderHistory = useCallback(() => {
    if (diaryHistoryQuery.isFetchingNextPage) return;
    if (!diaryHistoryQuery.hasNextPage && !diaryHistoryQuery.isFetchNextPageError) return;
    void diaryHistoryQuery.fetchNextPage();
  }, [diaryHistoryQuery]);

  const isInitialLoading =
    (diaryNextQuery.isLoading && !diaryNextQuery.data) ||
    (diaryHistoryQuery.isLoading && !diaryHistoryQuery.data);

  const isDataReady = Boolean(diaryNextQuery.data && diaryHistoryQuery.data);

  return {
    nextToWatch,
    onHold,
    unstarted,
    watchedHistory,
    isInitialLoading,
    isDataReady,
    hasOlderHistory: Boolean(diaryHistoryQuery.hasNextPage),
    isFetchingOlderHistory: diaryHistoryQuery.isFetchingNextPage,
    isFetchOlderHistoryError: diaryHistoryQuery.isFetchNextPageError,
    handleLoadOlderHistory,
    handleToggleWatch,
    rewatchConfirmTarget,
    setRewatchConfirmTarget,
    handleConfirmSingleWatch,
    handleConfirmRewatchSeries,
    quickWatchTarget,
    handleCloseQuickWatch,
    handleConfirmQuickWatch,
  };
};

export default useMobileTVDiaryLogic;
