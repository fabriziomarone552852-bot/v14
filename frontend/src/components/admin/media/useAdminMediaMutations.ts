// src/components/admin/media/useAdminMediaMutations.ts
import { useCallback } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  updateAdminMediaPlatform,
  deleteAdminMediaPlatform,
  updateAdminMediaList,
  deleteAdminMediaList,
  updateAdminMediaQuote,
  deleteAdminMediaQuote,
  type AdminMediaListUpdatePayload,
  type AdminMediaQuoteUpdatePayload,
} from '@/api/adminMediaApi';
import { useConfirm } from '@/context/ConfirmContext';
import { extractErrorMessage } from '@/utils/errorUtils';
import { formatAdminSingleDeleteLabel } from '../common/adminGridUtils';
import {
  buildAdminMediaListUpdatePayload,
  buildAdminMediaQuoteUpdatePayload,
} from './adminMediaUtils';
import type {
  EnrichedAdminMediaListItem,
  EnrichedAdminMediaQuoteItem,
  EnrichedAdminViewingPlatformItem,
} from './types';

interface UseAdminMediaMutationsParams {
  showFeedback: (type: 'success' | 'error', text: string) => void;
  onCancelPlatformDraft: (id: number) => void;
  onCancelListDraft: (id: number) => void;
  onCancelQuoteDraft: (mediaType: 'tv' | 'movie', id: number) => void;
}

