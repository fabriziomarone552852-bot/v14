// src/components/trackers/books/detail/BookDetailModal.tsx
import React, { useMemo, useRef, useState } from 'react';
import { BookOpen, Plus } from 'lucide-react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';
import { getMediaBorderClass } from '@/utils/mediaStatusTheme';
import { findTrackedBookForRecommendation } from '@/utils/bookRecommendationsUtils';
import { TrackerDetailListsDrawer } from '@/components/trackers/shared/detail/TrackerDetailListsDrawer';
import { TrackerDetailFriendsDrawer } from '@/components/trackers/shared/detail/TrackerDetailFriendsDrawer';
import { TrackerListManagerModal } from '@/components/trackers/shared/detail/TrackerListManagerModal';
import { TrackerListDetailModal } from '@/components/trackers/shared/detail/TrackerListDetailModal';
import { TrackerImageModal } from '@/components/trackers/shared/detail/TrackerImageModal';
import { useMediaLists } from '@/hooks/queries/useTrackersQueries';
import {
  useBookDetail,
  useBookFriendsReviews,
  useBookRecommendations,
} from '@/hooks/queries/useBookQueries';
import { resolveImageUrl } from '@/utils/imageUtils';
import { BookDetailHeader } from './BookDetailHeader';
import { BookDetailSidebar } from './BookDetailSidebar';
import { BookOverviewTab } from './BookOverviewTab';
import { BookReadingTab } from './BookReadingTab';
import { BookReviewTab } from './BookReviewTab';
import { BookRecommendationPreviewModal } from './BookRecommendationPreviewModal';
import {
  extractBookId,
  findMatchingTrackedBook,
  isBookSearchResult,
  searchResultToPreviewBook,
  type Book,
  type BookDetailTarget,
  type BookLogCreatePayload,
  type BookLogUpdatePayload,
  type BookProgressPayload,
  type BookRecommendationItem,
  type BookSearchResult,
  type BookStatus,
  type BookUpdatePayload,
} from '@/types/books';
import type { BookDetailTabType } from '@/hooks/trackers/useBookPageLogic';
import type { SeriesFriendDisplayItem } from '@/types/trackers';

interface BookDetailModalProps {
  isOpen: boolean;
  onClose: () => void;
  bookTarget: BookDetailTarget;
  allBooks: Book[];
  initialTab?: BookDetailTabType;
  initialReviewLogId?: number;
  onAddExternalBook?: (
    result: BookSearchResult,
    status?: BookStatus
  ) => Promise<Book | null | undefined>;
  onUpdateBook: (bookId: number, payload: BookUpdatePayload) => void;
  onRecordProgress: (bookId: number, payload: BookProgressPayload) => void;
  onAddLog?: (bookId: number, payload: BookLogCreatePayload) => void;
  onUpdateLog?: (logId: number, payload: BookLogUpdatePayload) => void;
  onDeleteLog?: (logId: number) => void;
  onDeleteSession: (sessionId: number) => void;
  onMarkBookRead: (bookId: number, isHistoric?: boolean) => void;
  onAddQuote?: (bookId: number, quoteText: string, pageNumber?: number | null) => void;
  onDeleteQuote?: (quoteId: number) => void;
  onRemoveBook: (book: Book) => void;
  onSelectBook: (book: Book) => void;
  onAuthorClick?: (author: string) => void;
  onGenreClick?: (genre: string) => void;
  zIndexClass?: string;
}

