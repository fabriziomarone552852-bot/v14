import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type InfiniteData,
} from '@tanstack/react-query';
import { api } from '@/api/apiService';
import type { NotificationCreate, NotificationResponse } from '@/types/notifications';

export const NOTIFICATIONS_STALE_TIME_MS = 3 * 60 * 1000; // 3 minuti
export const BELL_NOTIFICATIONS_LIMIT = 50;
export const ARCHIVE_NOTIFICATIONS_PAGE_SIZE = 50;

interface NotificationsSnapshot {
  prevAll?: NotificationResponse[];
  prevUnread?: NotificationResponse[];
  prevArchive?: Array<[readonly unknown[], InfiniteData<NotificationResponse[]> | undefined]>;
}

export function flattenUniqueNotifications(
  pages: ReadonlyArray<ReadonlyArray<NotificationResponse>> | undefined
): NotificationResponse[] {
  if (!pages || pages.length === 0) return [];
  const seenIds = new Set<number>();
  const result: NotificationResponse[] = [];
  for (const page of pages) {
    if (!Array.isArray(page)) continue;
    for (const item of page) {
      if (!seenIds.has(item.id)) {
        seenIds.add(item.id);
        result.push(item);
      }
    }
  }
  return result;
}

export const useCreateInteractionMutation = () => {
  const queryClient = useQueryClient();

  return useMutation<NotificationResponse, Error, NotificationCreate>({
    mutationFn: async (payload) => {
      const res = await api.post<NotificationResponse>('/interactions', payload);
      if (!res) throw new Error('No response');
      return res;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['interactions'] });
    },
  });
};

export const useDeleteReviewCommentMutation = () => {
  const queryClient = useQueryClient();

  return useMutation<void, Error, number>({
    mutationFn: async (commentId: number) => {
      await api.delete(`/interactions/comments/${commentId}`);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['interactions'] });
      void queryClient.invalidateQueries({ queryKey: ['trackers'] });
    },
  });
};

export const useReadInteractionMutation = () => {
  const queryClient = useQueryClient();

  return useMutation<NotificationResponse, Error, number, NotificationsSnapshot>({
    mutationFn: async (interactionId: number) => {
      const res = await api.get<NotificationResponse>(`/interactions/${interactionId}`);
      if (!res) throw new Error('No response');
      return res;
    },
    onMutate: async (interactionId) => {
      await queryClient.cancelQueries({ queryKey: ['interactions'] });
      const prevAll = queryClient.getQueryData<NotificationResponse[]>(['interactions', 'all']);
      const prevUnread = queryClient.getQueryData<NotificationResponse[]>(['interactions', 'unread']);
      const prevArchive = queryClient.getQueriesData<InfiniteData<NotificationResponse[]>>({
        queryKey: ['interactions', 'archive'],
      });
      const nowIso = new Date().toISOString();

      if (prevAll) {
        queryClient.setQueryData<NotificationResponse[]>(
          ['interactions', 'all'],
          prevAll.map((item) =>
            item.id === interactionId && !item.read_at ? { ...item, read_at: nowIso } : item
          )
        );
      }
      if (prevUnread) {
        queryClient.setQueryData<NotificationResponse[]>(
          ['interactions', 'unread'],
          prevUnread.filter((item) => item.id !== interactionId)
        );
      }
      queryClient.setQueriesData<InfiniteData<NotificationResponse[]>>(
        { queryKey: ['interactions', 'archive'] },
        (old) =>
          old
            ? {
                ...old,
                pages: old.pages.map((page) =>
                  page.map((item) =>
                    item.id === interactionId && !item.read_at ? { ...item, read_at: nowIso } : item
                  )
                ),
              }
            : old
      );

      return { prevAll, prevUnread, prevArchive };
    },
    onError: (_err, _id, context) => {
      if (context?.prevAll) queryClient.setQueryData(['interactions', 'all'], context.prevAll);
      if (context?.prevUnread) queryClient.setQueryData(['interactions', 'unread'], context.prevUnread);
      if (context?.prevArchive) {
        for (const [key, data] of context.prevArchive) {
          queryClient.setQueryData(key, data);
        }
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ['interactions'] });
    },
  });
};

