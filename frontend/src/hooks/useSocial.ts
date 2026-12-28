import { useQuery, useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import type { FriendshipResponse, FriendStatusResponse } from '@/types/social';

export const SOCIAL_STALE_TIME_MS = 3 * 60 * 1000; // 3 minuti (PERF-006)

export const SOCIAL_QUERY_KEYS = {
  all: ['social'] as const,
  friends: ['social', 'friends'] as const,
  pending: ['social', 'pending'] as const,
  sent: ['social', 'sent'] as const,
};

/**
 * Aggiorna immediatamente in cache le liste `friends` e `pending` quando l'utente
 * accetta una richiesta di amicizia (Precisazione 13), poi riallinea con il server.
 */
export function applyAcceptedFriendshipToCache(
  queryClient: QueryClient,
  requesterId: number,
  acceptedFriendship?: FriendshipResponse | null
): void {
  const prevPending =
    queryClient.getQueryData<FriendshipResponse[]>(SOCIAL_QUERY_KEYS.pending) ?? [];
  const matchedPending = prevPending.find(
    (req) => req.requester_id === requesterId || req.addressee_id === requesterId
  );

  queryClient.setQueryData<FriendshipResponse[]>(SOCIAL_QUERY_KEYS.pending, (old = []) =>
    old.filter((req) => req.requester_id !== requesterId && req.addressee_id !== requesterId)
  );

  const normalizedAccepted: FriendshipResponse | null = acceptedFriendship
    ? {
        ...matchedPending,
        ...acceptedFriendship,
        status: 'accepted',
        requester: acceptedFriendship.requester ?? matchedPending?.requester,
        addressee: acceptedFriendship.addressee ?? matchedPending?.addressee,
      }
    : matchedPending
      ? { ...matchedPending, status: 'accepted' }
      : null;

  if (normalizedAccepted) {
    queryClient.setQueryData<FriendshipResponse[]>(SOCIAL_QUERY_KEYS.friends, (old = []) => {
      const exists = old.some(
        (f) =>
          f.id === normalizedAccepted.id ||
          (f.requester_id === normalizedAccepted.requester_id &&
            f.addressee_id === normalizedAccepted.addressee_id)
      );
      if (exists) {
        return old.map((f) => (f.id === normalizedAccepted.id ? normalizedAccepted : f));
      }
      return [normalizedAccepted, ...old];
    });
  }

  void queryClient.invalidateQueries({
    queryKey: SOCIAL_QUERY_KEYS.all,
    refetchType: 'active',
  });
}

export const useSocial = () => {
  const queryClient = useQueryClient();

  const { data: friends = [] as FriendshipResponse[], isLoading: isLoadingFriends } = useQuery<
    FriendshipResponse[]
  >({
    queryKey: SOCIAL_QUERY_KEYS.friends,
    queryFn: async ({ signal }) => {
      const res = await api.get<FriendshipResponse[]>('/social/friends', { signal });
      return Array.isArray(res) ? res : [];
    },
    staleTime: SOCIAL_STALE_TIME_MS,
  });

  const { data: pendingRequests = [] as FriendshipResponse[], isLoading: isLoadingPending } =
    useQuery<FriendshipResponse[]>({
      queryKey: SOCIAL_QUERY_KEYS.pending,
      queryFn: async ({ signal }) => {
        const res = await api.get<FriendshipResponse[]>('/social/friends/pending', { signal });
        return Array.isArray(res) ? res : [];
      },
      staleTime: SOCIAL_STALE_TIME_MS,
    });

  const { data: sentRequests = [] as FriendshipResponse[], isLoading: isLoadingSent } = useQuery<
    FriendshipResponse[]
  >({
    queryKey: SOCIAL_QUERY_KEYS.sent,
    queryFn: async ({ signal }) => {
      const res = await api.get<FriendshipResponse[]>('/social/friends/pending/sent', { signal });
      return Array.isArray(res) ? res : [];
    },
    staleTime: SOCIAL_STALE_TIME_MS,
  });

  const searchUser = useMutation<FriendStatusResponse[], Error, string>({
    mutationFn: async (query: string) =>
      (await api.get<FriendStatusResponse[]>(`/social/search?q=${encodeURIComponent(query)}`)) ||
      [],
  });

  const sendRequest = useMutation<FriendshipResponse | null, Error, number>({
    mutationFn: async (userId: number) => {
      return await api.post<FriendshipResponse>(`/social/friends/request/${userId}`);
    },
    onSuccess: (created) => {
      if (created) {
        queryClient.setQueryData<FriendshipResponse[]>(SOCIAL_QUERY_KEYS.sent, (old = []) => {
          if (old.some((r) => r.id === created.id)) return old;
          return [created, ...old];
        });
      }
      void queryClient.invalidateQueries({
        queryKey: SOCIAL_QUERY_KEYS.all,
        refetchType: 'active',
      });
    },
  });

  const acceptRequest = useMutation<FriendshipResponse | null, Error, number>({
    mutationFn: async (userId: number) => {
      return await api.post<FriendshipResponse>(`/social/friends/accept/${userId}`);
    },
    onSuccess: (accepted, requesterId) => {
      applyAcceptedFriendshipToCache(queryClient, requesterId, accepted ?? null);
    },
  });

  const removeFriendship = useMutation<void, Error, number>({
    mutationFn: async (userId: number) => {
      await api.delete(`/social/friends/${userId}`);
    },
    onSuccess: (_data, otherUserId) => {
      const stripUser = (old: FriendshipResponse[] = []) =>
        old.filter((f) => f.requester_id !== otherUserId && f.addressee_id !== otherUserId);
      queryClient.setQueryData<FriendshipResponse[]>(SOCIAL_QUERY_KEYS.friends, stripUser);
      queryClient.setQueryData<FriendshipResponse[]>(SOCIAL_QUERY_KEYS.pending, stripUser);
      queryClient.setQueryData<FriendshipResponse[]>(SOCIAL_QUERY_KEYS.sent, stripUser);
      void queryClient.invalidateQueries({
        queryKey: SOCIAL_QUERY_KEYS.all,
        refetchType: 'active',
      });
    },
  });

  return {
    friends,
    isLoadingFriends,
    pendingRequests,
    isLoadingPending,
    sentRequests,
    isLoadingSent,
    searchUser,
    sendRequest,
    acceptRequest,
    removeFriendship,
  };
};
