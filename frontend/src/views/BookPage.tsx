// src/views/BookPage.tsx
// Pagina Web Desktop Libri (Blocco 7A):
// - Testata (TrackerHeader senza Statistiche fino al 7C), Obiettivo multi-unità, "Cosa leggere oggi?"
// - 3 card in alto (TopBookCards), Libreria & Ricerca progressiva (BookLibrary)
// - Colonna laterale (BookQuoteWidget + "In lettura ora" con Aggiorna / L'ho letto)
// - Modali operativi (Obiettivo, Filtri, Anteprima, Scelta edizione/doppione, Manuale, Aggiorna, L'ho letto, Conflitto, Scheda provvisoria)
import React, { useCallback, useMemo, useState } from 'react';
import { Loader2, X } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import PageLoadingState from '@/components/shared/feedback/PageLoadingState';
import { QueryLoadIssueBanner } from '@/components/shared/feedback/QueryLoadIssueBanner';
import { TrackerHeader } from '@/components/trackers/shared/TrackerHeader';
import RandomTrackerModal, { type RandomMediaItem } from '@/components/trackers/shared/RandomTrackerModal';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { TopBookCards } from '@/components/trackers/books/TopBookCards';
import { BookLibrary } from '@/components/trackers/books/BookLibrary';
import { BookQuoteWidget } from '@/components/trackers/books/BookQuoteWidget';
import { BookReadingSidebarWidget } from '@/components/trackers/books/BookReadingSidebarWidget';
import { BookGoalModal } from '@/components/trackers/books/BookGoalModal';
import { BookFilterModal } from '@/components/trackers/books/BookFilterModal';
import { BookPreviewModal } from '@/components/trackers/books/BookPreviewModal';
import {
  BookAddChoiceModal,
  buildAddPayloadFromSearchResult,
} from '@/components/trackers/books/BookAddChoiceModal';
import { BookManualCreateModal } from '@/components/trackers/books/BookManualCreateModal';
import { BookProgressModal } from '@/components/trackers/books/BookProgressModal';
import { BookReadCompleteModal } from '@/components/trackers/books/BookReadCompleteModal';
import { BookConflictModal } from '@/components/trackers/books/BookConflictModal';
import { BookProvisionalDetailModal } from '@/components/trackers/books/BookProvisionalDetailModal';
import { useBookPageLogic } from '@/hooks/trackers/useBookPageLogic';
import { useBookProgressiveSearch } from '@/hooks/queries/useBookProgressiveSearch';
import { useBookMutations } from '@/hooks/mutations/useBookMutations';
import { bookKeys } from '@/hooks/queries/bookKeys';
import type {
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
  const logic = useBookPageLogic();
  const mutations = useBookMutations();

  // Stato ricerca progressiva online (attiva solo con query >= 2 caratteri in modalità online)
  const searchState = useBookProgressiveSearch(logic.searchQuery, {
    enabled: logic.isOnlineSearchActive && logic.searchQuery.trim().length >= 2,
    lang: 'it',
    debounceMs: 250,
  });

  // Modali di ricerca (Anteprima in sola lettura e Scelta edizione/doppione)
  const [previewItem, setPreviewItem] = useState<BookSearchResult | null>(null);
  const [addChoiceState, setAddChoiceState] = useState<{
    group: BookSearchVisualGroup;
    initialItem: BookSearchResult;
  } | null>(null);
  const [previouslyReadBanner, setPreviouslyReadBanner] = useState<string | null>(null);

  const handleIngestResultFeedback = useCallback((res: BookWorkIngestResponse) => {
    if (res.previously_read) {
      const msg = res.previously_read_notice || `Hai già letto questo libro (${res.canonical_title}).`;
      setPreviouslyReadBanner(msg);
      showTrackerToast(msg, 'info', 5500);
    } else {
      showTrackerToast(`“${res.canonical_title}” aggiunto a Da leggere`, 'success', 3000);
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

  const handleRequestAddFromSearch = useCallback(
    (group: BookSearchVisualGroup, selectedItem: BookSearchResult) => {
      const hasMultipleEditions = group.items.length > 1;
      const hasVitaCandidateChoice =
        selectedItem.candidate_existing_work_id != null ||
        (group.existing_vita_work_id != null && selectedItem.existing_edition_id == null);

      if (hasMultipleEditions || hasVitaCandidateChoice) {
        setAddChoiceState({ group, initialItem: selectedItem });
        return;
      }

      const payload = buildAddPayloadFromSearchResult(selectedItem, {
        existingWorkId: selectedItem.existing_work_id ?? undefined,
      });
      void executeAddWork(payload);
    },
    [executeAddWork]
  );

  const handleAddFromPreview = useCallback(
    (item: BookSearchResult) => {
      setPreviewItem(null);
      const matchingGroup = searchState.groups.find((g) => g.items.includes(item));
      if (matchingGroup) {
        handleRequestAddFromSearch(matchingGroup, item);
        return;
      }
      const syntheticGroup: BookSearchVisualGroup = {
        group_key: item.visual_group_key || item.external_id,
        display_title: item.title,
        display_authors: item.authors,
        existing_vita_work_id: item.existing_work_id ?? item.candidate_existing_work_id ?? null,
        in_vita_badge: item.in_vita_badge,
        items: [item],
      };
      handleRequestAddFromSearch(syntheticGroup, item);
    },
    [searchState.groups, handleRequestAddFromSearch]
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

  const currentYear = logic.stats?.year ?? new Date().getFullYear();

  return (
    <div className="flex flex-col gap-5 max-w-[1600px] mx-auto min-h-full xl:h-full xl:overflow-hidden relative p-2 xl:p-0">
      {/* Indicatore refresh non invasivo in sovraimpressione (0px layout shift) */}
      {logic.isRefreshing && (
        <div
          aria-live="polite"
          className="fixed bottom-4 right-4 z-40 inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-white/95 border border-gray-200 shadow-md text-xs font-semibold text-blue-600"
        >
          <Loader2 className="w-3.5 h-3.5 animate-spin" />
          <span>Aggiornamento...</span>
        </div>
      )}

      {/* Testata condivisa (senza pulsante Statistiche fino al Blocco 7C) */}
      <TrackerHeader
        title="Libri"
        goalLabel={`Obiettivo Lettura ${currentYear}`}
        goalPercent={logic.goalHeader.percent}
        goalViewType="fraction"
        onToggleGoalViewType={() => logic.setIsGoalModalOpen(true)}
        currentCount={logic.stats?.goal.books_current ?? 0}
        goalTotal={logic.stats?.goal.books_target ?? 0}
        goalDisplayText={logic.goalHeader.displayText}
        goalSubtext={logic.goalHeader.subtext}
        hideStatsButton={true}
        onOpenStats={() => undefined}
        onOpenRandom={() => logic.setIsRandomModalOpen(true)}
        randomButtonTooltip="Cosa leggere oggi? Scegliamo un libro tra i tuoi Da leggere!"
        randomButtonLabelTop="Cosa leggere oggi?"
        randomButtonLabelBottom="Scegliamo un libro per te!"
      />

      {/* Avviso esplicito se il libro appena aggiunto era già stato letto in passato */}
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

      {/* Riga superiore: 3 Card oneste (Ultimo aggiunto, Ultimo posseduto, Ultimo letto) */}
      <TopBookCards books={logic.books} onOpenBook={(id) => logic.setSelectedDetailWorkId(id)} />

      {/* Corpo principale: Libreria (8 colonne) + Colonna laterale (4 colonne) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 flex-1 min-h-0">
        <BookLibrary
          searchQuery={logic.searchQuery}
          onSearchChange={logic.handleSearchChange}
          isOnlineSearchMode={logic.isOnlineSearchActive}
          onToggleOnlineSearchMode={logic.setIsOnlineSearchActive}
          searchState={searchState}
          onRetrySearch={searchState.retry}
          hasActiveFilters={logic.hasActiveFilters}
          onOpenFilterModal={() => logic.setIsFilterModalOpen(true)}
          activeTab={logic.activeTab}
          onTabChange={logic.setActiveTab}
          statusCounts={logic.statusCounts}
          allBooks={logic.books}
          displayBooks={logic.displayBooks}
          isAdding={mutations.isAddingBook}
          onOpenBook={(id) => logic.setSelectedDetailWorkId(id)}
          onPreviewSearchItem={(item) => setPreviewItem(item)}
          onAddSearchItem={handleRequestAddFromSearch}
          onOpenManualCreate={() => logic.setIsManualCreateModalOpen(true)}
        />

        {/* Colonna laterale */}
        <div className="xl:col-span-4 flex flex-col gap-4 h-[600px] xl:h-full min-h-0 overflow-hidden pr-1">
          <BookQuoteWidget
            dailyQuote={logic.dailyQuote}
            isQuoteExpanded={logic.isQuoteExpanded}
            setIsQuoteExpanded={logic.setIsQuoteExpanded}
          />
          <BookReadingSidebarWidget
            readingBooks={logic.currentlyReadingBooks}
            onOpenBook={(id) => logic.setSelectedDetailWorkId(id)}
            onOpenProgress={(book) => logic.setProgressBook(book)}
            onOpenReadComplete={(book) => logic.setReadCompleteBook(book)}
          />
        </div>
      </div>

      {/* MODALI */}
      <BookGoalModal
        isOpen={logic.isGoalModalOpen}
        onClose={() => logic.setIsGoalModalOpen(false)}
        goal={logic.stats?.goal}
        year={currentYear}
        isSaving={mutations.isUpdatingGoal}
        onSave={(payload) => mutations.updateYearlyGoalAsync(payload)}
      />

      <RandomTrackerModal<RandomBookItem>
        isOpen={logic.isRandomModalOpen}
        onClose={() => logic.setIsRandomModalOpen(false)}
        items={randomItems}
        modalTitle="Cosa leggere oggi?"
        emptyMessage="La tua libreria è vuota: aggiungi almeno un libro Da leggere!"
        noUnstartedMessage="Non hai nessun libro nello stato Da leggere!"
        isUnstartedItem={(item) => item.status === 'to_read'}
        unstartedOnly={true}
        unstartedButtonTitle="ESTRAI TRA I LIBRI DA LEGGERE"
        unstartedButtonSubtitle="Sceglie casualmente tra i libri nella tua lista Da leggere"
        onItemClick={(item) => logic.setSelectedDetailWorkId(item.workId)}
      />

      <BookFilterModal
        isOpen={logic.isFilterModalOpen}
        onClose={() => logic.setIsFilterModalOpen(false)}
        filters={logic.filters}
        onFilterChange={logic.setFilters}
        onReset={logic.handleResetFilters}
        hasActiveFilters={logic.hasActiveFilters}
        books={logic.books}
        sagas={logic.sagas}
        myLists={logic.myLists}
      />

      <BookPreviewModal
        isOpen={Boolean(previewItem)}
        onClose={() => setPreviewItem(null)}
        item={previewItem}
        isAdding={mutations.isAddingBook}
        onAdd={handleAddFromPreview}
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
        onOpenMarkAsRead={(book) => logic.setReadCompleteBook(book)}
      />

      <BookReadCompleteModal
        isOpen={Boolean(logic.readCompleteBook)}
        onClose={() => logic.setReadCompleteBook(null)}
        book={logic.readCompleteBook}
        isSubmitting={false}
        onConfirmRead={(workId, payload) =>
          mutations.completeReadAsync({ workId, payload })
        }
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

      <BookProvisionalDetailModal
        workId={logic.selectedDetailWorkId}
        onClose={() => logic.setSelectedDetailWorkId(null)}
      />
    </div>
  );
};

export default BookPage;
