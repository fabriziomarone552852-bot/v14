// src/views/BookPage.tsx
// Pagina Web Desktop Libri allineata 1:1 a MoviePage (Blocco 7A-BIS / 7B-1):
// - Unica scheda unificata BookDetailModal per libreria, ricerca, 3 card in alto,
//   "In lettura ora", calendario, consigliati e "Cosa leggere oggi?".
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { X } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import PageLoadingState from '@/components/shared/feedback/PageLoadingState';
import { QueryLoadIssueBanner } from '@/components/shared/feedback/QueryLoadIssueBanner';
import { TrackerHeader } from '@/components/trackers/shared/TrackerHeader';
import RandomTrackerModal, { type RandomMediaItem } from '@/components/trackers/shared/RandomTrackerModal';
import { TopBookCards } from '@/components/trackers/books/TopBookCards';
import { BookLibrary } from '@/components/trackers/books/BookLibrary';
import { BookQuoteWidget } from '@/components/trackers/books/BookQuoteWidget';
import { BookReadingSidebarWidget } from '@/components/trackers/books/BookReadingSidebarWidget';
import { BookSidebarCalendarWidget } from '@/components/trackers/books/BookSidebarCalendarWidget';
import { BookFilterModal } from '@/components/trackers/books/BookFilterModal';
import {
  BookAddChoiceModal,
  buildAddPayloadFromSearchResult,
} from '@/components/trackers/books/BookAddChoiceModal';
import { BookManualCreateModal } from '@/components/trackers/books/BookManualCreateModal';
import { BookProgressModal } from '@/components/trackers/books/BookProgressModal';
import { BookConflictModal } from '@/components/trackers/books/BookConflictModal';
import { BookStatsModal } from '@/components/trackers/books/stats/BookStatsModal';
import { BookDetailModal } from '@/components/trackers/books/detail/BookDetailModal';
import { buildAuthorWorkPreviewGroup } from '@/components/trackers/books/detail/bookDetailViewModel';
import type { BookReviewFormPreset } from '@/components/trackers/books/detail/useBookReviewTabLogic';
import { PersonDetailModal } from '@/components/trackers/shared/detail/PersonDetailModal';
import { useBookPageLogic } from '@/hooks/trackers/useBookPageLogic';
import { useBookProgressiveSearch } from '@/hooks/queries/useBookProgressiveSearch';
import { useBookMutations } from '@/hooks/mutations/useBookMutations';
import { bookKeys } from '@/hooks/queries/bookKeys';
import { pickPreferredEdition } from '@/utils/bookDisplayUtils';
import type {
  BookAuthorWorkItem,
  BookSearchResult,
  BookSearchVisualGroup,
  BookWorkAddRequest,
  BookWorkIngestResponse,
  BookWorkManualCreateRequest,
} from '@/types/books';

interface RandomBookItem extends RandomMediaItem {
  workId: number;
}

const BookPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const logic = useBookPageLogic();
  const mutations = useBookMutations();

  const [deepLinkReview, setDeepLinkReview] = useState<{
    tab?: 'overview' | 'reading' | 'saga' | 'review';
    logId?: number | null;
    formPreset?: BookReviewFormPreset | null;
  }>({});

  // Deep-link da notifica commento recensione libro (?book_id=...&open_review=true&open_review_log_id=...)
  useEffect(() => {
    const rawBookId = searchParams.get('book_id') || searchParams.get('work_id');
    const parsedBookId = rawBookId ? Number(rawBookId) : NaN;
    if (!Number.isFinite(parsedBookId) || parsedBookId <= 0) return;
    const openReview = searchParams.get('open_review') === 'true';
    const rawLogId = searchParams.get('open_review_log_id');
    const parsedLogId = rawLogId ? Number(rawLogId) : NaN;
    const validLogId = Number.isFinite(parsedLogId) && parsedLogId > 0 ? parsedLogId : null;
    setDeepLinkReview({
      tab: openReview || validLogId ? 'review' : 'overview',
      logId: validLogId,
    });
    logic.handleOpenBookById(parsedBookId);
    const next = new URLSearchParams(searchParams);
    next.delete('book_id');
    next.delete('work_id');
    next.delete('open_review');
    next.delete('open_review_log_id');
    setSearchParams(next, { replace: true });
  }, [searchParams, setSearchParams, logic.handleOpenBookById]);

  // Ricerca progressiva online attiva automaticamente quando si digita (anche con Formati scelti!)
  const searchState = useBookProgressiveSearch(logic.searchQuery, {
    enabled: logic.isOnlineSearchActive,
    lang: 'it',
    debounceMs: 250,
  });

  const [addChoiceState, setAddChoiceState] = useState<{
    group: BookSearchVisualGroup;
    initialItem: BookSearchResult;
  } | null>(null);
  const [previouslyReadBanner, setPreviouslyReadBanner] = useState<string | null>(null);
  const [statsAuthor, setStatsAuthor] = useState<{ name: string; workId: number | null } | null>(null);

  const handleIngestResultFeedback = useCallback((res: BookWorkIngestResponse) => {
    if (res.previously_read) {
      const msg = res.previously_read_notice || `Hai già letto questo libro (${res.canonical_title}).`;
      setPreviouslyReadBanner(msg);
    }
  }, []);

  const executeAddWork = useCallback(
    async (payload: BookWorkAddRequest) => {
      const res = await mutations.addBookWorkAsync(payload);
      if (res && typeof res === 'object' && 'work_id' in res) {
        handleIngestResultFeedback(res);
      }
    },
    [mutations, handleIngestResultFeedback]
  );

  // "+" aggiunge subito l'edizione proposta rispettando gli eventuali Formati scelti e preferendo l'italiano
  const handleQuickAddGroup = useCallback(
    (group: BookSearchVisualGroup, explicitItem?: BookSearchResult) => {
      const selectedItem =
        explicitItem ?? pickPreferredEdition(group.items, logic.filters.formats);

      const hasVitaCandidateChoice =
        selectedItem.candidate_existing_work_id != null ||
        (group.existing_vita_work_id != null && selectedItem.existing_edition_id == null);

      if (hasVitaCandidateChoice) {
        setAddChoiceState({ group, initialItem: selectedItem });
        return;
      }

      const payload = buildAddPayloadFromSearchResult(selectedItem, {
        existingWorkId: selectedItem.existing_work_id ?? undefined,
        siblingItems: group.items,
      });
      void executeAddWork(payload);
    },
    [executeAddWork, logic.filters.formats]
  );

  const handleManualCreate = useCallback(
    async (payload: BookWorkManualCreateRequest) => {
      const res = await mutations.createManualBookWorkAsync(payload);
      if (res && typeof res === 'object' && 'work_id' in res) {
        handleIngestResultFeedback(res);
      }
    },
    [mutations, handleIngestResultFeedback]
  );

  const randomItems = useMemo<RandomBookItem[]>(
    () =>
      logic.books.map((b) => ({
        id: b.work_id,
        workId: b.work_id,
        title: b.title,
        poster_path: b.cover_url,
        status: b.status,
      })),
    [logic.books]
  );

  if (logic.loadGuard.isLoading) {
    return <PageLoadingState messages={['Caricamento Libreria Libri...']} />;
  }

  if (logic.loadGuard.hasLoadIssue && !logic.hasData) {
    return (
      <div className="p-6 max-w-2xl mx-auto">
        <QueryLoadIssueBanner
          message={
            logic.loadGuard.loadIssueMessage ||
            'Impossibile caricare la libreria Libri in questo momento.'
          }
          onRetry={logic.handleRetry}
          isRetrying={logic.isRefreshing}
        />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-5 max-w-[1600px] mx-auto min-h-full xl:h-full xl:overflow-hidden relative p-2 xl:p-0">
      <TrackerHeader
        title="Libri"
        goalLabel={logic.goalHeader.label}
        goalPercent={logic.goalHeader.percent}
        goalViewType="fraction"
        onToggleGoalViewType={logic.handleHeaderGoalClick}
        currentCount={
          logic.goalMetric === 'pages'
            ? (logic.stats?.goal.pages_current ?? 0)
            : (logic.stats?.goal.books_current ?? 0)
        }
        goalTotal={
          logic.goalMetric === 'pages'
            ? (logic.stats?.goal.pages_target ?? 7200)
            : (logic.stats?.goal.books_target ?? 24)
        }
        goalDisplayText={logic.goalHeader.displayText}
        goalDisplayTooltip={logic.goalHeader.tooltipText}
        onOpenStats={() => logic.setIsStatsModalOpen(true)}
        statsButtonTitle="Vedi Statistiche Libri"
        onOpenRandom={() => logic.setIsRandomModalOpen(true)}
        randomButtonTooltip="Cosa leggere oggi? Scegliamo un libro tra i tuoi Da leggere!"
        randomButtonLabelTop="Cosa leggere oggi?"
        randomButtonLabelBottom="Scegliamo un libro per te!"
      />

      {previouslyReadBanner && (
        <div
          role="status"
          className="rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-2.5 flex items-center justify-between gap-3 text-sm text-indigo-900 shrink-0"
        >
          <span className="font-semibold">{previouslyReadBanner}</span>
          <button
            type="button"
            onClick={() => setPreviouslyReadBanner(null)}
            aria-label="Chiudi avviso"
            className="p-1 rounded-lg hover:bg-indigo-100 text-indigo-700 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      <TopBookCards books={logic.books} onOpenBook={logic.handleOpenBookById} />

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 flex-1 min-h-0">
        <BookLibrary
          searchQuery={logic.searchQuery}
          onSearchChange={logic.handleSearchChange}
          isOnlineSearchActive={logic.isOnlineSearchActive}
          searchState={searchState}
          onRetrySearch={searchState.retry}
          selectedFormats={logic.filters.formats}
          hasActiveFilters={logic.hasActiveFilters}
          onOpenFilterModal={() => logic.setIsFilterModalOpen(true)}
          activeTab={logic.activeTab}
          onTabChange={logic.setActiveTab}
          allBooks={logic.books}
          displayBooks={logic.displayBooks}
          onOpenBook={logic.handleOpenBookById}
          onPreviewGroup={logic.handleOpenPreviewGroup}
          onQuickAddGroup={(grp) => handleQuickAddGroup(grp)}
          onOpenManualCreate={() => logic.setIsManualCreateModalOpen(true)}
        />

        <div className="xl:col-span-4 flex flex-col gap-4 h-[600px] xl:h-full min-h-0 overflow-y-auto overscroll-x-none no-scrollbar pr-2">
          <BookQuoteWidget
            dailyQuote={logic.dailyQuote}
            isQuoteExpanded={logic.isQuoteExpanded}
            setIsQuoteExpanded={logic.setIsQuoteExpanded}
          />

          <BookReadingSidebarWidget
            readingBooks={logic.currentlyReadingBooks}
            onOpenBook={logic.handleOpenBookById}
            onOpenProgress={(book) => logic.setProgressBook(book)}
            onOpenReadComplete={(book) => {
              setDeepLinkReview({ tab: 'review', formPreset: 'standard' });
              logic.handleOpenBookById(book.work_id);
            }}
          />

          <div className="mx-2 mb-4 flex-1 flex flex-col min-h-0">
            <BookSidebarCalendarWidget
              books={logic.books}
              isPageReady={logic.isPageReady}
              onOpenBook={logic.handleOpenBookById}
            />
          </div>
        </div>
      </div>

      <RandomTrackerModal<RandomBookItem>
        isOpen={logic.isRandomModalOpen}
        onClose={() => logic.setIsRandomModalOpen(false)}
        items={randomItems}
        modalTitle="Cosa leggere oggi?"
        emptyMessage="Nessun libro salvato nella libreria."
        noUnstartedMessage="Non hai nessun libro da leggere in lista!"
        isUnstartedItem={(item) => item.status === 'to_read'}
        unstartedOnly={true}
        unstartedButtonTitle="ESTRAI TRA I LIBRI DA LEGGERE"
        unstartedButtonSubtitle="Sceglie casualmente tra i libri nella tua lista Da leggere"
        onItemClick={(item) => logic.handleOpenBookById(item.workId)}
      />

      <BookFilterModal
        isOpen={logic.isFilterModalOpen}
        onClose={() => logic.setIsFilterModalOpen(false)}
        filters={logic.filters}
        onFilterChange={logic.handleFilterChange}
        onReset={logic.handleResetFilters}
        hasActiveFilters={logic.hasActiveFilters}
        books={logic.books}
        sagas={logic.sagas}
        myLists={logic.myLists}
      />

      <BookAddChoiceModal
        isOpen={Boolean(addChoiceState)}
        onClose={() => setAddChoiceState(null)}
        group={addChoiceState?.group ?? null}
        initialItem={addChoiceState?.initialItem ?? null}
        isSubmitting={mutations.isAddingBook}
        onConfirmAdd={executeAddWork}
      />

      <BookManualCreateModal
        isOpen={logic.isManualCreateModalOpen}
        onClose={() => logic.setIsManualCreateModalOpen(false)}
        initialTitle={logic.searchQuery.trim()}
        isSaving={mutations.isCreatingManual}
        onCreate={handleManualCreate}
      />

      <BookProgressModal
        isOpen={Boolean(logic.progressBook)}
        onClose={() => logic.setProgressBook(null)}
        book={logic.progressBook}
        isSubmitting={mutations.isUpdatingProgress}
        onSubmitProgress={(workId, payload) =>
          mutations.updateProgressAsync({ workId, payload })
        }
        onCorrectSession={(sessionId, payload) =>
          mutations.updateSessionAsync({ sessionId, payload })
        }
        onOpenMarkAsRead={(book) => {
          logic.setProgressBook(null);
          setDeepLinkReview({ tab: 'review', formPreset: 'standard' });
          logic.handleOpenBookById(book.work_id);
        }}
      />

      <BookConflictModal
        books={logic.books}
        onForceUseLocal={(workId, payload) =>
          mutations.updateProgressAsync({ workId, payload })
        }
        onKeepServer={(workId) => {
          void queryClient.invalidateQueries({ queryKey: bookKeys.summary(), refetchType: 'active' });
          void queryClient.invalidateQueries({ queryKey: bookKeys.detail(workId), refetchType: 'active' });
        }}
      />

      {logic.isStatsModalOpen && (
        <BookStatsModal
          onClose={() => logic.setIsStatsModalOpen(false)}
          onOpenBook={logic.handleOpenBookById}
          onOpenBookSaga={(workId) => {
            setDeepLinkReview({ tab: 'saga' });
            logic.handleOpenBookById(workId);
          }}
          onOpenAuthor={(author) => setStatsAuthor(author)}
        />
      )}

      <PersonDetailModal
        isOpen={Boolean(statsAuthor)}
        bookAuthor={statsAuthor}
        allUserBooks={logic.books}
        zIndexClass="z-[10060]"
        onClose={() => setStatsAuthor(null)}
        onSelectBookWork={(item: BookAuthorWorkItem) => {
          setStatsAuthor(null);
          logic.setIsStatsModalOpen(false);
          if (item.work_id != null) {
            logic.handleOpenBookById(item.work_id);
            return;
          }
          logic.handleOpenPreviewGroup(buildAuthorWorkPreviewGroup(item));
        }}
      />

      {/* UNICA SCHEDA LIBRO (modalità anteprima o scheda normale) */}
      <BookDetailModal
        isOpen={Boolean(logic.detailTarget)}
        target={logic.detailTarget}
        initialTab={deepLinkReview.tab}
        initialReviewLogId={deepLinkReview.logId}
        initialReviewFormPreset={deepLinkReview.formPreset}
        allUserBooks={logic.books}
        preferredFormats={logic.filters.formats}
        onClose={() => {
          logic.setDetailTarget(null);
          setDeepLinkReview({});
        }}
        onGenreClick={logic.handleFilterByGenre}
        onAuthorClick={logic.handleFilterByAuthor}
        onSearchInVita={logic.handleSearchInVita}
        onPreviouslyReadNotice={(msg) => setPreviouslyReadBanner(msg)}
      />
    </div>
  );
};

export default BookPage;
