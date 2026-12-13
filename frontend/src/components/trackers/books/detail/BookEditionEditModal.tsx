// src/components/trackers/books/detail/BookEditionEditModal.tsx
import React, { useEffect, useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { sanitizeDecimalString, parseDecimalValue } from '@/utils/decimalUtils';
import type { Book, BookUpdatePayload } from '@/types/books';

interface BookEditionEditModalProps {
  isOpen: boolean;
  onClose: () => void;
  book: Book;
  onSave: (payload: BookUpdatePayload) => void;
  zIndexClass?: string;
}

export const BookEditionEditModal: React.FC<BookEditionEditModalProps> = ({
  isOpen,
  onClose,
  book,
  onSave,
  zIndexClass = 'z-[10060]',
}) => {
  const [customTitle, setCustomTitle] = useState('');
  const [customAuthorsText, setCustomAuthorsText] = useState('');
  const [pagesOverride, setPagesOverride] = useState('');
  const [italyDate, setItalyDate] = useState('');
  const [seriesName, setSeriesName] = useState('');
  const [seriesPos, setSeriesPos] = useState('');

  useEffect(() => {
    if (!isOpen) return;
    setCustomTitle(book.custom_title ?? book.title ?? '');
    const authorsSource =
      book.custom_authors && book.custom_authors.length > 0 ? book.custom_authors : book.authors;
    setCustomAuthorsText((authorsSource || []).join(', '));
    setPagesOverride(String(book.total_pages_override ?? book.page_count ?? ''));
    setItalyDate(book.italy_release_date || '');
    setSeriesName(book.custom_series_name ?? book.series_name ?? '');
    const pos = book.custom_series_position ?? book.series_position;
    setSeriesPos(pos !== null && pos !== undefined ? String(pos) : '');
  }, [isOpen, book]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const parsedPages = pagesOverride.trim() ? parseInt(pagesOverride, 10) || 0 : 0;
    const parsedPos = seriesPos.trim() ? parseDecimalValue(seriesPos, 0) || null : null;
    const parsedAuthors = customAuthorsText
      .split(',')
      .map((a) => a.trim())
      .filter(Boolean);

    onSave({
      custom_title: customTitle.trim() || null,
      custom_authors: parsedAuthors.length > 0 ? parsedAuthors : null,
      total_pages_override: parsedPages,
      italy_release_date: italyDate || null,
      custom_series_name: seriesName.trim() || null,
      custom_series_position: parsedPos,
    });
    onClose();
  };

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title="Personalizza Edizione"
      maxWidthClass="max-w-md"
      zIndexClass={zIndexClass}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-xs font-bold text-gray-600 mb-1">Titolo libro</label>
          <input
            type="text"
            value={customTitle}
            onChange={(e) => setCustomTitle(e.target.value)}
            placeholder="Lascia vuoto per ripristinare il titolo originale"
            className="w-full px-3 py-2 rounded-xl border border-gray-200 bg-gray-50 focus:bg-white text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
          />
        </div>

        <div>
          <label className="block text-xs font-bold text-gray-600 mb-1">Autore / Autori</label>
          <input
            type="text"
            value={customAuthorsText}
            onChange={(e) => setCustomAuthorsText(e.target.value)}
            placeholder="Es. Oscar Wilde (separa più autori con una virgola)"
            className="w-full px-3 py-2 rounded-xl border border-gray-200 bg-gray-50 focus:bg-white text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
          />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-bold text-gray-600 mb-1">
              Pagine mia edizione
            </label>
            <input
              type="text"
              inputMode="numeric"
              value={pagesOverride}
              onChange={(e) => setPagesOverride(e.target.value.replace(/[^0-9]/g, ''))}
              placeholder="Es. 380"
              className="w-full px-3 py-2 rounded-xl border border-gray-200 bg-gray-50 focus:bg-white text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
            />
          </div>
          <div>
            <label className="block text-xs font-bold text-gray-600 mb-1">
              Data uscita Italia
            </label>
            <input
              type="date"
              value={italyDate}
              onChange={(e) => setItalyDate(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-gray-200 bg-gray-50 focus:bg-white text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
            />
          </div>
        </div>

        <div className="grid grid-cols-3 gap-3">
          <div className="col-span-2">
            <label className="block text-xs font-bold text-gray-600 mb-1">Saga / Serie</label>
            <input
              type="text"
              value={seriesName}
              onChange={(e) => setSeriesName(e.target.value)}
              placeholder="Es. Dune"
              className="w-full px-3 py-2 rounded-xl border border-gray-200 bg-gray-50 focus:bg-white text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
            />
          </div>
          <div>
            <label className="block text-xs font-bold text-gray-600 mb-1">Volume #</label>
            <input
              type="text"
              inputMode="decimal"
              value={seriesPos}
              onChange={(e) => setSeriesPos(sanitizeDecimalString(e.target.value))}
              placeholder="Es. 1"
              className="w-full px-3 py-2 rounded-xl border border-gray-200 bg-gray-50 focus:bg-white text-sm font-semibold focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
            />
          </div>
        </div>

        <div className="flex justify-end gap-2 pt-2 border-t border-gray-100">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-xl text-xs font-bold text-gray-600 hover:bg-gray-100 cursor-pointer"
          >
            Annulla
          </button>
          <button
            type="submit"
            className="px-5 py-2 rounded-xl text-xs font-bold bg-blue-600 hover:bg-blue-700 text-white shadow-xs cursor-pointer"
          >
            Salva
          </button>
        </div>
      </form>
    </BaseModal>
  );
};
