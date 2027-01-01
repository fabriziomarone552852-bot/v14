// src/components/trackers/books/detail/BookMainOverview.tsx
// Vista principale della tab "Recensioni & Citazioni" dei Libri, allineata 1:1 a MovieMainOverview:
// - Riquadro voti in alto: fonte esterna SOLO se disponibile e consentita dai termini (mai Google),
//   AMICI (media delle medie) e IL TUO VOTO.
// - Sezione Citazioni con aggiunta/modifica inline (con pagina facoltativa) ed eliminazione.
import React, { useEffect, useRef } from 'react';
import type { BookQuoteDetailItem } from '@/types/books';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import { AddButton } from '@/components/shared/utils/AddButton';
import { TrashIcon } from '@/components/shared/utils/Icons';

export interface BookMainOverviewProps {
  sourceRatingValue: number | null;
  sourceRatingLabel: string | null;
  friendsAverage: number | null;
  friendsDisplayStars: string | null;
  friendsCount: number;
  myAverage: number | null;
  logsCount: number;
  quotes: ReadonlyArray<BookQuoteDetailItem>;
  editingQuoteId?: number | null;
  onOpenFriendsReviews: () => void;
  onOpenMyReviews: () => void;
  isAddingQuote: boolean;
  newQuoteText: string;
  setNewQuoteText: (s: string) => void;
  newQuotePage: string;
  setNewQuotePage: (s: string) => void;
  isSavingQuote?: boolean;
  onSaveQuote: () => void;
  onDeleteQuote: (id: number) => void;
  onEditQuote: (quote: BookQuoteDetailItem) => void;
  onCancelQuote: () => void;
  onOpenAddQuote: () => void;
}

