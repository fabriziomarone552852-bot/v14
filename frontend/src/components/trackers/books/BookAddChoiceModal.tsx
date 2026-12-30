// src/components/trackers/books/BookAddChoiceModal.tsx
// Modale scelta edizione / scelta libro già presente in Vita ("È un libro diverso") prima dell'aggiunta.
import React, { useEffect, useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import {
  getBookFormatLabel,
  type BookFormat,
  type BookSearchResult,
  type BookSearchVisualGroup,
  type BookWorkAddRequest,
} from '@/types/books';
import { getBookLanguageLabel, getBookSourceHumanName } from '@/utils/bookDisplayUtils';
import { pickPreferredEdition } from './BookSearchGroupCard';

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

export function buildAddPayloadFromSearchResult(
  item: BookSearchResult,
  options?: { existingWorkId?: number | null; forceNewWork?: boolean }
): BookWorkAddRequest {
  const safeFormat = toSafeBookFormat(item.format);
  if (options?.existingWorkId) {
    return {
      existing_work_id: options.existingWorkId,
      existing_edition_id: item.existing_edition_id ?? undefined,
      status: 'to_read',
      preferred_format: safeFormat,
      external_data:
        item.existing_edition_id != null
          ? undefined
          : {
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
            },
    };
  }

  return {
    force_new_work: Boolean(options?.forceNewWork),
    status: 'to_read',
    preferred_format: safeFormat,
    external_data: {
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
    },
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
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [linkMode, setLinkMode] = useState<'existing' | 'new'>('existing');

  useEffect(() => {
    if (!isOpen || !group) return;
    const preferred = initialItem ?? pickPreferredEdition(group.items);
    const idx = group.items.findIndex((it) => it === preferred);
    setSelectedIndex(idx >= 0 ? idx : 0);
    setLinkMode('existing');
  }, [isOpen, group, initialItem]);

  if (!group) return null;

  const selectedItem = group.items[selectedIndex] ?? group.items[0];
  const candidateWorkId =
    selectedItem?.existing_work_id ??
    selectedItem?.candidate_existing_work_id ??
    group.existing_vita_work_id ??
    null;
  const candidateTitle =
    selectedItem?.candidate_existing_work_title || group.display_title;
  const hasCandidateConflict = candidateWorkId != null;

  const handleConfirm = async () => {
    if (!selectedItem) return;
    const payload =
      hasCandidateConflict && linkMode === 'existing'
        ? buildAddPayloadFromSearchResult(selectedItem, { existingWorkId: candidateWorkId })
        : buildAddPayloadFromSearchResult(selectedItem, {
            forceNewWork: hasCandidateConflict && linkMode === 'new',
          });
    await onConfirmAdd(payload);
    onClose();
  };

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title="Aggiungi alla tua libreria"
      maxWidthClass="max-w-lg"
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
        <div>
          <h4 className="text-base font-bold text-gray-900">{group.display_title}</h4>
          {group.display_authors.length > 0 && (
            <p className="text-xs text-gray-500">{group.display_authors.join(', ')}</p>
          )}
        </div>

        {/* Scelta tra libro già presente in Vita o "È un libro diverso" */}
        {hasCandidateConflict && (
          <div className="p-3 rounded-xl border border-indigo-200 bg-indigo-50/70 space-y-2">
            <p className="text-xs font-bold text-indigo-900">
              Esiste già in Vita un libro con questo titolo e autore (“{candidateTitle}”).
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setLinkMode('existing')}
                className={`p-2.5 rounded-xl border text-left text-xs font-bold transition-all cursor-pointer ${
                  linkMode === 'existing'
                    ? 'border-indigo-600 bg-white text-indigo-800 shadow-xs'
                    : 'border-indigo-200 bg-indigo-50/40 text-gray-700 hover:bg-white'
                }`}
              >
                Usa il libro già presente in Vita
                <span className="block font-normal text-[11px] text-gray-500 mt-0.5">
                  Condivide recensioni e voti degli amici
                </span>
              </button>
              <button
                type="button"
                onClick={() => setLinkMode('new')}
                className={`p-2.5 rounded-xl border text-left text-xs font-bold transition-all cursor-pointer ${
                  linkMode === 'new'
                    ? 'border-amber-600 bg-white text-amber-900 shadow-xs'
                    : 'border-indigo-200 bg-indigo-50/40 text-gray-700 hover:bg-white'
                }`}
              >
                È un libro diverso
                <span className="block font-normal text-[11px] text-gray-500 mt-0.5">
                  Crea una scheda separata
                </span>
              </button>
            </div>
          </div>
        )}

        {/* Scelta edizione (proposta italiana di default) */}
        {group.items.length > 1 && (
          <div className="space-y-2">
            <label className="block text-xs font-bold text-gray-500 uppercase">
              Scegli l’edizione (proposta italiana predefinita)
            </label>
            <div className="max-h-60 overflow-y-auto modal-scrollbar space-y-1.5 pr-1">
              {group.items.map((ed, idx) => {
                const active = idx === selectedIndex;
                return (
                  <button
                    key={`${ed.source}-${ed.external_id}-${idx}`}
                    type="button"
                    onClick={() => setSelectedIndex(idx)}
                    className={`w-full p-2.5 rounded-xl border text-left transition-all cursor-pointer ${
                      active
                        ? 'border-blue-500 bg-blue-50/70 shadow-xs'
                        : 'border-gray-200 bg-white hover:bg-gray-50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 text-xs font-bold text-gray-900">
                      <span className="truncate">{ed.title}</span>
                      <span className="shrink-0 px-1.5 py-0.5 rounded bg-gray-100 text-gray-700 text-[10px]">
                        {getBookFormatLabel(ed.format) || 'Carta'}
                      </span>
                    </div>
                    <div className="mt-0.5 flex flex-wrap gap-x-2 text-[11px] text-gray-500">
                      <span>{getBookLanguageLabel(ed.language)}</span>
                      {ed.publisher && <span>· {ed.publisher}</span>}
                      {ed.published_year && <span>· {ed.published_year}</span>}
                      {ed.page_count && <span>· {ed.page_count} pag.</span>}
                      {ed.isbn_13 && <span className="font-mono">· {ed.isbn_13}</span>}
                      <span>· {getBookSourceHumanName(ed.source)}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </BaseModal>
  );
};

export default BookAddChoiceModal;
