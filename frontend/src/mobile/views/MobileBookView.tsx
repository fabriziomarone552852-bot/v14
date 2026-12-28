// src/mobile/views/MobileBookView.tsx
import React, { useCallback, useState } from 'react';
import PageLoadingState from '@/components/shared/feedback/PageLoadingState';
import PageErrorState from '@/components/shared/feedback/PageErrorState';
import RandomTrackerModal from '@/components/trackers/shared/RandomTrackerModal';
import { BookManualCreateModal } from '@/components/trackers/books/BookManualCreateModal';
import { MobileTrackerPaginationDots } from '@/mobile/components/trackers/shared';
import { MobileBookUpcomingSlide } from '@/mobile/components/trackers/books/MobileBookUpcomingSlide';
import { MobileBookReadingSlide } from '@/mobile/components/trackers/books/MobileBookReadingSlide';
import { MobileBookDashboardSlide } from '@/mobile/components/trackers/books/MobileBookDashboardSlide';
import { MobileBookCatalogModal } from '@/mobile/components/trackers/books/MobileBookCatalogModal';
import { MobileBookSearchModal } from '@/mobile/components/trackers/books/MobileBookSearchModal';
import { MobileBookDetailModal } from '@/mobile/components/trackers/books/MobileBookDetailModal';
import { MobileBookStatsModal } from '@/mobile/components/trackers/books/MobileBookStatsModal';
import { useBookPageLogic } from '@/hooks/trackers/useBookPageLogic';
import { useTrackerHeader } from '@/context/TrackerHeaderContext';
import { useMobileHorizontalSlidePages } from '@/mobile/hooks/useMobileHorizontalSlidePages';
import { SelectModalDialog } from '@/components/shared/form/SelectModalDialog';
import { filterListsByMediaType } from '@/utils/trackerListUtils';
import type { Book } from '@/types/books';

