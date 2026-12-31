// src/components/trackers/books/detail/bookDetailCacheUtils.ts
// Helper di cache per BookDetailModal:
// 1) seed sincrono da anteprima a scheda tracciata (0ms, zero smontaggi/lampeggi);
// 2) merge dell'arricchimento in sottofondo che riempie solo i campi vuoti senza
//    mai sostituire copertina o trama già visibili mentre la scheda è aperta.
import type { QueryClient } from '@tanstack/react-query';
import { bookKeys } from '@/hooks/queries/bookKeys';
import type {
  BookPreviewResponse,
  BookSearchResult,
  BookWorkDetailResponse,
  BookWorkIngestResponse,
  BookWorkRecommendationsResponse,
} from '@/types/books';
import {
  buildSyntheticDetailFromPreview,
  type DerivedBookDetailViewModel,
} from './bookDetailViewModel';

export function seedBookDetailCacheFromPreview(params: {
  queryClient: QueryClient;
  ingest: BookWorkIngestResponse;
  vm: DerivedBookDetailViewModel;
  previewItem: BookSearchResult | null;
  previewData: BookPreviewResponse | null;
  prevRecs: BookWorkRecommendationsResponse | null;
}): void {
  const { queryClient, ingest, vm, previewItem, previewData, prevRecs } = params;
  const existingCached = queryClient.getQueryData<BookWorkDetailResponse>(
    bookKeys.detail(ingest.work_id)
  );
  const seededDetail: BookWorkDetailResponse = existingCached
    ? {
        ...existingCached,
        in_user_library: true,
        cover_url: existingCached.cover_url || vm.coverUrl,
        overview: existingCached.overview || vm.resolvedOverview,
        genres: existingCached.genres || (vm.genres.length ? vm.genres.join(', ') : null),
        first_published_year: existingCached.first_published_year ?? vm.firstPublishedYear,
        original_title: existingCached.original_title ?? vm.originalTitle,
        tracking:
          existingCached.tracking ??
          buildSyntheticDetailFromPreview({ ingest, vm, previewItem, previewData }).tracking,
      }
    : buildSyntheticDetailFromPreview({ ingest, vm, previewItem, previewData });

  queryClient.setQueryData(bookKeys.detail(ingest.work_id), seededDetail);
  if (prevRecs && prevRecs.recommendations.length > 0) {
    queryClient.setQueryData(bookKeys.recommendations(ingest.work_id, 6), {
      ...prevRecs,
      work_id: ingest.work_id,
    });
  }
}

/**
 * Unisce una risposta di arricchimento in sottofondo nello stato già visibile in modale:
 * riempie i campi vuoti (pagine, editore, ISBN, anno, generi, trama/copertina mancanti),
 * ma non sostituisce mai copertina o trama già mostrate all'utente mentre la scheda è aperta.
 */
export function mergeEnrichedBookDetail(
  prev: BookWorkDetailResponse | undefined,
  incoming: BookWorkDetailResponse
): BookWorkDetailResponse {
  if (!prev) return incoming;
  return {
    ...incoming,
    cover_url: prev.cover_url || incoming.cover_url,
    cover_source: prev.cover_url ? prev.cover_source : incoming.cover_source,
    overview: prev.overview || incoming.overview,
    overview_source: prev.overview ? prev.overview_source : incoming.overview_source,
    genres: prev.genres || incoming.genres,
    first_published_year: prev.first_published_year ?? incoming.first_published_year,
    original_title: prev.original_title ?? incoming.original_title,
    subtitle: prev.subtitle ?? incoming.subtitle,
  };
}
