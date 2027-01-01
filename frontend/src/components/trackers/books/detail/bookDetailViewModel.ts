// src/components/trackers/books/detail/bookDetailViewModel.ts
// Funzioni pure per derivare subito (a 0ms) titolo, autori, copertina, generi, edizione attiva
// e BookSummaryItem sintetico per i modali operativi della scheda Libro.
import type {
  BookAuthorWorkItem,
  BookEditionDetailItem,
  BookPreviewResponse,
  BookSearchResult,
  BookSearchVisualGroup,
  BookSummaryItem,
  BookWorkDetailResponse,
  BookWorkIngestResponse,
} from '@/types/books';
import {
  pickGroupBestOverview,
  pickGroupCoverCandidates,
} from '@/utils/bookDisplayUtils';
import {
  buildEditionMetaFromDetail,
  type BookOverviewEditionMeta,
} from './BookOverviewTab';
import type { BookSourceUsedEntry } from './BookEditionMetaRow';
import type { BookDetailTarget } from './useBookDetailModalLogic';

export interface DerivedBookDetailViewModel {
  title: string;
  subtitle: string | null;
  originalTitle: string | null;
  firstPublishedYear: number | null;
  authors: string[];
  coverUrl: string | null;
  fallbackCoverUrls: string[];
  genres: string[];
  activeEdition: BookEditionDetailItem | null;
  editionMeta: BookOverviewEditionMeta | null;
  sourcesUsed: BookSourceUsedEntry[];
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

  const groupCoverCandidates =
    currentTarget?.mode === 'preview' ? pickGroupCoverCandidates(currentTarget.group) : [];

  const primaryCover =
    detail?.cover_url ??
    summaryMatch?.cover_url ??
    previewData?.resolved_cover_url ??
    previewItem?.cover_url ??
    previewItem?.runtime_cover_url ??
    groupCoverCandidates[0] ??
    null;

  const fallbackCoverUrls = groupCoverCandidates.filter((u) => u !== primaryCover);
  const coverUrl = primaryCover;

  const subtitle =
    detail?.subtitle ?? previewData?.subtitle ?? previewItem?.subtitle ?? null;

  const originalTitle =
    detail?.original_title ?? previewData?.original_title ?? null;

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

  const firstPublishedYear =
    detail?.first_published_year ??
    previewData?.first_published_year ??
    activeEdition?.published_year ??
    summaryMatch?.first_published_year ??
    previewData?.published_year ??
    previewItem?.published_year ??
    null;

  const isPreviewSelection = currentTarget?.mode === 'preview' && !detail?.in_user_library && !summaryMatch;
  const fallbackEd = isPreviewSelection ? activeEdition : null;
  const editionMeta: BookOverviewEditionMeta | null =
    !isPreviewSelection && activeEdition
      ? buildEditionMetaFromDetail(activeEdition)
      : previewItem || previewData
      ? {
          format: previewItem?.format ?? previewData?.format ?? fallbackEd?.format ?? 'paper',
          bindingDetail: null,
          language: previewItem?.language ?? previewData?.language ?? fallbackEd?.language ?? null,
          publisher: previewItem?.publisher ?? previewData?.publisher ?? fallbackEd?.publisher ?? null,
          publishedYear: previewItem?.published_year ?? previewData?.published_year ?? fallbackEd?.published_year ?? null,
          pageCount: previewItem?.page_count ?? previewData?.page_count ?? fallbackEd?.page_count ?? null,
          audioDurationMinutes: null,
          isbn13: previewItem?.isbn_13 ?? previewData?.isbn_13 ?? fallbackEd?.isbn_13 ?? null,
          source: previewItem?.source ?? previewData?.source ?? fallbackEd?.source ?? null,
          sourceUrl: previewItem?.source_url ?? previewData?.source_url ?? fallbackEd?.source_url ?? null,
        }
      : null;

  const sourcesUsed: BookSourceUsedEntry[] =
    detail?.sources_used && detail.sources_used.length > 0
      ? detail.sources_used
      : previewData?.sources_used && previewData.sources_used.length > 0
      ? previewData.sources_used
      : [];

