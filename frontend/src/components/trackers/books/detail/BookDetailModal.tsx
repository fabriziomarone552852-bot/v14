// src/components/trackers/books/detail/BookDetailModal.tsx
// Unica scheda Desktop del Libro (Blocco 7B-1) allineata 1:1 a MovieDetailModal:
// - Sostituisce sia BookPreviewModal sia BookProvisionalDetailModal.
// - Modalità anteprima se il libro non è in libreria; "+" aggiunge e passa subito a scheda normale.
// - Copertina e titolo compaiono a 0ms; dettagli in sovraimpressione senza spostamenti.
import React, { useMemo, useRef } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { TrackerDetailListsDrawer } from '@/components/trackers/shared/detail/TrackerDetailListsDrawer';
import type { BookFormat, BookSummaryItem } from '@/types/books';
import { BookDetailHeader } from './BookDetailHeader';
import { BookDetailSidebar } from './BookDetailSidebar';
import { BookOverviewTab } from './BookOverviewTab';
import { BookReadingTab } from './BookReadingTab';
import { BookSagaTab } from './BookSagaTab';
import { BookDetailOverlays } from './BookDetailOverlays';
import { deriveBookDetailViewModel } from './bookDetailViewModel';
import {
  useBookDetailModalLogic,
  type BookDetailTarget,
} from './useBookDetailModalLogic';

export type { BookDetailTarget };

export interface BookDetailModalProps {
  isOpen: boolean;
  target: BookDetailTarget | null;
  allUserBooks: ReadonlyArray<BookSummaryItem>;
  preferredFormats?: ReadonlyArray<BookFormat>;
  onClose: () => void;
  onGenreClick?: (genre: string) => void;
  onAuthorClick?: (author: string) => void;
  onSearchInVita?: (query: string) => void;
  onPreviouslyReadNotice?: (msg: string) => void;
  zIndexClass?: string;
}

