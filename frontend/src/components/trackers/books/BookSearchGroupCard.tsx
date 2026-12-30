// src/components/trackers/books/BookSearchGroupCard.tsx
// Singolo gruppo di ricerca Libri con edizioni apribili, anteprima (senza aggiunta) e pulsante "+".
import React, { useEffect, useState } from 'react';
import { ChevronDown, ChevronUp, Plus, Check, ExternalLink } from 'lucide-react';
import {
  getBookFormatLabel,
  type BookSearchResult,
  type BookSearchVisualGroup,
} from '@/types/books';
import {
  getBookLanguageLabel,
  getBookSourceAttribution,
  getBookSourceHumanName,
} from '@/utils/bookDisplayUtils';

export interface BookSearchGroupCardProps {
  group: BookSearchVisualGroup;
  ownedWorkId?: number | null;
  isAdding?: boolean;
  onPreview: (item: BookSearchResult) => void;
  onAdd: (group: BookSearchVisualGroup, selectedItem: BookSearchResult) => void;
  onOpenOwned?: (workId: number) => void;
}

export function pickPreferredEdition(items: ReadonlyArray<BookSearchResult>): BookSearchResult {
  const italian = items.find((it) => (it.language || '').toLowerCase().startsWith('it'));
  if (italian) return italian;
  return items[0];
}

