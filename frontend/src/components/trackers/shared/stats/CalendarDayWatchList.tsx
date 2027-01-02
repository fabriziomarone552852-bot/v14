// src/components/trackers/shared/stats/CalendarDayWatchList.tsx
import React, { useMemo, useState } from 'react';
import { ChevronDown } from 'lucide-react';
import { TrackerRatingBadge } from '@/components/trackers/shared/detail/TrackerRatingBadge';
import {
  buildCalendarDaySeriesGroups,
  shouldGroupCalendarDayItems,
  toggleExpandedGroupKey,
  type CalendarDayGroupableItem,
} from './calendarDayGrouping';

export interface CalendarDayWatchListProps {
  items: ReadonlyArray<CalendarDayGroupableItem>;
  variant: 'desktop' | 'mobile';
  initialExpandedKeys?: ReadonlySet<string>;
  fallbackIcon?: string;
  onItemClick?: (item: CalendarDayGroupableItem) => void;
}

const getPosterUrl = (path: string | null | undefined): string | null => {
  if (!path) return null;
  return path.startsWith('http') ? path : `https://image.tmdb.org/t/p/w200${path}`;
};

export const CalendarDayWatchList: React.FC<CalendarDayWatchListProps> = ({
  items,
  variant,
  initialExpandedKeys,
  fallbackIcon = '🎬',
  onItemClick,
}) => {
  const [expandedKeys, setExpandedKeys] = useState<Set<string>>(
    () => new Set(initialExpandedKeys ?? [])
  );

  const isGrouped = shouldGroupCalendarDayItems(items);
  const groups = useMemo(
    () => (isGrouped ? buildCalendarDaySeriesGroups(items) : []),
    [isGrouped, items]
  );

  const isMobile = variant === 'mobile';

  if (!isGrouped) {
    return (
      <>
        {items.map((item, idx) => {
          const poster = getPosterUrl(item.posterPath);
          return (
            <div
              key={`cal-flat-${idx}-${item.id}`}
              data-testid="calendar-day-flat-row"
              role={onItemClick ? 'button' : undefined}
              tabIndex={onItemClick ? 0 : undefined}
              onClick={onItemClick ? () => onItemClick(item) : undefined}
              onKeyDown={
                onItemClick
                  ? (e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        onItemClick(item);
                      }
                    }
                  : undefined
              }
              className={
                isMobile
                  ? `flex items-center gap-2.5 p-2 rounded-xl border border-slate-100 bg-slate-50 ${
                      onItemClick ? 'cursor-pointer active:bg-slate-100' : ''
                    }`
                  : `flex items-center gap-3 p-2.5 rounded-xl border border-slate-100 bg-slate-50 hover:bg-slate-100/80 transition-colors ${
                      onItemClick ? 'cursor-pointer' : ''
                    }`
              }
            >
              {poster ? (
                <img
                  src={poster}
                  alt=""
                  className="w-10 h-14 object-cover rounded-lg shrink-0 shadow-xs"
                />
              ) : (
                <div
                  className={`w-10 h-14 rounded-lg bg-slate-200 shrink-0 flex items-center justify-center font-bold text-slate-400 ${
                    isMobile ? 'text-[10px]' : 'text-xs'
                  }`}
                >
                  {isMobile ? item.typeFallbackLabel || 'MEDIA' : fallbackIcon}
                </div>
              )}
              <div className="flex-1 min-w-0">
                <h4
                  className={`font-black text-slate-800 truncate ${
                    isMobile ? 'text-xs' : 'text-sm'
                  }`}
                >
                  {item.title}
                </h4>
                {item.subtitle && (
                  <p
                    className={`font-semibold text-slate-500 truncate ${
                      isMobile ? 'text-[11px] mt-0.5' : 'text-xs'
                    }`}
                  >
                    {item.subtitle}
                  </p>
                )}
                <div className="flex items-center gap-2 mt-1 flex-wrap">
                  {item.rating !== undefined && item.rating !== null && item.rating > 0 && (
                    <TrackerRatingBadge rating={item.rating} />
                  )}
                  {!isMobile && item.platformName && (
                    <span className="text-[9px] font-bold uppercase text-blue-600 bg-blue-50 px-1.5 py-0.5 rounded border border-blue-200 inline-block">
                      {item.platformName}
                    </span>
                  )}
                </div>
                {item.notes &&
                  (isMobile ? (
                    <p className="text-[10px] text-slate-400 italic line-clamp-1 mt-0.5">
                      {item.notes}
                    </p>
                  ) : (
                    <p className="text-xs text-slate-600 bg-white p-2 rounded-lg mt-1 italic border border-slate-100">
                      &ldquo;{item.notes}&rdquo;
                    </p>
                  ))}
              </div>
            </div>
          );
        })}
      </>
    );
  }

  return (
    <>
      {groups.map((group) => {
        const poster = getPosterUrl(group.posterPath);
        const isExpanded = expandedKeys.has(group.groupKey);
        return (
          <div
            key={group.groupKey}
            data-testid="calendar-day-series-group"
            className="rounded-xl border border-slate-200/80 bg-slate-50 overflow-hidden"
          >
            <button
              type="button"
              aria-expanded={isExpanded}
              onClick={() =>
                setExpandedKeys((prev) => toggleExpandedGroupKey(prev, group.groupKey))
              }
              className={`group w-full flex items-center gap-3 text-left hover:bg-slate-100/80 active:bg-slate-100 transition-colors cursor-pointer ${
                isMobile ? 'p-2' : 'p-2.5'
              }`}
            >
              {poster ? (
                <img
                  src={poster}
                  alt=""
                  className="w-10 h-14 object-cover rounded-lg shrink-0 shadow-xs"
                />
              ) : (
                <div
                  className={`w-10 h-14 rounded-lg bg-slate-200 shrink-0 flex items-center justify-center font-bold text-slate-400 ${
                    isMobile ? 'text-[10px]' : 'text-xs'
                  }`}
                >
                  {isMobile ? group.episodes[0]?.typeFallbackLabel || 'TV' : '🎬'}
                </div>
              )}

              <div className="flex-1 min-w-0">
                <h4
                  className={`font-black text-slate-800 truncate ${
                    isMobile ? 'text-xs' : 'text-sm'
                  }`}
                >
                  {group.seriesTitle}
                </h4>
                <div className="flex items-center gap-1.5 mt-1 flex-wrap">
                  <span className="text-[11px] font-bold text-blue-700 bg-blue-50 px-2 py-0.5 rounded-full border border-blue-100">
                    {group.episodeCountLabel}
                  </span>
                  {group.seasonRangeLabel && (
                    <span className="text-[11px] font-bold text-slate-600 bg-white px-2 py-0.5 rounded-full border border-slate-200">
                      {group.seasonRangeLabel}
                    </span>
                  )}
                </div>
              </div>

              <span
                aria-hidden="true"
                className={`w-7 h-7 rounded-full flex items-center justify-center shrink-0 transition-colors ${
                  isExpanded
                    ? 'bg-blue-50 text-blue-600'
                    : 'text-slate-400 group-hover:bg-slate-200/60 group-hover:text-slate-600'
                }`}
              >
                <ChevronDown
                  className={`w-4 h-4 transition-transform duration-200 shrink-0 ${
                    isExpanded ? 'rotate-180' : ''
                  }`}
                />
              </span>
            </button>

            {isExpanded && (
              <div
                data-testid="calendar-day-group-episodes"
                className="border-t border-slate-200/70 bg-white divide-y divide-slate-100 px-3 py-1.5 animate-fadeIn"
              >
                {group.episodes.map((ep, epIdx) => (
                  <div
                    key={`grp-ep-${group.groupKey}-${epIdx}-${ep.id}`}
                    className="py-1.5 flex items-start justify-between gap-2"
                  >
                    <div className="min-w-0 flex-1">
                      <p
                        className={`font-semibold text-slate-700 truncate ${
                          isMobile ? 'text-[11px]' : 'text-xs'
                        }`}
                      >
                        {ep.subtitle || ep.title}
                      </p>
                      {ep.notes && (
                        <p className="text-[11px] text-slate-500 italic line-clamp-2 mt-0.5">
                          &ldquo;{ep.notes}&rdquo;
                        </p>
                      )}
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      {ep.rating !== undefined && ep.rating !== null && ep.rating > 0 && (
                        <TrackerRatingBadge rating={ep.rating} />
                      )}
                      {!isMobile && ep.platformName && (
                        <span className="text-[9px] font-bold uppercase text-blue-600 bg-blue-50 px-1.5 py-0.5 rounded border border-blue-200">
                          {ep.platformName}
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        );
      })}
    </>
  );
};

export default CalendarDayWatchList;
