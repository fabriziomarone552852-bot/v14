// src/mobile/components/trackers/movies/detail/buildMobileMovieDetailTabs.tsx
import { Clock, Info, Layers, Star } from 'lucide-react';
import type { MovieDetailTabType } from '@/hooks/trackers/useMovieUrlParams';
import type { MobileTrackerBottomBarTab } from '../../shared/detail/MobileTrackerDetailBottomBar';

export interface BuildMobileMovieDetailTabsParams {
  activeTab: MovieDetailTabType;
  showCinemaTab: boolean;
  showSagaTab: boolean;
  reviewsCount: number;
}

export function buildMobileMovieDetailTabs({
  activeTab,
  showCinemaTab,
  showSagaTab,
  reviewsCount,
}: BuildMobileMovieDetailTabsParams): MobileTrackerBottomBarTab<MovieDetailTabType>[] {
  const list: MobileTrackerBottomBarTab<MovieDetailTabType>[] = [
    {
      id: 'overview',
      label: 'Panoramica',
      icon: (
        <Info
          className={`w-5 h-5 ${
            activeTab === 'overview' ? 'stroke-[2.5]' : 'stroke-2'
          }`}
        />
      ),
    },
  ];

  if (showCinemaTab) {
    list.push({
      id: 'cinema',
      label: 'Orari',
      icon: (
        <Clock
          className={`w-5 h-5 ${
            activeTab === 'cinema' ? 'stroke-[2.5]' : 'stroke-2'
          }`}
        />
      ),
    });
  }

  if (showSagaTab) {
    list.push({
      id: 'saga',
      label: 'Saga',
      icon: (
        <Layers
          className={`w-5 h-5 ${
            activeTab === 'saga' ? 'stroke-[2.5]' : 'stroke-2'
          }`}
        />
      ),
    });
  }

  list.push({
    id: 'review',
    label: 'Recensioni',
    icon: (
      <Star
        className={`w-5 h-5 ${
          activeTab === 'review'
            ? 'fill-blue-500 text-blue-600 stroke-[2.5]'
            : 'stroke-2'
        }`}
      />
    ),
    badge: reviewsCount > 0 ? reviewsCount : undefined,
  });

  return list;
}
