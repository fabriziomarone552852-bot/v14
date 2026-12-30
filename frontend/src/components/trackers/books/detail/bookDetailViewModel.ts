// src/components/trackers/books/detail/bookDetailViewModel.ts
// Funzioni pure per derivare subito (a 0ms) titolo, autori, copertina, generi, edizione attiva
// e BookSummaryItem sintetico per i modali operativi della scheda Libro.
import type {
  BookEditionDetailItem,
  BookPreviewResponse,
  BookSearchResult,
  BookSummaryItem,
  BookWorkDetailResponse,
} from '@/types/books';
import {
  buildEditionMetaFromDetail,
  type BookOverviewEditionMeta,
} from './BookOverviewTab';
import type { BookDetailTarget } from './useBookDetailModalLogic';

export interface DerivedBookDetailViewModel {
  title: string;
  authors: string[];
  coverUrl: string | null;
  genres: string[];
  activeEdition: BookEditionDetailItem | null;
  editionMeta: BookOverviewEditionMeta | null;
  resolvedOverview: string | null;
  overviewNotice: string | null;
  status: string | null;
  ownedFormats: string[];
  summaryForModals: BookSummaryItem | null;
}

export function deriveBookDetailViewModel(params: {
  currentTarget: BookDetailTarget | null;
  detail: BookWorkDetailResponse | null;
  summaryMatch: BookSummaryItem | null;
  previewData: BookPreviewResponse | null;
  previewItem: BookSearchResult | null;
  googleOverviewText: string | null | undefined;
  googleOverviewMessage: string | null | undefined;
}): DerivedBookDetailViewModel {
  const {
    currentTarget,
    detail,
    summaryMatch,
    previewData,
    previewItem,
    googleOverviewText,
    googleOverviewMessage,
  } = params;

  const title =
    detail?.canonical_title ??
    summaryMatch?.title ??
    previewData?.title ??
    previewItem?.title ??
    (currentTarget?.mode === 'preview' ? currentTarget.group.display_title : 'Libro');

  const authors = detail?.authors?.length
    ? detail.authors
    : summaryMatch?.authors?.length
    ? summaryMatch.authors
    : previewData?.authors?.length
    ? previewData.authors
    : previewItem?.authors?.length
    ? previewItem.authors
    : currentTarget?.mode === 'preview'
    ? currentTarget.group.display_authors
    : [];

  const coverUrl =
    detail?.cover_url ??
    summaryMatch?.cover_url ??
    previewData?.resolved_cover_url ??
    previewItem?.cover_url ??
    previewItem?.runtime_cover_url ??
    null;

  const rawGenres =
    detail?.genres ?? summaryMatch?.genres ?? previewData?.genres ?? previewItem?.genres ?? '';
  const genres = rawGenres
    .split(',')
    .map((g) => g.trim())
    .filter(Boolean);

  const activeEdition = detail?.editions?.length
    ? detail.editions.find((e) => e.id === detail.tracking?.edition_id) ??
      detail.editions.find((e) => e.is_default_italian) ??
      detail.editions[0] ??
      null
    : null;

  const editionMeta: BookOverviewEditionMeta | null = activeEdition
    ? buildEditionMetaFromDetail(activeEdition)
    : previewData || previewItem
    ? {
        format: previewData?.format ?? previewItem?.format ?? 'paper',
        bindingDetail: null,
        language: previewData?.language ?? previewItem?.language ?? null,
        publisher: previewData?.publisher ?? previewItem?.publisher ?? null,
        publishedYear: previewData?.published_year ?? previewItem?.published_year ?? null,
        pageCount: previewData?.page_count ?? previewItem?.page_count ?? null,
        audioDurationMinutes: null,
        isbn13: previewData?.isbn_13 ?? previewItem?.isbn_13 ?? null,
        source: previewData?.source ?? previewItem?.source ?? null,
        sourceUrl: previewData?.source_url ?? previewItem?.source_url ?? null,
      }
    : null;

  const resolvedOverview =
    detail?.overview ?? googleOverviewText ?? previewData?.overview ?? previewItem?.overview ?? null;

  const overviewNotice = detail
    ? googleOverviewMessage ?? null
    : previewData?.google_overview_deferred
    ? 'La trama di Google Books verrà caricata dopo l’aggiunta del libro.'
    : null;

  const status = detail?.tracking?.status ?? summaryMatch?.status ?? null;
  const ownedFormats = detail
    ? detail.ownerships.map((o) => o.owned_format)
    : summaryMatch?.owned_formats ?? [];

  let summaryForModals: BookSummaryItem | null = summaryMatch;
  if (!summaryForModals && detail?.tracking) {
    const t = detail.tracking;
    summaryForModals = {
      tracking_id: t.tracking_id,
      work_id: detail.work_id,
      edition_id: t.edition_id,
      title: detail.canonical_title,
      authors: detail.authors,
      genres: detail.genres,
      cover_url: detail.cover_url,
      cover_source: detail.cover_source,
      status: t.status,
      is_rereading: t.is_rereading,
      current_cycle_number: t.current_cycle_number,
      preferred_format: t.preferred_format,
      edition_format: activeEdition?.format ?? t.preferred_format,
      edition_language: activeEdition?.language ?? null,
      progress_unit: t.progress_unit,
      current_page: t.current_page,
      progress_percent: t.progress_percent,
      current_minutes: t.current_minutes,
      effective_total_pages: t.effective_total_pages,
      effective_total_minutes: t.effective_total_minutes,
      total_pages_override: t.total_pages_override,
      total_minutes_override: t.total_minutes_override,
      my_rating: detail.logs[0]?.rating ?? null,
      read_count: detail.logs.length,
      owned_formats: detail.ownerships.map((o) => o.owned_format),
      is_obtained: detail.ownerships.length > 0,
      sagas: detail.sagas,
      first_published_year: detail.first_published_year,
      italy_release_date: detail.italy_release_date,
      personal_italy_release_date: t.personal_italy_release_date,
      started_rome_date: t.started_rome_date,
      last_finished_rome_date: detail.logs[0]?.finished_rome_date ?? null,
      added_at: t.added_at,
      updated_at: t.updated_at,
    };
  }

  return {
    title,
    authors,
    coverUrl,
    genres,
    activeEdition,
    editionMeta,
    resolvedOverview,
    overviewNotice,
    status,
    ownedFormats,
    summaryForModals,
  };
}
