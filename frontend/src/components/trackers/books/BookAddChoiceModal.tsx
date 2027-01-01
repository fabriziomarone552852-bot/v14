// src/components/trackers/books/BookAddChoiceModal.tsx
// Modale mostrato SOLO se in Vita esiste già un libro con stesso titolo e autore:
// consente di scegliere tra il libro già presente in Vita oppure "È un libro diverso".
import React, { useEffect, useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import type {
  BookFormat,
  BookSearchResult,
  BookSearchVisualGroup,
  BookWorkAddRequest,
} from '@/types/books';
import { pickPreferredEdition } from '@/utils/bookDisplayUtils';

export interface BookAddChoiceModalProps {
  isOpen: boolean;
  onClose: () => void;
  group: BookSearchVisualGroup | null;
  initialItem: BookSearchResult | null;
  isSubmitting: boolean;
  onConfirmAdd: (payload: BookWorkAddRequest) => Promise<void>;
}

function toSafeBookFormat(raw: string | null | undefined): BookFormat {
  if (raw === 'ebook' || raw === 'audiobook' || raw === 'paper') return raw;
  return 'paper';
}

function pickGroupFallbackCoverAndOverview(
  item: BookSearchResult,
  siblings?: ReadonlyArray<BookSearchResult>
): {
  fallback_cover_url: string | null;
  fallback_cover_source: string | null;
  fallback_overview: string | null;
  fallback_overview_source: string | null;
} {
  const pool = siblings && siblings.length > 0 ? siblings : [item];
  const ranked = [...pool].sort((a, b) => {
    const aIt = (a.language || '').toLowerCase().startsWith('it') ? 0 : 1;
    const bIt = (b.language || '').toLowerCase().startsWith('it') ? 0 : 1;
    if (aIt !== bIt) return aIt - bIt;
    const aSrc = a.source === 'apple_books' ? 0 : a.source === 'open_library' ? 1 : 2;
    const bSrc = b.source === 'apple_books' ? 0 : b.source === 'open_library' ? 1 : 2;
    return aSrc - bSrc;
  });

  let fbCoverUrl: string | null = null;
  let fbCoverSrc: string | null = null;
  for (const cand of ranked) {
    const cSrc = (cand.cover_source || cand.source || '').toLowerCase();
    if (cSrc === 'google_books' || cSrc === 'google_books_runtime' || cSrc === 'google_books_no_cover') {
      continue;
    }
    if (cand.cover_url && !cand.cover_url.includes('/b/olid/')) {
      fbCoverUrl = cand.cover_url;
      fbCoverSrc = cSrc || 'apple_books';
      break;
    }
  }

  let fbOv: string | null = null;
  let fbOvSrc: string | null = null;
  for (const cand of ranked) {
    const oSrc = (cand.overview_source || cand.source || '').toLowerCase();
    if (oSrc === 'google_books') continue;
    if (cand.overview && cand.overview.trim().length >= 20) {
      fbOv = cand.overview.trim();
      fbOvSrc = oSrc || 'apple_books';
      break;
    }
  }
  return {
    fallback_cover_url: fbCoverUrl,
    fallback_cover_source: fbCoverSrc,
    fallback_overview: fbOv,
    fallback_overview_source: fbOvSrc,
  };
}

export function buildAddPayloadFromSearchResult(
  item: BookSearchResult,
  options?: {
    existingWorkId?: number | null;
    forceNewWork?: boolean;
    siblingItems?: ReadonlyArray<BookSearchResult>;
  }
): BookWorkAddRequest {
  const safeFormat = toSafeBookFormat(item.format);
  const fb = pickGroupFallbackCoverAndOverview(item, options?.siblingItems);
  const externalBase = {
    source: item.source,
    source_url: item.source_url,
    apple_track_id: item.apple_track_id,
    google_books_id: item.google_books_id,
    openlibrary_work_id: item.openlibrary_work_id,
    openlibrary_edition_key: item.openlibrary_edition_key,
    openlibrary_cover_id: item.openlibrary_cover_id,
    isbn_10: item.isbn_10,
    isbn_13: item.isbn_13,
    title: item.title,
    subtitle: item.subtitle,
    authors: item.authors,
    overview: item.overview_source === 'google_books' ? null : item.overview,
    publisher: item.publisher,
    published_date: item.published_date,
    italy_release_date: item.italy_release_date,
    published_year: item.published_year,
    page_count: item.page_count,
    language: item.language,
    genres: item.genres,
    format: safeFormat,
    cover_url: item.cover_source === 'google_books' ? null : item.cover_url,
    cover_source: item.cover_source ?? undefined,
    fallback_cover_url: fb.fallback_cover_url,
    fallback_cover_source: fb.fallback_cover_source,
    fallback_overview: fb.fallback_overview,
    fallback_overview_source: fb.fallback_overview_source,
  };
  if (options?.existingWorkId) {
    return {
      existing_work_id: options.existingWorkId,
      existing_edition_id: item.existing_edition_id ?? undefined,
      status: 'to_read',
      preferred_format: safeFormat,
      external_data: item.existing_edition_id != null ? undefined : externalBase,
    };
  }

  return {
    force_new_work: Boolean(options?.forceNewWork),
    status: 'to_read',
    preferred_format: safeFormat,
    external_data: externalBase,
  };
}

export const BookAddChoiceModal: React.FC<BookAddChoiceModalProps> = ({
  isOpen,
  onClose,
  group,
  initialItem,
  isSubmitting,
  onConfirmAdd,
}) => {
  const [linkMode, setLinkMode] = useState<'existing' | 'new'>('existing');

  useEffect(() => {
    if (isOpen) setLinkMode('existing');
  }, [isOpen, group]);

  if (!group) return null;

  const selectedItem = initialItem ?? pickPreferredEdition(group.items);
  const candidateWorkId =
    selectedItem?.existing_work_id ??
    selectedItem?.candidate_existing_work_id ??
    group.existing_vita_work_id ??
    null;
  const candidateTitle =
    selectedItem?.candidate_existing_work_title || group.display_title;

  const handleConfirm = async () => {
    if (!selectedItem) return;
    const payload =
      candidateWorkId != null && linkMode === 'existing'
        ? buildAddPayloadFromSearchResult(selectedItem, { existingWorkId: candidateWorkId })
        : buildAddPayloadFromSearchResult(selectedItem, {
            forceNewWork: candidateWorkId != null && linkMode === 'new',
          });
    await onConfirmAdd(payload);
    onClose();
  };

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title="Libro già presente in Vita"
      maxWidthClass="max-w-md"
      zIndexClass="z-[10060]"
      footer={
        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100 rounded-xl cursor-pointer"
          >
            Annulla
          </button>
          <button
            type="button"
            disabled={isSubmitting}
            onClick={handleConfirm}
            className="px-4 py-2 text-sm font-bold text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded-xl cursor-pointer"
          >
            {isSubmitting ? 'Aggiunta...' : 'Aggiungi a Da leggere'}
          </button>
        </div>
      }
    >
      <div className="space-y-4">
        <p className="text-sm text-gray-700">
          In Vita esiste già un libro con titolo e autore corrispondenti a{' '}
          <strong>“{candidateTitle}”</strong>. Come vuoi aggiungerlo?
        </p>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          <button
            type="button"
            onClick={() => setLinkMode('existing')}
            className={`p-3 rounded-xl border text-left text-xs font-bold transition-all cursor-pointer ${
              linkMode === 'existing'
                ? 'border-blue-600 bg-blue-50/70 text-blue-900 shadow-xs'
                : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50'
            }`}
          >
            Usa il libro già presente in Vita
            <span className="block font-normal text-[11px] text-gray-500 mt-0.5">
              Condivide voti e recensioni degli amici
            </span>
          </button>
          <button
            type="button"
            onClick={() => setLinkMode('new')}
            className={`p-3 rounded-xl border text-left text-xs font-bold transition-all cursor-pointer ${
              linkMode === 'new'
                ? 'border-amber-600 bg-amber-50/70 text-amber-900 shadow-xs'
                : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50'
            }`}
          >
            È un libro diverso
            <span className="block font-normal text-[11px] text-gray-500 mt-0.5">
              Crea una scheda separata
            </span>
          </button>
        </div>
      </div>
    </BaseModal>
  );
};

export default BookAddChoiceModal;
