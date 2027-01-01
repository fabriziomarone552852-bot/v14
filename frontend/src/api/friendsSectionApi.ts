// src/api/friendsSectionApi.ts
// Client HTTP tipizzato per la Sezione Amici unificata (Blocco 4D — Film, Serie TV, Puntate, Libri).
import { api } from './apiService';
import type {
  FriendLogLocateResponse,
  FriendMediaDetailPageResponse,
  FriendsMediaType,
  FriendsSectionSummaryResponse,
} from '@/types/friendsSection';

export const friendsSectionApi = {
  getSummary: async (
    mediaType: FriendsMediaType,
    targetId: number,
    options?: { limit?: number; signal?: AbortSignal }
  ): Promise<FriendsSectionSummaryResponse> => {
    const params = new URLSearchParams();
    if (options?.limit != null) params.set('limit', String(options.limit));
    const qs = params.toString();
    const res = await api.get<FriendsSectionSummaryResponse>(
      `/trackers/friends/${mediaType}/${targetId}${qs ? `?${qs}` : ''}`,
      { signal: options?.signal }
    );
    if (!res) {
      throw new Error('Impossibile caricare il riepilogo amici.');
    }
    return res;
  },

  getFriendDetailPage: async (
    mediaType: FriendsMediaType,
    targetId: number,
    friendId: number,
    options?: {
      cursor?: string | null;
      limit?: number;
      focusLogId?: number | null;
      signal?: AbortSignal;
    }
  ): Promise<FriendMediaDetailPageResponse> => {
    const params = new URLSearchParams();
    if (options?.cursor) params.set('cursor', options.cursor);
    if (options?.limit != null) params.set('limit', String(options.limit));
    if (options?.focusLogId != null) params.set('focus_log_id', String(options.focusLogId));
    const qs = params.toString();
    const res = await api.get<FriendMediaDetailPageResponse>(
      `/trackers/friends/${mediaType}/${targetId}/${friendId}${qs ? `?${qs}` : ''}`,
      { signal: options?.signal }
    );
    if (!res) {
      throw new Error("Impossibile caricare il dettaglio dell'amico.");
    }
    return res;
  },

  locateLog: async (
    mediaType: FriendsMediaType,
    targetId: number,
    logId: number,
    options?: { signal?: AbortSignal }
  ): Promise<FriendLogLocateResponse> => {
    const res = await api.get<FriendLogLocateResponse>(
      `/trackers/friends/${mediaType}/${targetId}/locate-log/${logId}`,
      { signal: options?.signal }
    );
    if (!res) {
      throw new Error('Impossibile verificare la recensione richiesta.');
    }
    return res;
  },
};
