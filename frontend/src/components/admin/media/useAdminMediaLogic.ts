// src/components/admin/media/useAdminMediaLogic.ts
import { useState, useMemo, useCallback } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  fetchAdminMediaPlatforms,
  fetchAdminMediaLists,
  fetchAdminMediaQuotes,
} from '@/api/adminMediaApi';
import { fetchSystemUsers, type SystemUserItem } from '@/api/adminApi';
import {
  matchesAdminMediaListSearch,
  matchesAdminMediaQuoteSearch,
  matchesAdminPlatformSearch,
} from './adminMediaUtils';
import { useAdminMediaMutations } from './useAdminMediaMutations';
import type {
  MediaAdminSubTab,
  EnrichedAdminViewingPlatformItem,
  EnrichedAdminMediaListItem,
  EnrichedAdminMediaQuoteItem,
  MediaFeedbackMessage,
} from './types';

export const useAdminMediaLogic = () => {
  const [subTab, setSubTab] = useState<MediaAdminSubTab>('platforms');
  const [selectedUserId, setSelectedUserId] = useState<number | null>(null);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [message, setMessage] = useState<MediaFeedbackMessage | null>(null);

  const [platformDrafts, setPlatformDrafts] = useState<Record<number, { name?: string }>>({});
  const [listDrafts, setListDrafts] = useState<
    Record<number, { name?: string; description?: string; visibility?: string }>
  >({});
  const [quoteDrafts, setQuoteDrafts] = useState<Record<string, { quoteText?: string }>>({});

  const {
    data: rawPlatforms = [],
    isLoading: loadingPlatforms,
    refetch: refetchPlatforms,
  } = useQuery({
    queryKey: ['admin', 'media-platforms'],
    queryFn: fetchAdminMediaPlatforms,
    staleTime: 60_000,
  });

  const {
    data: rawLists = [],
    isLoading: loadingLists,
    refetch: refetchLists,
  } = useQuery({
    queryKey: ['admin', 'media-lists'],
    queryFn: fetchAdminMediaLists,
    staleTime: 60_000,
  });

  const {
    data: rawQuotes = [],
    isLoading: loadingQuotes,
    refetch: refetchQuotes,
  } = useQuery({
    queryKey: ['admin', 'media-quotes'],
    queryFn: fetchAdminMediaQuotes,
    staleTime: 60_000,
  });

  const { data: users = [] } = useQuery<SystemUserItem[]>({
    queryKey: ['admin', 'users'],
    queryFn: fetchSystemUsers,
    staleTime: 120_000,
  });

  const isLoading = loadingPlatforms || loadingLists || loadingQuotes;

  const enrichedPlatforms: EnrichedAdminViewingPlatformItem[] = useMemo(
    () =>
      rawPlatforms.map((p) => {
        const draft = platformDrafts[p.id];
        return { ...p, draftName: draft?.name !== undefined ? draft.name : p.name };
      }),
    [rawPlatforms, platformDrafts]
  );

  const enrichedLists: EnrichedAdminMediaListItem[] = useMemo(
    () =>
      rawLists.map((l) => {
        const draft = listDrafts[l.id];
        return {
          ...l,
          draftName: draft?.name !== undefined ? draft.name : l.name,
          draftDescription:
            draft?.description !== undefined ? draft.description : (l.description ?? ''),
          draftVisibility: draft?.visibility !== undefined ? draft.visibility : l.visibility,
        };
      }),
    [rawLists, listDrafts]
  );

  const enrichedQuotes: EnrichedAdminMediaQuoteItem[] = useMemo(
    () =>
      rawQuotes.map((q) => {
        const draft = quoteDrafts[`${q.media_type}_${q.id}`];
        return {
          ...q,
          draftQuoteText: draft?.quoteText !== undefined ? draft.quoteText : q.quote_text,
        };
      }),
    [rawQuotes, quoteDrafts]
  );

  const filteredPlatforms = useMemo(
    () =>
      enrichedPlatforms.filter(
        (p) =>
          (selectedUserId === null || p.user_id === selectedUserId) &&
          matchesAdminPlatformSearch(p, searchQuery)
      ),
    [enrichedPlatforms, selectedUserId, searchQuery]
  );

  const filteredLists = useMemo(
    () =>
      enrichedLists.filter(
        (l) =>
          (selectedUserId === null || l.user_id === selectedUserId) &&
          matchesAdminMediaListSearch(l, searchQuery)
      ),
    [enrichedLists, selectedUserId, searchQuery]
  );

  const filteredQuotes = useMemo(
    () =>
      enrichedQuotes.filter(
        (quote) =>
          (selectedUserId === null || quote.user_id === selectedUserId) &&
          matchesAdminMediaQuoteSearch(quote, searchQuery)
      ),
    [enrichedQuotes, selectedUserId, searchQuery]
  );

  const showFeedback = useCallback((type: 'success' | 'error', text: string) => {
    setMessage({ type, text });
    setTimeout(() => setMessage(null), 4000);
  }, []);

  const handleDraftPlatformChange = useCallback((id: number, name: string) => {
    setPlatformDrafts((prev) => ({ ...prev, [id]: { ...prev[id], name } }));
  }, []);

  const handleCancelPlatformDraft = useCallback((id: number) => {
    setPlatformDrafts((prev) => {
      const copy = { ...prev };
      delete copy[id];
      return copy;
    });
  }, []);

  const isPlatformDirty = useCallback(
    (id: number) => {
      const draft = platformDrafts[id];
      if (!draft) return false;
      const original = rawPlatforms.find((p) => p.id === id);
      return Boolean(original && draft.name !== undefined && draft.name.trim() !== original.name);
    },
    [platformDrafts, rawPlatforms]
  );

  const handleDraftListChange = useCallback(
    (id: number, field: 'name' | 'description' | 'visibility', value: string) => {
      const original = rawLists.find((l) => l.id === id);
      if (original?.is_text_masked) return;
      setListDrafts((prev) => ({ ...prev, [id]: { ...prev[id], [field]: value } }));
    },
    [rawLists]
  );

  const handleCancelListDraft = useCallback((id: number) => {
    setListDrafts((prev) => {
      const copy = { ...prev };
      delete copy[id];
      return copy;
    });
  }, []);

  const isListDirty = useCallback(
    (id: number) => {
      const draft = listDrafts[id];
      if (!draft) return false;
      const original = rawLists.find((l) => l.id === id);
      if (!original || original.is_text_masked) return false;
      return (
        (draft.name !== undefined && draft.name.trim() !== original.name) ||
        (draft.description !== undefined && draft.description !== (original.description ?? '')) ||
        (draft.visibility !== undefined && draft.visibility !== original.visibility)
      );
    },
    [listDrafts, rawLists]
  );

  const handleDraftQuoteChange = useCallback(
    (mediaType: 'tv' | 'movie', id: number, textVal: string) => {
      const original = rawQuotes.find((q) => q.id === id && q.media_type === mediaType);
      if (original?.is_text_masked) return;
      setQuoteDrafts((prev) => ({ ...prev, [`${mediaType}_${id}`]: { quoteText: textVal } }));
    },
    [rawQuotes]
  );

  const handleCancelQuoteDraft = useCallback((mediaType: 'tv' | 'movie', id: number) => {
    setQuoteDrafts((prev) => {
      const copy = { ...prev };
      delete copy[`${mediaType}_${id}`];
      return copy;
    });
  }, []);

  const isQuoteDirty = useCallback(
    (mediaType: 'tv' | 'movie', id: number) => {
      const draft = quoteDrafts[`${mediaType}_${id}`];
      if (!draft) return false;
      const original = rawQuotes.find((q) => q.id === id && q.media_type === mediaType);
      if (!original || original.is_text_masked) return false;
      return draft.quoteText !== undefined && draft.quoteText.trim() !== original.quote_text;
    },
    [quoteDrafts, rawQuotes]
  );

  const mutations = useAdminMediaMutations({
    showFeedback,
    onCancelPlatformDraft: handleCancelPlatformDraft,
    onCancelListDraft: handleCancelListDraft,
    onCancelQuoteDraft: handleCancelQuoteDraft,
  });

  const refetchAll = useCallback(() => {
    refetchPlatforms();
    refetchLists();
    refetchQuotes();
  }, [refetchPlatforms, refetchLists, refetchQuotes]);

  return {
    subTab,
    setSubTab,
    selectedUserId,
    setSelectedUserId,
    searchQuery,
    setSearchQuery,
    message,
    setMessage,
    isLoading,
    isSaving: mutations.isSaving,
    users,
    filteredPlatforms,
    totalPlatformsCount: rawPlatforms.length,
    handleDraftPlatformChange,
    handleCancelPlatformDraft,
    isPlatformDirty,
    handleSavePlatform: mutations.handleSavePlatform,
    handleDeletePlatform: mutations.handleDeletePlatform,
    filteredLists,
    totalListsCount: rawLists.length,
    handleDraftListChange,
    handleCancelListDraft,
    isListDirty,
    handleSaveList: mutations.handleSaveList,
    handleDeleteList: mutations.handleDeleteList,
    filteredQuotes,
    totalQuotesCount: rawQuotes.length,
    handleDraftQuoteChange,
    handleCancelQuoteDraft,
    isQuoteDirty,
    handleSaveQuote: mutations.handleSaveQuote,
    handleDeleteQuote: mutations.handleDeleteQuote,
    refetchAll,
  };
};
