// src/components/trackers/books/detail/useBookReviewQuotes.ts
import { useState, useEffect, useCallback } from 'react';
import type { BookQuote } from '@/types/books';
import { useBookMutations } from '@/hooks/mutations/useBookMutations';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';

interface UseBookReviewQuotesProps {
  bookId: number;
  initialQuotes: BookQuote[];
  userId?: number;
}

export const useBookReviewQuotes = ({
  bookId,
  initialQuotes,
  userId,
}: UseBookReviewQuotesProps) => {
  const { addQuote, updateQuote, deleteQuote } = useBookMutations();

  const [localQuotes, setLocalQuotes] = useState<BookQuote[]>(initialQuotes);
  useEffect(() => {
    setLocalQuotes(initialQuotes);
  }, [initialQuotes]);

  const [isAddingQuote, setIsAddingQuote] = useState(false);
  const [newQuoteText, setNewQuoteText] = useState('');
  const [newQuotePage, setNewQuotePage] = useState('');
  const [editingQuoteId, setEditingQuoteId] = useState<number | null>(null);

  const handleOpenAddQuote = useCallback(() => {
    setEditingQuoteId(null);
    setNewQuoteText('');
    setNewQuotePage('');
    setIsAddingQuote(true);
  }, []);

  const handleEditQuote = useCallback((quote: BookQuote) => {
    setEditingQuoteId(quote.id);
    setNewQuoteText(quote.quote_text);
    setNewQuotePage(quote.page_number ? String(quote.page_number) : '');
    setIsAddingQuote(true);
  }, []);

  const handleCancelQuote = useCallback(() => {
    setEditingQuoteId(null);
    setNewQuoteText('');
    setNewQuotePage('');
    setIsAddingQuote(false);
  }, []);

  const handleSaveQuote = useCallback(() => {
    const text = newQuoteText.trim();
    if (!text) return;
    const pageNum = newQuotePage.trim() ? parseInt(newQuotePage, 10) || null : null;

    if (editingQuoteId) {
      const qId = editingQuoteId;
      setLocalQuotes((prev) =>
        prev.map((q) => (q.id === qId ? { ...q, quote_text: text, page_number: pageNum } : q))
      );
      updateQuote(
        { quoteId: qId, quote_text: text, page_number: pageNum },
        { onSuccess: () => showTrackerToast('Citazione modificata!', 'success') }
      );
    } else {
      const tempQuote: BookQuote = {
        id: Date.now(),
        user_id: userId || 0,
        book_id: bookId,
        quote_text: text,
        page_number: pageNum,
        created_at: new Date().toISOString(),
      };
      setLocalQuotes((prev) => [tempQuote, ...prev]);
      addQuote(
        { bookId, quote_text: text, page_number: pageNum },
        { onSuccess: () => showTrackerToast('Citazione aggiunta!', 'success') }
      );
    }

    setNewQuoteText('');
    setNewQuotePage('');
    setEditingQuoteId(null);
    setIsAddingQuote(false);
  }, [addQuote, bookId, editingQuoteId, newQuotePage, newQuoteText, updateQuote, userId]);

  const handleDeleteQuote = useCallback(
    (quoteId: number) => {
      setLocalQuotes((prev) => prev.filter((q) => q.id !== quoteId));
      if (editingQuoteId === quoteId) {
        setEditingQuoteId(null);
        setNewQuoteText('');
        setNewQuotePage('');
        setIsAddingQuote(false);
      }
      deleteQuote(quoteId, {
        onSuccess: () => showTrackerToast('Citazione rimossa', 'info'),
      });
    },
    [deleteQuote, editingQuoteId]
  );

  return {
    quotes: localQuotes,
    isAddingQuote,
    setIsAddingQuote,
    newQuoteText,
    setNewQuoteText,
    newQuotePage,
    setNewQuotePage,
    editingQuoteId,
    handleOpenAddQuote,
    handleEditQuote,
    handleCancelQuote,
    handleSaveQuote,
    handleDeleteQuote,
  };
};
