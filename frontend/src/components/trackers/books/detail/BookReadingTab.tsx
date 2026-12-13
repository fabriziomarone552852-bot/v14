// src/components/trackers/books/detail/BookReadingTab.tsx
import React from 'react';
import { BookOpen, Clock, Trash2 } from 'lucide-react';
import { BookProgressControl } from './BookProgressControl';
import type { Book, BookProgressPayload } from '@/types/books';

interface BookReadingTabProps {
  book: Book;
  onRecordProgress: (payload: BookProgressPayload) => void;
  onCompleteBook: () => void;
  onDeleteSession: (sessionId: number) => void;
}

export const BookReadingTab: React.FC<BookReadingTabProps> = ({
  book,
  onRecordProgress,
  onCompleteBook,
  onDeleteSession,
}) => {
  const totalPagesLogged = book.reading_sessions.reduce(
    (sum, s) => sum + (s.pages_read > 0 ? s.pages_read : 0),
    0
  );
  const totalMinutesLogged = book.reading_sessions.reduce(
    (sum, s) => sum + (s.duration_minutes || 0),
    0
  );

  return (
    <div className="flex flex-col gap-5 animate-fadeIn h-full min-h-0">
      {/* Controllo avanzamento lettura */}
      <div className="shrink-0">
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-xs font-extrabold uppercase tracking-wider text-gray-500 flex items-center gap-1.5">
            <BookOpen className="w-3.5 h-3.5 text-blue-600" />
            <span>Avanzamento Lettura</span>
          </h3>
          {(totalPagesLogged > 0 || totalMinutesLogged > 0) && (
            <div className="flex items-center gap-2 text-[11px] font-bold text-gray-500">
              {totalPagesLogged > 0 && <span>{totalPagesLogged} pag. registrate</span>}
              {totalMinutesLogged > 0 && (
                <span className="inline-flex items-center gap-1">
                  <Clock className="w-3 h-3 text-gray-400" />
                  {totalMinutesLogged >= 60
                    ? `${Math.floor(totalMinutesLogged / 60)}h ${totalMinutesLogged % 60}m`
                    : `${totalMinutesLogged}m`}
                </span>
              )}
            </div>
          )}
        </div>

        <BookProgressControl
          book={book}
          onSaveProgress={onRecordProgress}
          onCompleteBook={onCompleteBook}
        />
      </div>

      {/* Storico Sessioni di Lettura */}
      <div className="flex-1 min-h-0 flex flex-col gap-2.5">
        <div className="flex items-center justify-between shrink-0">
          <h4 className="text-xs font-extrabold uppercase tracking-wider text-gray-500">
            Sessioni di Lettura
          </h4>
          {book.reading_sessions.length > 0 && (
            <span className="text-[11px] font-bold text-gray-600 bg-gray-200/80 px-2 py-0.5 rounded-full">
              {book.reading_sessions.length}
            </span>
          )}
        </div>

        {book.reading_sessions.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-gray-200 bg-white/70 p-6 text-center">
            <p className="text-xs text-gray-400 italic">
              Nessuna sessione registrata. Aggiorna la pagina o la percentuale qui sopra per tenere traccia del tuo ritmo di lettura.
            </p>
          </div>
        ) : (
          <div className="flex flex-col gap-2 overflow-y-auto modal-scrollbar pr-1 pb-4">
            {book.reading_sessions.map((s) => (
              <div
                key={s.id}
                className="group flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl bg-white border border-gray-200/80 hover:border-blue-200 transition-colors shadow-2xs"
              >
                <div className="min-w-0 flex items-center gap-3 flex-wrap">
                  <span className="text-xs font-bold text-gray-500 shrink-0">
                    {new Date(s.session_date).toLocaleDateString('it-IT', {
                      day: '2-digit',
                      month: 'short',
                      year: 'numeric',
                    })}
                  </span>
                  <span className="text-xs font-extrabold text-gray-900">
                    {s.pages_read > 0
                      ? `+${s.pages_read} pag.`
                      : s.to_percent !== null && s.to_percent !== undefined
                      ? `${Math.round(s.from_percent ?? 0)}% → ${Math.round(s.to_percent)}%`
                      : 'Sessione'}
                  </span>
                  {s.from_page !== null &&
                    s.from_page !== undefined &&
                    s.to_page !== null &&
                    s.to_page !== undefined && (
                      <span className="text-[11px] font-medium text-gray-400">
                        (pag. {s.from_page} → {s.to_page})
                      </span>
                    )}
                  {s.duration_minutes ? (
                    <span className="text-[11px] font-semibold text-blue-600 bg-blue-50 px-2 py-0.5 rounded-full">
                      {s.duration_minutes}m
                    </span>
                  ) : null}
                </div>

                <button
                  type="button"
                  onClick={() => onDeleteSession(s.id)}
                  className="opacity-0 group-hover:opacity-100 p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-lg transition-all cursor-pointer shrink-0"
                  title="Elimina sessione"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