  // La trama è dell'Opera: in anteprima usa subito la migliore trama IT del gruppo o quella live di /preview
  const groupBestOverview =
    currentTarget?.mode === 'preview' ? pickGroupBestOverview(currentTarget.group).overview : null;

  const resolvedOverview =
    detail?.overview ??
    googleOverviewText ??
    previewData?.overview ??
    previewItem?.overview ??
    groupBestOverview ??
    null;

  const overviewNotice = detail ? googleOverviewMessage ?? null : null;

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
      my_rating: (() => {
        const rated = detail.logs.filter((l) => typeof l.rating === 'number' && l.rating > 0);
        if (rated.length === 0) return null;
        const sum = rated.reduce((acc, l) => acc + (l.rating ?? 0), 0);
        return sum / rated.length;
      })(),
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
    subtitle,
    originalTitle,
    firstPublishedYear,
    authors,
    coverUrl,
    fallbackCoverUrls,
    genres,
    activeEdition,
    editionMeta,
    sourcesUsed,
    resolvedOverview,
    overviewNotice,
    status,
    ownedFormats,
    summaryForModals,
  };
}

/**
 * Costruisce una scheda dettaglio completa a 0ms a partire dai dati già visibili in anteprima + risposta POST:
 * evita qualsiasi smontaggio, ricaricamento o lampeggio quando l'utente preme "+" dentro la scheda.
 */
export function buildSyntheticDetailFromPreview(params: {
  ingest: BookWorkIngestResponse;
  vm: DerivedBookDetailViewModel;
  previewItem: BookSearchResult | null;
  previewData: BookPreviewResponse | null;
}): BookWorkDetailResponse {
  const { ingest, vm, previewItem, previewData } = params;
  const effFormat = ingest.preferred_format ?? vm.editionMeta?.format ?? 'paper';
  const editionId = ingest.edition_id ?? 0;
  const syntheticEdition: BookEditionDetailItem = {
    id: editionId,
    work_id: ingest.work_id,
    title: ingest.canonical_title || vm.title,
    subtitle: vm.subtitle,
    authors: ingest.authors.length ? ingest.authors : vm.authors,
    publisher: vm.editionMeta?.publisher ?? null,
    published_date: previewData?.published_date ?? previewItem?.published_date ?? null,
    published_year: vm.editionMeta?.publishedYear ?? null,
    language: vm.editionMeta?.language ?? 'it',
    format: effFormat,
    binding_detail: vm.editionMeta?.bindingDetail ?? null,
    page_count: vm.editionMeta?.pageCount ?? null,
    audio_duration_minutes: vm.editionMeta?.audioDurationMinutes ?? null,
    isbn_10: ingest.isbn_10 ?? previewData?.isbn_10 ?? previewItem?.isbn_10 ?? null,
    isbn_13: ingest.isbn_13 ?? vm.editionMeta?.isbn13 ?? null,
    cover_url: vm.coverUrl ?? ingest.resolved_cover_url ?? null,
    cover_source: ingest.resolved_cover_source ?? previewData?.resolved_cover_source ?? null,
    source: vm.editionMeta?.source ?? previewItem?.source ?? 'apple_books',
    source_url: vm.editionMeta?.sourceUrl ?? null,
    apple_track_id: previewData?.apple_track_id ?? previewItem?.apple_track_id ?? null,
    google_books_id: previewData?.google_books_id ?? previewItem?.google_books_id ?? null,
    openlibrary_edition_key: previewData?.openlibrary_edition_key ?? previewItem?.openlibrary_edition_key ?? null,
    is_default_italian: true,
  };
  return {
    work_id: ingest.work_id,
    requested_work_id: ingest.work_id,
    redirected_from_work_id: null,
    canonical_title: ingest.canonical_title || vm.title,
    subtitle: vm.subtitle,
    original_title: vm.originalTitle,
    authors: ingest.authors.length ? ingest.authors : vm.authors,
    overview: vm.resolvedOverview,
    overview_source: previewData?.overview_source ?? previewItem?.overview_source ?? null,
    google_overview_available: false,
    genres: vm.genres.length ? vm.genres.join(', ') : null,
    first_published_year: vm.firstPublishedYear,
    italy_release_date: previewData?.italy_release_date ?? previewItem?.italy_release_date ?? null,
    cover_url: vm.coverUrl ?? ingest.resolved_cover_url ?? null,
    cover_source: ingest.resolved_cover_source ?? previewData?.resolved_cover_source ?? null,
    sources_used: vm.sourcesUsed,
    enrichment_pending: false,
    editions: [syntheticEdition],
    sagas: [],
    in_user_library: true,
    tracking: {
      tracking_id: ingest.tracking_id,
      work_id: ingest.work_id,
      edition_id: ingest.edition_id,
      status: ingest.status || 'to_read',
      preferred_format: effFormat,
      is_rereading: false,
      current_cycle_number: ingest.current_cycle_number || 1,
      progress_unit: effFormat === 'audiobook' ? 'minutes' : 'pages',
      current_page: 0,
      progress_percent: 0,
      current_minutes: 0,
      effective_total_pages: vm.editionMeta?.pageCount ?? null,
      effective_total_minutes: vm.editionMeta?.audioDurationMinutes ?? null,
      total_pages_override: null,
      total_minutes_override: null,
      personal_italy_release_date: null,
      current_segment_number: 1,
      segment_start_page: 0,
      segment_start_minutes: 0,
      prior_segments_unlogged_pages: 0,
      prior_segments_unlogged_audio_minutes: 0,
      started_at: null,
      started_rome_date: null,
      dropped_rome_date: null,
      dropped_unlogged_pages: 0,
      dropped_unlogged_audio_minutes: 0,
      obtained_at: null,
      custom_poster_path: null,
      custom_backdrop_path: null,
      added_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    },
    logs: [],
    abandoned_attempts: [],
    quotes: [],
    ownerships: [],
    sessions_page: {
      work_id: ingest.work_id,
      items: [],
      next_cursor: null,
      has_more: false,
      cursor_reset: false,
      total_returned: 0,
    },
  };
}

