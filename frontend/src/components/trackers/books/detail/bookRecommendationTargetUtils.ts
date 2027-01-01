// src/components/trackers/books/detail/bookRecommendationTargetUtils.ts
// Conversioni pure in BookSearchVisualGroup per anteprima in scheda da Consigliati e volumi Saga.
import type { BookSearchVisualGroup, BookWorkRecommendationItem } from '@/types/books';
import type { BookSagaFullVolumeItem } from '@/types/bookSocial';

export function buildPreviewGroupFromRecommendation(
  rec: BookWorkRecommendationItem
): BookSearchVisualGroup {
  return {
    group_key: rec.item_key,
    display_title: rec.title,
    display_authors: rec.authors,
    existing_vita_work_id: rec.open_work_id,
    in_vita_badge: rec.in_library_badge,
    items: [
      {
        external_id: rec.item_key,
        apple_track_id: null,
        google_books_id: null,
        open_library_key: null,
        openlibrary_work_id: null,
        openlibrary_edition_key: null,
        openlibrary_cover_id: null,
        isbn_10: null,
        isbn_13: rec.isbn_13,
        source: rec.source,
        source_url: rec.source_url,
        format: rec.format || 'paper',
        title: rec.title,
        subtitle: null,
        authors: rec.authors,
        overview: null,
        overview_source: null,
        publisher: null,
        published_date: rec.published_year ? String(rec.published_year) : null,
        italy_release_date: null,
        published_year: rec.published_year,
        page_count: rec.page_count,
        language: rec.language,
        genres: rec.genres,
        cover_url: rec.cover_url,
        cover_source: rec.cover_source,
        runtime_cover_url: rec.cover_url,
        average_rating: null,
        source_ratings_count: null,
        existing_book_id: null,
        existing_work_id: rec.open_work_id,
        existing_edition_id: rec.edition_id,
        already_in_vita: Boolean(rec.open_work_id),
        in_vita_badge: rec.in_library_badge,
        match_kind: null,
        candidate_existing_work_id: null,
        candidate_existing_work_title: null,
        visual_group_key: rec.item_key,
      },
    ],
  };
}

export function buildPreviewGroupFromSagaVolume(
  vol: BookSagaFullVolumeItem
): BookSearchVisualGroup {
  return {
    group_key: vol.item_key,
    display_title: vol.title,
    display_authors: vol.authors,
    existing_vita_work_id: vol.work_id,
    in_vita_badge: vol.in_user_library ? 'Nella tua libreria' : null,
    items: [
      {
        external_id: vol.item_key,
        apple_track_id: vol.apple_track_id,
        google_books_id: null,
        open_library_key: vol.openlibrary_work_id,
        openlibrary_work_id: vol.openlibrary_work_id,
        openlibrary_edition_key: null,
        openlibrary_cover_id: null,
        isbn_10: null,
        isbn_13: vol.isbn_13,
        source: vol.source || 'wikidata',
        source_url: vol.source_url,
        format: 'paper',
        title: vol.title,
        subtitle: null,
        authors: vol.authors,
        overview: null,
        overview_source: null,
        publisher: null,
        published_date: vol.published_year ? String(vol.published_year) : null,
        italy_release_date: null,
        published_year: vol.published_year,
        page_count: null,
        language: 'it',
        genres: null,
        cover_url: vol.cover_url,
        cover_source: vol.cover_source,
        runtime_cover_url: vol.cover_url,
        average_rating: null,
        source_ratings_count: null,
        existing_book_id: null,
        existing_work_id: vol.work_id,
        existing_edition_id: null,
        already_in_vita: Boolean(vol.work_id),
        in_vita_badge: vol.in_user_library ? 'Nella tua libreria' : null,
        match_kind: null,
        candidate_existing_work_id: null,
        candidate_existing_work_title: null,
        visual_group_key: vol.item_key,
      },
    ],
  };
}