export const BookDetailModal: React.FC<BookDetailModalProps> = ({
  isOpen,
  onClose,
  bookTarget,
  allBooks,
  initialTab = 'overview',
  initialReviewLogId,
  onAddExternalBook,
  onUpdateBook,
  onRecordProgress,
  onDeleteSession,
  onMarkBookRead,
  onRemoveBook,
  onSelectBook,
  onAuthorClick,
  onGenreClick,
  zIndexClass = 'z-[10020]',
}) => {
  const posterRef = useRef<HTMLDivElement>(null);
  const [isWritingReview, setIsWritingReview] = useState(false);
  const [isAdding, setIsAdding] = useState(false);
  const [previewRecommendation, setPreviewRecommendation] =
    useState<BookRecommendationItem | null>(null);

  const trackedBook = useMemo(
    () => findMatchingTrackedBook(allBooks, bookTarget),
    [allBooks, bookTarget]
  );
  const targetId = trackedBook?.book_id ?? extractBookId(bookTarget);
  const { data: fetchedBook } = useBookDetail(targetId, isOpen && !trackedBook && targetId > 0);

  const previewBook = useMemo(() => {
    if (trackedBook || fetchedBook) return null;
    return isBookSearchResult(bookTarget) ? searchResultToPreviewBook(bookTarget) : null;
  }, [trackedBook, fetchedBook, bookTarget]);

  const book = trackedBook || fetchedBook || previewBook;
  const isTracked = Boolean(trackedBook || (fetchedBook && fetchedBook.status !== 'untracked'));

  const { data: myLists = [] } = useMediaLists();
  const { data: friendsLogs = [], isLoading: isFriendsLoading } = useBookFriendsReviews(
    targetId,
    isOpen && targetId > 0
  );
  const { data: recommendationsData, isLoading: isRecommendationsLoading } =
    useBookRecommendations(targetId, isOpen && targetId > 0);

  const [activeTab, setActiveTab] = useState<BookDetailTabType>(initialTab);
  const [showFriendsPanel, setShowFriendsPanel] = useState(false);
  const [showListsPanel, setShowListsPanel] = useState(false);
  const [isListManagerOpen, setIsListManagerOpen] = useState(false);
  const [isImageModalOpen, setIsImageModalOpen] = useState(false);
  const [listDetailId, setListDetailId] = useState<number | null>(null);

  const listsWithBook = useMemo(
    () =>
      targetId > 0
        ? myLists.filter((l) =>
            (l.items || []).some((it) => it.book_id === targetId || it.book?.id === targetId)
          )
        : [],
    [myLists, targetId]
  );

  const friendsDisplay = useMemo<SeriesFriendDisplayItem[]>(() => {
    const seen = new Set<number>();
    const out: SeriesFriendDisplayItem[] = [];
    for (const fl of friendsLogs) {
      if (seen.has(fl.friend_id)) continue;
      seen.add(fl.friend_id);
      out.push({
        id: fl.friend_id,
        name: fl.friend_name,
        avatar: fl.friend_avatar ? resolveImageUrl(fl.friend_avatar) : '/default-avatar.png',
        status: fl.status || 'read',
      });
    }
    return out;
  }, [friendsLogs]);

  const sagaBooks = useMemo(() => {
    if (!book?.series_name) return [];
    const norm = book.series_name.trim().toLowerCase();
    return allBooks
      .filter((b) => (b.series_name || '').trim().toLowerCase() === norm)
      .sort((a, b) => (a.series_position ?? 999) - (b.series_position ?? 999));
  }, [allBooks, book?.series_name]);

  if (!isOpen || !book) return null;

  const handleAddCurrentBook = async () => {
    if (isTracked || isAdding || !onAddExternalBook || !isBookSearchResult(bookTarget)) return;
    setIsAdding(true);
    try {
      await onAddExternalBook(bookTarget, 'to_read');
    } finally {
      setIsAdding(false);
    }
  };

  const handleToggleLibrary = () => {
    if (isTracked) {
      onRemoveBook(book);
    } else {
      void handleAddCurrentBook();
    }
  };

  const handleSelectRecommendation = (rec: BookRecommendationItem) => {
    const existing = findTrackedBookForRecommendation(rec, allBooks);
    if (existing) {
      onSelectBook(existing);
      setActiveTab('overview');
      return;
    }
    setPreviewRecommendation(rec);
  };

  const posterUrl =
    resolveTrackerImageUrl(book.custom_poster_path || book.cover_url, 'w500') || '/no-poster.png';
  const backdropUrl = resolveTrackerImageUrl(
    book.custom_backdrop_path || book.custom_poster_path || book.cover_url,
    'w780'
  );
  const genres = (book.genres || '')
    .split(',')
    .map((g) => g.trim())
    .filter(Boolean);

  const renderUntrackedPrompt = (message: string) => (
    <div className="flex-1 h-full flex flex-col items-center justify-center gap-4 py-12">
      <EmptyState message={message} />
      {onAddExternalBook && (
        <button
          type="button"
          disabled={isAdding}
          onClick={() => void handleAddCurrentBook()}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-xs font-bold shadow-sm transition-colors cursor-pointer"
        >
          <Plus className="w-4 h-4" />
          <span>{isAdding ? 'Aggiunta...' : 'Aggiungi alla libreria'}</span>
        </button>
      )}
    </div>
  );

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title=""
      maxWidthClass="max-w-5xl"
      hideHeader={true}
      zIndexClass={zIndexClass}
    >
      <div
        className={`-m-6 relative flex flex-col ${
          activeTab === 'review' && isWritingReview
            ? 'h-[88vh] max-h-[88vh]'
            : 'min-h-[70vh] max-h-[85vh]'
        } rounded-2xl overflow-hidden bg-gray-50 transition-[height,min-height] duration-200`}
      >
        <BookDetailHeader
          backdropUrl={backdropUrl}
          onClose={onClose}
          isUserTracked={isTracked}
          status={book.status}
          isObtained={Boolean(book.is_obtained || book.obtained_at)}
          obtainedAt={book.obtained_at}
          onToggleObtained={() =>
            onUpdateBook(book.book_id, { is_obtained: !book.is_obtained && !book.obtained_at })
          }
          onMarkHistoric={() => onMarkBookRead(book.book_id, true)}
          onTogglePaused={() =>
            onUpdateBook(book.book_id, {
              status: book.status === 'on_hold' ? 'reading' : 'on_hold',
            })
          }
          onToggleDropped={() =>
            onUpdateBook(book.book_id, {
              status: book.status === 'dropped' ? 'reading' : 'dropped',
            })
          }
          genres={genres}
          onGenreClick={onGenreClick}
          isFriendsLoading={isFriendsLoading}
          friends={friendsDisplay}
          onOpenFriendsPanel={() => {
            setShowListsPanel(false);
            setShowFriendsPanel(true);
          }}
          getStatusBorderColor={(st) => getMediaBorderClass(st)}
          listsWithBook={listsWithBook}
          onOpenListManager={() => setIsListManagerOpen(true)}
          onOpenListDrawer={(id) => {
            if (id) {
              setListDetailId(id);
            } else {
              setShowFriendsPanel(false);
              setShowListsPanel(true);
            }
          }}
          posterRef={posterRef}
        />

        <div className="flex-1 flex min-h-0 relative z-20">
          <BookDetailSidebar
            posterUrl={posterUrl}
            title={book.title}
            status={book.status}
            isTracked={isTracked}
            isAdding={isAdding}
            progressPercent={book.progress_percent}
            activeTab={activeTab}
            onTabChange={setActiveTab}
            onOpenImageModal={() => setIsImageModalOpen(true)}
            onToggleLibrary={handleToggleLibrary}
            onMarkReadQuick={() => {
              if (isTracked) onMarkBookRead(book.book_id, false);
            }}
            hasSaga={sagaBooks.length > 1}
            reviewsCount={book.logs.length}
            posterRef={posterRef}
          />

          <div className="flex-1 min-w-0 overflow-y-auto overflow-x-hidden bg-transparent modal-scrollbar p-6 relative z-10">
            {activeTab === 'overview' && (
              <BookOverviewTab
                book={book}
                isTracked={isTracked}
                allBooks={allBooks}
                recommendations={recommendationsData?.recommendations || []}
                isLoadingRecommendations={isRecommendationsLoading}
                onSelectRecommendation={handleSelectRecommendation}
                onUpdateBook={(payload) => onUpdateBook(book.book_id, payload)}
                onAuthorClick={onAuthorClick}
              />
            )}

            {activeTab === 'reading' &&
              (isTracked ? (
                <BookReadingTab
                  book={book}
                  onRecordProgress={(payload) => onRecordProgress(book.book_id, payload)}
                  onCompleteBook={() => onMarkBookRead(book.book_id, false)}
                  onDeleteSession={onDeleteSession}
                />
              ) : (
                renderUntrackedPrompt(
                  'Aggiungi questo libro alla tua libreria per tracciare avanzamento e sessioni di lettura.'
                )
              ))}

            {activeTab === 'review' &&
              (isTracked ? (
                <BookReviewTab
                  book={book}
                  initialReviewLogId={initialReviewLogId}
                  onWritingReviewChange={setIsWritingReview}
                />
              ) : (
                renderUntrackedPrompt(
                  'Aggiungi questo libro alla tua libreria per scrivere recensioni o salvare citazioni.'
                )
              ))}

            {activeTab === 'saga' && (
              <div className="flex flex-col gap-4 animate-fadeIn">
                <h3 className="text-xs font-extrabold uppercase tracking-wider text-gray-500">
                  Volumi in &ldquo;{book.series_name}&rdquo;
                </h3>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                  {sagaBooks.map((sb) => {
                    const sbCover = resolveTrackerImageUrl(sb.custom_poster_path || sb.cover_url, 'w300');
                    const isCurrent = sb.book_id === book.book_id;
                    return (
                      <div
                        key={sb.book_id}
                        onClick={() => onSelectBook(sb)}
                        className={`flex items-center gap-3 p-3 rounded-2xl border cursor-pointer transition-all shadow-2xs ${
                          isCurrent
                            ? 'bg-blue-50 border-blue-400'
                            : 'bg-white border-gray-200 hover:border-blue-300 hover:shadow-sm'
                        }`}
                      >
                        <div className="w-11 h-16 rounded-lg overflow-hidden bg-gray-100 shrink-0">
                          {sbCover ? (
                            <img src={sbCover} alt={sb.title} className="w-full h-full object-cover" />
                          ) : (
                            <div className="w-full h-full flex items-center justify-center text-gray-400">
                              <BookOpen className="w-4 h-4" />
                            </div>
                          )}
                        </div>
                        <div className="min-w-0">
                          {sb.series_position !== null && sb.series_position !== undefined && (
                            <span className="text-[10px] font-black text-blue-600 uppercase">
                              Vol. #{sb.series_position}
                            </span>
                          )}
                          <p className="text-xs font-bold text-gray-900 line-clamp-2">{sb.title}</p>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </div>

        <TrackerDetailListsDrawer
          isOpen={showListsPanel}
          onClose={() => setShowListsPanel(false)}
          lists={listsWithBook}
          onSelectList={(id) => {
            setShowListsPanel(false);
            setListDetailId(id);
          }}
          onOpenManager={() => {
            setShowListsPanel(false);
            setIsListManagerOpen(true);
          }}
        />

        <TrackerDetailFriendsDrawer
          isOpen={showFriendsPanel}
          onClose={() => setShowFriendsPanel(false)}
          friends={friendsDisplay}
          getStatusBorderColor={(st) => getMediaBorderClass(st)}
          mediaType="books"
        />
      </div>

      {isTracked && isListManagerOpen && (
        <TrackerListManagerModal
          isOpen={isListManagerOpen}
          onClose={() => setIsListManagerOpen(false)}
          bookId={book.book_id}
          zIndexClass="z-[10050]"
        />
      )}

      {listDetailId !== null && (
        <TrackerListDetailModal
          isOpen={listDetailId !== null}
          onClose={() => setListDetailId(null)}
          listId={listDetailId}
          zIndexClass="z-[10050]"
        />
      )}

      {isTracked && isImageModalOpen && (
        <TrackerImageModal
          isOpen={isImageModalOpen}
          onClose={() => setIsImageModalOpen(false)}
          currentUrl={book.custom_poster_path || book.cover_url || ''}
          onSave={(url) => {
            onUpdateBook(book.book_id, { custom_poster_path: url || null });
            setIsImageModalOpen(false);
          }}
          zIndexClass="z-[10050]"
        />
      )}

      {previewRecommendation && onAddExternalBook && (
        <BookRecommendationPreviewModal
          isOpen={Boolean(previewRecommendation)}
          onClose={() => setPreviewRecommendation(null)}
          recommendation={previewRecommendation}
          onAddBook={(res, st) => onAddExternalBook(res, st)}
          onOpenAddedBook={(added) => {
            setPreviewRecommendation(null);
            onSelectBook(added);
            setActiveTab('overview');
          }}
          zIndexClass="z-[10060]"
        />
      )}
    </BaseModal>
  );
};
