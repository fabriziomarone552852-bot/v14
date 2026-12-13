// src/views/BookPage.tsx
import React from 'react';
import PageLoadingState from '@/components/shared/feedback/PageLoadingState';
import PageErrorState from '@/components/shared/feedback/PageErrorState';
import { TrackerHeader } from '@/components/trackers/shared/TrackerHeader';
import RandomTrackerModal from '@/components/trackers/shared/RandomTrackerModal';
import { TopBookCards } from '@/components/trackers/books/TopBookCards';
import { BookLibrary } from '@/components/trackers/books/BookLibrary';
import { BookQuoteWidget } from '@/components/trackers/books/BookQuoteWidget';
import { BookReadingSidebarWidget } from '@/components/trackers/books/BookReadingSidebarWidget';
import { UpcomingBookCalendarWidget } from '@/components/trackers/books/UpcomingBookCalendarWidget';
import { BookFilterModal } from '@/components/trackers/books/BookFilterModal';
import { BookManualCreateModal } from '@/components/trackers/books/BookManualCreateModal';
import { BookDetailModal } from '@/components/trackers/books/detail/BookDetailModal';
import { BookStatsModal } from '@/components/trackers/books/stats/BookStatsModal';
import { useBookPageLogic } from '@/hooks/trackers/useBookPageLogic';
import type { Book } from '@/types/books';

const BookPage: React.FC = () => {
  const {
    books,
    isLoading,
    isError,
    handleRetry,
    goal,
    currentBooksRead,
    goalPercent,
    goalViewType,
    setGoalViewType,
    myQuotes,
    myLists,
    displayBooks,
    activeTab,
    setActiveTab,
    filters,
    searchQuery,
    hasActiveFilters,
    handleFilterChange,
    handleResetFilters,
    debouncedQuery,
    setDebouncedQuery,
    isGlobalSearchActive,
    isSearchLoading,
    searchResults,
    hasMoreResults,
    isFetchingMore,
    fetchMoreResults,
    isFilterModalOpen,
    setIsFilterModalOpen,
    isManualCreateOpen,
    setIsManualCreateOpen,
    isQuoteExpanded,
    setIsQuoteExpanded,
    isRandomModalOpen,
    setRandomModalOpen,
    statsModalOpen,
    setStatsModalOpen,
    detailModalOpen,
    setDetailModalOpen,
    detailModalBook,
    detailModalTab,
    openBookDetail,
    handleAddExternalBook,
    handleRemoveBookWithConfirm,
    handleGenreClick,
    handleAuthorClick,
    mutations,
  } = useBookPageLogic();

  if (isLoading) {
    return <PageLoadingState messages={['Caricamento Libreria Libri...']} />;
  }

  if (isError) {
    return <PageErrorState message="Errore nel caricamento dei Libri." onRetry={handleRetry} />;
  }

  return (
    <div className="flex flex-col gap-5 max-w-[1600px] mx-auto min-h-full xl:h-full xl:overflow-hidden relative p-2 xl:p-0">
      <TrackerHeader
        title="Libri"
        goalLabel="Obiettivo Annuale di Libri"
        goalPercent={goalPercent}
        goalViewType={goalViewType}
        onToggleGoalViewType={() =>
          setGoalViewType((prev) => (prev === 'percent' ? 'fraction' : 'percent'))
        }
        currentCount={currentBooksRead}
        goalTotal={goal}
        onOpenStats={() => setStatsModalOpen(true)}
        onOpenRandom={() => setRandomModalOpen(true)}
        statsButtonTitle="Vedi Statistiche Libri"
        randomButtonTooltip="Non sai cosa leggere? Scegliamo un libro per te!"
      />

      {/* TOP ROW: 3 GLASS CARDS */}
      <TopBookCards books={books} openBookDetail={(b) => openBookDetail(b)} />

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 flex-1 min-h-0">
        <BookLibrary
          setIsFilterModalOpen={setIsFilterModalOpen}
          hasActiveFilters={hasActiveFilters}
          searchQuery={searchQuery}
          setDebouncedQuery={setDebouncedQuery}
          handleFilterChange={handleFilterChange}
          filters={filters}
          activeTab={activeTab}
          setActiveTab={setActiveTab}
          debouncedQuery={debouncedQuery}
          isGlobalSearchActive={isGlobalSearchActive}
          isSearchLoading={isSearchLoading}
          searchResults={searchResults}
          books={books}
          displayBooks={displayBooks}
          openBookDetail={(b) => openBookDetail(b)}
          onAddExternalBook={handleAddExternalBook}
          onRemoveBook={handleRemoveBookWithConfirm}
          onOpenManualCreate={() => setIsManualCreateOpen(true)}
          hasMoreResults={hasMoreResults}
          isFetchingMore={isFetchingMore}
          fetchMoreResults={fetchMoreResults}
        />

        {/* SIDEBAR DESTRA (4 Colonne — identica a Film e Serie TV) */}
        <div className="xl:col-span-4 flex flex-col gap-6 h-[600px] xl:h-full min-h-0 overflow-y-auto overscroll-x-none no-scrollbar pr-2">
          <BookQuoteWidget
            myQuotes={myQuotes}
            isQuoteExpanded={isQuoteExpanded}
            setIsQuoteExpanded={setIsQuoteExpanded}
          />

          <div className="mx-2 mb-4 overflow-visible flex-1 flex flex-col min-h-0 relative">
            <div
              className={`absolute inset-0 transition-all duration-500 ease-in-out origin-top flex flex-col min-h-0 ${
                isQuoteExpanded
                  ? 'opacity-0 pointer-events-none translate-y-4'
                  : 'opacity-100 translate-y-0 delay-100'
              }`}
            >
              <UpcomingBookCalendarWidget
                books={books}
                openBookDetail={(b) => openBookDetail(b)}
              />
            </div>
            <div
              className={`absolute -top-6 left-0 right-0 transition-all duration-500 ease-in-out origin-top flex flex-col min-h-0 ${
                isQuoteExpanded
                  ? 'opacity-100 translate-y-0 delay-100'
                  : 'opacity-0 pointer-events-none -translate-y-4'
              }`}
            >
              <BookReadingSidebarWidget
                books={books}
                openBookDetail={(b) => openBookDetail(b)}
                onQuickProgress={(bookId, payload) =>
                  mutations.recordProgress({ bookId, payload })
                }
              />
            </div>
          </div>
        </div>
      </div>

      {/* Estrazione Casuale "Cosa leggere oggi?" */}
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

      {/* Modale Dettaglio Libro */}
      {detailModalOpen && detailModalBook && (
        <BookDetailModal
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
          onAuthorClick={handleAuthorClick}
          onGenreClick={handleGenreClick}
        />
      )}

      {/* Modale Statistiche */}
      {statsModalOpen && <BookStatsModal onClose={() => setStatsModalOpen(false)} />}

      {/* Modale Filtri */}
      <BookFilterModal
        isOpen={isFilterModalOpen}
        onClose={() => setIsFilterModalOpen(false)}
        filters={filters}
        onFilterChange={handleFilterChange}
        onReset={handleResetFilters}
        hasActiveFilters={hasActiveFilters}
        books={books}
        myLists={myLists}
      />

      {/* Modale Inserimento Manuale */}
      <BookManualCreateModal
        isOpen={isManualCreateOpen}
        onClose={() => setIsManualCreateOpen(false)}
        onCreate={mutations.createManualBookAsync}
        isSubmitting={mutations.isCreatingManual}
        onCreated={(created) => openBookDetail(created)}
      />
    </div>
  );
};

export default BookPage;
