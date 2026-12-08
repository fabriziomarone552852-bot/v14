// src/mobile/components/trackers/shared/detail/MobileMediaTagSection.tsx
import React from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import { FilmIcon, TvIcon } from '@/components/shared/utils/Icons';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import { getMediaBorderClass } from '@/utils/mediaStatusTheme';
import type { MediaTagTitleGroup } from '@/hooks/trackers/useMediaTagGroupedReviews';

export interface MobileMediaTagSectionProps {
  variant: 'movie' | 'tv';
  title: string;
  groups: MediaTagTitleGroup[];
  isCollapsed: boolean;
  onToggleCollapse: () => void;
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
 * Sezione collassabile Film / Serie TV dentro il modale di dettaglio di un Tag media.
 * Riunisce più recensioni dello stesso titolo sotto un'unica locandina a sinistra.
 */
export const MobileMediaTagSection: React.FC<MobileMediaTagSectionProps> = ({
  variant,
  title,
  groups,
  isCollapsed,
  onToggleCollapse,
  onSelectReview,
}) => {
  if (groups.length === 0) return null;

  const FallbackIcon = variant === 'movie' ? FilmIcon : TvIcon;

  return (
    <section
      className={`w-full transition-[margin] duration-300 ${
        isCollapsed ? 'mb-1 last:mb-2' : 'mb-5 last:mb-2'
      }`}
    >
      {/* Pillola centrale cliccabile in stile catalogo / persone mobile */}
      <div className="w-full flex items-center justify-center my-3">
        <button
          type="button"
          onClick={onToggleCollapse}
          aria-expanded={!isCollapsed}
          aria-label={isCollapsed ? `Espandi sezione ${title}` : `Riduci sezione ${title}`}
          className={`px-4 py-1 rounded-full text-[11px] font-black tracking-wide uppercase text-center select-none inline-flex items-center gap-1.5 border shadow-2xs transition-all duration-200 active:scale-95 cursor-pointer ${
            isCollapsed
              ? 'text-gray-500 bg-gray-100 border-gray-300/70'
              : 'text-gray-700 bg-gray-200 border-gray-300/70'
          }`}
        >
          <span>{title}</span>
          <span className="text-[10px] font-bold text-gray-500">({groups.length})</span>
          <ChevronDown
            className={`w-3.5 h-3.5 text-gray-500 transition-transform duration-300 ${
              isCollapsed ? 'rotate-0' : 'rotate-180'
            }`}
          />
        </button>
      </div>

      {/* Elenco card raggruppate per titolo */}
      <div
        aria-hidden={isCollapsed}
        className={`grid transition-[grid-template-rows,opacity,transform] duration-300 ease-in-out origin-top ${
          isCollapsed
            ? 'grid-rows-[0fr] opacity-0 scale-95 pointer-events-none'
            : 'grid-rows-[1fr] opacity-100 scale-100'
        }`}
      >
        <div className="overflow-hidden">
          <div className="space-y-2.5 pt-0.5 pb-1">
            {groups.map((group) => {
              const borderClass = getMediaBorderClass(group.status, group.tmdbStatus, {
                isThick: true,
              });

              return (
                <div
                  key={`${group.mediaType}-${group.tmdbId}`}
                  className="bg-white border border-gray-200/90 rounded-2xl p-2.5 shadow-2xs flex items-start gap-3"
                >
                  {/* Locandina unica a sinistra */}
                  <button
                    type="button"
                    tabIndex={isCollapsed ? -1 : 0}
                    onClick={() =>
                      onSelectReview(group.mediaType, group.tmdbId, group.reviews[0].logId)
                    }
                    className={`w-20 shrink-0 relative aspect-[2/3] rounded-xl overflow-hidden shadow-xs bg-gray-900 ${borderClass} active:scale-[0.97] transition-all cursor-pointer`}
                    title={group.title}
                  >
                    {group.posterUrl ? (
                      <img
                        src={group.posterUrl}
                        alt={group.title}
                        className="w-full h-full object-cover"
                        loading="lazy"
                      />
                    ) : (
                      <div className="w-full h-full p-1.5 flex flex-col items-center justify-center text-center bg-linear-to-b from-gray-800 to-gray-950 text-gray-300">
                        <FallbackIcon className="w-5 h-5 text-gray-500 mb-1" />
                        <span className="text-[10px] font-bold text-white/90 line-clamp-2 leading-tight">
                          {group.title}
                        </span>
                      </div>
                    )}
                  </button>

                  {/* Titolo + elenco recensioni distinte a lato */}
                  <div className="flex-1 min-w-0 flex flex-col">
                    <div className="flex items-baseline justify-between gap-2 mb-1.5">
                      <h3 className="text-xs font-extrabold text-gray-900 line-clamp-2 leading-snug">
                        {group.title}
                      </h3>
                      {group.year && (
                        <span className="text-[10px] font-semibold text-gray-400 shrink-0">
                          {group.year}
                        </span>
                      )}
                    </div>

                    <div className="space-y-1.5">
                      {group.reviews.map((rev) => (
                        <button
                          key={rev.logId}
                          type="button"
                          tabIndex={isCollapsed ? -1 : 0}
                          onClick={() =>
                            onSelectReview(group.mediaType, group.tmdbId, rev.logId)
                          }
                          className="w-full text-left p-2 rounded-xl bg-gray-50/90 hover:bg-blue-50/70 active:scale-[0.99] border border-gray-200/80 transition-all cursor-pointer group"
                        >
                          <div className="flex items-center justify-between gap-2 mb-1">
                            <div className="flex items-center gap-1.5 min-w-0">
                              {rev.rating > 0 ? (
                                <StarRating
                                  value={rev.rating}
                                  hideNumber
                                  readonly
                                  iconClassName="w-3 h-3"
                                  gapClassName="gap-0.5"
                                />
                              ) : (
                                <span className="text-[10px] font-semibold text-gray-400 italic">
                                  Senza voto
                                </span>
                              )}
                            </div>

                            <div className="flex items-center gap-1 shrink-0">
                              <span className="text-[10px] font-medium text-gray-400">
                                {formatReviewDate(rev.updatedAt)}
                              </span>
                              <ChevronRight className="w-3.5 h-3.5 text-gray-400 group-hover:text-blue-600 transition-colors" />
                            </div>
                          </div>

                          <p className="text-[11px] text-gray-700 leading-snug line-clamp-3 break-words">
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
        </div>
      </div>
    </section>
  );
};

export default MobileMediaTagSection;