export const MobileBookView: React.FC = () => {
  const {
    books,
    isLoading,
    isError,
    handleRetry,
    goal,
    currentBooksRead,
    goalPercent,
    myQuotes,
    myLists,
    hasActiveFilters,
    isRandomModalOpen,
    setRandomModalOpen,
    statsModalOpen,
    setStatsModalOpen,
    isManualCreateOpen,
    setIsManualCreateOpen,
    detailModalOpen,
    setDetailModalOpen,
    detailModalBook,
    detailModalTab,
    openBookDetail,
    handleAddExternalBook,
    handleRemoveBookWithConfirm,
    mutations,
  } = useBookPageLogic();

  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [isCatalogOpen, setIsCatalogOpen] = useState(false);
  const [isListsModalOpen, setIsListsModalOpen] = useState(false);

  const handleOpenSearch = useCallback(() => setIsSearchOpen(true), []);
  const handleOpenRandom = useCallback(() => setRandomModalOpen(true), [setRandomModalOpen]);

  useTrackerHeader({
    onOpenSearch: handleOpenSearch,
    onOpenRandom: handleOpenRandom,
    hasActiveFilters,
  });

  // 3 slide circolari simmetriche alle Serie TV:
  // 0 = Uscite & Timeline, 1 = In Lettura (iniziale), 2 = Dashboard
  const {
    activePageIndex,
    setActivePageIndex,
    getSlideClass,
    handleTouchStart,
    handleTouchEnd,
    handleTouchCancel,
  } = useMobileHorizontalSlidePages<0 | 1 | 2>({
    pageCount: 3,
    initialPage: 1,
    circular: true,
  });

  if (isLoading) {
    return <PageLoadingState messages={['Caricamento Libri Mobile...']} />;
  }

  if (isError) {
    return <PageErrorState message="Errore nel caricamento dei libri." onRetry={handleRetry} />;
  }

  const bookLists = filterListsByMediaType(myLists, 'book');

  return (
    <div
      className="h-full w-full flex flex-col justify-between overflow-hidden animate-fadeIn relative select-none"
      onTouchStart={handleTouchStart}
      onTouchEnd={handleTouchEnd}
      onTouchCancel={handleTouchCancel}
    >
      <div className="flex-1 min-h-0 w-full max-w-lg mx-auto flex flex-col pl-[calc(var(--vita-safe-left)+8px)] pr-[calc(var(--vita-safe-right)+8px)]">
      <div className="flex-1 min-h-0 relative overflow-hidden">
        {/* SLIDE 0 (SINISTRA): PROSSIME USCITE IT & TIMELINE LETTURE */}
        <MobileBookUpcomingSlide
          className={getSlideClass(0)}
          books={books}
          onOpenBookDetail={(b) => openBookDetail(b)}
        />

        {/* SLIDE 1 (CENTRALE, INIZIALE): IN LETTURA */}
        <MobileBookReadingSlide
          className={getSlideClass(1)}
          books={books}
          onOpenBookDetail={(b) => openBookDetail(b)}
          onSaveProgress={(bookId, payload) => mutations.recordProgress({ bookId, payload })}
          onMarkRead={(bookId) => mutations.markBookRead({ bookId, isHistoric: false })}
          onResumeBook={(bookId) => mutations.updateBook({ bookId, payload: { status: 'reading' } })}
          onOpenCatalog={() => setIsCatalogOpen(true)}
        />

        {/* SLIDE 2 (DESTRA): DASHBOARD */}
        <MobileBookDashboardSlide
          className={getSlideClass(2)}
          goalPercent={goalPercent}
          currentBooksRead={currentBooksRead}
          goal={goal}
          books={books}
          myQuotes={myQuotes}
          myLists={myLists}
          onOpenBookDetail={(b) => openBookDetail(b)}
          onOpenStats={() => setStatsModalOpen(true)}
          onOpenCatalog={() => setIsCatalogOpen(true)}
          onOpenPersonalLists={() => setIsListsModalOpen(true)}
          onOpenManualCreate={() => setIsManualCreateOpen(true)}
        />
      </div>
      </div>

      <MobileTrackerPaginationDots
        activePageIndex={activePageIndex}
        onSelectPage={(idx: number) => setActivePageIndex(idx as 0 | 1 | 2)}
        labels={['Uscite & Timeline', 'In Lettura', 'Dashboard']}
      />

      {/* Modali */}
      <MobileBookSearchModal
        isOpen={isSearchOpen}
        onClose={() => setIsSearchOpen(false)}
        books={books}
        onOpenBookDetail={(b) => openBookDetail(b)}
        onAddExternalBook={handleAddExternalBook}
        onRemoveBook={handleRemoveBookWithConfirm}
        onOpenManualCreate={() => setIsManualCreateOpen(true)}
      />

      <MobileBookCatalogModal
        isOpen={isCatalogOpen}
        onClose={() => setIsCatalogOpen(false)}
        books={books}
        onOpenBookDetail={(b) => {
          setIsCatalogOpen(false);
          openBookDetail(b);
        }}
      />

      {detailModalOpen && detailModalBook && (
        <MobileBookDetailModal
          isOpen={detailModalOpen}
          onClose={() => setDetailModalOpen(false)}
          bookTarget={detailModalBook}
          allBooks={books}
          initialTab={detailModalTab}
          onAddExternalBook={(res, status) => handleAddExternalBook(res, false, status)}
          onUpdateBook={(bookId, payload) => mutations.updateBook({ bookId, payload })}
          onRecordProgress={(bookId, payload) => mutations.recordProgress({ bookId, payload })}
          onAddLog={(bookId, payload) => mutations.addBookLog({ bookId, payload })}
          onUpdateLog={(logId, payload) => mutations.updateBookLog({ logId, payload })}
          onDeleteLog={(logId) => mutations.deleteBookLog(logId)}
          onDeleteSession={(sessionId) => mutations.deleteSession(sessionId)}
          onMarkBookRead={(bookId, isHistoric) => mutations.markBookRead({ bookId, isHistoric })}
          onAddQuote={(bookId, quoteText, pageNumber) =>
            mutations.addQuote({ bookId, quote_text: quoteText, page_number: pageNumber })
          }
          onDeleteQuote={(quoteId) => mutations.deleteQuote(quoteId)}
          onRemoveBook={handleRemoveBookWithConfirm}
          onSelectBook={(b) => openBookDetail(b)}
        />
      )}

      <MobileBookStatsModal
        isOpen={statsModalOpen}
        onClose={() => setStatsModalOpen(false)}
      />

      <RandomTrackerModal
        isOpen={isRandomModalOpen}
        onClose={() => setRandomModalOpen(false)}
        items={books}
        onItemClick={(item) => {
          setRandomModalOpen(false);
          openBookDetail(item as Book);
        }}
        modalTitle="Cosa leggere oggi?"
        emptyMessage="Nessun libro salvato nella libreria."
        noUnstartedMessage="Non hai nessun libro da leggere in lista!"
      />

      <BookManualCreateModal
        isOpen={isManualCreateOpen}
        onClose={() => setIsManualCreateOpen(false)}
        onCreate={mutations.createManualBookAsync}
        isSubmitting={mutations.isCreatingManual}
        onCreated={(created) => openBookDetail(created)}
      />

      {/* Modale Liste Personali Libri */}
      <SelectModalDialog
        isOpen={isListsModalOpen}
        onClose={() => setIsListsModalOpen(false)}
        title={`Le tue Liste Libri (${bookLists.length})`}
        zIndex={10035}
      >
        {bookLists.length === 0 ? (
          <div className="p-6 text-center text-xs text-gray-500">
            Nessuna lista contiene ancora libri. Apri un libro e tocca l'icona Liste in alto per aggiungerlo!
          </div>
        ) : (
          <div className="divide-y divide-gray-100">
            {bookLists.map((lst) => {
              const items = (lst.items || []).filter(
                (it) => it.media_type === 'book' || Boolean(it.book_id)
              );
              return (
                <div key={lst.id} className="p-3.5 space-y-2">
                  <div className="flex items-center justify-between">
                    <p className="text-sm font-extrabold text-gray-900">{lst.name}</p>
                    <span className="text-xs font-bold text-blue-600">{items.length} libri</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {items.map((it) => {
                      const targetId = it.book_id ?? it.book?.id;
                      const match = books.find((b) => b.book_id === targetId);
                      return (
                        <button
                          key={it.id}
                          type="button"
                          onClick={() => {
                            setIsListsModalOpen(false);
                            if (match) openBookDetail(match);
                          }}
                          className="px-2.5 py-1 rounded-lg bg-gray-100 text-xs font-bold text-gray-700 cursor-pointer"
                        >
                          {match?.title || it.book?.title || 'Libro'}
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </SelectModalDialog>
    </div>
  );
};

export default MobileBookView;
