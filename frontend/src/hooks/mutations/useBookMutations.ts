// src/hooks/mutations/useBookMutations.ts
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '@/api/apiService';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import {
  BOOKS_QUERY_KEY,
  BOOK_STATS_QUERY_KEY,
  BOOK_FULL_STATS_QUERY_KEY,
  BOOK_QUOTES_QUERY_KEY,
} from '@/hooks/queries/useBookQueries';
import type {
  Book,
  BookLogCreatePayload,
  BookLogUpdatePayload,
  BookManualCreatePayload,
  BookProgressPayload,
  BookQuote,
  BookSearchResult,
  BookStatus,
  BookUpdatePayload,
  BookReadingFormat,
} from '@/types/books';

interface AddBookVariables {
  book_id?: number;
  external_data?: BookSearchResult;
  status?: BookStatus;
  preferred_format?: BookReadingFormat | null;
}

export const useBookMutations = () => {
  const queryClient = useQueryClient();

  const upsertBookInCache = (updated: Book) => {
    queryClient.setQueryData<Book[]>(BOOKS_QUERY_KEY, (old) => {
      if (!old) return [updated];
      const exists = old.some((b) => b.book_id === updated.book_id);
      if (!exists) return [updated, ...old];
      return old.map((b) => (b.book_id === updated.book_id ? updated : b));
    });
    queryClient.setQueryData<Book>(['trackers', 'books', 'detail', updated.book_id], updated);
  };

  const invalidateBookStats = () => {
    queryClient.invalidateQueries({ queryKey: BOOK_STATS_QUERY_KEY });
    queryClient.invalidateQueries({ queryKey: BOOK_FULL_STATS_QUERY_KEY });
  };

  // --- Aggiunta da ricerca esterna / catalogo ---
  const addBookMutation = useMutation({
    mutationFn: async (vars: AddBookVariables) => {
      return await api.post<Book>('/trackers/books', {
        book_id: vars.book_id,
        external_data: vars.external_data
          ? {
              google_books_id: vars.external_data.google_books_id,
              open_library_key: vars.external_data.open_library_key,
              isbn_10: vars.external_data.isbn_10,
              isbn_13: vars.external_data.isbn_13,
              source: vars.external_data.source,
              title: vars.external_data.title,
              subtitle: vars.external_data.subtitle,
              authors: vars.external_data.authors,
              overview: vars.external_data.overview,
              publisher: vars.external_data.publisher,
              published_date: vars.external_data.published_date,
              italy_release_date: vars.external_data.italy_release_date,
              published_year: vars.external_data.published_year,
              page_count: vars.external_data.page_count,
              language: vars.external_data.language,
              genres: vars.external_data.genres,
              cover_url: vars.external_data.cover_url,
              average_rating: vars.external_data.average_rating,
            }
          : undefined,
        status: vars.status ?? 'to_read',
        preferred_format: vars.preferred_format ?? null,
      });
    },
    onSuccess: (created) => {
      if (created) upsertBookInCache(created);
      invalidateBookStats();
    },
    onError: () => {
      showTrackerToast('Errore durante l\'aggiunta del libro.', 'warning');
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
    },
  });

  // --- Creazione manuale libro ---
  const createManualBookMutation = useMutation({
    mutationFn: async (payload: BookManualCreatePayload) => {
      return await api.post<Book>('/trackers/books/manual', payload);
    },
    onSuccess: (created) => {
      if (created) upsertBookInCache(created);
      invalidateBookStats();
    },
    onError: () => {
      showTrackerToast('Errore durante la creazione del libro.', 'warning');
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
    },
  });

  // --- Aggiornamento stato / metadati utente (0ms Optimistic UI) ---
  const updateBookMutation = useMutation({
    mutationFn: async ({ bookId, payload }: { bookId: number; payload: BookUpdatePayload }) => {
      return await api.patch<Book>(`/trackers/books/${bookId}`, payload);
    },
    onMutate: async ({ bookId, payload }) => {
      await queryClient.cancelQueries({ queryKey: BOOKS_QUERY_KEY });
      const previous = queryClient.getQueryData<Book[]>(BOOKS_QUERY_KEY);
      queryClient.setQueryData<Book[]>(BOOKS_QUERY_KEY, (old) => {
        if (!old) return old;
        return old.map((b) => {
          if (b.book_id !== bookId) return b;
          const nextFormat = payload.preferred_format !== undefined ? payload.preferred_format : b.preferred_format;
          const nextOverride =
            payload.total_pages_override !== undefined
              ? payload.total_pages_override || null
              : b.total_pages_override;
          const nextEffective = nextOverride || b.page_count || null;
          const nextStatus = payload.status ?? b.status;
          const nextCustomTitle =
            payload.custom_title !== undefined
              ? payload.custom_title?.trim() || null
              : b.custom_title;
          const nextCustomAuthors =
            payload.custom_authors !== undefined
              ? (payload.custom_authors || []).map((a) => a.trim()).filter(Boolean)
              : b.custom_authors;
          const hasNextAuthors = Boolean(nextCustomAuthors && nextCustomAuthors.length > 0);
          const nextObtained =
            payload.is_obtained !== undefined ? payload.is_obtained : b.is_obtained;
          const nextObtainedAt =
            payload.is_obtained === true
              ? b.obtained_at || new Date().toISOString()
              : payload.is_obtained === false
              ? null
              : b.obtained_at;
          return {
            ...b,
            ...payload,
            title: nextCustomTitle || b.title,
            custom_title: nextCustomTitle,
            authors: hasNextAuthors && nextCustomAuthors ? nextCustomAuthors : b.authors,
            authors_text:
              hasNextAuthors && nextCustomAuthors ? nextCustomAuthors.join(', ') : b.authors_text,
            custom_authors: hasNextAuthors ? nextCustomAuthors : null,
            is_obtained: nextObtained,
            obtained_at: nextObtainedAt,
            preferred_format: nextFormat,
            total_pages_override: nextOverride,
            effective_page_count: nextEffective,
            status: nextStatus,
            progress_percent:
              nextStatus === 'read' ? 100 : nextStatus === 'to_read' ? 0 : (payload.progress_percent ?? b.progress_percent),
            current_page:
              nextStatus === 'read' && nextEffective
                ? nextEffective
                : nextStatus === 'to_read'
                ? 0
                : (payload.current_page ?? b.current_page),
          };
        });
      });
      return { previous };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.previous) queryClient.setQueryData(BOOKS_QUERY_KEY, ctx.previous);
      showTrackerToast('Impossibile aggiornare il libro.', 'warning');
    },
    onSuccess: (updated) => {
      if (updated) upsertBookInCache(updated);
      invalidateBookStats();
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
    },
  });

  // --- Rimozione libro (0ms Optimistic UI) ---
  const deleteBookMutation = useMutation({
    mutationFn: async (bookId: number) => {
      await api.delete(`/trackers/books/${bookId}`);
      return bookId;
    },
    onMutate: async (bookId) => {
      await queryClient.cancelQueries({ queryKey: BOOKS_QUERY_KEY });
      const previous = queryClient.getQueryData<Book[]>(BOOKS_QUERY_KEY);
      queryClient.setQueryData<Book[]>(BOOKS_QUERY_KEY, (old) =>
        old ? old.filter((b) => b.book_id !== bookId) : old
      );
      return { previous };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.previous) queryClient.setQueryData(BOOKS_QUERY_KEY, ctx.previous);
      showTrackerToast('Errore nella rimozione del libro.', 'warning');
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
      invalidateBookStats();
    },
  });

  // --- Aggiornamento avanzamento pagine / percentuale (0ms Optimistic UI) ---
  const recordProgressMutation = useMutation({
    mutationFn: async ({ bookId, payload }: { bookId: number; payload: BookProgressPayload }) => {
      return await api.post<Book>(`/trackers/books/${bookId}/progress`, payload);
    },
    onMutate: async ({ bookId, payload }) => {
      await queryClient.cancelQueries({ queryKey: BOOKS_QUERY_KEY });
      const previous = queryClient.getQueryData<Book[]>(BOOKS_QUERY_KEY);
      queryClient.setQueryData<Book[]>(BOOKS_QUERY_KEY, (old) => {
        if (!old) return old;
        return old.map((b) => {
          if (b.book_id !== bookId) return b;
          const effPages = b.effective_page_count || b.page_count || 0;
          let nextPage = b.current_page;
          let nextPct = b.progress_percent;
          const unit =
            payload.progress_unit ||
            (payload.progress_percent !== undefined && payload.current_page === undefined
              ? 'percent'
              : effPages > 0
              ? 'pages'
              : 'percent');

          if (unit === 'percent' || effPages <= 0) {
            nextPct = Math.max(0, Math.min(100, payload.progress_percent ?? b.progress_percent));
            nextPage = effPages > 0 ? Math.round((nextPct / 100) * effPages) : 0;
          } else {
            nextPage = Math.max(0, Math.min(effPages, payload.current_page ?? b.current_page));
            nextPct = Math.round((nextPage / effPages) * 1000) / 10;
          }

          const nextStatus: BookStatus | string = payload.mark_as_read
            ? 'read'
            : b.status === 'to_read' || b.status === 'on_hold'
            ? 'reading'
            : b.status;

          return {
            ...b,
            status: nextStatus,
            progress_unit: unit,
            current_page: payload.mark_as_read && effPages > 0 ? effPages : nextPage,
            progress_percent: payload.mark_as_read ? 100 : nextPct,
          };
        });
      });
      return { previous };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.previous) queryClient.setQueryData(BOOKS_QUERY_KEY, ctx.previous);
      showTrackerToast('Errore nel salvataggio del progresso lettura.', 'warning');
    },
    onSuccess: (updated) => {
      if (updated) upsertBookInCache(updated);
      invalidateBookStats();
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
    },
  });

  // --- Eliminazione sessione pagine ---
  const deleteSessionMutation = useMutation({
    mutationFn: async (sessionId: number) => {
      return await api.delete<Book>(`/trackers/books/sessions/${sessionId}`);
    },
    onSuccess: (updated) => {
      if (updated) upsertBookInCache(updated);
      invalidateBookStats();
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
    },
  });

  // --- Diario Letture & Recensioni ---
  const addBookLogMutation = useMutation({
    mutationFn: async ({ bookId, payload }: { bookId: number; payload: BookLogCreatePayload }) => {
      return await api.post<Book>(`/trackers/books/${bookId}/logs`, payload);
    },
    onSuccess: (updated) => {
      if (updated) upsertBookInCache(updated);
      invalidateBookStats();
    },
    onError: () => {
      showTrackerToast('Errore nel salvataggio della recensione.', 'warning');
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
    },
  });

  const updateBookLogMutation = useMutation({
    mutationFn: async ({ logId, payload }: { logId: number; payload: BookLogUpdatePayload }) => {
      return await api.patch<Book>(`/trackers/books/logs/${logId}`, payload);
    },
    onSuccess: (updated) => {
      if (updated) upsertBookInCache(updated);
      invalidateBookStats();
    },
    onError: () => {
      showTrackerToast('Errore nella modifica della recensione.', 'warning');
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
    },
  });

  const deleteBookLogMutation = useMutation({
    mutationFn: async (logId: number) => {
      return await api.delete<Book>(`/trackers/books/logs/${logId}`);
    },
    onSuccess: (updated) => {
      if (updated) upsertBookInCache(updated);
      invalidateBookStats();
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
    },
  });

  const markBookReadMutation = useMutation({
    mutationFn: async ({ bookId, isHistoric = false }: { bookId: number; isHistoric?: boolean }) => {
      return await api.post<Book>(
        `/trackers/books/${bookId}/read-complete?is_historic=${isHistoric ? 'true' : 'false'}`
      );
    },
    onMutate: async ({ bookId }) => {
      await queryClient.cancelQueries({ queryKey: BOOKS_QUERY_KEY });
      const previous = queryClient.getQueryData<Book[]>(BOOKS_QUERY_KEY);
      queryClient.setQueryData<Book[]>(BOOKS_QUERY_KEY, (old) =>
        old
          ? old.map((b) =>
              b.book_id === bookId
                ? {
                    ...b,
                    status: 'read',
                    progress_percent: 100,
                    current_page: b.effective_page_count || b.page_count || b.current_page,
                  }
                : b
            )
          : old
      );
      return { previous };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.previous) queryClient.setQueryData(BOOKS_QUERY_KEY, ctx.previous);
      showTrackerToast('Errore nel segnare il libro come letto.', 'warning');
    },
    onSuccess: (updated) => {
      if (updated) upsertBookInCache(updated);
      invalidateBookStats();
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
    },
  });

  // --- Citazioni ---
  const addQuoteMutation = useMutation({
    mutationFn: async ({
      bookId,
      quote_text,
      page_number,
    }: {
      bookId: number;
      quote_text: string;
      page_number?: number | null;
    }) => {
      return await api.post<BookQuote>(`/trackers/books/${bookId}/quotes`, {
        quote_text,
        page_number: page_number ?? null,
      });
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
      queryClient.invalidateQueries({ queryKey: BOOK_QUOTES_QUERY_KEY });
    },
  });

  const updateQuoteMutation = useMutation({
    mutationFn: async ({
      quoteId,
      quote_text,
      page_number,
    }: {
      quoteId: number;
      quote_text: string;
      page_number?: number | null;
    }) => {
      return await api.patch<BookQuote>(`/trackers/books/quotes/${quoteId}`, {
        quote_text,
        page_number: page_number ?? null,
      });
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
      queryClient.invalidateQueries({ queryKey: BOOK_QUOTES_QUERY_KEY });
    },
  });

  const deleteQuoteMutation = useMutation({
    mutationFn: async (quoteId: number) => {
      await api.delete(`/trackers/books/quotes/${quoteId}`);
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: BOOKS_QUERY_KEY });
      queryClient.invalidateQueries({ queryKey: BOOK_QUOTES_QUERY_KEY });
    },
  });

  return {
    addBook: addBookMutation.mutate,
    addBookAsync: addBookMutation.mutateAsync,
    isAddingBook: addBookMutation.isPending,
    createManualBook: createManualBookMutation.mutate,
    createManualBookAsync: createManualBookMutation.mutateAsync,
    isCreatingManual: createManualBookMutation.isPending,
    updateBook: updateBookMutation.mutate,
    updateBookAsync: updateBookMutation.mutateAsync,
    deleteBook: deleteBookMutation.mutate,
    recordProgress: recordProgressMutation.mutate,
    recordProgressAsync: recordProgressMutation.mutateAsync,
    isRecordingProgress: recordProgressMutation.isPending,
    deleteSession: deleteSessionMutation.mutate,
    addBookLog: addBookLogMutation.mutate,
    addBookLogAsync: addBookLogMutation.mutateAsync,
    updateBookLog: updateBookLogMutation.mutate,
    updateBookLogAsync: updateBookLogMutation.mutateAsync,
    deleteBookLog: deleteBookLogMutation.mutate,
    markBookRead: markBookReadMutation.mutate,
    addQuote: addQuoteMutation.mutate,
    addQuoteAsync: addQuoteMutation.mutateAsync,
    updateQuote: updateQuoteMutation.mutate,
    deleteQuote: deleteQuoteMutation.mutate,
  };
};
