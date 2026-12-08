// frontend/src/components/trackers/shared/detail/MediaTagSection.tsx
import React from 'react';
import { ChevronRight, Film, Tv } from 'lucide-react';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import { getMediaBorderClass } from '@/utils/mediaStatusTheme';
import type { MediaTagTitleGroup } from '@/hooks/trackers/useMediaTagGroupedReviews';

export interface MediaTagSectionProps {
  variant: 'movie' | 'tv';
  title: string;
  groups: MediaTagTitleGroup[];
  onSelectReview: (mediaType: 'movie' | 'tv', tmdbId: number, logId: number) => void;
}

const formatReviewDate = (dateStr: string | null): string => {
  if (!dateStr) return 'Senza data';
  const parsed = new Date(dateStr);
  if (Number.isNaN(parsed.getTime())) return 'Senza data';
  return parsed.toLocaleDateString('it-IT', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
};

/**
 * Sezione desktop Film / Serie TV dentro il modale di dettaglio di un Tag recensioni.
 * Raggruppa più recensioni dello stesso titolo sotto un'unica locandina a sinistra.
 */
export const MediaTagSection: React.FC<MediaTagSectionProps> = ({
  variant,
  title,
  groups,
  onSelectReview,
}) => {
  const isMovie = variant === 'movie';
  const HeaderIcon = isMovie ? Film : Tv;
  const headerAccent = isMovie ? 'text-blue-600' : 'text-indigo-600';
  const hoverBorder = isMovie ? 'hover:border-blue-300' : 'hover:border-indigo-300';

  return (
    <section className="space-y-2.5">
      <div className="flex items-center gap-1.5 text-xs font-black uppercase tracking-wider text-gray-700">
        <HeaderIcon className={`w-3.5 h-3.5 ${headerAccent}`} />
        <span>{title}</span>
        <span className="text-[11px] font-bold text-gray-400">({groups.length})</span>
      </div>

      {groups.length === 0 ? (
        <p className="text-xs text-gray-400 italic py-2">
          {isMovie
            ? 'Nessun film con questo tag.'
            : 'Nessuna serie TV con questo tag.'}
        </p>
      ) : (
        <div className="space-y-3">
          {groups.map((group) => {
            const borderClass = getMediaBorderClass(group.status, group.tmdbStatus, {
              isThick: true,
            });

            return (
              <div
                key={`${group.mediaType}-${group.tmdbId}`}
                className={`bg-white border border-gray-200/90 ${hoverBorder} rounded-2xl p-3.5 shadow-2xs flex items-start gap-4 transition-colors`}
              >
                {/* Locandina unica a sinistra */}
                <button
                  type="button"
                  onClick={() =>
                    onSelectReview(group.mediaType, group.tmdbId, group.reviews[0].logId)
                  }
                  className={`w-20 sm:w-22 shrink-0 relative aspect-[2/3] rounded-xl overflow-hidden shadow-xs bg-gray-900 ${borderClass} hover:scale-[1.02] active:scale-[0.98] transition-all cursor-pointer`}
                  title={`Apri ${group.title}`}
                >
                  {group.posterUrl ? (
                    <img
                      src={group.posterUrl}
                      alt={group.title}
                      className="w-full h-full object-cover"
                      loading="lazy"
                    />
                  ) : (
                    <div className="w-full h-full p-2 flex flex-col items-center justify-center text-center bg-linear-to-b from-gray-800 to-gray-950 text-gray-300">
                      <HeaderIcon className="w-5 h-5 text-gray-500 mb-1" />
                      <span className="text-[10px] font-bold text-white/90 line-clamp-2 leading-tight">
                        {group.title}
                      </span>
                    </div>
                  )}
                </button>

                {/* Titolo + elenco recensioni distinte a destra */}
                <div className="flex-1 min-w-0 flex flex-col">
                  <div className="flex items-baseline justify-between gap-2 mb-2">
                    <h3 className="text-sm font-extrabold text-gray-900 line-clamp-1">
                      {group.title}
                    </h3>
                    {group.year && (
                      <span className="text-xs font-semibold text-gray-400 shrink-0">
                        ({group.year})
                      </span>
                    )}
                  </div>

                  <div className="space-y-2">
                    {group.reviews.map((rev) => (
                      <button
                        key={rev.logId}
                        type="button"
                        onClick={() =>
                          onSelectReview(group.mediaType, group.tmdbId, rev.logId)
                        }
                        className="w-full text-left p-2.5 rounded-xl bg-gray-50/90 hover:bg-blue-50/70 border border-gray-200/80 hover:border-blue-300 transition-all cursor-pointer group"
                      >
                        <div className="flex items-center justify-between gap-2 mb-1">
                          <div className="flex items-center gap-2 flex-wrap min-w-0">
                            {rev.rating > 0 ? (
                              <StarRating
                                value={rev.rating}
                                hideNumber
                                readonly
                                iconClassName="w-3.5 h-3.5"
                                gapClassName="gap-0.5"
                              />
                            ) : (
                              <span className="text-[11px] font-semibold text-gray-400 italic">
                                Senza voto
                              </span>
                            )}

                            {rev.viewingPlatformName && (
                              <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-md bg-white text-slate-600 border border-slate-200">
                                {rev.viewingPlatformName}
                              </span>
                            )}
                          </div>

                          <div className="flex items-center gap-1 shrink-0">
                            <span className="text-[11px] font-medium text-gray-400">
                              {formatReviewDate(rev.updatedAt)}
                            </span>
                            <ChevronRight className="w-4 h-4 text-gray-400 group-hover:text-blue-600 transition-colors" />
                          </div>
                        </div>

                        <p className="text-xs text-gray-700 leading-relaxed line-clamp-3 break-words">
                          {rev.notes.trim() ? (
                            rev.notes
                          ) : (
                            <span className="italic text-gray-400">
                              Nessun commento testuale.
                            </span>
                          )}
                        </p>
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
};

export default MediaTagSection;
