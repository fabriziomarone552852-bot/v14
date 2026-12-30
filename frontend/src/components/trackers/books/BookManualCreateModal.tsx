// src/components/trackers/books/BookManualCreateModal.tsx
// Modale inserimento manuale di un libro non trovato nelle fonti esterne (Titolo e Autore obbligatori).
// Usa esclusivamente campi decimali testuali con decimalUtils.ts (virgola e punto).
import React, { useEffect, useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import {
  BOOK_BINDING_LABELS,
  BOOK_FORMAT_OPTIONS,
  type BookBindingDetail,
  type BookFormat,
  type BookWorkManualCreateRequest,
} from '@/types/books';
import { parseDecimalValue, sanitizeDecimalString } from '@/utils/decimalUtils';

export interface BookManualCreateModalProps {
  isOpen: boolean;
  onClose: () => void;
  initialTitle?: string;
  isSaving: boolean;
  onCreate: (payload: BookWorkManualCreateRequest) => Promise<void>;
}

export const BookManualCreateModal: React.FC<BookManualCreateModalProps> = ({
  isOpen,
  onClose,
  initialTitle = '',
  isSaving,
  onCreate,
}) => {
  const [title, setTitle] = useState('');
  const [author, setAuthor] = useState('');
  const [format, setFormat] = useState<BookFormat>('paper');
  const [binding, setBinding] = useState<BookBindingDetail | ''>('');
  const [publisher, setPublisher] = useState('');
  const [yearStr, setYearStr] = useState('');
  const [pagesStr, setPagesStr] = useState('');
  const [audioHoursStr, setAudioHoursStr] = useState('');
  const [audioMinsStr, setAudioMinsStr] = useState('');
  const [language, setLanguage] = useState('it');
  const [isbn13, setIsbn13] = useState('');
  const [genres, setGenres] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setTitle(initialTitle);
    setAuthor('');
    setFormat('paper');
    setBinding('');
    setPublisher('');
    setYearStr('');
    setPagesStr('');
    setAudioHoursStr('');
    setAudioMinsStr('');
    setLanguage('it');
    setIsbn13('');
    setGenres('');
    setError(null);
  }, [isOpen, initialTitle]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const cleanTitle = title.trim();
    const authors = author
      .split(',')
      .map((a) => a.trim())
      .filter(Boolean);

    if (!cleanTitle) {
      setError('Inserisci il titolo del libro.');
      return;
    }
    if (authors.length === 0) {
      setError('Inserisci almeno un autore.');
      return;
    }

    const parsedYear = yearStr.trim() ? parseDecimalValue(yearStr) : null;
    if (yearStr.trim() && (parsedYear === null || !Number.isInteger(parsedYear) || parsedYear < 1000 || parsedYear > 2200)) {
      setError('Anno di pubblicazione non valido.');
      return;
    }

    const parsedPages = pagesStr.trim() ? parseDecimalValue(pagesStr) : null;
    if (pagesStr.trim() && (parsedPages === null || !Number.isInteger(parsedPages) || parsedPages < 1)) {
      setError('Il numero di pagine deve essere un intero positivo.');
      return;
    }

    let totalAudioMinutes: number | null = null;
    if (format === 'audiobook' && (audioHoursStr.trim() || audioMinsStr.trim())) {
      const h = audioHoursStr.trim() ? parseDecimalValue(audioHoursStr) : 0;
      const m = audioMinsStr.trim() ? parseDecimalValue(audioMinsStr) : 0;
      if (h === null || m === null || h < 0 || m < 0) {
        setError('Durata audiolibro non valida.');
        return;
      }
      totalAudioMinutes = Math.round(h * 60 + m);
      if (totalAudioMinutes <= 0) totalAudioMinutes = null;
    }

    const payload: BookWorkManualCreateRequest = {
      title: cleanTitle,
      authors,
      format,
      binding_detail: format === 'paper' && binding ? binding : null,
      publisher: publisher.trim() || null,
      published_year: parsedYear,
      page_count: format !== 'audiobook' ? parsedPages : null,
      audio_duration_minutes: format === 'audiobook' ? totalAudioMinutes : null,
      language: language.trim() || 'it',
      isbn_13: isbn13.trim() || null,
      genres: genres.trim() || null,
      status: 'to_read',
    };

    try {
      await onCreate(payload);
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Errore durante il salvataggio del libro.');
    }
  };

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title="Inserisci libro manualmente"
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
            type="submit"
            form="manual-book-form"
            disabled={isSaving}
            className="px-4 py-2 text-sm font-bold text-white bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded-xl cursor-pointer"
          >
            {isSaving ? 'Salvataggio...' : 'Salva in Da leggere'}
          </button>
        </div>
      }
    >
      <form id="manual-book-form" onSubmit={handleSubmit} className="space-y-3.5">
        <div>
          <label htmlFor="manual-book-title" className="block text-xs font-bold text-gray-600 uppercase mb-1">
            Titolo *
          </label>
          <input
            id="manual-book-title"
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Es. Il nome della rosa"
            className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        <div>
          <label htmlFor="manual-book-author" className="block text-xs font-bold text-gray-600 uppercase mb-1">
            Autore * (più autori separati da virgola)
          </label>
          <input
            id="manual-book-author"
            type="text"
            value={author}
            onChange={(e) => setAuthor(e.target.value)}
            placeholder="Es. Umberto Eco"
            className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        <div className="grid grid-cols-3 gap-2">
          {BOOK_FORMAT_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              onClick={() => setFormat(opt.value)}
              className={`py-2 px-3 rounded-xl border text-xs font-bold transition-all cursor-pointer ${
                format === opt.value
                  ? 'border-blue-500 bg-blue-50 text-blue-700'
                  : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>

        {format === 'paper' && (
          <div>
            <label className="block text-xs font-bold text-gray-500 uppercase mb-1">
              Rilegatura (facoltativa)
            </label>
            <div className="flex gap-2">
              {(['', 'paperback', 'hardcover'] as const).map((b) => (
                <button
                  key={b || 'none'}
                  type="button"
                  onClick={() => setBinding(b)}
                  className={`px-3 py-1.5 rounded-lg border text-xs font-semibold cursor-pointer ${
                    binding === b
                      ? 'border-blue-500 bg-blue-50 text-blue-700'
                      : 'border-gray-200 bg-white text-gray-600 hover:bg-gray-50'
                  }`}
                >
                  {b === '' ? 'Non specificata' : BOOK_BINDING_LABELS[b]}
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="grid grid-cols-2 gap-3">
          {format !== 'audiobook' ? (
            <div>
              <label htmlFor="manual-book-pages" className="block text-xs font-bold text-gray-500 uppercase mb-1">
                Pagine
              </label>
              <input
                id="manual-book-pages"
                type="text"
                inputMode="decimal"
                value={pagesStr}
                onChange={(e) => setPagesStr(sanitizeDecimalString(e.target.value))}
                placeholder="Es. 512"
                className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label htmlFor="manual-book-hours" className="block text-xs font-bold text-gray-500 uppercase mb-1">
                  Ore
                </label>
                <input
                  id="manual-book-hours"
                  type="text"
                  inputMode="decimal"
                  value={audioHoursStr}
                  onChange={(e) => setAudioHoursStr(sanitizeDecimalString(e.target.value))}
                  placeholder="Es. 10"
                  className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
              <div>
                <label htmlFor="manual-book-mins" className="block text-xs font-bold text-gray-500 uppercase mb-1">
                  Minuti
                </label>
                <input
                  id="manual-book-mins"
                  type="text"
                  inputMode="decimal"
                  value={audioMinsStr}
                  onChange={(e) => setAudioMinsStr(sanitizeDecimalString(e.target.value))}
                  placeholder="Es. 30"
                  className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
            </div>
          )}

          <div>
            <label htmlFor="manual-book-year" className="block text-xs font-bold text-gray-500 uppercase mb-1">
              Anno
            </label>
            <input
              id="manual-book-year"
              type="text"
              inputMode="decimal"
              value={yearStr}
              onChange={(e) => setYearStr(sanitizeDecimalString(e.target.value))}
              placeholder="Es. 1980"
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label htmlFor="manual-book-publisher" className="block text-xs font-bold text-gray-500 uppercase mb-1">
              Editore
            </label>
            <input
              id="manual-book-publisher"
              type="text"
              value={publisher}
              onChange={(e) => setPublisher(e.target.value)}
              placeholder="Es. Bompiani"
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <div>
            <label htmlFor="manual-book-lang" className="block text-xs font-bold text-gray-500 uppercase mb-1">
              Lingua
            </label>
            <input
              id="manual-book-lang"
              type="text"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              placeholder="it"
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label htmlFor="manual-book-isbn" className="block text-xs font-bold text-gray-500 uppercase mb-1">
              ISBN (facoltativo)
            </label>
            <input
              id="manual-book-isbn"
              type="text"
              value={isbn13}
              onChange={(e) => setIsbn13(e.target.value)}
              placeholder="978..."
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <div>
            <label htmlFor="manual-book-genres" className="block text-xs font-bold text-gray-500 uppercase mb-1">
              Generi (separati da virgola)
            </label>
            <input
              id="manual-book-genres"
              type="text"
              value={genres}
              onChange={(e) => setGenres(e.target.value)}
              placeholder="Giallo, Storico"
              className="w-full px-3 py-2 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
        </div>

        {error && (
          <div className="p-2.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 font-medium">
            {error}
          </div>
        )}
      </form>
    </BaseModal>
  );
};

export default BookManualCreateModal;