export const useInfiniteArchiveNotifications = (pageSize: number = ARCHIVE_NOTIFICATIONS_PAGE_SIZE) => {
  return useInfiniteQuery<
    NotificationResponse[],
    Error,
    InfiniteData<NotificationResponse[]>,
    readonly ['interactions', 'archive', number],
    number | undefined
  >({
    queryKey: ['interactions', 'archive', pageSize] as const,
    initialPageParam: undefined,
    queryFn: async ({ pageParam }) => {
      const params: Record<string, number> = { limit: pageSize };
      if (typeof pageParam === 'number' && pageParam > 0) {
        params.before_id = pageParam;
      }
      const res = await api.get<NotificationResponse[]>('/interactions', { params });
      return Array.isArray(res) ? res : [];
    },
    getNextPageParam: (lastPage) => {
      if (!Array.isArray(lastPage) || lastPage.length < pageSize) {
        return undefined;
      }
      return lastPage[lastPage.length - 1]?.id;
    },
    staleTime: NOTIFICATIONS_STALE_TIME_MS,
    refetchOnWindowFocus: false,
  });
};

export const useNotifications = () => {
  const queryClient = useQueryClient();

  const { data: unreadNotifications = [] as NotificationResponse[], isLoading: isLoadingUnread } =
    useQuery<NotificationResponse[]>({
      queryKey: ['interactions', 'unread'],
      queryFn: async () => {
        const res = await api.get<NotificationResponse[]>('/interactions', {
          params: { unread_only: true, limit: BELL_NOTIFICATIONS_LIMIT },
        });
        return Array.isArray(res) ? res : [];
      },
      staleTime: NOTIFICATIONS_STALE_TIME_MS,
      refetchOnWindowFocus: false,
    });

  const {
    data: allNotifications = [] as NotificationResponse[],
    isLoading: isLoadingAll,
    isError: isErrorAll,
  } = useQuery<NotificationResponse[]>({
    queryKey: ['interactions', 'all'],
    queryFn: async () => {
      const res = await api.get<NotificationResponse[]>('/interactions', {
        params: { limit: BELL_NOTIFICATIONS_LIMIT },
      });
      return Array.isArray(res) ? res : [];
    },
    staleTime: NOTIFICATIONS_STALE_TIME_MS,
    refetchOnWindowFocus: false,
  });

  const readInteraction = useReadInteractionMutation();
  const createInteraction = useCreateInteractionMutation();

  const deleteNotification = useMutation<void, Error, number, NotificationsSnapshot>({
    mutationFn: async (interactionId: number) => {
      await api.delete(`/interactions/${interactionId}`);
    },
    onMutate: async (interactionId) => {
      await queryClient.cancelQueries({ queryKey: ['interactions'] });
      const prevAll = queryClient.getQueryData<NotificationResponse[]>(['interactions', 'all']);
      const prevUnread = queryClient.getQueryData<NotificationResponse[]>(['interactions', 'unread']);
      const prevArchive = queryClient.getQueriesData<InfiniteData<NotificationResponse[]>>({
        queryKey: ['interactions', 'archive'],
      });

      if (prevAll) {
        queryClient.setQueryData<NotificationResponse[]>(
          ['interactions', 'all'],
          prevAll.filter((item) => item.id !== interactionId)
        );
      }
      if (prevUnread) {
        queryClient.setQueryData<NotificationResponse[]>(
          ['interactions', 'unread'],
          prevUnread.filter((item) => item.id !== interactionId)
        );
      }
      queryClient.setQueriesData<InfiniteData<NotificationResponse[]>>(
        { queryKey: ['interactions', 'archive'] },
        (old) =>
          old
            ? {
                ...old,
                pages: old.pages.map((page) => page.filter((item) => item.id !== interactionId)),
              }
            : old
      );

      return { prevAll, prevUnread, prevArchive };
    },
    onError: (_err, _id, context) => {
      if (context?.prevAll) queryClient.setQueryData(['interactions', 'all'], context.prevAll);
      if (context?.prevUnread) queryClient.setQueryData(['interactions', 'unread'], context.prevUnread);
      if (context?.prevArchive) {
        for (const [key, data] of context.prevArchive) {
          queryClient.setQueryData(key, data);
        }
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ['interactions'] });
    },
  });

  return {
    unreadNotifications,
    isLoadingUnread,
    allNotifications,
    isLoadingAll,
    isErrorAll,
    readInteraction,
    deleteNotification,
    createInteraction,
  };
};
