// src/mobile/components/trackers/books/MobileBookDetailModal.tsx
import React, { useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import { BookOpen, Plus } from 'lucide-react';
import { EyeIcon, EyePlayIcon, EyeClosedIcon } from '@/components/shared/utils/Icons';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { useBackHandler } from '@/utils/backButtonManager';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';
import { resolveImageUrl } from '@/utils/imageUtils';
import { getMediaStatusConfig } from '@/utils/mediaStatusTheme';
import { findTrackedBookForRecommendation } from '@/utils/bookRecommendationsUtils';
import { MobileTrackerDetailBanner } from '@/mobile/components/trackers/shared/detail/MobileTrackerDetailBanner';
import {
  MobileTrackerDetailBottomBar,
  type MobileTrackerBottomBarTab,
} from '@/mobile/components/trackers/shared/detail/MobileTrackerDetailBottomBar';
import { BookReadingTab } from '@/components/trackers/books/detail/BookReadingTab';
import { BookRecommendationPreviewModal } from '@/components/trackers/books/detail/BookRecommendationPreviewModal';
import { MobileBookOverviewTab } from './detail/MobileBookOverviewTab';
import { MobileBookReviewTab } from './detail/MobileBookReviewTab';
import { MobileBookDetailDrawers } from './detail/MobileBookDetailDrawers';
import { useMediaLists } from '@/hooks/queries/useTrackersQueries';
import {
  useBookDetail,
  useBookFriendsReviews,
  useBookRecommendations,
} from '@/hooks/queries/useBookQueries';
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

type MobileBookTab = 'overview' | 'reading' | 'review';

interface MobileBookDetailModalProps {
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
  onSelectBook?: (book: Book) => void;
}

export const MobileBookDetailModal: React.FC<MobileBookDetailModalProps> = ({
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
}) => {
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
  const { data: friendsLogs = [] } = useBookFriendsReviews(targetId, isOpen && targetId > 0);
  const { data: recommendationsData, isLoading: isRecommendationsLoading } =
    useBookRecommendations(targetId, isOpen && targetId > 0);

  const [activeTab, setActiveTab] = useState<MobileBookTab>(
    initialTab === 'review' ? 'review' : initialTab === 'reading' ? 'reading' : 'overview'
  );
  const [isWritingReview, setIsWritingReview] = useState(false);
  const [isAdding, setIsAdding] = useState(false);
  const [previewRecommendation, setPreviewRecommendation] =
    useState<BookRecommendationItem | null>(null);
  const [isStatusModalOpen, setIsStatusModalOpen] = useState(false);
  const [isFormatModalOpen, setIsFormatModalOpen] = useState(false);
  const [isOptionsModalOpen, setIsOptionsModalOpen] = useState(false);
  const [isListsDrawerOpen, setIsListsDrawerOpen] = useState(false);
  const [isFriendsDrawerOpen, setIsFriendsDrawerOpen] = useState(false);
  const [isListManagerOpen, setIsListManagerOpen] = useState(false);
  const [isImageModalOpen, setIsImageModalOpen] = useState(false);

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

  useBackHandler(
    isOpen &&
      !previewRecommendation &&
      !isStatusModalOpen &&
      !isFormatModalOpen &&
      !isOptionsModalOpen &&
      !isListsDrawerOpen &&
      !isFriendsDrawerOpen &&
      !isListManagerOpen &&
      !isImageModalOpen,
    () => {
      onClose();
      return true;
    },
    25
  );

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
    if (existing && onSelectBook) {
      onSelectBook(existing);
      setActiveTab('overview');
      return;
    }
    setPreviewRecommendation(rec);
  };

  const backdropUrl = resolveTrackerImageUrl(
    book.custom_backdrop_path || book.custom_poster_path || book.cover_url,
    'w780'
  );
  const genres = (book.genres || '')
    .split(',')
    .map((g) => g.trim())
    .filter(Boolean);
  const statusConfig = getMediaStatusConfig(isTracked ? book.status : null);

  const statusIconNode = !isTracked ? (
    <Plus className="w-5 h-5" />
  ) : book.status === 'read' ? (
    <EyeIcon className="w-5 h-5" />
  ) : book.status === 'reading' ? (
    <EyePlayIcon className="w-5 h-5" />
  ) : (
    <EyeClosedIcon className="w-5 h-5" />
  );

  const bottomTabs: MobileTrackerBottomBarTab<MobileBookTab>[] = [
    {
      id: 'overview',
      label: 'Panoramica',
      icon: (
        <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={2}
            d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
          />
        </svg>
      ),
    },
    {
      id: 'reading',
      label: 'Lettura',
      icon: <BookOpen className="w-5 h-5" />,
    },
    {
      id: 'review',
      label: 'Recensioni',
      badge: book.logs.length > 0 ? book.logs.length : undefined,
      icon: (
        <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={2}
            d="M11.049 2.927c.3-.921 1.603-.921 1.902 0l1.519 4.674a1 1 0 00.95.69h4.915c.969 0 1.371 1.24.588 1.81l-3.976 2.888a1 1 0 00-.363 1.118l1.518 4.674c.3.922-.755 1.688-1.538 1.118l-3.976-2.888a1 1 0 00-1.176 0l-3.976 2.888c-.783.57-1.838-.197-1.538-1.118l1.518-4.674a1 1 0 00-.363-1.118l-3.976-2.888c-.784-.57-.38-1.81.588-1.81h4.914a1 1 0 00.951-.69l1.519-4.674z"
          />
        </svg>
      ),
    },
  ];

  const renderUntrackedPrompt = (message: string) => (
    <div className="flex-1 flex flex-col items-center justify-center gap-4 py-12 text-center">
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

  return createPortal(
    <div className="fixed inset-0 z-[10030] bg-gray-50 flex flex-col h-[100dvh] w-full overflow-hidden pointer-events-auto animate-fadeIn select-none">
      {/* 1. BANNER SUPERIORE CONDIVISO */}
      <MobileTrackerDetailBanner
        backdropUrl={backdropUrl}
        title={book.title}
        genres={genres}
        friends={friendsDisplay}
        lists={isTracked ? listsWithBook : []}
        StatusIcon={statusIconNode}
        statusColor={statusConfig.tabBg}
        onStatusClick={() => {
          if (isTracked) setIsStatusModalOpen(true);
          else void handleAddCurrentBook();
        }}
        onClose={onClose}
        onOpenOptions={isTracked ? () => setIsOptionsModalOpen(true) : undefined}
        onOpenFriendsDrawer={() => setIsFriendsDrawerOpen(true)}
        onOpenListsDrawer={isTracked ? () => setIsListsDrawerOpen(true) : undefined}
        optionsTitle="Opzioni libro"
        closeAriaLabel="Chiudi dettaglio libro"
      />

      {/* 2. CONTENUTO SCROLLABILE */}
      <div
        className={`flex-1 min-h-0 flex flex-col relative ${
          isWritingReview
            ? 'overflow-visible z-40'
            : 'overflow-y-auto p-4 scrollbar-none [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]'
        }`}
      >
        {activeTab === 'overview' && (
          <MobileBookOverviewTab
            book={book}
            isTracked={isTracked}
            isAdding={isAdding}
            allBooks={allBooks}
            recommendations={recommendationsData?.recommendations || []}
            isLoadingRecommendations={isRecommendationsLoading}
            onSelectRecommendation={handleSelectRecommendation}
            onToggleLibrary={handleToggleLibrary}
            onUpdateBook={(payload) => onUpdateBook(book.book_id, payload)}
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
            <MobileBookReviewTab
              book={book}
              initialReviewLogId={initialReviewLogId}
              onWritingReviewChange={setIsWritingReview}
            />
          ) : (
            renderUntrackedPrompt(
              'Aggiungi questo libro alla tua libreria per scrivere recensioni o salvare citazioni.'
            )
          ))}
      </div>

      {/* 3. BARRA INFERIORE CONDIVISA (Panoramica | Lettura | Recensioni) */}
      <MobileTrackerDetailBottomBar
        activeTab={activeTab}
        tabs={bottomTabs}
        onTabChange={setActiveTab}
      />

      {/* 4. DRAWERS E MODALI SECONDARI */}
      {isTracked && (
        <MobileBookDetailDrawers
          book={book}
          listsWithBook={listsWithBook}
          friendsDisplay={friendsDisplay}
          isStatusModalOpen={isStatusModalOpen}
          onCloseStatusModal={() => setIsStatusModalOpen(false)}
          isFormatModalOpen={isFormatModalOpen}
          onOpenFormatModal={() => setIsFormatModalOpen(true)}
          onCloseFormatModal={() => setIsFormatModalOpen(false)}
          isOptionsModalOpen={isOptionsModalOpen}
          onCloseOptionsModal={() => setIsOptionsModalOpen(false)}
          isListsDrawerOpen={isListsDrawerOpen}
          onCloseListsDrawer={() => setIsListsDrawerOpen(false)}
          isFriendsDrawerOpen={isFriendsDrawerOpen}
          onCloseFriendsDrawer={() => setIsFriendsDrawerOpen(false)}
          isListManagerOpen={isListManagerOpen}
          onOpenListManager={() => setIsListManagerOpen(true)}
          onCloseListManager={() => setIsListManagerOpen(false)}
          isImageModalOpen={isImageModalOpen}
          onOpenImageModal={() => setIsImageModalOpen(true)}
          onCloseImageModal={() => setIsImageModalOpen(false)}
          onUpdateBook={onUpdateBook}
          onMarkBookRead={onMarkBookRead}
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
            onSelectBook?.(added);
            setActiveTab('overview');
          }}
          zIndexClass="z-[10060]"
        />
      )}
    </div>,
    document.body
  );
};
