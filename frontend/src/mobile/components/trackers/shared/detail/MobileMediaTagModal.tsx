// src/mobile/components/trackers/shared/detail/MobileMediaTagModal.tsx
import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Hash, Loader2, Search, X } from 'lucide-react';
import type { TrackerReviewTagItem } from '@/types/trackers';
import type { MediaTagModalUiSnapshot } from '@/context/TrackerModalStackContext';
import { movieKeys } from '@/hooks/queries/movieKeys';
import { useTagGroupedReviews } from '@/hooks/queries/useMovieQueries';
import { useFilteredTagReviewsPayload } from '@/hooks/trackers/useMediaTagGroupedReviews';
import { useQueryLoadGuard } from '@/hooks/ui/useQueryLoadGuard';
import { useBackHandler } from '@/utils/backButtonManager';
import { QueryLoadIssueBanner } from '@/components/shared/feedback/QueryLoadIssueBanner';
import { MobileMediaTagSection } from './MobileMediaTagSection';
import { MobileFullscreenModalShell } from '@/mobile/components/common/MobileFullscreenModalShell';

export interface MobileMediaTagModalProps {
  isOpen: boolean;
  tag: TrackerReviewTagItem | null;
  onClose: () => void;
  onSelectMovieReview: (movieTmdbId: number, logId: number) => void;
  onSelectSeriesReview: (seriesTmdbId: number, logId: number) => void;
  zIndexClass?: string;
  initialUiState?: Partial<MediaTagModalUiSnapshot>;
  onUiStateChange?: (patch: Partial<MediaTagModalUiSnapshot>) => void;
}

interface MobileMediaTagModalContentProps {
  tag: TrackerReviewTagItem;
  onClose: () => void;
  onSelectMovieReview: (movieTmdbId: number, logId: number) => void;
  onSelectSeriesReview: (seriesTmdbId: number, logId: number) => void;
  zIndexClass: string;
  initialUiState?: Partial<MediaTagModalUiSnapshot>;
  onUiStateChange?: (patch: Partial<MediaTagModalUiSnapshot>) => void;
}

