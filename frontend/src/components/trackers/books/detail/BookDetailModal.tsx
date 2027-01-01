// src/components/trackers/books/detail/BookDetailModal.tsx
// Unica scheda Desktop del Libro (Blocco 7B-3-BIS) allineata 1:1 a MovieDetailModal:
// - Modalità anteprima se il libro non è in libreria; "+" aggiunge e passa subito a scheda normale.
// - Saga completa subito (anche in anteprima e con 1 solo libro in libreria).
// - Recensioni, "L'ho letto" e "Inserimento Storico" tutte inline dentro la tab Recensioni & Citazioni.
import React, { useEffect, useMemo, useRef, useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { PersonDetailModal } from '@/components/trackers/shared/detail/PersonDetailModal';
import { TrackerDetailListsDrawer } from '@/components/trackers/shared/detail/TrackerDetailListsDrawer';
import type { BookAuthorWorkItem, BookFormat, BookSummaryItem } from '@/types/books';
import { BookDetailHeader } from './BookDetailHeader';
import { BookDetailSidebar } from './BookDetailSidebar';
import { BookOverviewTab } from './BookOverviewTab';
import { BookReadingTab } from './BookReadingTab';
import { BookReviewTab } from './BookReviewTab';
import { BookSagaTab } from './BookSagaTab';
import { BookDetailOverlays } from './BookDetailOverlays';
import type { BookReviewFormPreset } from './useBookReviewTabLogic';
import {
  buildAuthorWorkPreviewGroup,
  deriveBookDetailViewModel,
} from './bookDetailViewModel';
import {
  useBookDetailModalLogic,
  type BookDetailTarget,
} from './useBookDetailModalLogic';

export type { BookDetailTarget };

export interface BookDetailModalProps {
  isOpen: boolean;
  target: BookDetailTarget | null;
  initialTab?: 'overview' | 'reading' | 'saga' | 'review';
  initialReviewLogId?: number | null;
  initialReviewFormPreset?: BookReviewFormPreset | null;
  allUserBooks: ReadonlyArray<BookSummaryItem>;
  preferredFormats?: ReadonlyArray<BookFormat>;
  onClose: () => void;
  onGenreClick?: (genre: string) => void;
  onAuthorClick?: (author: string) => void;
  onSearchInVita?: (query: string) => void;
  onPreviouslyReadNotice?: (msg: string) => void;
  zIndexClass?: string;
}

const EMPTY_PREFERRED_FORMATS: ReadonlyArray<BookFormat> = [];

export const BookDetailModal: React.FC<BookDetailModalProps> = ({
  isOpen,
  target,
  initialTab = 'overview',
  initialReviewLogId = null,
  initialReviewFormPreset = null,
  allUserBooks,
  preferredFormats = EMPTY_PREFERRED_FORMATS,
  onClose,
  onGenreClick,
  onSearchInVita,
  onPreviouslyReadNotice,
  zIndexClass = 'z-[10020]',
}) => {
  const posterRef = useRef<HTMLDivElement>(null);
  const [activeAuthor, setActiveAuthor] = useState<{ name: string; workId: number | null } | null>(
    null
  );

  useEffect(() => {
    if (!isOpen) setActiveAuthor(null);
  }, [isOpen]);

  const logic = useBookDetailModalLogic({
    isOpen,
    initialTarget: target,
    initialTab,
    initialReviewLogId,
    initialReviewFormPreset,
    allUserBooks,
    preferredFormats,
    onCloseRoot: onClose,
    onSearchInVita,
    onPreviouslyReadNotice,
  });

  const detail = logic.detail;
  const previewData = logic.previewQuery.data ?? null;
  const friendsList = logic.friendsSummaryQuery.data?.friends ?? [];
  // Regola 7B-3-BIS Punto 7: conta SOLO le letture registrate (anche senza voto), MAI le citazioni
  const reviewsBadgeCount = (detail?.logs ?? []).length;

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

  const patchStatus = (status: 'on_hold' | 'dropped') => {
    if (!logic.canonicalWorkId) return;
    void logic.runBusyAction(() =>
      logic.mutations
        .patchTrackingAsync({ workId: logic.canonicalWorkId!, payload: { status } })
        .then(() => undefined)
    );
  };

  const runBookAction = (fn: () => Promise<unknown>) =>
    logic.runBusyAction(async () => {
      await fn();
    });

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={logic.handleCloseOrPop}
      title=""
      maxWidthClass="max-w-5xl"
      hideHeader={true}
      zIndexClass={zIndexClass}
    >
      <div className="-m-6 relative flex flex-col h-[80vh] min-h-[580px] max-h-[85vh] rounded-2xl overflow-hidden bg-gray-50 transition-[height,min-height] duration-200">
        <BookDetailHeader
          backdropUrl={vm.coverUrl}
          onClose={logic.handleCloseOrPop}
          isUserTracked={logic.isTracked}
          status={vm.status}
          ownedFormats={vm.ownedFormats}
          onOpenOwnershipModal={() => logic.setIsOwnershipModalOpen(true)}
          onMarkHistoric={() => logic.openInlineReviewForm('historic')}
          onOpenEditionAndSaga={() => logic.setIsEditionAndSagaOpen(true)}
          onPauseReading={() => patchStatus('on_hold')}
          onResumeReading={() => {
            if (logic.canonicalWorkId)
              void runBookAction(() => logic.mutations.resumeReadingAsync(logic.canonicalWorkId!));
          }}
          onDropBook={() => patchStatus('dropped')}
          genres={vm.genres}
          onGenreClick={onGenreClick ? (g) => { onClose(); onGenreClick(g); } : undefined}
          listsWithBook={logic.listsWithBook}
          onOpenListManager={() => logic.setIsListManagerOpen(true)}
          onOpenListDrawer={(id) => {
            if (id) logic.setListDetailId(id);
            else logic.setShowListsPanel(true);
          }}
          friends={friendsList}
          onSelectFriendAvatar={(friendId) => {
            logic.setReviewLaunchState({ view: 'friend_detail', friendId, logId: null });
            logic.setActiveTab('review');
          }}
          onOpenAllFriends={() => {
            logic.setReviewLaunchState({ view: 'friends_reviews', friendId: null, logId: null });
            logic.setActiveTab('review');
          }}
          posterRef={posterRef}
        />

        <div className="flex-1 flex min-h-0 relative z-20">
          <BookDetailSidebar
            posterUrl={vm.coverUrl}
            fallbackPosterUrls={vm.fallbackCoverUrls}
            title={vm.title}
            authorLine={vm.authors.join(', ') || null}
            isTracked={logic.isTracked}
            status={vm.status}
            activeTab={logic.activeTab}
            onTabChange={(nextTab) => {
              if (nextTab === 'review') logic.setReviewLaunchState({});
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
            showReviewsTab={Boolean(logic.isTracked || (logic.canonicalWorkId && friendsList.length > 0))}
            reviewsCount={reviewsBadgeCount}
            posterRef={posterRef}
          />

          <div
            ref={logic.scrollContainerRef}
            className="flex-1 min-w-0 overflow-y-auto overflow-x-hidden bg-transparent modal-scrollbar p-6 relative z-10"
          >
            {logic.activeTab === 'overview' && (
              <BookOverviewTab
                title={vm.title}
                originalTitle={vm.originalTitle}
                subtitle={vm.subtitle}
                authors={vm.authors}
                publishedYear={vm.firstPublishedYear}
                effectiveTotalPages={
                  detail?.tracking?.effective_total_pages ??
                  logic.summaryMatch?.effective_total_pages ??
                  vm.editionMeta?.pageCount
                }
                effectiveTotalMinutes={
                  detail?.tracking?.effective_total_minutes ??
                  logic.summaryMatch?.effective_total_minutes ??
                  vm.editionMeta?.audioDurationMinutes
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
                sourcesUsed={vm.sourcesUsed}
                previewEditions={
                  !logic.isTracked && logic.currentTarget.mode === 'preview'
                    ? logic.currentTarget.group.items
                    : undefined
                }
                selectedPreviewEditionIdx={logic.selectedPreviewIdx}
                onSelectPreviewEdition={logic.setSelectedPreviewIdx}
                onAuthorClick={(author) => {
                  setActiveAuthor({ name: author, workId: logic.canonicalWorkId ?? null });
                }}
                isPreviewMode={!logic.isTracked}
                allUserBooks={allUserBooks}
                recommendations={
                  logic.canonicalWorkId
                    ? logic.recsQuery.data?.recommendations ??
                      logic.previewRecsQuery.data?.recommendations ??
                      []
                    : logic.previewRecsQuery.data?.recommendations ?? []
                }
                isLoadingRecommendations={
                  logic.canonicalWorkId
                    ? logic.recsQuery.isLoading && !logic.previewRecsQuery.data
                    : logic.previewRecsQuery.isLoading || logic.previewRecsQuery.isFetching
                }
                hasRecommendationsError={
                  logic.canonicalWorkId ? logic.recsQuery.isError : logic.previewRecsQuery.isError
                }
                onRetryRecommendations={() => {
                  if (logic.canonicalWorkId) void logic.recsQuery.refetch();
                  else void logic.previewRecsQuery.refetch();
                }}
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
                  runBookAction(() =>
                    logic.mutations.patchTrackingAsync({
                      workId: detail.work_id,
                      payload: { status: 'reading', started_rome_date: startedDate },
                    })
                  )
                }
                onUpdateCurrentStartDate={(startedDate) =>
                  runBookAction(() =>
                    logic.mutations.patchTrackingAsync({
                      workId: detail.work_id,
                      payload: { started_rome_date: startedDate },
                    })
                  )
                }
                onUpdateLogStartDate={(logId, startedDate) =>
                  runBookAction(() =>
                    logic.mutations.updateLogAsync({
                      logId,
                      payload: { started_rome_date: startedDate },
                    })
                  )
                }
                onOpenProgress={() => logic.setIsProgressModalOpen(true)}
                onOpenReadComplete={() => logic.openInlineReviewForm('standard')}
                onResumeReading={() => runBookAction(() => logic.mutations.resumeReadingAsync(detail.work_id))}
                onRestartAfterDrop={() => runBookAction(() => logic.mutations.restartAfterDropAsync({ workId: detail.work_id }))}
                onStartReread={() => runBookAction(() => logic.mutations.startRereadAsync({ workId: detail.work_id }))}
                onEditSession={(s) => logic.setEditingSession(s)}
                onDeleteSession={logic.handleDeleteSessionWithConfirm}
                onEditLog={(l) => logic.openInlineReviewForm('standard', l.id)}
                onDeleteLog={(l) => void logic.handleDeleteLogWithPreview(l)}
              />
            )}

            {logic.activeTab === 'saga' && (
              <BookSagaTab
                sagas={logic.fullSagas}
                allUserBooks={allUserBooks}
                currentWorkId={logic.canonicalWorkId}
                isLoading={logic.fullSagasQuery.isLoading}
                hasError={logic.fullSagasQuery.isError}
                sourceUnavailable={Boolean(logic.fullSagasQuery.data?.source_unavailable)}
                onRetry={() => void logic.fullSagasQuery.refetch()}
                onSelectVolume={logic.handleSelectSagaVolume}
                onQuickAddVolume={logic.handleQuickAddSagaVolume}
              />
            )}

            {logic.activeTab === 'review' && logic.canonicalWorkId && (
              <BookReviewTab
                workId={logic.canonicalWorkId}
                detail={detail}
                initialView={logic.reviewLaunchState.view}
                initialFriendId={logic.reviewLaunchState.friendId}
                initialReviewLogId={logic.reviewLaunchState.logId}
                initialFormPreset={logic.reviewLaunchState.formPreset}
                initialEditLogId={logic.reviewLaunchState.editLogId}
                launchNonce={logic.reviewLaunchState.nonce}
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
      />

      <PersonDetailModal
        isOpen={Boolean(activeAuthor)}
        bookAuthor={activeAuthor}
        allUserBooks={allUserBooks}
        zIndexClass="z-[10060]"
        onClose={() => setActiveAuthor(null)}
        onSelectBookWork={(item: BookAuthorWorkItem) => {
          setActiveAuthor(null);
          if (item.work_id != null) {
            if (item.work_id !== logic.canonicalWorkId) {
              logic.pushTarget({ mode: 'work', workId: item.work_id });
            }
            return;
          }
          logic.pushTarget({ mode: 'preview', group: buildAuthorWorkPreviewGroup(item) });
        }}
      />
    </BaseModal>
  );
};

export default BookDetailModal;
