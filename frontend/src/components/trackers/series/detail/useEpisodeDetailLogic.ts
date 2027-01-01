// src/components/trackers/series/detail/useEpisodeDetailLogic.ts
import { useState, useMemo, useEffect, useCallback, useRef } from 'react';
import type {
  TMDBEpisode,
  TMDBSeries,
  UserEpisodeLog,
  UnifiedReviewData,
  SeriesQuote,
} from '@/types/trackers';
import { useFriendsEpisodeReviews, useTVPlatforms } from '@/hooks/queries/useTrackersQueries';
import { useTrackersMutations } from '@/hooks/mutations/useTrackersMutations';
import type { EpisodeLogMutationPayload } from '@/hooks/mutations/useEpisodeLogMutations';
import { useConfirm } from '@/context/ConfirmContext';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { extractApiErrorMessage } from '@/utils/apiErrorUtils';
import { buildUnifiedPlatforms } from '@/components/trackers/shared/platformUtils';
import { useUnifiedFriendsSection } from '@/components/trackers/shared/detail/useUnifiedFriendsSection';
import { mapFriendLogEntryToUnifiedReview } from '@/components/trackers/shared/detail/friendSectionAdapter';
import { toLocalIsoDate, resolveEpisodeWatchedAtOnSave } from '@/utils/reviewDateUtils';
import {
  getTodayIsoDate,
  computeMyEpisodeAverage,
  computeFriendsEpisodeAverage,
  getEpisodeImagePlaceholder,
} from './episodeDetailUtils';
import { useEpisodeReviewComments } from './useEpisodeReviewComments';

export type EpisodeViewState =
  | 'main'
  | 'reviews'
  | 'form'
  | 'friends_reviews'
  | 'friend_detail'
  | 'quotes'
  | 'review_detail';

interface UseEpisodeDetailLogicProps {
  episode: TMDBEpisode;
  tmdbSeries?: TMDBSeries;
  logs: UserEpisodeLog[];
  isHistoricMode?: boolean;
  initialView?: EpisodeViewState;
  initialReviewLogId?: number;
  useUnifiedFriends?: boolean;
}

