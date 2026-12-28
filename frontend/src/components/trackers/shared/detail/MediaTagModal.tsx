// frontend/src/components/trackers/shared/detail/MediaTagModal.tsx
import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Hash, Loader2, Search, X } from 'lucide-react';
import type { TrackerReviewTagItem } from '@/types/trackers';
import type {
  MediaTagModalUiSnapshot,
  PersonCreditFilterTab,
} from '@/context/TrackerModalStackContext';
import { movieKeys } from '@/hooks/queries/movieKeys';
import { useTagGroupedReviews } from '@/hooks/queries/useMovieQueries';
import { useFilteredTagReviewsPayload } from '@/hooks/trackers/useMediaTagGroupedReviews';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import { useQueryLoadGuard } from '@/hooks/ui/useQueryLoadGuard';
import { useBackHandler } from '@/utils/backButtonManager';
import { QueryLoadIssueBanner } from '@/components/shared/feedback/QueryLoadIssueBanner';
import { MediaTagSection } from './MediaTagSection';

export interface MediaTagModalProps {
  isOpen: boolean;
  tag: TrackerReviewTagItem | null;
  onClose: () => void;
  onSelectMovieReview: (movieTmdbId: number, logId: number) => void;
  onSelectSeriesReview: (seriesTmdbId: number, logId: number) => void;
  zIndexClass?: string;
  initialUiState?: Partial<MediaTagModalUiSnapshot>;
  onUiStateChange?: (patch: Partial<MediaTagModalUiSnapshot>) => void;
}

interface MediaTagModalContentProps {
  tag: TrackerReviewTagItem;
  onClose: () => void;
  onSelectMovieReview: (movieTmdbId: number, logId: number) => void;
  onSelectSeriesReview: (seriesTmdbId: number, logId: number) => void;
  zIndexClass: string;
  initialUiState?: Partial<MediaTagModalUiSnapshot>;
  onUiStateChange?: (patch: Partial<MediaTagModalUiSnapshot>) => void;
}