export function useAdminMediaMutations({
  showFeedback,
  onCancelPlatformDraft,
  onCancelListDraft,
  onCancelQuoteDraft,
}: UseAdminMediaMutationsParams) {
  const queryClient = useQueryClient();
  const { confirm } = useConfirm();

  const updatePlatformMutation = useMutation({
    mutationFn: ({ id, name }: { id: number; name: string }) =>
      updateAdminMediaPlatform(id, { name }),
    onSuccess: (updated) => {
      showFeedback('success', `Piattaforma #${updated.id} "${updated.name}" aggiornata.`);
      onCancelPlatformDraft(updated.id);
      queryClient.invalidateQueries({ queryKey: ['admin', 'media-platforms'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'platforms'] });
    },
    onError: (err: unknown) => {
      showFeedback('error', extractErrorMessage(err, 'Errore nel salvataggio piattaforma.'));
    },
  });

  const deletePlatformMutation = useMutation({
    mutationFn: (id: number) => deleteAdminMediaPlatform(id),
    onSuccess: (_, id) => {
      showFeedback('success', `Piattaforma #${id} eliminata con successo.`);
      onCancelPlatformDraft(id);
      queryClient.invalidateQueries({ queryKey: ['admin', 'media-platforms'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'platforms'] });
    },
    onError: (err: unknown) => {
      showFeedback('error', extractErrorMessage(err, "Errore nell'eliminazione piattaforma."));
    },
  });

  const updateListMutation = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: AdminMediaListUpdatePayload }) =>
      updateAdminMediaList(id, payload),
    onSuccess: (updated) => {
      showFeedback(
        'success',
        updated.is_text_masked
          ? `Lista #${updated.id} salvata.`
          : `Lista #${updated.id} "${updated.name}" salvata.`
      );
      onCancelListDraft(updated.id);
      queryClient.invalidateQueries({ queryKey: ['admin', 'media-lists'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'media-lists'] });
    },
    onError: (err: unknown) => {
      showFeedback('error', extractErrorMessage(err, 'Errore nel salvataggio lista.'));
    },
  });

  const deleteListMutation = useMutation({
    mutationFn: (id: number) => deleteAdminMediaList(id),
    onSuccess: (_, id) => {
      showFeedback('success', `Lista #${id} eliminata con successo.`);
      onCancelListDraft(id);
      queryClient.invalidateQueries({ queryKey: ['admin', 'media-lists'] });
      queryClient.invalidateQueries({ queryKey: ['trackers', 'media-lists'] });
    },
    onError: (err: unknown) => {
      showFeedback('error', extractErrorMessage(err, "Errore nell'eliminazione lista."));
    },
  });

  const updateQuoteMutation = useMutation({
    mutationFn: ({
      mediaType,
      id,
      payload,
    }: {
      mediaType: 'tv' | 'movie';
      id: number;
      payload: AdminMediaQuoteUpdatePayload;
    }) => updateAdminMediaQuote(mediaType, id, payload),
    onSuccess: (updated) => {
      showFeedback('success', `Citazione #${updated.id} (${updated.media_type.toUpperCase()}) aggiornata.`);
      onCancelQuoteDraft(updated.media_type, updated.id);
      queryClient.invalidateQueries({ queryKey: ['admin', 'media-quotes'] });
    },
    onError: (err: unknown) => {
      showFeedback('error', extractErrorMessage(err, 'Errore nel salvataggio citazione.'));
    },
  });

  const deleteQuoteMutation = useMutation({
    mutationFn: ({ mediaType, id }: { mediaType: 'tv' | 'movie'; id: number }) =>
      deleteAdminMediaQuote(mediaType, id),
    onSuccess: (_, { mediaType, id }) => {
      showFeedback('success', `Citazione #${id} (${mediaType.toUpperCase()}) eliminata.`);
      onCancelQuoteDraft(mediaType, id);
      queryClient.invalidateQueries({ queryKey: ['admin', 'media-quotes'] });
    },
    onError: (err: unknown) => {
      showFeedback('error', extractErrorMessage(err, "Errore nell'eliminazione citazione."));
    },
  });

  const handleSavePlatform = useCallback(
    (item: EnrichedAdminViewingPlatformItem) => {
      updatePlatformMutation.mutate({
        id: item.id,
        name: (item.draftName || item.name).trim(),
      });
    },
    [updatePlatformMutation]
  );

  const handleDeletePlatform = useCallback(
    (id: number, name: string) => {
      confirm({
        title: 'Elimina piattaforma',
        message: `Sei sicuro di voler eliminare la piattaforma "${name}"? I log associati verranno disassociati.`,
        confirmText: 'Elimina',
        isDestructive: true,
        onConfirm: () => deletePlatformMutation.mutate(id),
      });
    },
    [confirm, deletePlatformMutation]
  );

  const handleSaveList = useCallback(
    (item: EnrichedAdminMediaListItem) => {
      const payload = buildAdminMediaListUpdatePayload(item);
      if (!payload) return;
      updateListMutation.mutate({ id: item.id, payload });
    },
    [updateListMutation]
  );

  const handleDeleteList = useCallback(
    (item: EnrichedAdminMediaListItem) => {
      const label = formatAdminSingleDeleteLabel({
        entitySingular: 'la lista',
        id: item.id,
        title: item.name,
        username: item.username || `User #${item.user_id}`,
        isTextMasked: item.is_text_masked,
      });
      confirm({
        title: 'Elimina lista multimediale',
        message: `Sei sicuro di voler eliminare ${label} e tutti gli elementi al suo interno?`,
        confirmText: 'Elimina',
        isDestructive: true,
        onConfirm: () => deleteListMutation.mutate(item.id),
      });
    },
    [confirm, deleteListMutation]
  );

  const handleSaveQuote = useCallback(
    (item: EnrichedAdminMediaQuoteItem) => {
      const payload = buildAdminMediaQuoteUpdatePayload(item);
      if (!payload) return;
      updateQuoteMutation.mutate({ mediaType: item.media_type, id: item.id, payload });
    },
    [updateQuoteMutation]
  );

  const handleDeleteQuote = useCallback(
    (item: EnrichedAdminMediaQuoteItem) => {
      const ownerLabel = item.username || `User #${item.user_id}`;
      confirm({
        title: 'Elimina citazione',
        message: `Sei sicuro di voler eliminare la citazione #${item.id} (${item.media_type.toUpperCase()}, di ${ownerLabel})?`,
        confirmText: 'Elimina',
        isDestructive: true,
        onConfirm: () => deleteQuoteMutation.mutate({ mediaType: item.media_type, id: item.id }),
      });
    },
    [confirm, deleteQuoteMutation]
  );

  const isSaving =
    updatePlatformMutation.isPending ||
    deletePlatformMutation.isPending ||
    updateListMutation.isPending ||
    deleteListMutation.isPending ||
    updateQuoteMutation.isPending ||
    deleteQuoteMutation.isPending;

  return {
    isSaving,
    handleSavePlatform,
    handleDeletePlatform,
    handleSaveList,
    handleDeleteList,
    handleSaveQuote,
    handleDeleteQuote,
  };
}
