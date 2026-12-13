// src/components/trackers/books/BookManualCreateModal.tsx
import React, { useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { sanitizeDecimalString, parseDecimalValue } from '@/utils/decimalUtils';
import {
  BOOK_FORMAT_OPTIONS,
  type Book,
  type BookManualCreatePayload,
  type BookReadingFormat,
  type BookStatus,
} from '@/types/books';

interface BookManualCreateModalProps {
  isOpen: boolean;
  onClose: () => void;
  onCreate: (payload: BookManualCreatePayload) => Promise<Book | null | undefined>;
  isSubmitting?: boolean;
  onCreated?: (book: Book) => void;
}

const STATUS_CHOICES: { value: BookStatus; label: string }[] = [
  { value: 'to_read', label: 'Da leggere' },
  { value: 'reading', label: 'In lettura' },
  { value: 'read', label: 'Letto' },
  { value: 'on_hold', label: 'In pausa' },
];

export const BookManualCreateModal: React.FC<BookManualCreateModalProps> = ({
  isOpen,
  onClose,
  onCreate,
  isSubmitting = false,
  onCreated,
}) => {
  const [title, setTitle] = useState('');
  const [authorsText, setAuthorsText] = useState('');
  const [pageCount, setPageCount] = useState('');
  const [publisher, setPublisher] = useState('');
  const [italyReleaseDate, setItalyReleaseDate] = useState('');
  const [isbn13, setIsbn13] = useState('');
  const [genres, setGenres] = useState('');
  const [seriesName, setSeriesName] = useState('');
  const [seriesPosition, setSeriesPosition] = useState('');
  const [coverUrl, setCoverUrl] = useState('');
  const [overview, setOverview] = useState('');
  const [status, setStatus] = useState<BookStatus>('to_read');
  const [preferredFormat, setPreferredFormat] = useState<BookReadingFormat | ''>('');

  const resetForm = () => {
    setTitle('');
    setAuthorsText('');
    setPageCount('');
    setPublisher('');
    setItalyReleaseDate('');
    setIsbn13('');
    setGenres('');
    setSeriesName('');
    setSeriesPosition('');
    setCoverUrl('');
    setOverview('');
    setStatus('to_read');
    setPreferredFormat('');
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) {
      showTrackerToast('Inserisci almeno il titolo del libro.', 'warning');
      return;
    }

    const parsedPages = pageCount.trim() ? Math.max(1, Math.round(parseDecimalValue(pageCount, 0))) : null;
    const parsedSeriesPos = seriesPosition.trim() ? parseDecimalValue(seriesPosition, 0) || null : null;
    const authors = authorsText
      .split(',')
      .map((a) => a.trim())
      .filter(Boolean);

    const payload: BookManualCreatePayload = {
      title: title.trim(),
      authors,
      page_count: parsedPages,
      publisher: publisher.trim() || null,
      published_date: italyReleaseDate || null,
      italy_release_date: italyReleaseDate || null,
      isbn_13: isbn13.trim() || null,
      genres: genres.trim() || null,
      series_name: seriesName.trim() || null,
      series_position: parsedSeriesPos,
      cover_url: coverUrl.trim() || null,
      overview: overview.trim() || null,
      status,
      preferred_format: preferredFormat || null,
    };

    const created = await onCreate(payload);
    if (created) {
      resetForm();
      onClose();
      onCreated?.(created);
    }
  };

  return (
    <BaseModal isOpen={isOpen} onClose={onClose} title="Aggiungi Libro Manualmente" maxWidthClass="max-w-xl">
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-xs font-bold uppercase tracking-wider text-gray-500 mb-1">
            Titolo *
          </label>
          <input
            type="text"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Es. Il nome della rosa"
            className="w-full px-3.5 py-2.5 rounded-xl border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-bold uppercase tracking-wider text-gray-500 mb-1">
              Autore/i (separati da virgola)
            </label>
            <input
              type="text"
              value={authorsText}
              onChange={(e) => setAuthorsText(e.target.value)}
              placeholder="Es. Umberto Eco"
              className="w-full px-3.5 py-2 rounded-xl border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <div>
            <label className="block text-xs font-bold uppercase tracking-wider text-gray-500 mb-1">
              Pagine (opzionale per Audiolibri)
            </label>
            <input
              type="text"
              inputMode="numeric"
              value={pageCount}
              onChange={(e) => setPageCount(e.target.value.replace(/[^0-9]/g, ''))}
              placeholder="Es. 512"
              className="w-full px-3.5 py-2 rounded-xl border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
        </div>

        {/* Stato e Formato */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-bold uppercase tracking-wider text-gray-500 mb-1">
              Stato
            </label>
            <div className="grid grid-cols-2 gap-1.5">
              {STATUS_CHOICES.map((st) => (
                <button
                  key={st.value}
                  type="button"
                  onClick={() => setStatus(st.value)}
                  className={`py-2 px-2.5 rounded-xl text-xs font-bold border transition-all cursor-pointer ${
                    status === st.value
                      ? 'bg-blue-600 text-white border-blue-600'
                      : 'bg-gray-50 text-gray-700 border-gray-200 hover:border-blue-300'
                  }`}
                >
                  {st.label}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-bold uppercase tracking-wider text-gray-500 mb-1">
              Formato lettura
            </label>
            <div className="grid grid-cols-2 gap-1.5">
              {BOOK_FORMAT_OPTIONS.map((fmt) => (
                <button
                  key={fmt.value}
                  type="button"
                  onClick={() =>
                    setPreferredFormat((prev) => (prev === fmt.value ? '' : fmt.value))
                  }
                  className={`py-2 px-2 rounded-xl text-xs font-bold border transition-all cursor-pointer ${
                    preferredFormat === fmt.value
                      ? 'bg-indigo-600 text-white border-indigo-600'
                      : 'bg-gray-50 text-gray-700 border-gray-200 hover:border-indigo-300'
                  }`}
                >
                  {fmt.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div>
            <label className="block text-xs font-bold uppercase tracking-wider text-gray-500 mb-1">
              Editore
            </label>
            <input
              type="text"
              value={publisher}
              onChange={(e) => setPublisher(e.target.value)}
              placeholder="Es. Bompiani"
              className="w-full px-3 py-2 rounded-xl border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <div>
            <label className="block text-xs font-bold uppercase tracking-wider text-gray-500 mb-1">
              Data uscita IT
            </label>
            <input
              type="date"
              value={italyReleaseDate}
              onChange={(e) => setItalyReleaseDate(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <div>
            <label className="block text-xs font-bold uppercase tracking-wider text-gray-500 mb-1">
              ISBN-13
            </label>
            <input
              type="text"
              value={isbn13}
              onChange={(e) => setIsbn13(e.target.value)}
              placeholder="978..."
              className="w-full px-3 py-2 rounded-xl border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="sm:col-span-2">
            <label className="block text-xs font-bold uppercase tracking-wider text-gray-500 mb-1">
              Saga / Serie (opzionale)
            </label>
            <input
              type="text"
              value={seriesName}
              onChange={(e) => setSeriesName(e.target.value)}
              placeholder="Es. Il Signore degli Anelli"
              className="w-full px-3 py-2 rounded-xl border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <div>
            <label className="block text-xs font-bold uppercase tracking-wider text-gray-500 mb-1">
              Volume #
            </label>
            <input
              type="text"
              inputMode="decimal"
              value={seriesPosition}
              onChange={(e) => setSeriesPosition(sanitizeDecimalString(e.target.value))}
              placeholder="Es. 1"
              className="w-full px-3 py-2 rounded-xl border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-bold uppercase tracking-wider text-gray-500 mb-1">
              Generi (separati da virgola)
            </label>
            <input
              type="text"
              value={genres}
              onChange={(e) => setGenres(e.target.value)}
              placeholder="Es. Giallo, Storico"
              className="w-full px-3 py-2 rounded-xl border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <div>
            <label className="block text-xs font-bold uppercase tracking-wider text-gray-500 mb-1">
              URL Copertina (solo link)
            </label>
            <input
              type="url"
              value={coverUrl}
              onChange={(e) => setCoverUrl(e.target.value)}
              placeholder="https://..."
              className="w-full px-3 py-2 rounded-xl border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-bold uppercase tracking-wider text-gray-500 mb-1">
            Trama / Note
          </label>
          <textarea
            rows={3}
            value={overview}
            onChange={(e) => setOverview(e.target.value)}
            placeholder="Breve descrizione del libro..."
            className="w-full px-3.5 py-2 rounded-xl border border-gray-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none"
          />
        </div>

        <div className="flex justify-end gap-2 pt-3 border-t border-gray-100">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-xl text-xs font-bold text-gray-600 hover:bg-gray-100 cursor-pointer"
          >
            Annulla
          </button>
          <button
            type="submit"
            disabled={isSubmitting}
            className="px-5 py-2 rounded-xl text-xs font-bold bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 cursor-pointer"
          >
            {isSubmitting ? 'Salvataggio...' : 'Salva Libro'}
          </button>
        </div>
      </form>
    </BaseModal>
  );
};