const MediaTagModalContent: React.FC<MediaTagModalContentProps> = ({
  tag,
  onClose,
  onSelectMovieReview,
  onSelectSeriesReview,
  zIndexClass,
  initialUiState,
  onUiStateChange,
}) => {
  const [activeTab, setActiveTab] = useState<PersonCreditFilterTab>(
    initialUiState?.activeTab ?? 'all'
  );
  const [searchQuery, setSearchQuery] = useState(initialUiState?.searchQuery ?? '');
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const hasRestoredScrollRef = useRef(false);
  const { handleScroll, scrollbarClass } = useFadeScrollbar(800);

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

  const handleSelectReview = (
    mediaType: 'movie' | 'tv',
    tmdbId: number,
    logId: number
  ) => {
    onUiStateChange?.({
      activeTab,
      searchQuery,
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
    <div
      className={`fixed inset-0 ${zIndexClass} bg-black/60 backdrop-blur-xs flex items-center justify-center sm:p-4 animate-fadeIn select-none`}
      onClick={onClose}
    >
      <div
        className="w-full h-[100dvh] sm:h-auto sm:max-h-[88vh] sm:max-w-3xl bg-white sm:rounded-2xl shadow-2xl flex flex-col overflow-hidden relative"
        onClick={(e) => e.stopPropagation()}
      >
        {/* 1. TESTATA SCURA (stile PersonDetailHeader) */}
        <div className="shrink-0 bg-gradient-to-br from-slate-900 via-slate-800 to-blue-950 text-white relative z-10">
          <div className="p-4 sm:p-5 flex items-center justify-between gap-4">
            <div className="flex items-center gap-3.5 min-w-0">
              <div className="w-11 h-11 rounded-2xl bg-indigo-500/25 border border-indigo-300/30 flex items-center justify-center shrink-0 shadow-inner">
                <Hash className="w-5 h-5 text-indigo-200" />
              </div>
              <div className="min-w-0">
                <h2 className="text-lg sm:text-2xl font-extrabold leading-tight truncate">
                  #{tag.category_name}
                </h2>
                <p className="text-xs text-slate-300 mt-0.5 font-medium">
                  {tagLoadGuard.isLoading
                    ? 'Caricamento recensioni...'
                    : tagLoadGuard.hasLoadIssue
                      ? 'Dati non disponibili'
                      : `${totalTitlesCount} ${totalTitlesCount === 1 ? 'titolo' : 'titoli'} · ${totalReviewsCount} ${totalReviewsCount === 1 ? 'recensione' : 'recensioni'}`}
                </p>
              </div>
            </div>

            <button
              type="button"
              onClick={onClose}
              className="p-2 rounded-full bg-white/10 hover:bg-white/20 text-white transition-colors cursor-pointer shrink-0 active:scale-90"
              aria-label="Chiudi scheda tag"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* 2. CORPO INFERIORE: TABS + RICERCA + ELENCO RAGGRUPPATO */}
        <div className="relative flex-1 min-h-[260px] flex flex-col">
          {/* Barra Tabs + Ricerca interna */}
          <div className="shrink-0 px-4 py-2.5 bg-gray-50 border-b border-gray-200 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              {(
                [
                  { id: 'all', label: 'Tutti', count: totalTitlesCount },
                  { id: 'movies', label: 'Film', count: movieGroups.length },
                  { id: 'tv', label: 'Serie TV', count: seriesGroups.length },
                ] as Array<{ id: PersonCreditFilterTab; label: string; count: number }>
              ).map((tab) => {
                const isActive = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setActiveTab(tab.id)}
                    className={`px-3 py-1.5 rounded-xl text-xs font-extrabold transition-all cursor-pointer flex items-center gap-1.5 ${
                      isActive
                        ? 'bg-blue-600 text-white shadow-xs'
                        : 'bg-white text-gray-600 border border-gray-200 hover:bg-gray-100'
                    }`}
                  >
                    <span>{tab.label}</span>
                    <span
                      className={`text-[10px] px-1.5 py-0.2 rounded-full ${
                        isActive ? 'bg-white/20 text-white' : 'bg-gray-100 text-gray-500'
                      }`}
                    >
                      {tab.count}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-white border border-gray-200 focus-within:border-blue-400 min-w-[190px] flex-1 sm:flex-initial">
              <Search className="w-3.5 h-3.5 text-gray-400 shrink-0" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Filtra titoli o commenti..."
                className="w-full text-xs text-gray-800 placeholder:text-gray-400 bg-transparent focus:outline-none select-text"
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => setSearchQuery('')}
                  className="text-gray-400 hover:text-gray-700 cursor-pointer"
                  aria-label="Svuota filtro"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>
          </div>

          {/* Corpo Scrollabile */}
          <div
            ref={scrollContainerRef}
            onScroll={handleScroll}
            className={`flex-1 min-h-0 overflow-y-auto p-4 space-y-5 bg-gray-50/40 ${scrollbarClass}`}
          >
            {tagLoadGuard.isLoading ? (
              <div className="py-12 flex flex-col items-center justify-center gap-2 text-sm text-gray-400 font-medium">
                <Loader2 className="w-6 h-6 animate-spin text-blue-600" />
                <span>Caricamento recensioni...</span>
              </div>
            ) : tagLoadGuard.hasLoadIssue ? (
              <div className="py-6">
                <QueryLoadIssueBanner
                  message={tagLoadGuard.loadIssueMessage ?? 'Impossibile caricare le recensioni.'}
                  onRetry={() => void tagLoadGuard.retry()}
                  isRetrying={tagQuery.isFetching}
                />
              </div>
            ) : !hasAnyGroup ? (
              <div className="py-12 flex flex-col items-center justify-center text-center gap-3">
                <p className="text-sm text-gray-500 font-medium">
                  {hasSearch
                    ? `Nessuna recensione trovata per "${searchQuery.trim()}" con #${tag.category_name}.`
                    : `Nessuna recensione associata al tag #${tag.category_name}.`}
                </p>
                {hasSearch && (
                  <button
                    type="button"
                    onClick={() => setSearchQuery('')}
                    className="px-4 py-1.5 rounded-xl text-xs font-bold bg-blue-50 text-blue-600 hover:bg-blue-100 transition-colors cursor-pointer"
                  >
                    Azzera filtro
                  </button>
                )}
              </div>
            ) : (
              <>
                {(activeTab === 'all' || activeTab === 'movies') && (
                  <MediaTagSection
                    variant="movie"
                    title="Film"
                    groups={movieGroups}
                    onSelectReview={handleSelectReview}
                  />
                )}

                {(activeTab === 'all' || activeTab === 'tv') && (
                  <MediaTagSection
                    variant="tv"
                    title="Serie TV"
                    groups={seriesGroups}
                    onSelectReview={handleSelectReview}
                  />
                )}
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export const MediaTagModal: React.FC<MediaTagModalProps> = ({
  isOpen,
  tag,
  onClose,
  onSelectMovieReview,
  onSelectSeriesReview,
  zIndexClass = 'z-[10038]',
  initialUiState,
  onUiStateChange,
}) => {
  const isModalActive = isOpen && Boolean(tag);

  useBackHandler(
    isModalActive,
    () => {
      onClose();
      return true;
    },
    35
  );

  useEffect(() => {
    if (!isModalActive) return;
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        onClose();
      }
    };
    window.addEventListener('keydown', handleEsc, true);
    return () => window.removeEventListener('keydown', handleEsc, true);
  }, [isModalActive, onClose]);

  if (!isModalActive || !tag) return null;

  return createPortal(
    <MediaTagModalContent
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

export default MediaTagModal;