export const useEpisodeDetailLogic = ({
  episode,
  tmdbSeries,
  logs,
  isHistoricMode = false,
  initialView = 'main',
  initialReviewLogId,
  useUnifiedFriends = false,
}: UseEpisodeDetailLogicProps) => {
  const [view, setView] = useState<EpisodeViewState>(initialView);
  const [selectedFriendId, setSelectedFriendId] = useState<string | null>(null);
  const [selectedReview, setSelectedReview] = useState<UnifiedReviewData | null>(null);

  const ownMatchForNotification = useMemo(
    () => (initialReviewLogId ? logs.find((l) => l.id === initialReviewLogId) ?? null : null),
    [initialReviewLogId, logs]
  );

  const { data: friendsLogsData = [] } = useFriendsEpisodeReviews(
    episode.id,
    !useUnifiedFriends
  );

  const friendsSection = useUnifiedFriendsSection({
    mediaType: 'episode',
    targetId: episode.id,
    selectedFriendId,
    isDetailViewActive: view === 'friend_detail' || view === 'review_detail',
    unresolvedNotificationLogId:
      useUnifiedFriends && initialReviewLogId && !ownMatchForNotification
        ? initialReviewLogId
        : null,
    enabledSummary: useUnifiedFriends && episode.id > 0,
  });

  useEffect(() => {
    if (!initialReviewLogId || ownMatchForNotification) return;
    const loc = friendsSection.locateResult;
    if (loc && loc.accessible && loc.log && loc.friend_id) {
      setSelectedFriendId(String(loc.friend_id));
      setSelectedReview(
        mapFriendLogEntryToUnifiedReview({
          entry: loc.log,
          friendName: loc.friend_name || 'Amico',
          friendAvatar: loc.friend_avatar,
          mediaType: 'episode',
        })
      );
      setView('review_detail');
    }
  }, [initialReviewLogId, ownMatchForNotification, friendsSection.locateResult]);

  const { data: dbPlatforms = [] } = useTVPlatforms();
  const { confirm } = useConfirm();

  const {
    toggleEpisodeWatched,
    addEpisodeLog,
    updateEpisodeLog,
    deleteEpisodeLog,
    addQuote,
    updateQuote,
    deleteQuote,
  } = useTrackersMutations();

  const { commentMentions, handleSendComment } = useEpisodeReviewComments({
    view,
    setView,
    selectedReview,
    setSelectedReview,
    logs,
    friendEntries: friendsSection.friendEntries,
    initialReviewLogId,
  });

  // Stato form recensione episodio
  const [editingLogId, setEditingLogId] = useState<number | null>(null);
  const [rating, setRating] = useState<number>(0);
  const [review, setReview] = useState<string>('');
  const [visibility, setVisibility] = useState<string>('friends_only');
  const [platform, setPlatform] = useState<string>('');
  const [isDropdownOpen, setIsDropdownOpen] = useState<boolean>(false);
  const [isDatePickerOpen, setIsDatePickerOpen] = useState<boolean>(false);
  const [reviewDate, setReviewDate] = useState<string>(getTodayIsoDate);
  const [initialReviewDate, setInitialReviewDate] = useState<string>('');

  const allPlatforms = useMemo(() => buildUnifiedPlatforms(dbPlatforms), [dbPlatforms]);
  const myAverage = useMemo(() => computeMyEpisodeAverage(logs), [logs]);
  const friendsAverage = useMemo(
    () =>
      useUnifiedFriends
        ? friendsSection.friendsAverageStars
        : computeFriendsEpisodeAverage(friendsLogsData),
    [useUnifiedFriends, friendsSection.friendsAverageStars, friendsLogsData]
  );
  const tmdbValue = typeof episode.vote_average === 'number' ? episode.vote_average / 2 : null;
  const imagePlaceholder = useMemo(
    () => getEpisodeImagePlaceholder(episode, tmdbSeries),
    [episode, tmdbSeries]
  );

  const openNewReview = useCallback(() => {
    setEditingLogId(null);
    setRating(0);
    setReview('');
    setVisibility('friends_only');
    setPlatform('');
    setInitialReviewDate('');
    setReviewDate(getTodayIsoDate());
    setView('form');
  }, []);

  const openEditReview = useCallback((log: UserEpisodeLog) => {
    const localDate = toLocalIsoDate(log.watched_at);
    setEditingLogId(log.id);
    setRating((log.rating || 0) / 2);
    setReview(log.notes || '');
    setVisibility(log.review_visibility || 'friends_only');
    setPlatform(log.viewing_platform_name || '');
    setInitialReviewDate(localDate);
    setReviewDate(localDate);
    setView('form');
  }, []);

  const handleDeleteLog = useCallback(
    (logId: number) => {
      confirm({
        title: 'Elimina recensione',
        message: 'Vuoi davvero eliminare questa recensione?',
        confirmText: 'Elimina',
        isDestructive: true,
        onConfirm: () => {
          deleteEpisodeLog(logId);
          setView('reviews');
          setSelectedReview(null);
        },
      });
    },
    [confirm, deleteEpisodeLog]
  );

  const handleSave = useCallback(() => {
    const payloadRating = rating > 0 ? Math.round(rating * 2) : null;
    const watchedAtDecision = resolveEpisodeWatchedAtOnSave({
      isEditing: Boolean(editingLogId),
      reviewDate,
      initialReviewDate,
      todayIsoDate: getTodayIsoDate(),
    });
    const payload: EpisodeLogMutationPayload = {
      rating: payloadRating,
      notes: review,
      review_visibility: visibility,
      viewing_platform_name: platform || null,
      ...(watchedAtDecision.includeField ? { watched_at: watchedAtDecision.value } : {}),
    };

    if (editingLogId) {
      updateEpisodeLog({ log_id: editingLogId, payload });
    } else {
      addEpisodeLog({ episode_id: episode.id, payload });
    }
    setView('reviews');
  }, [
    editingLogId,
    updateEpisodeLog,
    rating,
    review,
    visibility,
    platform,
    reviewDate,
    initialReviewDate,
    addEpisodeLog,
    episode.id,
  ]);

  // Stato ottimistico locale per Watch Count e Citazioni (0ms di latenza visiva)
  const serverWatchCount = episode.watch_count ?? (logs.length > 0 ? logs.length : 0);
  const [optimisticWatchCount, setOptimisticWatchCount] = useState<number>(serverWatchCount);
  const [localQuotes, setLocalQuotes] = useState<SeriesQuote[]>(episode.quotes || []);
  const savingQuoteRef = useRef(false);

  useEffect(() => {
    const count = episode.watch_count ?? (logs.length > 0 ? logs.length : 0);
    setOptimisticWatchCount(count);
  }, [episode.watch_count, logs.length]);

  useEffect(() => {
    if (episode.quotes) {
      setLocalQuotes(episode.quotes);
    }
  }, [episode.quotes]);

  const handleToggleWatched = useCallback(() => {
    const isCurrentlyWatched = optimisticWatchCount > 0;
    const nextWatched = !isCurrentlyWatched;
    setOptimisticWatchCount(nextWatched ? Math.max(1, optimisticWatchCount + 1) : 0);
    toggleEpisodeWatched({
      episode_id: episode.id,
      watched: nextWatched,
      is_historic: nextWatched ? isHistoricMode : undefined,
    });
  }, [optimisticWatchCount, toggleEpisodeWatched, episode.id, isHistoricMode]);

  const handleSaveQuote = useCallback(
    (text: string, quoteId?: number | null) => {
      if (savingQuoteRef.current) return;
      const clean = text.trim();
      if (!clean) return;
      savingQuoteRef.current = true;
      const previousQuotes = localQuotes;

      if (quoteId) {
        setLocalQuotes((prev) =>
          prev.map((q) => (q.id === quoteId ? { ...q, quote_text: clean } : q))
        );
        updateQuote(
          { quote_id: quoteId, payload: { quote_text: clean } },
          {
            onError: (err: unknown) => {
              setLocalQuotes(previousQuotes);
              showTrackerToast(
                extractApiErrorMessage(err, 'Impossibile modificare la citazione.'),
                'warning'
              );
            },
            onSettled: () => {
              savingQuoteRef.current = false;
            },
          }
        );
      } else {
        const tempQuote: SeriesQuote = {
          id: -Date.now(),
          episode_id: episode.id,
          quote_text: clean,
          created_at: new Date().toISOString(),
          series_title: tmdbSeries?.title || '',
          season_number: episode.season_number,
          episode_number: episode.episode_number,
          series_poster_path: tmdbSeries?.poster_path || null,
        };
        setLocalQuotes((prev) => [tempQuote, ...prev]);
        addQuote(
          { episode_id: episode.id, quote_text: clean },
          {
            onError: (err: unknown) => {
              setLocalQuotes(previousQuotes);
              showTrackerToast(
                extractApiErrorMessage(err, 'Impossibile salvare la citazione.'),
                'warning'
              );
            },
            onSettled: () => {
              savingQuoteRef.current = false;
            },
          }
        );
      }
    },
    [
      addQuote,
      episode.episode_number,
      episode.id,
      episode.season_number,
      localQuotes,
      tmdbSeries?.poster_path,
      tmdbSeries?.title,
      updateQuote,
    ]
  );

  const handleDeleteQuote = useCallback(
    (quoteId: number) => {
      const previousQuotes = localQuotes;
      setLocalQuotes((prev) => prev.filter((q) => q.id !== quoteId));
      deleteQuote(quoteId, {
        onError: (err: unknown) => {
          setLocalQuotes(previousQuotes);
          showTrackerToast(
            extractApiErrorMessage(err, 'Impossibile eliminare la citazione.'),
            'warning'
          );
        },
      });
    },
    [deleteQuote, localQuotes]
  );

  return {
    view,
    setView,
    selectedFriendId,
    setSelectedFriendId,
    selectedReview,
    setSelectedReview,
    editingLogId,
    rating,
    setRating,
    review,
    setReview,
    visibility,
    setVisibility,
    platform,
    setPlatform,
    allPlatforms,
    reviewDate,
    setReviewDate,
    isDropdownOpen,
    setIsDropdownOpen,
    isDatePickerOpen,
    setIsDatePickerOpen,
    myAverage,
    friendsAverage,
    tmdbValue,
    imagePlaceholder,
    friendsLogsData,
    friendsSection,
    openNewReview,
    openEditReview,
    handleDeleteLog,
    handleSave,
    handleToggleWatched,
    handleSaveQuote,
    handleDeleteQuote,
    optimisticWatchCount,
    isWatched: optimisticWatchCount > 0,
    quotes: localQuotes,
    commentMentions,
    handleSendComment,
  };
};