export const BookSearchGroupCard: React.FC<BookSearchGroupCardProps> = ({
  group,
  ownedWorkId,
  isAdding = false,
  onPreview,
  onAdd,
  onOpenOwned,
}) => {
  const [expanded, setExpanded] = useState(false);
  const primary = pickPreferredEdition(group.items);
  const coverUrl = primary.cover_url || primary.runtime_cover_url || null;
  const [coverFailed, setCoverFailed] = useState(false);

  useEffect(() => {
    setCoverFailed(false);
  }, [coverUrl]);

  const authorsText =
    group.display_authors.length > 0
      ? group.display_authors.join(', ')
      : primary.authors.join(', ');
  const isOwned = typeof ownedWorkId === 'number' && ownedWorkId > 0;
  const isInVita = !isOwned && group.existing_vita_work_id != null;
  const primaryAttribution = getBookSourceAttribution(primary.source, primary.source_url);

  return (
    <div className="rounded-xl border border-gray-200 bg-white shadow-xs hover:shadow-sm transition-shadow overflow-hidden">
      <div className="p-3 flex items-start gap-3">
        {/* Copertina cliccabile -> solo anteprima (o scheda se già in libreria) */}
        <button
          type="button"
          onClick={() => (isOwned && onOpenOwned ? onOpenOwned(ownedWorkId) : onPreview(primary))}
          className="w-14 h-20 shrink-0 rounded-lg overflow-hidden bg-slate-800 border border-gray-200 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
          aria-label={`Apri anteprima di ${group.display_title}`}
        >
          {coverUrl && !coverFailed ? (
            <img
              src={coverUrl}
              alt={group.display_title}
              loading="lazy"
              onError={() => setCoverFailed(true)}
              className="w-full h-full object-cover"
            />
          ) : (
            <div className="w-full h-full p-1.5 flex flex-col justify-center bg-gradient-to-br from-slate-700 to-slate-900 text-white text-left">
              <span className="text-[9px] font-bold leading-tight line-clamp-3">
                {group.display_title}
              </span>
              {authorsText && (
                <span className="text-[8px] text-slate-300 truncate mt-0.5">{authorsText}</span>
              )}
            </div>
          )}
        </button>

        {/* Contenuto principale */}
        <div className="flex-1 min-w-0">
          <div className="flex items-start justify-between gap-2">
            <button
              type="button"
              onClick={() => (isOwned && onOpenOwned ? onOpenOwned(ownedWorkId) : onPreview(primary))}
              className="text-left min-w-0 cursor-pointer group focus:outline-none"
            >
              <h4 className="text-sm font-bold text-gray-900 group-hover:text-blue-600 transition-colors line-clamp-2 leading-snug">
                {group.display_title}
              </h4>
              {authorsText && (
                <p className="text-xs text-gray-600 truncate mt-0.5">{authorsText}</p>
              )}
            </button>

            {/* Pulsante azione principale: Apri se in libreria, altrimenti "+" */}
            {isOwned ? (
              <button
                type="button"
                onClick={() => onOpenOwned?.(ownedWorkId)}
                className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-50 text-emerald-700 border border-emerald-200 text-xs font-bold hover:bg-emerald-100 transition-colors cursor-pointer"
              >
                <Check className="w-3.5 h-3.5" />
                Nella tua libreria
              </button>
            ) : (
              <button
                type="button"
                disabled={isAdding}
                onClick={() => onAdd(group, primary)}
                title="Aggiungi a Da leggere"
                aria-label={`Aggiungi ${group.display_title} a Da leggere`}
                className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-bold shadow-xs transition-colors cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" />
                Aggiungi
              </button>
            )}
          </div>

          {/* Metadati rapidi + Badge Vita + Attribuzione */}
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px] text-gray-500">
            {isInVita && (
              <span className="px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200 font-bold">
                {group.in_vita_badge || 'Già presente in Vita'}
              </span>
            )}
            <span className="px-1.5 py-0.5 rounded bg-gray-100 text-gray-700 font-medium">
              {getBookFormatLabel(primary.format) || 'Carta'}
            </span>
            {primary.language && (
              <span>{getBookLanguageLabel(primary.language)}</span>
            )}
            {primary.published_year && <span>· {primary.published_year}</span>}
            {primary.page_count && <span>· {primary.page_count} pag.</span>}
            {primary.publisher && <span className="truncate max-w-[180px]">· {primary.publisher}</span>}
          </div>

          <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setExpanded((v) => !v)}
                className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 hover:text-blue-800 cursor-pointer"
              >
                {expanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                {group.items.length === 1
                  ? 'Dettagli edizione'
                  : `Mostra ${group.items.length} edizioni`}
              </button>
              <button
                type="button"
                onClick={() => onPreview(primary)}
                className="text-xs font-medium text-gray-500 hover:text-gray-800 cursor-pointer"
              >
                Anteprima
              </button>
            </div>

            {primaryAttribution && primaryAttribution.url && (
              <a
                href={primaryAttribution.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-[11px] text-gray-400 hover:text-blue-600 transition-colors"
              >
                {primaryAttribution.label}
                <ExternalLink className="w-3 h-3" />
              </a>
            )}
          </div>
        </div>
      </div>

      {/* Elenco edizioni espandibile */}
      {expanded && (
        <div className="border-t border-gray-100 bg-gray-50/70 divide-y divide-gray-100">
          {group.items.map((ed, idx) => {
            const edAttr = getBookSourceAttribution(ed.source, ed.source_url);
            return (
              <div
                key={`${ed.source}-${ed.external_id}-${idx}`}
                className="px-3 py-2 flex items-center justify-between gap-3 text-xs"
              >
                <div className="min-w-0 flex-1">
                  <div className="font-semibold text-gray-800 truncate">
                    {ed.title}
                    {ed.subtitle ? ` — ${ed.subtitle}` : ''}
                  </div>
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-gray-500 mt-0.5">
                    <span className="font-medium text-gray-700">
                      {getBookFormatLabel(ed.format) || 'Carta'}
                    </span>
                    <span>{getBookLanguageLabel(ed.language)}</span>
                    {ed.publisher && <span>{ed.publisher}</span>}
                    {ed.published_year && <span>{ed.published_year}</span>}
                    {ed.page_count && <span>{ed.page_count} pag.</span>}
                    {ed.isbn_13 && <span className="font-mono text-[10px]">ISBN {ed.isbn_13}</span>}
                    <span className="text-gray-400">({getBookSourceHumanName(ed.source)})</span>
                    {edAttr?.url && (
                      <a
                        href={edAttr.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-blue-600 hover:underline inline-flex items-center gap-0.5"
                      >
                        {edAttr.label}
                      </a>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => onPreview(ed)}
                    className="px-2 py-1 rounded-lg border border-gray-200 bg-white text-gray-700 hover:bg-gray-100 font-medium cursor-pointer"
                  >
                    Anteprima
                  </button>
                  {!isOwned && (
                    <button
                      type="button"
                      disabled={isAdding}
                      onClick={() => onAdd(group, ed)}
                      className="px-2 py-1 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-bold cursor-pointer"
                      aria-label={`Aggiungi edizione ${getBookFormatLabel(ed.format) || 'Carta'}`}
                    >
                      +
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};

export default BookSearchGroupCard;
