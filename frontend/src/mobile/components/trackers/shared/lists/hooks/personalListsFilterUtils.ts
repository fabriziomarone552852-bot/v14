// src/mobile/components/trackers/shared/lists/hooks/personalListsFilterUtils.ts
import type { MediaList, SeriesSummary, TrackerMediaType } from '@/types/trackers';
import type { Movie } from '@/types/movies';
import type { CatalogStatusTab } from '../../catalog';
import {
  filterListItemsByMediaType,
  getMediaListItemTargetId,
  matchesListStatusTab,
} from '@/utils/trackerListUtils';
import { calculateMovieRating, calculateSeriesRating } from '@/utils/ratingUtils';
import {
  compareMoviesByLastReviewDesc,
  compareSeriesByLastReviewDesc,
} from '@/utils/trackerReviewSortUtils';

export const filterListsForTracker = (
  myLists: MediaList[],
  mediaType: TrackerMediaType
): MediaList[] =>
  myLists.filter((list) => {
    const totalItems = list.items?.length ?? 0;
    if (totalItems === 0) return true;
    return filterListItemsByMediaType(list, mediaType).length > 0;
  });

export const filterAndSortTrackerLists = ({
  trackerLists,
  listSort,
  statusFilter,
  mediaType,
  movies,
  series,
}: {
  trackerLists: MediaList[];
  listSort: string;
  statusFilter: CatalogStatusTab;
  mediaType: TrackerMediaType;
  movies: Movie[];
  series: SeriesSummary[];
}): MediaList[] => {
  let res = [...trackerLists];

  if (statusFilter !== 'all') {
    res = res.filter((list) => {
      const itemsOfType = filterListItemsByMediaType(list, mediaType);
      if (itemsOfType.length === 0) return false;
      return itemsOfType.some((item) => {
        const targetId = getMediaListItemTargetId(item, mediaType);
        if (mediaType === 'movie') {
          const existingMovie = movies.find((m) => m.tmdb_id === targetId);
          return matchesListStatusTab(existingMovie?.status, null, statusFilter);
        }
        const existingSeries = series.find((s) => s.tmdb_id === targetId);
        return matchesListStatusTab(
          existingSeries?.status || item.series?.status,
          existingSeries?.tmdb_status,
          statusFilter
        );
      });
    });
  }

  switch (listSort) {
    case 'name_asc':
      return res.sort((a, b) => a.name.localeCompare(b.name));
    case 'name_desc':
      return res.sort((a, b) => b.name.localeCompare(a.name));
    case 'count_desc':
      return res.sort(
        (a, b) =>
          filterListItemsByMediaType(b, mediaType).length -
          filterListItemsByMediaType(a, mediaType).length
      );
    case 'created_desc':
      return res.sort(
        (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
      );
    case 'recent':
    default:
      return res.sort((a, b) => {
        const timeA = a.updated_at
          ? new Date(a.updated_at).getTime()
          : new Date(a.created_at).getTime();
        const timeB = b.updated_at
          ? new Date(b.updated_at).getTime()
          : new Date(b.created_at).getTime();
        return timeB - timeA;
      });
  }
};

export const buildSelectedListSeries = ({
  selectedList,
  series,
  statusFilter,
  itemSort,
}: {
  selectedList: MediaList | null;
  series: SeriesSummary[];
  statusFilter: CatalogStatusTab;
  itemSort: string;
}): SeriesSummary[] => {
  if (!selectedList) return [];
  const matchingItems = filterListItemsByMediaType(selectedList, 'tv');

  let listSeries: Array<{ seriesItem: SeriesSummary; listAddedAt: string }> =
    matchingItems.map((item) => {
      const existing = series.find((s) => s.tmdb_id === item.series_tmdb_id);
      const listAddedAt = item.added_at || new Date().toISOString();

      if (existing) {
        return { seriesItem: existing, listAddedAt };
      }

      return {
        seriesItem: {
          id: -(item.id || 1),
          tmdb_id: item.series_tmdb_id || 0,
          title: item.series?.title || 'Serie TV',
          poster_path: item.series?.poster_path || null,
          first_air_date: item.series?.first_air_date || null,
          status: item.series?.status || 'untracked',
          added_at: listAddedAt,
          created_at: listAddedAt,
          updated_at: listAddedAt,
          episodes_total: 0,
          episodes_aired: 0,
          episodes_watched: 0,
          watched_minutes: 0,
        },
        listAddedAt,
      };
    });

  if (statusFilter !== 'all') {
    listSeries = listSeries.filter(({ seriesItem }) =>
      matchesListStatusTab(seriesItem.status, seriesItem.tmdb_status, statusFilter)
    );
  }

  switch (itemSort) {
    case 'added_asc':
      listSeries.sort(
        (a, b) =>
          new Date(a.listAddedAt).getTime() - new Date(b.listAddedAt).getTime()
      );
      break;
    case 'name_asc':
      listSeries.sort((a, b) => a.seriesItem.title.localeCompare(b.seriesItem.title));
      break;
    case 'name_desc':
      listSeries.sort((a, b) => b.seriesItem.title.localeCompare(a.seriesItem.title));
      break;
    case 'release_date_desc':
      listSeries.sort((a, b) =>
        (b.seriesItem.first_air_date || '').localeCompare(
          a.seriesItem.first_air_date || ''
        )
      );
      break;
    case 'rating_desc':
      listSeries.sort(
        (a, b) =>
          calculateSeriesRating(b.seriesItem) - calculateSeriesRating(a.seriesItem)
      );
      break;
    case 'added_desc':
      listSeries.sort(
        (a, b) =>
          new Date(b.listAddedAt).getTime() - new Date(a.listAddedAt).getTime()
      );
      break;
    case 'last_review_desc':
    default:
      listSeries.sort((a, b) =>
        compareSeriesByLastReviewDesc(
          a.seriesItem,
          b.seriesItem,
          new Date(a.listAddedAt).getTime(),
          new Date(b.listAddedAt).getTime()
        )
      );
      break;
  }

  return listSeries.map((entry) => entry.seriesItem);
};

export const buildSelectedListMovies = ({
  selectedList,
  movies,
  statusFilter,
  itemSort,
}: {
  selectedList: MediaList | null;
  movies: Movie[];
  statusFilter: CatalogStatusTab;
  itemSort: string;
}): Movie[] => {
  if (!selectedList) return [];
  const matchingItems = filterListItemsByMediaType(selectedList, 'movie');

  let listMovies: Array<{ movieItem: Movie; listAddedAt: string }> =
    matchingItems.map((item) => {
      const existing = movies.find((m) => m.tmdb_id === item.movie_tmdb_id);
      const listAddedAt = item.added_at || new Date().toISOString();

      if (existing) {
        return { movieItem: existing, listAddedAt };
      }

      return {
        movieItem: {
          id: -(item.id || 1),
          tmdb_id: item.movie_tmdb_id || 0,
          title: item.movie?.title || 'Film',
          poster_path: item.movie?.poster_path || null,
          backdrop_path: item.movie?.backdrop_path || null,
          release_date: item.movie?.release_date || null,
          genres: item.movie?.genres || null,
          status: 'to_watch',
          watch_count: 0,
          added_at: listAddedAt,
          updated_at: listAddedAt,
        } as Movie,
        listAddedAt,
      };
    });

  if (statusFilter !== 'all') {
    listMovies = listMovies.filter(({ movieItem }) =>
      matchesListStatusTab(movieItem.status, null, statusFilter)
    );
  }

  switch (itemSort) {
    case 'added_asc':
      listMovies.sort(
        (a, b) =>
          new Date(a.listAddedAt).getTime() - new Date(b.listAddedAt).getTime()
      );
      break;
    case 'name_asc':
      listMovies.sort((a, b) => a.movieItem.title.localeCompare(b.movieItem.title));
      break;
    case 'name_desc':
      listMovies.sort((a, b) => b.movieItem.title.localeCompare(a.movieItem.title));
      break;
    case 'release_date_desc':
      listMovies.sort((a, b) => {
        const dateA = a.movieItem.italy_release_date || a.movieItem.release_date || '';
        const dateB = b.movieItem.italy_release_date || b.movieItem.release_date || '';
        return dateB.localeCompare(dateA);
      });
      break;
    case 'rating_desc':
      listMovies.sort(
        (a, b) =>
          calculateMovieRating(b.movieItem) - calculateMovieRating(a.movieItem)
      );
      break;
    case 'added_desc':
      listMovies.sort(
        (a, b) =>
          new Date(b.listAddedAt).getTime() - new Date(a.listAddedAt).getTime()
      );
      break;
    case 'last_review_desc':
    default:
      listMovies.sort((a, b) =>
        compareMoviesByLastReviewDesc(
          a.movieItem,
          b.movieItem,
          new Date(a.listAddedAt).getTime(),
          new Date(b.listAddedAt).getTime()
        )
      );
      break;
  }

  return listMovies.map((entry) => entry.movieItem);
};
