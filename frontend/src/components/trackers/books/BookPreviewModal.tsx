// src/components/trackers/books/BookPreviewModal.tsx
// Anteprima in sola lettura di un gruppo/libro dai risultati di ricerca (NON salva mai nel DB):
// include la scelta compatta dell'edizione e l'attribuzione precisa della fonte.
import React, { useEffect, useMemo, useState } from 'react';
import { ExternalLink, Loader2, Plus, RefreshCw } from 'lucide-react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { useBookPreview } from '@/hooks/queries/useBookQueries';
import {
  getBookFormatLabel,
  type BookFormat,
  type BookSearchResult,
  type BookSearchVisualGroup,
} from '@/types/books';
import {
  getBookLanguageLabel,
  getBookSourceAttribution,
  getBookSourceHumanName,
  pickPreferredEdition,
} from '@/utils/bookDisplayUtils';

export interface BookPreviewModalProps {
  isOpen: boolean;
  onClose: () => void;
  group: BookSearchVisualGroup | null;
  preferredFormats?: ReadonlyArray<BookFormat>;
  isAdding?: boolean;
  onAdd: (group: BookSearchVisualGroup, selectedItem: BookSearchResult) => void;
}

function formatEditionOptionLabel(ed: BookSearchResult): string {
  const parts = [
    getBookFormatLabel(ed.format) || 'Carta',
    getBookLanguageLabel(ed.language),
    ed.publisher || null,
    ed.published_year ? String(ed.published_year) : null,
    ed.page_count ? `${ed.page_count} pag.` : null,
    getBookSourceHumanName(ed.source),
  ].filter(Boolean);
  return parts.join(' · ');
}