export const BookDetailModal: React.FC<BookDetailModalProps> = ({
  isOpen,
  target,
  allUserBooks,
  preferredFormats = [],
  onClose,
  onGenreClick,
  onAuthorClick,
  onSearchInVita,
  onPreviouslyReadNotice,
  zIndexClass = 'z-[10020]',
}) => {
  const posterRef = useRef<HTMLDivElement>(null);

  const logic = useBookDetailModalLogic({
    isOpen,
    initialTarget: target,
    allUserBooks,
    preferredFormats,
    onCloseRoot: onClose,
    onSearchInVita,
    onPreviouslyReadNotice,
  });

  const detail = logic.detail;
  const previewData = logic.previewQuery.data ?? null;

  const vm = useMemo(
    () =>
      deriveBookDetailViewModel({
        currentTarget: logic.currentTarget,
        detail,
        summaryMatch: logic.summaryMatch,
        previewData,
        previewItem: logic.previewItem,
        googleOverviewText: logic.googleOverviewQuery.data?.overview,
        googleOverviewMessage: logic.googleOverviewQuery.data?.message,
      }),
    [
      logic.currentTarget,
      detail,
      logic.summaryMatch,
      previewData,
      logic.previewItem,
      logic.googleOverviewQuery.data?.overview,
      logic.googleOverviewQuery.data?.message,
    ]
  );

  if (!isOpen || !logic.currentTarget) return null;

  const isOfflineUnavailable = Boolean(
    !detail && (logic.detailQuery.isError || logic.detailQuery.fetchStatus === 'paused')
  );

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={logic.handleCloseOrPop}
      title=""
      maxWidthClass="max-w-5xl"
      hideHeader={true}
      zIndexClass={zIndexClass}
    >
      <div className="-m-6 relative flex flex-col min-h-[70vh] max-h-[85vh] rounded-2xl overflow-hidden bg-gray-50 transition-[height,min-height] duration-200">
        <BookDetailHeader
          backdropUrl={vm.coverUrl}
          onClose={logic.handleCloseOrPop}
          isUserTracked={logic.isTracked}
          status={vm.status}
          ownedFormats={vm.ownedFormats}
          onOpenOwnershipModal={() => logic.setIsOwnershipModalOpen(true)}
          onMarkHistoric={() => logic.setReadCompleteState({ open: true, precision: 'unknown' })}
          onOpenCustomizeEdition={() => logic.setIsCustomizeEditionOpen(true)}
          onOpenSagaLinkModal={() => logic.setIsSagaLinkOpen(true)}
          onPauseReading={() => {
            if (!logic.canonicalWorkId) return;
            void logic.runBusyAction(async () => {
              await logic.mutations.patchTrackingAsync({
                workId: logic.canonicalWorkId!,
                payload: { status: 'on_hold' },
              });
              showTrackerToast('Libro messo in pausa', 'info');
            });
          }}
          onResumeReading={() => {
            if (!logic.canonicalWorkId) return;
            void logic.runBusyAction(async () => {
              await logic.mutations.resumeReadingAsync(logic.canonicalWorkId!);
              showTrackerToast('Lettura ripresa', 'success');
            });
          }}
          onDropBook={() => {
            if (!logic.canonicalWorkId) return;
            void logic.runBusyAction(async () => {
              await logic.mutations.patchTrackingAsync({
                workId: logic.canonicalWorkId!,
                payload: { status: 'dropped' },
              });
              showTrackerToast('Libro segnato come abbandonato', 'info');
            });
          }}
          genres={vm.genres}
          onGenreClick={
            onGenreClick
              ? (g) => {
                  onClose();
                  onGenreClick(g);
                }
              : undefined
          }
          listsWithBook={logic.listsWithBook}
          onOpenListManager={() => logic.setIsListManagerOpen(true)}
          onOpenListDrawer={(id) => {
            if (id) logic.setListDetailId(id);
            else logic.setShowListsPanel(true);
          }}
          posterRef={posterRef}
        />

        <div className="flex-1 flex min-h-0 relative z-20">
          <BookDetailSidebar
            posterUrl={vm.coverUrl}
            title={vm.title}
            authorLine={vm.authors.join(', ') || null}
            isTracked={logic.isTracked}
            status={vm.status}
            activeTab={logic.activeTab}
            onTabChange={(nextTab) => {
              logic.setActiveTab(nextTab);
              if (logic.scrollContainerRef.current) {
                logic.scrollContainerRef.current.scrollTop = 0;
              }
            }}
            onOpenImageModal={() => logic.setIsImageModalOpen(true)}
            isPressing={logic.isPressing}
            handlePointerDown={logic.startLongPress}
            handlePointerUp={logic.clearPressTimer}
            handleTouchStart={logic.startLongPress}
            handleTouchEnd={logic.clearPressTimer}
            handleClickTrack={logic.handleClickTrack}
            isAdding={logic.mutations.isAddingBook}
            hasSaga={logic.hasSagaTab}
            posterRef={posterRef}
          />

          <div
            ref={logic.scrollContainerRef}
            className="flex-1 min-w-0 overflow-y-auto overflow-x-hidden bg-transparent modal-scrollbar p-6 relative z-10"
          >
            {logic.activeTab === 'overview' && (
              <BookOverviewTab
                title={vm.title}
                originalTitle={detail?.original_title}
                subtitle={detail?.subtitle ?? previewData?.subtitle ?? logic.previewItem?.subtitle}
                authors={vm.authors}
                publishedYear={
                  detail?.first_published_year ??
                  vm.activeEdition?.published_year ??
                  logic.summaryMatch?.first_published_year ??
                  previewData?.published_year ??
                  logic.previewItem?.published_year
                }
                effectiveTotalPages={
                  detail?.tracking?.effective_total_pages ?? logic.summaryMatch?.effective_total_pages
                }
                effectiveTotalMinutes={
                  detail?.tracking?.effective_total_minutes ??
                  logic.summaryMatch?.effective_total_minutes
                }
                overview={vm.resolvedOverview}
                overviewNotice={vm.overviewNotice}
                isLoadingDetails={
                  logic.isWorkMode
                    ? logic.detailQuery.isLoading && !detail
                    : logic.previewQuery.isFetching && !previewData
                }
                isLoadingOverview={logic.googleOverviewQuery.isFetching}
                isOfflineUnavailable={isOfflineUnavailable}
                hasLoadError={
                  logic.isWorkMode ? logic.detailQuery.isError && !detail : logic.previewQuery.isError
                }
                onRetryLoad={() => {
                  if (logic.isWorkMode) void logic.detailQuery.refetch();
                  else void logic.previewQuery.refetch();
                }}
                editionMeta={vm.editionMeta}
                previewEditions={
                  !logic.isTracked && logic.currentTarget.mode === 'preview'
                    ? logic.currentTarget.group.items
                    : undefined
                }
                selectedPreviewEditionIdx={logic.selectedPreviewIdx}
                onSelectPreviewEdition={logic.setSelectedPreviewIdx}
                onAuthorClick={
                  onAuthorClick
                    ? (author) => {
                        onClose();
                        onAuthorClick(author);
                      }
                    : undefined
                }
                isPreviewMode={!logic.canonicalWorkId}
                recommendations={logic.recsQuery.data?.recommendations ?? []}
                isLoadingRecommendations={logic.recsQuery.isLoading}
                onSelectRecommendation={logic.handleSelectRecommendation}
                canFetchSimilarLive={Boolean(logic.canonicalWorkId)}
                similarLiveItems={logic.similarLiveItems}
                similarLiveMessage={logic.similarLiveMessage}
                similarLiveAttributionUrl={logic.similarLiveAttrUrl}
                isFetchingSimilarLive={logic.mutations.isFetchingSimilarLive}
                onFetchSimilarLive={() => void logic.handleFetchSimilarLive()}
              />
            )}

            {logic.activeTab === 'reading' && logic.isTracked && detail?.tracking && (
              <BookReadingTab
                tracking={detail.tracking}
                sessions={logic.mergedSessions}
                hasMoreSessions={Boolean(logic.sessionsInfiniteQuery.hasNextPage)}
                isFetchingMoreSessions={logic.sessionsInfiniteQuery.isFetchingNextPage}
                onLoadMoreSessions={() => void logic.sessionsInfiniteQuery.fetchNextPage()}
                logs={detail.logs}
                abandonedAttempts={detail.abandoned_attempts}
                positionMismatchNotice={logic.positionMismatchNotice}
                isBusy={logic.isActionBusy}
                onStartReading={(startedDate) =>
                  logic.runBusyAction(async () => {
                    await logic.mutations.patchTrackingAsync({
                      workId: detail.work_id,
                      payload: { status: 'reading', started_rome_date: startedDate },
                    });
                    showTrackerToast('Lettura avviata!', 'success');
                  })
                }
                onOpenProgress={() => logic.setIsProgressModalOpen(true)}
                onOpenReadComplete={() =>
                  logic.setReadCompleteState({ open: true, precision: 'day' })
                }
                onResumeReading={() =>
                  logic.runBusyAction(async () => {
                    await logic.mutations.resumeReadingAsync(detail.work_id);
                    showTrackerToast('Lettura ripresa', 'success');
                  })
                }
                onRestartAfterDrop={() =>
                  logic.runBusyAction(async () => {
                    await logic.mutations.restartAfterDropAsync({ workId: detail.work_id });
                    showTrackerToast('Nuova lettura avviata da capo', 'success');
                  })
                }
                onStartReread={() =>
                  logic.runBusyAction(async () => {
                    await logic.mutations.startRereadAsync({ workId: detail.work_id });
                    showTrackerToast('Rilettura avviata!', 'success');
                  })
                }
                onEditSession={(s) => logic.setEditingSession(s)}
                onDeleteSession={logic.handleDeleteSessionWithConfirm}
                onEditLog={(l) => logic.setEditingLog(l)}
                onDeleteLog={(l) => void logic.handleDeleteLogWithPreview(l)}
              />
            )}

            {logic.activeTab === 'saga' && logic.canonicalWorkId && (
              <BookSagaTab
                sagas={logic.multiBookSagas}
                currentWorkId={logic.canonicalWorkId}
                isLoading={logic.sagasSummaryQuery.isLoading}
                hasError={logic.sagasSummaryQuery.isError}
                onRetry={() => void logic.sagasSummaryQuery.refetch()}
                onSelectWork={(wid) => {
                  if (wid === logic.canonicalWorkId) return;
                  logic.pushTarget({ mode: 'work', workId: wid });
                }}
                onQuickAddWork={(wid) => {
                  void logic.mutations.addBookWorkAsync({ existing_work_id: wid, status: 'to_read' });
                }}
              />
            )}
          </div>
        </div>

        <TrackerDetailListsDrawer
          isOpen={logic.showListsPanel}
          onClose={() => logic.setShowListsPanel(false)}
          lists={logic.listsWithBook}
          onSelectList={(id) => logic.setListDetailId(id)}
          onOpenManager={() => logic.setIsListManagerOpen(true)}
        />
      </div>

      <BookDetailOverlays
        logic={logic}
        title={vm.title}
        coverUrl={vm.coverUrl}
        summaryForModals={vm.summaryForModals}
        onCloseRoot={onClose}
      />
    </BaseModal>
  );
};

export default BookDetailModal;
