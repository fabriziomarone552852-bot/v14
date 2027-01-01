// src/components/trackers/books/detail/useBookQuotesState.ts
// Stato e CRUD delle citazioni di un libro (con pagina facoltativa) estratti da useBookReviewTabLogic.
import { useCallback, useState } from 'react';
import { useConfirm } from '@/context/ConfirmContext';
import { useBookMutations } from '@/hooks/mutations/useBookMutations';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { extractApiErrorMessage } from '@/utils/apiErrorUtils';
import type { BookQuoteDetailItem } from '@/types/books';

export function useBookQuotesState(workId: number) {
  const { confirm } = useConfirm();
  const mutations = useBookMutations();

  const [isAddingQuote, setIsAddingQuote] = useState(false);
  const [editingQuoteId, setEditingQuoteId] = useState<number | null>(null);
  const [newQuoteText, setNewQuoteText] = useState('');
  const [newQuotePage, setNewQuotePage] = useState('');
  const [isSavingQuote, setIsSavingQuote] = useState(false);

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
    const clean = newQuoteText.trim();
    if (!clean) return;
    const parsedPage = newQuotePage.trim() ? Number(newQuotePage.trim()) : null;
    const validPage =
      parsedPage !== null && Number.isInteger(parsedPage) && parsedPage > 0 ? parsedPage : null;
    setIsSavingQuote(true);
    try {
      if (editingQuoteId) {
        await mutations.updateQuoteAsync({
          quoteId: editingQuoteId,
          payload: { quote_text: clean, page_number: validPage },
        });
      } else {
        await mutations.createQuoteAsync({
          workId,
          payload: { quote_text: clean, page_number: validPage },
        });
      }
      handleCancelQuote();
    } catch (err: unknown) {
      showTrackerToast(extractApiErrorMessage(err, 'Impossibile salvare la citazione.'), 'warning');
    } finally {
      setIsSavingQuote(false);
    }
  }, [newQuoteText, newQuotePage, editingQuoteId, mutations, workId, handleCancelQuote]);

  const handleDeleteQuote = useCallback(
    (quoteId: number) => {
      confirm({
        title: 'Elimina citazione',
        message: 'Vuoi eliminare questa citazione dal libro?',
        confirmText: 'Elimina',
        isDestructive: true,
        onConfirm: async () => {
          try {
            await mutations.deleteQuoteAsync(quoteId);
          } catch (err: unknown) {
            showTrackerToast(
              extractApiErrorMessage(err, 'Impossibile eliminare la citazione.'),
              'warning'
            );
          }
        },
      });
    },
    [confirm, mutations]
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