export const BookPreviewModal: React.FC<BookPreviewModalProps> = ({
  isOpen,
  onClose,
  group,
  preferredFormats = [],
  isAdding = false,
  onAdd,
}) => {
  const [selectedIndex, setSelectedIndex] = useState(0);

  useEffect(() => {
    if (!isOpen || !group || group.items.length === 0) return;
    const formatMatched =
      preferredFormats.length > 0
        ? group.items.filter((it) => {
            const f = it.format === 'ebook' || it.format === 'audiobook' ? it.format : 'paper';
            return preferredFormats.includes(f);
          })
        : group.items;
    const pool = formatMatched.length > 0 ? formatMatched : group.items;
    const preferred = pickPreferredEdition(pool);
    const idx = group.items.indexOf(preferred);
    setSelectedIndex(idx >= 0 ? idx : 0);
  }, [isOpen, group, preferredFormats]);

  const item = group?.items[selectedIndex] ?? group?.items[0] ?? null;

  const previewParams = useMemo(() => {
    if (!item) return null;
    return {
      source: item.source,
      title: item.title,
      authors: item.authors.join(', ') || undefined,
      isbn_13: item.isbn_13 ?? undefined,
      isbn_10: item.isbn_10 ?? undefined,
      apple_track_id: item.apple_track_id ?? undefined,
      google_books_id: item.google_books_id ?? undefined,
      openlibrary_edition_key: item.openlibrary_edition_key ?? undefined,
      openlibrary_work_id: item.openlibrary_work_id ?? undefined,
      openlibrary_cover_id: item.openlibrary_cover_id ?? undefined,
    };
  }, [item]);

  const previewQuery = useBookPreview(previewParams, {
    enabled: isOpen && Boolean(previewParams),
  });

  const data = previewQuery.data;
  const coverUrl =
    data?.resolved_cover_url ?? item?.cover_url ?? item?.runtime_cover_url ?? null;
  const [coverFailed, setCoverFailed] = useState(false);

  useEffect(() => {
    setCoverFailed(false);
  }, [coverUrl]);

  if (!group || !item) return null;

  const title = data?.title || item.title;
  const authors = data?.authors?.length ? data.authors : item.authors;
  const overview = data?.overview ?? item.overview;
  const source = data?.source || item.source;
  const sourceUrl = data?.source_url || item.source_url;
  const attribution = getBookSourceAttribution(source, sourceUrl);

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title="Anteprima libro"
      maxWidthClass="max-w-xl"
      footer={
        <div className="flex items-center justify-between gap-3">
          {attribution?.url ? (
            <a
              href={attribution.url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline"
            >
              {attribution.label}
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          ) : (
            <span className="text-xs text-gray-400">{getBookSourceHumanName(source)}</span>
          )}

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-sm font-medium text-gray-600 hover:bg-gray-100 rounded-xl cursor-pointer"
            >
              Chiudi
            </button>
            <button
              type="button"
              disabled={isAdding}
              onClick={() => onAdd(group, item)}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-sm font-bold text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded-xl cursor-pointer"
            >
              <Plus className="w-4 h-4" />
              Aggiungi a Da leggere
            </button>
          </div>
        </div>
      }
    >
      <div className="space-y-4">
        <div className="flex gap-4">
          <div className="w-24 h-36 shrink-0 rounded-xl overflow-hidden bg-gray-100 border border-gray-200 shadow-sm">
            {coverUrl && !coverFailed ? (
              <img
                src={coverUrl}
                alt={title}
                onError={() => setCoverFailed(true)}
                className="w-full h-full object-cover"
              />
            ) : (
              <img src="/no-poster.png" alt="No cover" className="w-full h-full object-cover opacity-50" />
            )}
          </div>

          <div className="flex-1 min-w-0 space-y-1.5">
            <h3 className="text-lg font-extrabold text-gray-900 leading-tight">{title}</h3>
            {(data?.subtitle || item.subtitle) && (
              <p className="text-xs text-gray-500">{data?.subtitle || item.subtitle}</p>
            )}
            {authors.length > 0 && (
              <p className="text-sm font-semibold text-gray-700">{authors.join(', ')}</p>
            )}

            <div className="pt-1 flex flex-wrap gap-1.5 text-xs">
              <span className="px-2 py-0.5 rounded-full bg-gray-100 text-gray-700 font-semibold">
                {getBookFormatLabel(data?.format || item.format) || 'Carta'}
              </span>
              {(data?.language || item.language) && (
                <span className="px-2 py-0.5 rounded-full bg-gray-100 text-gray-700">
                  {getBookLanguageLabel(data?.language || item.language)}
                </span>
              )}
              {(data?.published_year || item.published_year) && (
                <span className="px-2 py-0.5 rounded-full bg-gray-100 text-gray-700">
                  {data?.published_year || item.published_year}
                </span>
              )}
              {(data?.page_count || item.page_count) && (
                <span className="px-2 py-0.5 rounded-full bg-gray-100 text-gray-700">
                  {data?.page_count || item.page_count} pag.
                </span>
              )}
            </div>

            <div className="text-xs text-gray-500 space-y-0.5 pt-1">
              {(data?.publisher || item.publisher) && (
                <div>
                  <span className="font-semibold text-gray-600">Editore:</span>{' '}
                  {data?.publisher || item.publisher}
                </div>
              )}
              {(data?.isbn_13 || item.isbn_13) && (
                <div>
                  <span className="font-semibold text-gray-600">ISBN-13:</span>{' '}
                  <span className="font-mono">{data?.isbn_13 || item.isbn_13}</span>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Scelta compatta dell'edizione (solo se il gruppo ha più edizioni) */}
        {group.items.length > 1 && (
          <div className="flex items-center gap-2.5 bg-gray-50 border border-gray-200 rounded-xl px-3 py-2">
            <label
              htmlFor="preview-edition-select"
              className="text-xs font-bold text-gray-600 shrink-0"
            >
              Edizione ({group.items.length})
            </label>
            <select
              id="preview-edition-select"
              value={selectedIndex}
              onChange={(e) => setSelectedIndex(Number(e.target.value))}
              className="flex-1 min-w-0 bg-white border border-gray-200 rounded-lg px-2.5 py-1.5 text-xs font-medium text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500 cursor-pointer"
            >
              {group.items.map((ed, idx) => (
                <option key={`${ed.source}-${ed.external_id}-${idx}`} value={idx}>
                  {formatEditionOptionLabel(ed)}
                </option>
              ))}
            </select>
          </div>
        )}

        {/* Trama */}
        <div className="rounded-xl bg-gray-50 border border-gray-200 p-3.5 text-sm text-gray-700 leading-relaxed max-h-52 overflow-y-auto modal-scrollbar">
          {previewQuery.isError && !overview ? (
            <div className="flex items-center justify-between gap-2 text-xs text-red-700">
              <span>Impossibile completare l’anteprima in questo momento.</span>
              <button
                type="button"
                onClick={() => void previewQuery.refetch()}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-red-200 font-bold text-red-700 hover:bg-red-50 cursor-pointer shrink-0"
              >
                <RefreshCw className="w-3 h-3" />
                Riprova
              </button>
            </div>
          ) : previewQuery.isFetching && !overview ? (
            <div className="flex items-center gap-2 text-xs text-blue-600">
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>Caricamento anteprima...</span>
            </div>
          ) : overview ? (
            <p className="whitespace-pre-line">{overview}</p>
          ) : data?.google_overview_deferred ? (
            <p className="text-xs text-gray-500 italic">
              La trama di Google Books verrà caricata all’apertura della scheda del libro.
            </p>
          ) : (
            <p className="text-xs text-gray-500 italic">Nessuna trama disponibile per questa edizione.</p>
          )}
        </div>
      </div>
    </BaseModal>
  );
};

export default BookPreviewModal;
