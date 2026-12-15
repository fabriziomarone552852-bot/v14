// src/mobile/components/trackers/movies/MobileMovieCatalogGrid.tsx
import React, { useMemo } from 'react';
import type { Movie } from '@/types/movies';
import { FilmIcon, CheckCircleIcon } from '@/components/shared/utils/Icons';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { resolveImageUrl } from '@/utils/imageUtils';
import { getMediaBorderClass } from '@/utils/mediaStatusTheme';
import { useLongPress } from '@/mobile/hooks/useLongPress';
import { useProgressiveRenderCount } from '@/mobile/hooks/useProgressiveRenderCount';

export interface MobileMovieCatalogGridProps {
  movies: Movie[];
  onSelectMovie: (movie: Movie) => void;
  hasActiveFilters: boolean;
  onResetFilters?: () => void;
  emptyMessage?: string;
  resetFiltersLabel?: string;
  selectedMovieTmdbIds?: number[];
  onToggleSelectMovie?: (tmdbId: number) => void;
}

interface MovieCatalogSection {
  id: string;
  title: string;
  items: Movie[];
}

interface MovieCatalogGridItemProps {
  item: Movie;
  onSelectMovie: (movie: Movie) => void;
  isSelected?: boolean;
  isSelectionActive?: boolean;
  onToggleSelectMovie?: (tmdbId: number) => void;
}

const isTmdbPath = (raw: string): boolean =>
  !raw.startsWith('http') && !raw.startsWith('data:') && !raw.startsWith('/uploads');

const getMoviePosterInfo = (m: Movie): { src: string | null; srcSet?: string } => {
  const raw = m.custom_poster_path || m.poster_path;
  if (!raw) return { src: null };
  if (isTmdbPath(raw)) {
    return {
      src: `https://image.tmdb.org/t/p/w342${raw}`,
      srcSet: `https://image.tmdb.org/t/p/w185${raw} 185w, https://image.tmdb.org/t/p/w342${raw} 342w`,
    };
  }
  return {
    src: raw.startsWith('/uploads') ? resolveImageUrl(raw) : raw,
  };
};

const MovieCatalogGridItemComponent: React.FC<MovieCatalogGridItemProps> = ({
  item,
  onSelectMovie,
  isSelected = false,
  isSelectionActive = false,
  onToggleSelectMovie,
}) => {
  const longPressHandlers = useLongPress({
    delay: 450,
    onLongPress: () => {
      onToggleSelectMovie?.(item.tmdb_id);
    },
    onClick: () => {
      if (isSelectionActive && onToggleSelectMovie) {
        onToggleSelectMovie(item.tmdb_id);
      } else {
        onSelectMovie(item);
      }
    },
  });

  const { src: poster, srcSet } = getMoviePosterInfo(item);
  const borderClass = getMediaBorderClass(item.status, null, {
    isThick: true,
  });

  return (
    <div
      {...longPressHandlers}
      className={`w-full relative aspect-[2/3] rounded-xl overflow-hidden shadow-xs bg-gray-900 ${borderClass} active:scale-[0.96] transition-all duration-150 cursor-pointer group flex items-center justify-center select-none ${
        isSelected ? 'ring-3 ring-blue-500 shadow-blue-500/30' : ''
      }`}
      title={item.title}
    >
      {poster ? (
        <img
          src={poster}
          srcSet={srcSet}
          sizes="(max-width: 640px) 33vw, 185px"
          alt={item.title}
          className="w-full h-full object-cover"
          loading="lazy"
          decoding="async"
        />
      ) : (
        <div className="w-full h-full p-2 flex flex-col items-center justify-center text-center bg-linear-to-b from-gray-800 to-gray-950 text-gray-300">
          <FilmIcon className="w-6 h-6 text-gray-500 mb-1" />
          <span className="text-[11px] font-black line-clamp-2 leading-tight text-white/90">
            {item.title}
          </span>
          {(item.italy_release_date || item.release_date) && (
            <span className="text-[9px] font-semibold text-gray-400 mt-1">
              {(item.italy_release_date || item.release_date || '').substring(0, 4)}
            </span>
          )}
        </div>
      )}

      {isSelected && (
        <>
          <div className="absolute inset-0 bg-blue-600/30 pointer-events-none transition-opacity" />
          <div className="absolute bottom-1.5 right-1.5 z-10 w-6 h-6 rounded-full bg-blue-600 text-white flex items-center justify-center shadow-md border-2 border-white pointer-events-none">
            <CheckCircleIcon className="w-4 h-4" />
          </div>
        </>
      )}
    </div>
  );
};

/**
 * ATTENZIONE MANUTENZIONE: se aggiungi nuove prop visive a `MovieCatalogGridItemProps`,
 * aggiornale anche qui per evitare che React.memo mostri dati obsoleti.
 */
