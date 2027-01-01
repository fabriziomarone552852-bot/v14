// src/components/trackers/books/detail/useBookQuotesState.ts
// Stato e CRUD ottimistici (0ms) delle citazioni di un libro (con pagina facoltativa):
// chiusura immediata della riga di input, anti-doppio-clic e rollback esatto su errore.
import { useCallback, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useConfirm } from '@/context/ConfirmContext';
import { useBookMutations } from '@/hooks/mutations/useBookMutations';
import { bookKeys } from '@/hooks/queries/bookKeys';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { extractApiErrorMessage } from '@/utils/apiErrorUtils';
import type { BookQuoteDetailItem, BookWorkDetailResponse } from '@/types/books';

export function useBookQuotesState(workId: number) {
  const queryClient = useQueryClient();
  const { confirm } = useConfirm();
  const mutations = useBookMutations();

  const [isAddingQuote, setIsAddingQuote] = useState(false);
  const [editingQuoteId, setEditingQuoteId] = useState<number | null>(null);
  const [newQuoteText, setNewQuoteText] = useState('');
  const [newQuotePage, setNewQuotePage] = useState('');
  const [isSavingQuote, setIsSavingQuote] = useState(false);
  const savingQuoteRef = useRef(false);

  const handleOpenAddQuote = useCallback(() => {
    setEditingQuoteId(null);
    setNewQuoteText('');
    setNewQuotePage('');
    setIsAddingQuote(true);
  }, []);

  const handleEditQuote = useCallback((q: BookQuoteDetailItem) => {
    setEditingQuoteId(q.id);
    setNewQuoteText(q.quote_text);
    setNewQuotePage(q.page_number != null ? String(q.page_number) : '');
    setIsAddingQuote(true);
  }, []);

  const handleCancelQuote = useCallback(() => {
    setIsAddingQuote(false);
    setEditingQuoteId(null);
    setNewQuoteText('');
    setNewQuotePage('');
  }, []);

  const handleSaveQuote = useCallback(async () => {
    if (savingQuoteRef.current) return;
    const clean = newQuoteText.trim();
    if (!clean || workId <= 0) return;

    const parsedPage = newQuotePage.trim() ? Number(newQuotePage.trim()) : null;
    const validPage =
      parsedPage !== null && Number.isInteger(parsedPage) && parsedPage > 0 ? parsedPage : null;
    const targetEditId = editingQuoteId;

    savingQuoteRef.current = true;
    setIsSavingQuote(true);

    // Chiusura immediata della riga di input + aggiornamento ottimistico cache 0ms
    handleCancelQuote();
    const detailKey = bookKeys.detail(workId);
    const previousDetail = queryClient.getQueryData<BookWorkDetailResponse>(detailKey);
    const tempId = -Date.now();
    const nowIso = new Date().toISOString();

    queryClient.setQueryData<BookWorkDetailResponse>(detailKey, (old) => {
      if (!old) return old;
      if (targetEditId) {
        return {
          ...old,
          quotes: old.quotes.map((q) =>
            q.id === targetEditId
              ? { ...q, quote_text: clean, page_number: validPage }
              : q
          ),
        };
      }
      const optimisticQuote: BookQuoteDetailItem = {
        id: tempId,
        work_id: workId,
        quote_text: clean,
        page_number: validPage,
        created_at: nowIso,
      };
      return {
        ...old,
        quotes: [optimisticQuote, ...old.quotes],
      };
    });

    try {
      if (targetEditId) {
        await mutations.updateQuoteAsync({
          quoteId: targetEditId,
          payload: { quote_text: clean, page_number: validPage },
        });
      } else {
        await mutations.createQuoteAsync({
          workId,
          payload: { quote_text: clean, page_number: validPage },
        });
      }
    } catch (err: unknown) {
      if (previousDetail !== undefined) {
        queryClient.setQueryData(detailKey, previousDetail);
      } else {
        queryClient.setQueryData<BookWorkDetailResponse>(detailKey, (old) =>
          old ? { ...old, quotes: old.quotes.filter((q) => q.id !== tempId) } : old
        );
      }
      showTrackerToast(extractApiErrorMessage(err, 'Impossibile salvare la citazione.'), 'warning');
    } finally {
      savingQuoteRef.current = false;
      setIsSavingQuote(false);
    }
  }, [newQuoteText, newQuotePage, editingQuoteId, mutations, workId, handleCancelQuote, queryClient]);

  const handleDeleteQuote = useCallback(
    (quoteId: number) => {
      confirm({
        title: 'Elimina citazione',
        message: 'Vuoi eliminare questa citazione dal libro?',
        confirmText: 'Elimina',
        isDestructive: true,
        onConfirm: async () => {
          const detailKey = bookKeys.detail(workId);
          const previousDetail = queryClient.getQueryData<BookWorkDetailResponse>(detailKey);
          queryClient.setQueryData<BookWorkDetailResponse>(detailKey, (old) =>
            old ? { ...old, quotes: old.quotes.filter((q) => q.id !== quoteId) } : old
          );
          if (editingQuoteId === quoteId) {
            handleCancelQuote();
          }
          try {
            await mutations.deleteQuoteAsync(quoteId);
          } catch (err: unknown) {
            if (previousDetail !== undefined) {
              queryClient.setQueryData(detailKey, previousDetail);
            }
            showTrackerToast(
              extractApiErrorMessage(err, 'Impossibile eliminare la citazione.'),
              'warning'
            );
          }
        },
      });
    },
    [confirm, mutations, workId, queryClient, editingQuoteId, handleCancelQuote]
  );

  return {
    isAddingQuote,
    editingQuoteId,
    newQuoteText,
    setNewQuoteText,
    newQuotePage,
    setNewQuotePage,
    isSavingQuote,
    handleOpenAddQuote,
    handleEditQuote,
    handleCancelQuote,
    handleSaveQuote,
    handleDeleteQuote,
  };
}