const MobileMediaTagModalContent: React.FC<MobileMediaTagModalContentProps> = ({
  tag,
  onClose,
  onSelectMovieReview,
  onSelectSeriesReview,
  zIndexClass,
  initialUiState,
  onUiStateChange,
}) => {
  const [searchQuery, setSearchQuery] = useState(initialUiState?.searchQuery ?? '');
  const [isMoviesCollapsed, setIsMoviesCollapsed] = useState(
    Boolean(initialUiState?.isMoviesCollapsed)
  );
  const [isTvCollapsed, setIsTvCollapsed] = useState(
    Boolean(initialUiState?.isTvCollapsed)
  );
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const hasRestoredScrollRef = useRef(false);

  const tagQuery = useTagGroupedReviews(tag.id, true);
  const { data: tagPayload } = tagQuery;
  const tagLoadGuard = useQueryLoadGuard({
    enabled: tag.id > 0,
    queryKey: movieKeys.tagReviews(tag.id),
    isPending: tagQuery.isPending,
    isFetching: tagQuery.isFetching,
    isPlaceholderData: false,
    isError: tagQuery.isError && !tagPayload,
    isPaused: tagQuery.fetchStatus === 'paused',
    refetch: tagQuery.refetch,
    messages: {
      error: `Impossibile caricare le recensioni per #${tag.category_name}.`,
      paused: 'Connessione in attesa. Tocca Riprova per caricare le recensioni.',
      timeout: 'Il caricamento delle recensioni sta impiegando più del previsto.',
    },
  });

  const { movieGroups, seriesGroups, totalReviewsCount } = useFilteredTagReviewsPayload(
    tagPayload,
    searchQuery
  );

  useLayoutEffect(() => {
    if (
      !hasRestoredScrollRef.current &&
      typeof initialUiState?.scrollTop === 'number' &&
      initialUiState.scrollTop > 0 &&
      scrollContainerRef.current
    ) {
      scrollContainerRef.current.scrollTop = initialUiState.scrollTop;
      hasRestoredScrollRef.current = true;
    }
  }, [initialUiState?.scrollTop]);

  useBackHandler(
    true,
    () => {
      onClose();
      return true;
    },
    10
  );

  useEffect(() => {
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        onClose();
      }
    };
    window.addEventListener('keydown', handleEsc, true);
    return () => window.removeEventListener('keydown', handleEsc, true);
  }, [onClose]);

  const handleSelectReview = (
    mediaType: 'movie' | 'tv',
    tmdbId: number,
    logId: number
  ) => {
    onUiStateChange?.({
      searchQuery,
      isMoviesCollapsed,
      isTvCollapsed,
      scrollTop: scrollContainerRef.current?.scrollTop ?? 0,
    });
    if (mediaType === 'movie') {
      onSelectMovieReview(tmdbId, logId);
    } else {
      onSelectSeriesReview(tmdbId, logId);
    }
  };

  const totalTitlesCount = movieGroups.length + seriesGroups.length;
  const hasAnyGroup = totalTitlesCount > 0;
  const hasSearch = searchQuery.trim().length > 0;

  return (
    <MobileFullscreenModalShell
      zIndexClass={zIndexClass}
      backgroundClassName="bg-white"
      topSafeArea="child"
      bottomSafeArea="shell"
      horizontalSafeArea="child"
      usePortal={false}
      className="select-none"
    >
      {/* 1. HEADER: NOME DEL TAG + TASTO X PER CHIUDERE */}
      <div className="shrink-0 bg-white border-b border-gray-200 pb-3 pt-[calc(var(--vita-safe-top)+12px)] pl-[calc(var(--vita-safe-left)+14px)] pr-[calc(var(--vita-safe-right)+14px)] shadow-2xs">
        <div className="w-full max-w-lg mx-auto flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="inline-flex items-center gap-1 px-3 py-1 rounded-full bg-indigo-100 text-indigo-700 border border-indigo-200 shadow-2xs min-w-0">
              <Hash className="w-3.5 h-3.5 shrink-0" />
              <span className="text-xs sm:text-sm font-black truncate">
                {tag.category_name}
              </span>
            </div>
            {!tagLoadGuard.isLoading && !tagLoadGuard.hasLoadIssue && (
              <span className="text-[11px] font-bold text-gray-400 shrink-0">
                {totalTitlesCount} {totalTitlesCount === 1 ? 'titolo' : 'titoli'} ·{' '}
                {totalReviewsCount}{' '}
                {totalReviewsCount === 1 ? 'recensione' : 'recensioni'}
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-full text-gray-500 hover:text-gray-800 hover:bg-gray-100 active:scale-90 transition-all cursor-pointer shrink-0"
            aria-label="Chiudi"
            title="Chiudi"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
      </div>

      {/* 2. BARRA FILTRO INTERNO */}
      <div className="shrink-0 py-2.5 pl-[calc(var(--vita-safe-left)+12px)] pr-[calc(var(--vita-safe-right)+12px)] bg-white border-b border-gray-200 shadow-2xs">
        <div className="w-full max-w-lg mx-auto relative flex items-center">
          <Search className="w-4 h-4 text-gray-400 absolute left-3 pointer-events-none" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Filtra per titolo o testo recensione..."
            className="w-full pl-9 pr-8 py-2 bg-gray-50 border border-gray-200 rounded-xl text-xs text-gray-900 placeholder-gray-400 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 transition-all font-medium shadow-2xs select-text"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => setSearchQuery('')}
              className="absolute right-2.5 p-1 text-gray-400 hover:text-gray-700 active:scale-90 transition-all cursor-pointer"
              aria-label="Svuota filtro"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* 3. CORPO SCORREVOLE: FILM & SERIE TV COLLASSABILI */}
      <div
        ref={scrollContainerRef}
        className="flex-1 min-h-0 w-full overflow-y-auto no-scrollbar [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none] bg-gray-50/40 pt-1 pb-12 px-safe-x"
      >
        <div className="w-full max-w-lg mx-auto px-3">
          {tagLoadGuard.isLoading ? (
            <div className="py-16 flex flex-col items-center justify-center gap-2 text-xs text-gray-400 font-medium">
              <Loader2 className="w-6 h-6 animate-spin text-blue-600" />
              <span>Caricamento recensioni...</span>
            </div>
          ) : tagLoadGuard.hasLoadIssue ? (
            <div className="py-8">
              <QueryLoadIssueBanner
                message={tagLoadGuard.loadIssueMessage ?? 'Impossibile caricare le recensioni.'}
                onRetry={() => void tagLoadGuard.retry()}
                isRetrying={tagQuery.isFetching}
                compact
              />
            </div>
          ) : !hasAnyGroup ? (
            <div className="py-16 flex flex-col items-center justify-center text-center gap-3">
              <p className="text-xs text-gray-500 font-medium">
                {hasSearch
                  ? `Nessuna recensione trovata per "${searchQuery.trim()}" con #${tag.category_name}.`
                  : `Nessuna recensione associata al tag #${tag.category_name}.`}
              </p>
              {hasSearch && (
                <button
                  type="button"
                  onClick={() => setSearchQuery('')}
                  className="px-4 py-1.5 rounded-xl text-xs font-bold bg-blue-50 text-blue-600 active:scale-95 transition-all cursor-pointer"
                >
                  Azzera filtro
                </button>
              )}
            </div>
          ) : (
            <>
              <MobileMediaTagSection
                variant="movie"
                title="Film"
                groups={movieGroups}
                isCollapsed={isMoviesCollapsed}
                onToggleCollapse={() => setIsMoviesCollapsed((prev) => !prev)}
                onSelectReview={handleSelectReview}
              />

              <MobileMediaTagSection
                variant="tv"
                title="Serie TV"
                groups={seriesGroups}
                isCollapsed={isTvCollapsed}
                onToggleCollapse={() => setIsTvCollapsed((prev) => !prev)}
                onSelectReview={handleSelectReview}
              />
            </>
          )}
        </div>
      </div>
    </MobileFullscreenModalShell>
  );
};

export const MobileMediaTagModal: React.FC<MobileMediaTagModalProps> = ({
  isOpen,
  tag,
  onClose,
  onSelectMovieReview,
  onSelectSeriesReview,
  zIndexClass = 'z-[10038]',
  initialUiState,
  onUiStateChange,
}) => {
  if (!isOpen || !tag) return null;

  return createPortal(
    <MobileMediaTagModalContent
      key={tag.id}
      tag={tag}
      onClose={onClose}
      onSelectMovieReview={onSelectMovieReview}
      onSelectSeriesReview={onSelectSeriesReview}
      zIndexClass={zIndexClass}
      initialUiState={initialUiState}
      onUiStateChange={onUiStateChange}
    />,
    document.body
  );
};

export default MobileMediaTagModal;
