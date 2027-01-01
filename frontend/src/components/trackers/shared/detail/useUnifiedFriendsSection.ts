// src/components/trackers/shared/detail/useUnifiedFriendsSection.ts
// Hook condiviso per la Sezione Amici unificata (Blocco 4D / 7B-3) su Film, Serie TV, Puntate e Libri:
// - Livello 1 (`useFriendsSectionSummary`) + media AMICI a peso uguale per amico
// - Livello 2 on-demand paginato a cursore (`useFriendSectionDetailInfinite`)
// - Risoluzione `initialReviewLogId` da notifica commento con fallback pulito se non più accessibile
import { useMemo } from 'react';
import {
  useFriendLocateLog,
  useFriendSectionDetailInfinite,
  useFriendsSectionSummary,
} from '@/hooks/queries/useFriendsSectionQueries';
import type {
  FriendMediaDetailPageResponse,
  FriendMediaLogEntry,
  FriendMediaSummaryItem,
  FriendsMediaType,
} from '@/types/friendsSection';
import { buildFriendDetailSubtitle } from './friendSectionAdapter';

export interface UseUnifiedFriendsSectionParams {
  mediaType: FriendsMediaType;
  targetId: number | null | undefined;
  selectedFriendId: string | null;
  isDetailViewActive: boolean;
  /** `log_id` arrivato da una notifica, se NON già risolto tra i propri log personali */
  unresolvedNotificationLogId?: number | null;
  enabledSummary?: boolean;
}

export function useUnifiedFriendsSection({
  mediaType,
  targetId,
  selectedFriendId,
  isDetailViewActive,
  unresolvedNotificationLogId = null,
  enabledSummary = true,
}: UseUnifiedFriendsSectionParams) {
  const numericFriendId = selectedFriendId ? Number(selectedFriendId) : null;
  const validFriendId =
    numericFriendId !== null && Number.isFinite(numericFriendId) && numericFriendId > 0
      ? numericFriendId
      : null;

  const summaryQuery = useFriendsSectionSummary(mediaType, targetId, {
    enabled: enabledSummary,
  });

  const locateQuery = useFriendLocateLog(mediaType, targetId, unresolvedNotificationLogId, {
    enabled: Boolean(unresolvedNotificationLogId && unresolvedNotificationLogId > 0),
  });

  const detailQuery = useFriendSectionDetailInfinite(mediaType, targetId, validFriendId, {
    enabled: isDetailViewActive && Boolean(validFriendId),
    limit: 20,
    focusLogId: unresolvedNotificationLogId ?? null,
  });

  const friends: ReadonlyArray<FriendMediaSummaryItem> = useMemo(
    () => summaryQuery.data?.friends ?? [],
    [summaryQuery.data?.friends]
  );

  const selectedFriendSummary = useMemo(
    () => friends.find((f) => f.friend_id === validFriendId) ?? null,
    [friends, validFriendId]
  );

  const firstDetailPage: FriendMediaDetailPageResponse | null =
    detailQuery.data?.pages?.[0] ?? null;

  const friendEntries: FriendMediaLogEntry[] = useMemo(() => {
    const pages = detailQuery.data?.pages;
    if (!pages || pages.length === 0) return [];
    const seen = new Set<number>();
    const out: FriendMediaLogEntry[] = [];
    for (const page of pages) {
      if (page.focused_log && !seen.has(page.focused_log.log_id)) {
        seen.add(page.focused_log.log_id);
        out.push(page.focused_log);
      }
      for (const item of page.items) {
        if (!seen.has(item.log_id)) {
          seen.add(item.log_id);
          out.push(item);
        }
      }
    }
    return out;
  }, [detailQuery.data?.pages]);

  const friendName =
    firstDetailPage?.friend_name ??
    selectedFriendSummary?.friend_name ??
    locateQuery.data?.friend_name ??
    '';

  const friendAvatar =
    firstDetailPage?.friend_avatar ??
    selectedFriendSummary?.friend_avatar ??
    locateQuery.data?.friend_avatar ??
    null;

  const friendSubtitle = useMemo(() => {
    if (firstDetailPage) {
      return buildFriendDetailSubtitle(firstDetailPage);
    }
    if (!selectedFriendSummary) return null;
    return buildFriendDetailSubtitle({
      media_type: mediaType,
      activity_label: selectedFriendSummary.activity_label,
      reviews_label: selectedFriendSummary.reviews_label,
      display_stars: selectedFriendSummary.display_stars,
      ratings_count: selectedFriendSummary.ratings_count,
    });
  }, [firstDetailPage, selectedFriendSummary, mediaType]);

  // Riquadro "AMICI" in alto: media delle medie (ogni amico pesa una volta, mai 0 per nessun voto)
  const friendsAverageStars: number | null =
    summaryQuery.data?.friends_rounded_half_stars ??
    summaryQuery.data?.friends_average_stars ??
    null;

  const friendsDisplayStars: string | null =
    summaryQuery.data?.friends_display_stars ?? null;

  const inaccessibleNotice: string | null =
    unresolvedNotificationLogId &&
    locateQuery.data &&
    !locateQuery.data.accessible &&
    !locateQuery.data.is_mine
      ? locateQuery.data.message || 'Questa recensione non è più disponibile.'
      : null;

  return {
    summary: summaryQuery.data ?? null,
    friends,
    friendsCount: summaryQuery.data?.friends_count ?? 0,
    friendsAverageStars,
    friendsDisplayStars,
    isLoadingSummary: summaryQuery.isLoading,
    hasSummaryError: summaryQuery.isError,
    refetchSummary: () => {
      void summaryQuery.refetch();
    },
    detailPage: firstDetailPage,
    friendEntries,
    friendName,
    friendAvatar,
    friendSubtitle,
    isLoadingDetail: detailQuery.isLoading,
    hasDetailError: detailQuery.isError,
    refetchDetail: () => {
      void detailQuery.refetch();
    },
    hasMoreDetail: Boolean(detailQuery.hasNextPage),
    isFetchingMoreDetail: detailQuery.isFetchingNextPage,
    fetchMoreDetail: () => {
      if (detailQuery.hasNextPage && !detailQuery.isFetchingNextPage) {
        void detailQuery.fetchNextPage();
      }
    },
    locateResult: locateQuery.data ?? null,
    isLocatingLog: locateQuery.isLoading,
    inaccessibleNotice,
  };
}
