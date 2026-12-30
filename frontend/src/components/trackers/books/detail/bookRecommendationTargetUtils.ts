// src/components/trackers/books/detail/bookRecommendationTargetUtils.ts
// Conversione pura di un consigliato esterno (senza work_id) in BookSearchVisualGroup per l'anteprima in scheda.
import type { BookSearchVisualGroup, BookWorkRecommendationItem } from '@/types/books';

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