export const BookMainOverview: React.FC<BookMainOverviewProps> = ({
  sourceRatingValue,
  sourceRatingLabel,
  friendsAverage,
  friendsDisplayStars,
  friendsCount,
  myAverage,
  logsCount,
  quotes,
  editingQuoteId,
  onOpenFriendsReviews,
  onOpenMyReviews,
  isAddingQuote,
  newQuoteText,
  setNewQuoteText,
  newQuotePage,
  setNewQuotePage,
  isSavingQuote = false,
  onSaveQuote,
  onDeleteQuote,
  onEditQuote,
  onCancelQuote,
  onOpenAddQuote,
}) => {
  const quoteInputContainerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!isAddingQuote) return;
    const handleClickOutside = (event: MouseEvent) => {
      if (
        quoteInputContainerRef.current &&
        !quoteInputContainerRef.current.contains(event.target as Node)
      ) {
        if (!newQuoteText.trim()) onCancelQuote();
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [isAddingQuote, newQuoteText, onCancelQuote]);

  const showSourceColumn = Boolean(sourceRatingValue !== null && sourceRatingLabel);

  return (
    <div className="flex flex-col gap-6 animate-fadeIn h-full text-left">
      {/* VOTI GLOBALI A CONFRONTO (stesso riquadro 1:1 di MovieMainOverview) */}
      <div className="flex items-center justify-center gap-8 md:gap-12 bg-white p-6 rounded-2xl shadow-sm border border-gray-100 shrink-0">
        {showSourceColumn && (
          <>
            <div className="flex flex-col items-center gap-2">
              <span className="text-xs font-bold text-gray-500 uppercase tracking-wider">
                {sourceRatingLabel}
              </span>
              <div className="flex items-center">
                <StarRating
                  value={sourceRatingValue as number}
                  hideNumber
                  readonly
                  iconClassName="w-6 h-6"
                />
              </div>
            </div>
            <div className="w-px h-12 bg-gray-200 shrink-0" />
          </>
        )}

        {/* AMICI */}
        <button
          type="button"
          onClick={onOpenFriendsReviews}
          className="flex flex-col items-center gap-2 cursor-pointer hover:bg-gray-50 rounded-xl transition-colors p-2 -m-2 group"
          title={
            friendsDisplayStars
              ? `Media amici: ${friendsDisplayStars} (${friendsCount} ${friendsCount === 1 ? 'amico' : 'amici'})`
              : 'Vedi le attività e recensioni degli amici'
          }
        >
          <span className="text-xs font-bold text-gray-500 uppercase tracking-wider group-hover:text-blue-600 transition-colors">
            Amici
          </span>
          <div className="flex items-center">
            {friendsAverage !== null ? (
              <StarRating value={friendsAverage} hideNumber readonly iconClassName="w-6 h-6" />
            ) : (
              <span className="text-gray-400 font-medium">--</span>
            )}
          </div>
        </button>

        <div className="w-px h-12 bg-gray-200 shrink-0" />

        {/* IL TUO VOTO / LE MIE RECENSIONI */}
        <button
          type="button"
          onClick={onOpenMyReviews}
          className="flex flex-col items-center gap-2 cursor-pointer hover:bg-gray-50 rounded-xl transition-colors p-2 -m-2 group"
          title={
            logsCount > 0
              ? `Media basata su ${logsCount} ${logsCount === 1 ? 'lettura registrata' : 'letture registrate'}`
              : 'Apri le tue recensioni'
          }
        >
          <span className="text-xs font-bold text-gray-500 uppercase tracking-wider group-hover:text-blue-600 transition-colors">
            Il Tuo Voto
          </span>
          <div className="flex items-center">
            {myAverage !== null ? (
              <StarRating value={myAverage} hideNumber readonly iconClassName="w-6 h-6" />
            ) : (
              <span className="text-gray-400 font-medium">--</span>
            )}
          </div>
        </button>
      </div>

      {/* CITAZIONI */}
      <div className="flex-1 flex flex-col min-h-0 bg-white p-6 rounded-2xl shadow-sm border border-gray-100">
        <div className="flex items-center justify-between pb-4 border-b border-gray-100 shrink-0">
          <h2 className="text-lg font-bold text-gray-900 flex items-center gap-2">
            Citazioni
            {quotes.length > 0 && (
              <span className="bg-blue-100 text-blue-700 text-xs font-bold px-2 py-0.5 rounded-full">
                {quotes.length}
              </span>
            )}
          </h2>

          <div className="w-44">
            <AddButton compact label="Aggiungi Citazione" onClick={onOpenAddQuote} />
          </div>
        </div>

        {isAddingQuote && (
          <div
            ref={quoteInputContainerRef}
            className="pt-4 pb-3 flex flex-col gap-2 shrink-0 animate-fadeIn border-b border-gray-100 mb-2"
          >
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={newQuoteText}
                onChange={(e) => setNewQuoteText(e.target.value)}
                placeholder={
                  editingQuoteId
                    ? 'Modifica la citazione...'
                    : 'Scrivi una citazione memorabile del libro...'
                }
                className="flex-1 px-3.5 py-2.5 text-sm border border-gray-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
                onKeyDown={(e) => {
                  if (e.key === 'Enter') onSaveQuote();
                  else if (e.key === 'Escape') onCancelQuote();
                }}
                autoFocus
              />
              <input
                type="text"
                inputMode="numeric"
                value={newQuotePage}
                onChange={(e) => setNewQuotePage(e.target.value.replace(/[^\d]/g, '').slice(0, 5))}
                placeholder="Pag."
                aria-label="Numero di pagina (facoltativo)"
                className="w-20 px-3 py-2.5 text-sm border border-gray-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 text-center"
                onKeyDown={(e) => {
                  if (e.key === 'Enter') onSaveQuote();
                  else if (e.key === 'Escape') onCancelQuote();
                }}
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={onCancelQuote}
                className="px-3.5 py-1.5 text-xs font-bold text-white bg-red-600 hover:bg-red-700 rounded-lg cursor-pointer shadow-xs transition-colors"
              >
                Annulla
              </button>
              <button
                type="button"
                onClick={onSaveQuote}
                disabled={!newQuoteText.trim() || isSavingQuote}
                className="px-4 py-1.5 text-xs font-bold text-white bg-blue-600 hover:bg-blue-700 rounded-lg disabled:opacity-40 cursor-pointer shadow-xs"
              >
                {isSavingQuote ? 'Salvataggio...' : 'Salva'}
              </button>
            </div>
          </div>
        )}

        <div className="flex-1 overflow-y-auto custom-scrollbar flex flex-col gap-3 pt-4 pr-2">
          {quotes.length === 0 ? (
            <div className="flex-1 flex flex-col items-center justify-center h-full py-8">
              <EmptyState message="Nessuna citazione salvata per questo libro." />
            </div>
          ) : (
            quotes.map((q) => {
              const isBeingEdited = editingQuoteId === q.id;
              return (
                <div
                  key={q.id}
                  onClick={() => onEditQuote(q)}
                  className={`group relative bg-white border rounded-2xl p-4 flex items-start justify-between gap-3 shadow-xs transition-all cursor-pointer ${
                    isBeingEdited
                      ? 'border-blue-500 ring-2 ring-blue-500/20 bg-blue-50/20'
                      : 'border-gray-200 hover:border-blue-300 hover:bg-blue-50/10'
                  }`}
                  title="Clicca per modificare la citazione"
                >
                  <div className="flex-1 min-w-0">
                    <p className="text-gray-800 italic font-medium leading-relaxed select-none">
                      &ldquo;{q.quote_text}&rdquo;
                    </p>
                    {q.page_number != null && q.page_number > 0 && (
                      <span className="inline-block mt-1.5 text-[11px] font-bold text-gray-500 bg-gray-100 px-2 py-0.5 rounded-md">
                        Pag. {q.page_number}
                      </span>
                    )}
                  </div>

                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onEditQuote(q);
                      }}
                      className="opacity-0 group-hover:opacity-100 p-1.5 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-all cursor-pointer"
                      title="Modifica citazione"
                      aria-label="Modifica citazione"
                    >
                      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          strokeWidth={2}
                          d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z"
                        />
                      </svg>
                    </button>

                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onDeleteQuote(q.id);
                      }}
                      className="opacity-0 group-hover:opacity-100 p-1.5 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-lg transition-all cursor-pointer"
                      title="Elimina citazione"
                      aria-label="Elimina citazione"
                    >
                      <TrashIcon className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
};
