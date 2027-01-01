// src/components/trackers/books/detail/useBookDetailTargetHandlers.ts
// Handler di navigazione e aggiunta rapida da Consigliati e Saga per BookDetailModal.
import { useCallback } from 'react';
import { findBookSummaryMatch } from '@/utils/bookLibraryMembership';
import { buildAddPayloadFromSearchResult } from '@/components/trackers/books/BookAddChoiceModal';
import type {
  BookFormat,
  BookSearchVisualGroup,
  BookSummaryItem,
  BookWorkAddRequest,
  BookWorkRecommendationItem,
} from '@/types/books';
import type { BookSagaFullVolumeItem } from '@/types/bookSocial';
import { pickPreferredEdition } from '@/utils/bookDisplayUtils';
import {
  buildPreviewGroupFromRecommendation,
  buildPreviewGroupFromSagaVolume,
} from './bookRecommendationTargetUtils';
import type { BookDetailTarget } from './useBookDetailModalLogic';

export function resolveInitialPreviewIndex(
  target: BookDetailTarget | null,
  preferredFormats: ReadonlyArray<BookFormat>
): number {
  if (target?.mode !== 'preview' || target.group.items.length === 0) return 0;
  const pref = pickPreferredEdition(target.group.items, preferredFormats);
  const idx = target.group.items.indexOf(pref);
  return idx >= 0 ? idx : 0;
}

interface UseBookDetailTargetHandlersParams {
  allUserBooks: ReadonlyArray<BookSummaryItem>;
  canonicalWorkId: number | null;
  onCloseRoot: () => void;
  onSearchInVita?: (query: string) => void;
  pushTarget: (nextTarget: BookDetailTarget) => void;
  addBookWorkAsync: (payload: BookWorkAddRequest) => Promise<unknown>;
}

export function useBookDetailTargetHandlers({
  allUserBooks,
  canonicalWorkId,
  onCloseRoot,
  onSearchInVita,
  pushTarget,
  addBookWorkAsync,
}: UseBookDetailTargetHandlersParams) {
  const openLiveOrFallbackTarget = useCallback(
    (
      lookup: Parameters<typeof findBookSummaryMatch>[1],
      fallbackWorkId: number | null | undefined,
      buildPreview: () => BookSearchVisualGroup
    ) => {
      const liveMatch = findBookSummaryMatch(allUserBooks, lookup);
      if (liveMatch && liveMatch.work_id > 0) {
        if (liveMatch.work_id !== canonicalWorkId) {
          pushTarget({ mode: 'work', workId: liveMatch.work_id, initialSummary: liveMatch });
        }
        return;
      }
      if (fallbackWorkId && fallbackWorkId > 0) {
        if (fallbackWorkId !== canonicalWorkId) {
          pushTarget({ mode: 'work', workId: fallbackWorkId });
        }
        return;
      }
      pushTarget({ mode: 'preview', group: buildPreview() });
    },
    [allUserBooks, canonicalWorkId, pushTarget]
  );

  const handleSelectRecommendation = useCallback(
    (rec: BookWorkRecommendationItem) => {
      const liveMatch = findBookSummaryMatch(allUserBooks, {
        workId: rec.open_work_id,
        title: rec.title,
        authors: rec.authors,
        isbn13: rec.isbn_13,
      });
      if (!liveMatch && rec.action_mode === 'search_in_vita') {
        onCloseRoot();
        onSearchInVita?.(rec.search_query || `${rec.title} ${rec.authors[0] ?? ''}`.trim());
        return;
      }
      openLiveOrFallbackTarget(
        { workId: rec.open_work_id, title: rec.title, authors: rec.authors, isbn13: rec.isbn_13 },
        rec.open_work_id,
        () => buildPreviewGroupFromRecommendation(rec)
      );
    },
    [allUserBooks, onCloseRoot, onSearchInVita, openLiveOrFallbackTarget]
  );

  const handleSelectSagaVolume = useCallback(
    (vol: BookSagaFullVolumeItem) => {
      openLiveOrFallbackTarget(
        {
          workId: vol.work_id,
          title: vol.title,
          authors: vol.authors,
          isbn13: vol.isbn_13,
          appleTrackId: vol.apple_track_id,
          openLibraryWorkId: vol.openlibrary_work_id,
        },
        vol.work_id,
        () => buildPreviewGroupFromSagaVolume(vol)
      );
    },
    [openLiveOrFallbackTarget]
  );

  const handleQuickAddSagaVolume = useCallback(
    (vol: BookSagaFullVolumeItem) => {
      if (vol.work_id && vol.work_id > 0) {
        void addBookWorkAsync({ existing_work_id: vol.work_id, status: 'to_read' });
        return;
      }
      const group = buildPreviewGroupFromSagaVolume(vol);
      void addBookWorkAsync(
        buildAddPayloadFromSearchResult(group.items[0], { siblingItems: group.items })
      );
    },
    [addBookWorkAsync]
  );

  return {
    handleSelectRecommendation,
    handleSelectSagaVolume,
    handleQuickAddSagaVolume,
  };
}
