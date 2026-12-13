// src/mobile/components/trackers/books/MobileBookDashboardSlide.tsx
import React, { useMemo } from 'react';
import { BookIcon } from '@/components/shared/utils/Icons';
import {
  MobileTrackerGoalBar,
  MobileTrackerDailyQuote,
  MobileTrackerHighlightCard,
  MobileTrackerDashboardBanners,
} from '@/mobile/components/trackers/shared';
import { resolveTrackerImageUrl } from '@/utils/trackerImageUtils';
import type { Book, BookQuote } from '@/types/books';
import type { MediaList } from '@/types/trackers';

interface MobileBookDashboardSlideProps {
  className?: string;
  goalPercent: number;
  currentBooksRead: number;
  goal: number;
  books: Book[];
  myQuotes: BookQuote[];
  myLists: MediaList[];
  onOpenBookDetail: (book: Book) => void;
  onOpenStats: () => void;
  onOpenCatalog: () => void;
  onOpenPersonalLists: () => void;
  onOpenManualCreate?: () => void;
}

export const MobileBookDashboardSlide: React.FC<MobileBookDashboardSlideProps> = ({
  className = '',
  goalPercent,
  currentBooksRead,
  goal,
  books,
  myQuotes,
  myLists,
  onOpenBookDetail,
  onOpenStats,
  onOpenCatalog,
  onOpenPersonalLists,
}) => {
  const todayDateStr = new Date().toISOString().split('T')[0];
  const dateHash = todayDateStr.split('-').reduce((acc, val) => acc + parseInt(val, 10), 0);
  const dailyQuote = myQuotes && myQuotes.length > 0 ? myQuotes[dateHash % myQuotes.length] : null;

  const readingBooks = books.filter((b) => b.status === 'reading');
  const readBooks = books.filter((b) => b.status === 'read');

  const currentReading = readingBooks[0] || null;
  const lastAdded =
    books.length > 0
      ? [...books].sort(
          (a, b) => new Date(b.added_at || 0).getTime() - new Date(a.added_at || 0).getTime()
        )[0]
      : null;
  const lastRead =
    readBooks.length > 0
      ? [...readBooks].sort(
          (a, b) =>
            new Date(b.my_last_finished_at || b.updated_at || 0).getTime() -
            new Date(a.my_last_finished_at || a.updated_at || 0).getTime()
        )[0]
      : null;

  const catalogItems = useMemo(() => {
    return [...books]
      .sort(
        (a, b) =>
          new Date(b.added_at || b.updated_at || 0).getTime() -
          new Date(a.added_at || a.updated_at || 0).getTime()
      )
      .map((b) => ({
        id: b.book_id,
        title: b.title,
        posterUrl: resolveTrackerImageUrl(b.custom_poster_path || b.cover_url, 'w300'),
      }));
  }, [books]);

  return (
    <div
      className={`absolute inset-0 w-full h-full flex flex-col justify-between overflow-hidden p-2 gap-2 ${className}`}
    >
      {/* 1. OBIETTIVO ANNUALE LIBRI */}
      <MobileTrackerGoalBar
        title="Libri letti nell'anno"
        current={currentBooksRead}
        goal={goal}
        goalPercent={goalPercent}
        onOpenStats={onOpenStats}
      />

      {/* 2. CITAZIONE DEL GIORNO */}
      <MobileTrackerDailyQuote
        quoteText={dailyQuote?.quote_text}
        sourceTitle={dailyQuote?.book_title}
        sourceDetail={dailyQuote?.page_number ? `(pag. ${dailyQuote.page_number})` : undefined}
        placeholderText="Aggiungi citazioni dai tuoi libri preferiti"
      />

      {/* 3. LE 3 CARD IN EVIDENZA SULLA STESSA RIGA (identiche a Film & Serie TV) */}
      <div className="shrink-0 -mx-2 flex items-center justify-evenly py-0.5">
        <div className="w-[26%] max-w-[96px]">
          <MobileTrackerHighlightCard
            type="added"
            posterUrl={resolveTrackerImageUrl(
              lastAdded?.custom_poster_path || lastAdded?.cover_url,
              'w300'
            )}
            title={lastAdded?.title}
            placeholderIcon={<BookIcon className="w-5 h-5 opacity-30" />}
            onClick={() => lastAdded && onOpenBookDetail(lastAdded)}
          />
        </div>

        <div className="w-[26%] max-w-[96px]">
          <MobileTrackerHighlightCard
            type="watching"
            posterUrl={resolveTrackerImageUrl(
              currentReading?.custom_poster_path || currentReading?.cover_url,
              'w300'
            )}
            title={currentReading?.title}
            placeholderIcon={<BookIcon className="w-5 h-5 opacity-30" />}
            onClick={() => currentReading && onOpenBookDetail(currentReading)}
          />
        </div>

        <div className="w-[26%] max-w-[96px]">
          <MobileTrackerHighlightCard
            type="completed"
            posterUrl={resolveTrackerImageUrl(
              lastRead?.custom_poster_path || lastRead?.cover_url,
              'w300'
            )}
            title={lastRead?.title}
            placeholderIcon={<BookIcon className="w-5 h-5 opacity-30" />}
            onClick={() => lastRead && onOpenBookDetail(lastRead)}
          />
        </div>
      </div>

      {/* 4. I DUE BANNER INFERIORI: I TUOI LIBRI E LE TUE LISTE */}
      <MobileTrackerDashboardBanners
        mediaType="book"
        catalogTitle="I TUOI LIBRI"
        catalogItems={catalogItems}
        myLists={myLists}
        emptyCatalogMessage="Nessun libro in catalogo"
        emptyListsMessage="Nessuna lista con libri"
        onOpenCatalog={onOpenCatalog}
        onOpenPersonalLists={onOpenPersonalLists}
        placeholderIcon={<BookIcon className="w-6 h-6 opacity-30" />}
      />
    </div>
  );
};