export function buildAuthorWorkPreviewGroup(item: BookAuthorWorkItem): BookSearchVisualGroup {
  const synthetic: BookSearchResult = {
    external_id: item.apple_track_id || item.openlibrary_work_id || item.item_key,
    apple_track_id: item.apple_track_id,
    google_books_id: null,
    open_library_key: item.openlibrary_work_id ? `/works/${item.openlibrary_work_id}` : null,
    openlibrary_work_id: item.openlibrary_work_id,
    openlibrary_edition_key: null,
    openlibrary_cover_id: item.openlibrary_cover_id,
    isbn_10: null,
    isbn_13: item.isbn_13,
    source: item.source || 'open_library',
    source_url: item.source_url,
    format: item.format || 'paper',
    title: item.title,
    subtitle: item.subtitle,
    authors: item.authors,
    overview: item.overview,
    overview_source: item.overview ? item.source : null,
    publisher: null,
    published_date: item.published_year ? String(item.published_year) : null,
    italy_release_date: null,
    published_year: item.published_year,
    page_count: null,
    language: item.language,
    genres: item.genres,
    cover_url: item.cover_url,
    cover_source: item.cover_url ? item.source : null,
    runtime_cover_url: item.cover_url,
    average_rating: null,
    source_ratings_count: null,
    existing_book_id: null,
    existing_work_id: null,
    existing_edition_id: null,
    already_in_vita: false,
    in_vita_badge: null,
    match_kind: null,
    candidate_existing_work_id: null,
    candidate_existing_work_title: null,
    visual_group_key: item.item_key,
  };
  return {
    group_key: item.item_key,
    display_title: item.title,
    display_authors: item.authors,
    existing_vita_work_id: null,
    in_vita_badge: null,
    items: [synthetic],
  };
}
