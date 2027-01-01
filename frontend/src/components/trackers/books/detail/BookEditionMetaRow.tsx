// src/components/trackers/books/detail/BookEditionMetaRow.tsx
// Riga singola dati dell'edizione in Panoramica:
// - Al massimo 3 voci: formato + lingua a 3 lettere (es. "eBook - ITA" con nome completo in tooltip),
//   editore abbreviato con tooltip completo, ISBN. Dati mancanti omessi senza trattini.
// - Piccola icona ⓘ accanto che apre il popover fonte e link (chiusa da Esc prima della modale).
import React, { useEffect, useRef, useState } from 'react';
import { ExternalLink, Info } from 'lucide-react';
import { BOOK_BINDING_LABELS, getBookFormatLabel } from '@/types/books';
import {
  getBookLanguageCode3,
  getBookLanguageLabel,
  getBookSourceAttribution,
  getBookSourceHumanName,
} from '@/utils/bookDisplayUtils';
import type { BookOverviewEditionMeta } from './BookOverviewTab';

export interface BookSourceUsedEntry {
  source: string;
  label: string;
  url: string | null;
}

export interface BookEditionMetaRowProps {
  editionMeta: BookOverviewEditionMeta;
  sourcesUsed?: ReadonlyArray<BookSourceUsedEntry>;
}

export const BookEditionMetaRow: React.FC<BookEditionMetaRowProps> = ({
  editionMeta,
  sourcesUsed,
}) => {
  const [isSourceInfoOpen, setIsSourceInfoOpen] = useState(false);
  const sourceInfoRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!isSourceInfoOpen) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (sourceInfoRef.current && !sourceInfoRef.current.contains(e.target as Node)) {
        setIsSourceInfoOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        setIsSourceInfoOpen(false);
      }
    };
    document.addEventListener('mousedown', handlePointerDown);
    window.addEventListener('keydown', handleKeyDown, true);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      window.removeEventListener('keydown', handleKeyDown, true);
    };
  }, [isSourceInfoOpen]);

  const attribution = getBookSourceAttribution(editionMeta.source, editionMeta.sourceUrl);
  const sourceHumanName = getBookSourceHumanName(editionMeta.source);
  const formatText = editionMeta.format ? getBookFormatLabel(editionMeta.format) : null;
  const bindingLabel =
    editionMeta.bindingDetail === 'hardcover' || editionMeta.bindingDetail === 'paperback'
      ? BOOK_BINDING_LABELS[editionMeta.bindingDetail]
      : null;
  const langCode3 = getBookLanguageCode3(editionMeta.language);
  const langFullName = editionMeta.language ? getBookLanguageLabel(editionMeta.language) : undefined;
  const publisherText = editionMeta.publisher?.trim() || null;
  const isbnText = editionMeta.isbn13?.trim() || null;

  const hasFormatOrLang = Boolean(formatText || langCode3);
  const visibleColumnCount =
    (hasFormatOrLang ? 1 : 0) + (publisherText ? 1 : 0) + (isbnText ? 1 : 0);
  const firstColumnLabel = visibleColumnCount === 1 ? 'Formato' : 'Edizione';

  const resolvedSources: BookSourceUsedEntry[] = React.useMemo(() => {
    const out: BookSourceUsedEntry[] = [];
    const seen = new Set<string>();
    for (const s of sourcesUsed ?? []) {
      const key = `${s.source}:${s.url ?? ''}`;
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(s);
    }
    if (attribution) {
      const fallbackSrc = editionMeta.source || 'source';
      if (!out.some((x) => x.source === fallbackSrc)) {
        out.unshift({
          source: fallbackSrc,
          label: attribution.label || sourceHumanName,
          url: attribution.url,
        });
      }
    }
    return out;
  }, [sourcesUsed, attribution, editionMeta.source, sourceHumanName]);

  if (!hasFormatOrLang && !publisherText && !isbnText && resolvedSources.length === 0) {
    return null;
  }

  return (
    <div className="mt-auto shrink-0 pt-3 border-t border-gray-200 flex items-center justify-between gap-3 min-w-0">
      <div className="flex items-center gap-5 min-w-0 flex-1 overflow-hidden">
        {hasFormatOrLang && (
          <div className="shrink-0 text-xs">
            <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400 block">
              {firstColumnLabel}
            </span>
            <span className="font-semibold text-gray-800 whitespace-nowrap">
              {formatText && (
                <span title={bindingLabel ? `${formatText} (${bindingLabel})` : formatText}>
                  {formatText}
                </span>
              )}
              {formatText && langCode3 && ' - '}
              {langCode3 && (
                <span title={langFullName} className="cursor-help">
                  {langCode3}
                </span>
              )}
            </span>
          </div>
        )}

        {publisherText && (
          <div className="min-w-0 flex-1 overflow-hidden text-xs">
            <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400 block truncate">
              Editore
            </span>
            <span className="font-semibold text-gray-800 truncate block" title={publisherText}>
              {publisherText}
            </span>
          </div>
        )}

        {isbnText && (
          <div className="shrink-0 text-xs">
            <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400 block">
              ISBN
            </span>
            <span className="font-mono font-semibold text-gray-700 whitespace-nowrap">
              {isbnText}
            </span>
          </div>
        )}
      </div>

      {resolvedSources.length > 0 && (
        <div ref={sourceInfoRef} className="relative shrink-0">
          <button
            type="button"
            onClick={() => setIsSourceInfoOpen((v) => !v)}
            aria-label="Informazioni fonte dati"
            aria-expanded={isSourceInfoOpen}
            title={
              resolvedSources.length > 1
                ? `Fonti: ${resolvedSources.map((s) => getBookSourceHumanName(s.source)).join(', ')}`
                : `Fonte: ${sourceHumanName}`
            }
            className="w-7 h-7 rounded-full flex items-center justify-center text-gray-400 hover:text-blue-600 hover:bg-blue-50 transition-colors cursor-pointer"
          >
            <Info className="w-4 h-4" />
          </button>

          {isSourceInfoOpen && (
            <div
              role="dialog"
              aria-label="Fonte dati libro"
              className="absolute bottom-9 right-0 z-50 w-64 rounded-xl bg-white border border-gray-200 shadow-lg p-3 text-xs space-y-2 animate-fadeIn"
            >
              <p className="text-[10px] font-bold uppercase tracking-wider text-gray-400">
                {resolvedSources.length > 1 ? 'Fonti dati' : 'Fonte dati'}
              </p>
              <div className="space-y-1.5">
                {resolvedSources.map((srcEntry) => (
                  <div key={`${srcEntry.source}:${srcEntry.url ?? ''}`} className="flex flex-col">
                    <span className="font-semibold text-gray-800">
                      {getBookSourceHumanName(srcEntry.source)}
                    </span>
                    {srcEntry.url && (
                      <a
                        href={srcEntry.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 font-medium text-blue-600 hover:underline"
                      >
                        <span className="truncate">{srcEntry.label}</span>
                        <ExternalLink className="w-3 h-3 shrink-0" />
                      </a>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
