import React, { useMemo } from 'react';
import { TrackerTopCards, type TrackerTopCardItem } from '../shared/TrackerTopCards';
import type { SeriesDetailTarget, SeriesSummary } from '@/types/trackers';
import { getTopSeriesHighlights } from '@/utils/seriesStatusUtils';

interface TopSeriesCardsProps {
  series: SeriesSummary[] | undefined;
  openSeriesDetail: (series: SeriesDetailTarget) => void;
}

export const TopSeriesCards: React.FC<TopSeriesCardsProps> = ({ series, openSeriesDetail }) => {
  const { lastAdded, lastWatched, lastCompleted } = useMemo(
    () => getTopSeriesHighlights(series),
    [series]
  );

  const getContinueSubtitle = (s: SeriesSummary | null) => {
    if (!s) return '';
    if (s.next_episode_to_watch) {
      const ep = s.next_episode_to_watch;
      return `S${String(ep.season_number).padStart(2, '0')}E${String(ep.episode_number).padStart(2, '0')}`;
    }
    return 'In corso';
  };

  const cards: TrackerTopCardItem[] = [
    {
      label: 'Ultima aggiunta',
      title: lastAdded?.title || null,
      posterPath: lastAdded?.custom_poster_path || lastAdded?.poster_path || null,
      emptyTitle: 'Nessuna serie',
      onClick: () => lastAdded && openSeriesDetail(lastAdded),
    },
    {
      label: 'Continua a guardare',
      title: lastWatched?.title || null,
      subtitle: getContinueSubtitle(lastWatched),
      posterPath: lastWatched?.custom_poster_path || lastWatched?.poster_path || null,
      emptyTitle: 'Nessuna serie in visione',
      onClick: () => lastWatched && openSeriesDetail(lastWatched),
    },
    {
      label: 'Completata!',
      title: lastCompleted?.title || null,
      posterPath: lastCompleted?.custom_poster_path || lastCompleted?.poster_path || null,
      emptyTitle: 'Nessuna serie completata',
      onClick: () => lastCompleted && openSeriesDetail(lastCompleted),
    },
  ];

  return <TrackerTopCards cards={cards} />;
};
