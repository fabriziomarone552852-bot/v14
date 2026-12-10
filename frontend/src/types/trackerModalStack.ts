// src/types/trackerModalStack.ts
import type { MediaCreditPerson } from '@/types/people';
import type { TrackerReviewTagItem } from '@/types/trackers';
import type { MovieDetailTabType } from '@/hooks/trackers/useMovieUrlParams';

export type TrackerModalSurface = 'mobile' | 'desktop';
export type PersonCreditFilterTab = 'all' | 'movies' | 'tv';

export interface PersonModalUiSnapshot {
  creditSearch: string;
  isMoviesCollapsed: boolean;
  isTvCollapsed: boolean;
  activeTab: PersonCreditFilterTab;
  scrollTop: number;
}

export interface MediaTagModalUiSnapshot {
  searchQuery: string;
  isMoviesCollapsed: boolean;
  isTvCollapsed: boolean;
  activeTab: PersonCreditFilterTab;
  scrollTop: number;
}

export interface MovieModalUiSnapshot {
  activeTab: MovieDetailTabType;
  scrollTop: number;
}

export interface PushMovieDetailOptions {
  initialTab?: MovieDetailTabType;
  initialReviewLogId?: number;
}

export interface PushMediaDetailOptions {
  initialTab?: 'overview' | 'review';
  initialReviewLogId?: number;
}

export type TrackerModalStackEntry =
  | {
      uid: string;
      surface: TrackerModalSurface;
      type: 'person';
      person: MediaCreditPerson;
      uiState?: Partial<PersonModalUiSnapshot>;
    }
  | {
      uid: string;
      surface: TrackerModalSurface;
      type: 'media_tag';
      tag: TrackerReviewTagItem;
      uiState?: Partial<MediaTagModalUiSnapshot>;
    }
  | {
      uid: string;
      surface: TrackerModalSurface;
      type: 'movie';
      tmdbId: number;
      initialTab?: MovieDetailTabType;
      initialReviewLogId?: number;
      uiState?: Partial<MovieModalUiSnapshot>;
    }
  | {
      uid: string;
      surface: TrackerModalSurface;
      type: 'series';
      tmdbId: number;
      initialTab?: 'overview' | 'review';
      initialReviewLogId?: number;
    };

export interface TrackerModalStackContextValue {
  stack: TrackerModalStackEntry[];
  pushPerson: (person: MediaCreditPerson, surface?: TrackerModalSurface) => void;
  pushMediaTag: (tag: TrackerReviewTagItem, surface?: TrackerModalSurface) => void;
  pushMovie: (
    tmdbId: number,
    surface?: TrackerModalSurface,
    options?: PushMovieDetailOptions
  ) => void;
  pushSeries: (
    tmdbId: number,
    surface?: TrackerModalSurface,
    options?: PushMediaDetailOptions
  ) => void;
  updateTopPersonUiState: (patch: Partial<PersonModalUiSnapshot>) => void;
  updateTopMediaTagUiState: (patch: Partial<MediaTagModalUiSnapshot>) => void;
  updateTopMovieUiState: (patch: Partial<MovieModalUiSnapshot>) => void;
  pop: () => void;
  clearStack: () => void;
}