function areMovieGridItemPropsEqual(
  prev: MovieCatalogGridItemProps,
  next: MovieCatalogGridItemProps
): boolean {
  return (
    prev.item.tmdb_id === next.item.tmdb_id &&
    prev.item.title === next.item.title &&
    prev.item.status === next.item.status &&
    prev.item.poster_path === next.item.poster_path &&
    prev.item.custom_poster_path === next.item.custom_poster_path &&
    prev.isSelected === next.isSelected &&
    prev.isSelectionActive === next.isSelectionActive &&
    prev.onSelectMovie === next.onSelectMovie &&
    prev.onToggleSelectMovie === next.onToggleSelectMovie
  );
}

const MovieCatalogGridItem = React.memo(
  MovieCatalogGridItemComponent,
  areMovieGridItemPropsEqual
);

export const MobileMovieCatalogGrid: React.FC<MobileMovieCatalogGridProps> = ({
  movies,
  onSelectMovie,
  hasActiveFilters,
  onResetFilters,
  emptyMessage = 'Nessun film presente nel catalogo',
  resetFiltersLabel = 'Azzera tutti i filtri',
  selectedMovieTmdbIds = [],
  onToggleSelectMovie,
}) => {
  const selectedIdSet = useMemo(
    () => new Set<number>(selectedMovieTmdbIds),
    [selectedMovieTmdbIds]
  );
  const isSelectionActive = selectedIdSet.size > 0;

  const sections: MovieCatalogSection[] = useMemo(() => {
    const inLista: Movie[] = [];
    const guardati: Movie[] = [];

    movies.forEach((m) => {
      if (m.status === 'watched') {
        guardati.push(m);
      } else {
        inLista.push(m);
      }
    });

    return [
      { id: 'in_lista', title: 'In lista', items: inLista },
      { id: 'guardati', title: 'Guardati', items: guardati },
    ];
  }, [movies]);

  const { visibleCount, hasMore, sentinelRef } = useProgressiveRenderCount({
    totalCount: movies.length,
    initialCount: 60,
    step: 60,
    resetKey: `${movies.length}-${hasActiveFilters ? 'f' : 'a'}`,
  });

  const visibleSections = useMemo(() => {
    let remaining = visibleCount;
    return sections
      .map((sec) => {
        if (remaining <= 0 || sec.items.length === 0) {
          return { ...sec, items: [] as Movie[] };
        }
        const slice = sec.items.slice(0, remaining);
        remaining -= slice.length;
        return { ...sec, items: slice };
      })
      .filter((sec) => sec.items.length > 0);
  }, [sections, visibleCount]);

  if (movies.length === 0) {
    return (
      <div className="flex-1 min-h-0 w-full max-w-lg mx-auto flex flex-col items-center justify-center p-6 text-center animate-fadeIn">
        <EmptyState
          message={
            hasActiveFilters
              ? 'Nessun film corrisponde ai filtri selezionati'
              : emptyMessage
          }
          icon={<FilmIcon className="w-12 h-12 text-gray-300 mb-2" />}
        />
        {hasActiveFilters && onResetFilters && (
          <button
            type="button"
            onClick={onResetFilters}
            className="mt-4 px-4 py-2 rounded-xl text-xs font-bold bg-blue-50 text-blue-600 hover:bg-blue-100 active:scale-95 transition-all cursor-pointer"
          >
            {resetFiltersLabel}
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="flex-1 min-h-0 w-full overflow-y-auto no-scrollbar [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none] pt-1 pb-16 animate-fadeIn">
      <div className="w-full max-w-lg mx-auto px-3">
        {visibleSections.map((sec) => (
          <div key={sec.id} className="mb-6 last:mb-2 w-full">
            {/* PILLOLA CENTRALE GRIGIA CON NOME SEZIONE */}
            <div className="w-full flex items-center justify-center my-3.5">
              <span className="px-4 py-1 rounded-full text-[11px] font-black tracking-wide text-gray-700 bg-gray-200 border border-gray-300/70 shadow-2xs uppercase text-center select-none">
                {sec.title}
              </span>
            </div>

            {/* GRIGLIA A 3 COLONNE CENTRATA NELLA PAGINA */}
            <div className="w-full grid grid-cols-3 gap-2.5 sm:gap-3 content-start">
              {sec.items.map((item) => (
                <MovieCatalogGridItem
                  key={item.id || item.tmdb_id}
                  item={item}
                  onSelectMovie={onSelectMovie}
                  isSelected={selectedIdSet.has(item.tmdb_id)}
                  isSelectionActive={isSelectionActive}
                  onToggleSelectMovie={onToggleSelectMovie}
                />
              ))}
            </div>
          </div>
        ))}
        {hasMore && <div ref={sentinelRef} className="h-8 w-full" aria-hidden="true" />}
      </div>
    </div>
  );
};

export default MobileMovieCatalogGrid;
