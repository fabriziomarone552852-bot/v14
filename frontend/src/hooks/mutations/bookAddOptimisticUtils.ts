// src/hooks/mutations/bookAddOptimisticUtils.ts
// Helper puri per aggiunta ottimistica 0ms, risposta canonica e dedupe anti doppio-tocco sui Libri.
import type {
  BookSummaryItem,
  BookWorkAddRequest,
  BookWorkIngestResponse,
} from '@/types/books';

export const inFlightBookAdds = new Map<string, Promise<unknown>>();

export function getBookAddDedupeKey(payload: BookWorkAddRequest): string {
  if (payload.existing_work_id) return `w:${payload.existing_work_id}`;
  const ext = payload.external_data;
  if (ext?.isbn_13) return `isbn:${ext.isbn_13}`;
  if (ext?.apple_track_id) return `apple:${ext.apple_track_id}`;
  if (ext?.google_books_id) return `gb:${ext.google_books_id}`;
  if (ext?.openlibrary_edition_key) return `oled:${ext.openlibrary_edition_key}`;
  return `t:${(ext?.title || '').trim().toLowerCase()}|${(ext?.authors?.[0] || '').trim().toLowerCase()}`;
}

export function buildOptimisticSummaryFromAdd(
  payload: BookWorkAddRequest,
  tempWorkId: number
): BookSummaryItem {
  const ext = payload.external_data;
  const effFormat = payload.preferred_format ?? ext?.format ?? 'paper';
  return {
    tracking_id: -Date.now(),
    work_id: tempWorkId,
    edition_id: payload.existing_edition_id ?? null,
    title: ext?.title ?? 'Libro',
    authors: ext?.authors ?? [],
    genres: ext?.genres ?? null,
    cover_url: ext?.cover_url ?? null,
    cover_source: ext?.cover_source ?? null,
    status: payload.status ?? 'to_read',
    is_rereading: false,
    current_cycle_number: 1,
    preferred_format: effFormat,
    edition_format: ext?.format ?? effFormat,
    edition_language: ext?.language ?? 'it',
    isbn_13: ext?.isbn_13 ?? null,
    apple_track_id: ext?.apple_track_id ?? null,
    google_books_id: ext?.google_books_id ?? null,
    openlibrary_edition_key: ext?.openlibrary_edition_key ?? null,
    openlibrary_work_id: ext?.openlibrary_work_id ?? null,
    progress_unit: effFormat === 'audiobook' ? 'minutes' : 'pages',
    current_page: 0,
    progress_percent: 0,
    current_minutes: 0,
    effective_total_pages: ext?.page_count ?? null,
    effective_total_minutes: ext?.audio_duration_minutes ?? null,
    total_pages_override: payload.total_pages_override ?? null,
    total_minutes_override: payload.total_minutes_override ?? null,
    my_rating: null,
    read_count: 0,
    owned_formats: [],
    is_obtained: Boolean(payload.is_obtained),
    sagas: [],
    first_published_year: ext?.published_year ?? null,
    italy_release_date: ext?.italy_release_date ?? null,
    personal_italy_release_date: null,
    started_rome_date: null,
    last_finished_rome_date: null,
    added_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  };
}

export function buildCanonicalSummaryFromIngest(
  created: BookWorkIngestResponse,
  payload: BookWorkAddRequest
): BookSummaryItem {
  const ext = payload.external_data;
  const effFormat = created.preferred_format ?? payload.preferred_format ?? ext?.format ?? 'paper';
  return {
    tracking_id: created.tracking_id,
    work_id: created.work_id,
    edition_id: created.edition_id,
    title: created.canonical_title,
    authors: created.authors,
    genres: ext?.genres ?? null,
    cover_url: created.resolved_cover_url ?? ext?.cover_url ?? null,
    cover_source: created.resolved_cover_source ?? ext?.cover_source ?? null,
    status: created.status,
    is_rereading: false,
    current_cycle_number: created.current_cycle_number || 1,
    preferred_format: effFormat,
    edition_format: ext?.format ?? effFormat,
    edition_language: ext?.language ?? 'it',
    isbn_13: created.isbn_13 ?? ext?.isbn_13 ?? null,
    apple_track_id: ext?.apple_track_id ?? null,
    google_books_id: ext?.google_books_id ?? null,
    openlibrary_edition_key: ext?.openlibrary_edition_key ?? null,
    openlibrary_work_id: ext?.openlibrary_work_id ?? null,
    progress_unit: effFormat === 'audiobook' ? 'minutes' : 'pages',
    current_page: 0,
    progress_percent: 0,
    current_minutes: 0,
    effective_total_pages: ext?.page_count ?? null,
    effective_total_minutes: ext?.audio_duration_minutes ?? null,
    total_pages_override: payload.total_pages_override ?? null,
    total_minutes_override: payload.total_minutes_override ?? null,
    my_rating: null,
    read_count: created.previous_reads_count || 0,
    owned_formats: [],
    is_obtained: Boolean(payload.is_obtained),
    sagas: [],
    first_published_year: ext?.published_year ?? null,
    italy_release_date: ext?.italy_release_date ?? null,
    personal_italy_release_date: null,
    started_rome_date: null,
    last_finished_rome_date: null,
    added_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  };
}
