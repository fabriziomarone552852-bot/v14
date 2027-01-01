// src/hooks/queries/useFriendsSectionQueries.ts
// Hook TanStack Query per la Sezione Amici unificata (Blocco 4D — Film, Serie TV, Puntate, Libri).
import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query';
import { friendsSectionApi } from '@/api/friendsSectionApi';
import { friendsSectionKeys } from './bookKeys';
import type {
  FriendLogLocateResponse,
  FriendMediaDetailPageResponse,
  FriendsMediaType,
  FriendsSectionSummaryResponse,
} from '@/types/friendsSection';

const FRIENDS_SUMMARY_STALE_MS = 1000 * 60 * 3;
const FRIENDS_DETAIL_STALE_MS = 1000 * 60 * 2;

export function useFriendsSectionSummary(
  mediaType: FriendsMediaType,
  targetId: number | null | undefined,
  options?: { enabled?: boolean; limit?: number }
) {
  const queryClient = useQueryClient();
  const isEnabled = Boolean(targetId && targetId > 0) && (options?.enabled ?? true);

  return useQuery<FriendsSectionSummaryResponse>({
    queryKey: friendsSectionKeys.summary(mediaType, targetId),
    queryFn: async ({ signal }) => {
      const res = await friendsSectionApi.getSummary(mediaType, targetId as number, {
        limit: options?.limit,
        signal,
      });
      if (
        res.redirected_from_target_id != null &&
        res.target_id !== targetId
      ) {
        queryClient.setQueryData(
          friendsSectionKeys.summary(mediaType, res.target_id),
          res
        );
      }
      return res;
    },
    enabled: isEnabled,
    staleTime: FRIENDS_SUMMARY_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

export function useFriendSectionDetailInfinite(
  mediaType: FriendsMediaType,
  targetId: number | null | undefined,
  friendId: number | null | undefined,
  options?: {
    enabled?: boolean;
    limit?: number;
    focusLogId?: number | null;
  }
) {
  const isEnabled =
    Boolean(targetId && targetId > 0) &&
    Boolean(friendId && friendId > 0) &&
    (options?.enabled ?? false);

  return useInfiniteQuery<FriendMediaDetailPageResponse>({
    queryKey: friendsSectionKeys.detail(
      mediaType,
      targetId,
      friendId,
      options?.focusLogId ?? null
    ),
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam, signal }) =>
      friendsSectionApi.getFriendDetailPage(
        mediaType,
        targetId as number,
        friendId as number,
        {
          cursor: typeof pageParam === 'string' ? pageParam : null,
          limit: options?.limit ?? 20,
          focusLogId: typeof pageParam === 'string' ? null : (options?.focusLogId ?? null),
          signal,
        }
      ),
    getNextPageParam: (lastPage) =>
      lastPage.has_more && lastPage.next_cursor ? lastPage.next_cursor : undefined,
    enabled: isEnabled,
    staleTime: FRIENDS_DETAIL_STALE_MS,
    refetchOnWindowFocus: false,
  });
}

export function useFriendLocateLog(
  mediaType: FriendsMediaType,
  targetId: number | null | undefined,
  logId: number | null | undefined,
  options?: { enabled?: boolean }
) {
  const isEnabled =
    Boolean(targetId && targetId > 0) &&
    Boolean(logId && logId > 0) &&
    (options?.enabled ?? false);

  return useQuery<FriendLogLocateResponse>({
    queryKey: friendsSectionKeys.locateLog(mediaType, targetId, logId),
    queryFn: ({ signal }) =>
      friendsSectionApi.locateLog(mediaType, targetId as number, logId as number, { signal }),
    enabled: isEnabled,
    staleTime: 0,
    refetchOnWindowFocus: false,
  });
}
