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

export interface BookEditionMetaRowProps {
  editionMeta: BookOverviewEditionMeta;
}

export const BookEditionMetaRow: React.FC<BookEditionMetaRowProps> = ({ editionMeta }) => {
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
  if (!hasFormatOrLang && !publisherText && !isbnText && !attribution) {
    return null;
  }

  return (
    <div className="mt-auto shrink-0 pt-3 border-t border-gray-200 flex items-center justify-between gap-3 min-w-0">
      <div className="flex items-center gap-5 min-w-0 flex-1 overflow-hidden">
        {hasFormatOrLang && (
          <div className="shrink-0 text-xs">
            <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400 block">
              Edizione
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
          <div className="min-w-0 flex-1 text-xs">
            <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400 block">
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

      {attribution && (
        <div ref={sourceInfoRef} className="relative shrink-0">
          <button
            type="button"
            onClick={() => setIsSourceInfoOpen((v) => !v)}
            aria-label="Informazioni fonte dati"
            aria-expanded={isSourceInfoOpen}
            title={`Fonte: ${sourceHumanName}`}
            className="w-7 h-7 rounded-full flex items-center justify-center text-gray-400 hover:text-blue-600 hover:bg-blue-50 transition-colors cursor-pointer"
          >
            <Info className="w-4 h-4" />
          </button>

          {isSourceInfoOpen && (
            <div
              role="dialog"
              aria-label="Fonte dati libro"
              className="absolute bottom-9 right-0 z-50 w-56 rounded-xl bg-white border border-gray-200 shadow-lg p-3 text-xs space-y-1.5 animate-fadeIn"
            >
              <p className="text-[10px] font-bold uppercase tracking-wider text-gray-400">
                Fonte dati
              </p>
              <p className="font-semibold text-gray-800">{sourceHumanName}</p>
              {attribution.url && (
                <a
                  href={attribution.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 font-semibold text-blue-600 hover:underline pt-0.5"
                >
                  <span>{attribution.label}</span>
                  <ExternalLink className="w-3 h-3" />
                </a>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
