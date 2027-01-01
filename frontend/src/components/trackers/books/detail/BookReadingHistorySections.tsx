// src/components/trackers/books/detail/BookReadingHistorySections.tsx
// Sezioni storiche del tab "Lettura": sessioni della lettura attuale (paginate), letture completate
// e tentativi abbandonati chiaramente distinti. Zero termini tecnici.
import React, { useMemo, useState } from 'react';
import { Calendar, Loader2, Pencil, Trash2 } from 'lucide-react';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import { EmptyState } from '@/components/shared/utils/EmptyState';
import {
  getBookFormatLabel,
  type BookAbandonedAttemptItem,
  type BookLogDetailItem,
  type BookSessionPageItem,
} from '@/types/books';
import { formatAudioMinutes } from '@/utils/bookDisplayUtils';

export function formatItalianDate(iso?: string | null): string {
  if (!iso) return '';
  const m = iso.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (m) return `${m[3]}/${m[2]}/${m[1]}`;
  return iso;
}

function formatLogDateLabel(log: BookLogDetailItem): string {
  if (log.finished_date_precision === 'unknown') return 'Data sconosciuta';
  if (log.finished_date_precision === 'year' && log.finished_year) {
    return `Anno ${log.finished_year}`;
  }
  const end = formatItalianDate(log.finished_rome_date);
  const start = formatItalianDate(log.started_rome_date);
  if (start && end && start !== end) return `${start} → ${end}`;
  return end || 'Data non indicata';
}

function formatSessionDelta(session: BookSessionPageItem): string {
  if (session.reading_format === 'audiobook' || session.input_unit === 'minutes') {
    const mins = session.audio_minutes_delta ?? session.duration_minutes ?? 0;
    const base = mins > 0 ? `+${formatAudioMinutes(mins)}` : 'Posizione aggiornata';
    return session.to_minutes != null ? `${base} (a ${formatAudioMinutes(session.to_minutes)})` : base;
  }
  if (session.pages_read > 0) {
    return session.to_page != null
      ? `+${session.pages_read} pag. (a pag. ${session.to_page})`
      : `+${session.pages_read} pag.`;
  }
  if (session.to_percent != null) {
    return `Fino al ${Math.round(session.to_percent)}%`;
  }
  return 'Sessione registrata';
}

export interface BookReadingHistorySectionsProps {
  currentCycleNumber: number;
  sessions: ReadonlyArray<BookSessionPageItem>;
  hasMoreSessions: boolean;
  isFetchingMoreSessions: boolean;
  onLoadMoreSessions: () => void;
  logs: ReadonlyArray<BookLogDetailItem>;
  abandonedAttempts: ReadonlyArray<BookAbandonedAttemptItem>;
  onEditSession: (session: BookSessionPageItem) => void;
  onDeleteSession: (session: BookSessionPageItem) => void;
  onEditLog: (log: BookLogDetailItem) => void;
  onDeleteLog: (log: BookLogDetailItem) => void;
  onUpdateLogStartDate?: (logId: number, startedRomeDate: string | null) => Promise<void>;
}

export const BookReadingHistorySections: React.FC<BookReadingHistorySectionsProps> = ({
  currentCycleNumber,
  sessions,
  hasMoreSessions,
  isFetchingMoreSessions,
  onLoadMoreSessions,
  logs,
  abandonedAttempts,
  onEditSession,
  onDeleteSession,
  onEditLog,
  onDeleteLog,
  onUpdateLogStartDate,
}) => {
  const [editingStartLogId, setEditingStartLogId] = useState<number | null>(null);
  const currentSessions = useMemo(
    () => sessions.filter((s) => s.cycle_number === currentCycleNumber),
    [sessions, currentCycleNumber]
  );

  const sessionsTotalByCycle = useMemo(() => {
    const pagesMap = new Map<number, number>();
    const minsMap = new Map<number, number>();
    for (const s of sessions) {
      pagesMap.set(s.cycle_number, (pagesMap.get(s.cycle_number) ?? 0) + (s.pages_read || 0));
      minsMap.set(
        s.cycle_number,
        (minsMap.get(s.cycle_number) ?? 0) + (s.audio_minutes_delta || 0)
      );
    }
    return { pagesMap, minsMap };
  }, [sessions]);

  return (
    <>
      {/* SESSIONI DELLA LETTURA ATTUALE */}
      <div className="bg-white rounded-2xl border border-gray-200/80 shadow-xs p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-extrabold text-gray-900 uppercase tracking-wider">
            Sessioni di lettura
          </h3>
          {currentSessions.length > 0 && (
            <span className="text-xs font-bold text-gray-400">{currentSessions.length}</span>
          )}
        </div>

        {currentSessions.length === 0 ? (
          <p className="text-xs text-gray-400 italic py-2">
            Nessuna sessione registrata per la lettura attuale.
          </p>
        ) : (
          <div className="divide-y divide-gray-100">
            {currentSessions.map((session) => (
              <div key={session.id} className="py-2.5 flex items-center justify-between gap-3 group">
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-xs font-bold text-gray-900">
                      {formatItalianDate(session.session_rome_date) || 'Data non indicata'}
                    </span>
                    <span className="text-xs font-semibold text-blue-600">
                      {formatSessionDelta(session)}
                    </span>
                  </div>
                  {session.note && (
                    <p className="text-[11px] text-gray-500 mt-0.5 truncate">{session.note}</p>
                  )}
                </div>

                <div className="flex items-center gap-1 shrink-0 opacity-80 group-hover:opacity-100">
                  <button
                    type="button"
                    onClick={() => onEditSession(session)}
                    className="p-1.5 rounded-lg text-gray-400 hover:text-blue-600 hover:bg-blue-50 transition-colors cursor-pointer"
                    title="Modifica sessione"
                    aria-label="Modifica sessione"
                  >
                    <Pencil className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => onDeleteSession(session)}
                    className="p-1.5 rounded-lg text-gray-400 hover:text-red-600 hover:bg-red-50 transition-colors cursor-pointer"
                    title="Elimina sessione"
                    aria-label="Elimina sessione"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {hasMoreSessions && (
          <div className="pt-1 flex justify-center">
            <button
              type="button"
              disabled={isFetchingMoreSessions}
              onClick={onLoadMoreSessions}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-gray-100 hover:bg-gray-200 disabled:opacity-50 text-xs font-bold text-gray-700 cursor-pointer"
            >
              {isFetchingMoreSessions && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Carica altre sessioni
            </button>
          </div>
        )}
      </div>

      {/* LETTURE COMPLETATE */}
      <div className="bg-white rounded-2xl border border-gray-200/80 shadow-xs p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-extrabold text-gray-900 uppercase tracking-wider">
            Letture completate
          </h3>
          {logs.length > 0 && (
            <span className="text-xs font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full">
              {logs.length}
            </span>
          )}
        </div>

        {logs.length === 0 ? (
          <div className="py-2">
            <EmptyState message="Nessuna lettura completata." />
          </div>
        ) : (
          <div className="divide-y divide-gray-100">
            {logs.map((log) => {
              const isAudio = log.reading_format === 'audiobook';
              const totPages =
                (sessionsTotalByCycle.pagesMap.get(log.cycle_number) ?? 0) +
                (log.residual_pages || 0);
              const totMins =
                (sessionsTotalByCycle.minsMap.get(log.cycle_number) ?? 0) +
                (log.residual_audio_minutes || 0);
              const qtyLabel = isAudio
                ? totMins > 0
                  ? formatAudioMinutes(totMins)
                  : null
                : totPages > 0
                ? `${totPages} pag.`
                : null;

              return (
                <div key={log.id} className="py-3 flex items-center justify-between gap-3 group">
                  <div className="min-w-0 space-y-0.5">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-xs font-bold text-gray-900">
                        {formatLogDateLabel(log)}
                      </span>
                      {log.reading_format && (
                        <span className="px-2 py-0.5 rounded-full bg-gray-100 text-[10px] font-bold text-gray-600">
                          {getBookFormatLabel(log.reading_format)}
                        </span>
                      )}
                      {qtyLabel && (
                        <span className="text-xs font-medium text-gray-500">{qtyLabel}</span>
                      )}
                    </div>
                    {log.rating != null && log.rating > 0 && (
                      <div className="pt-0.5">
                        <StarRating value={log.rating / 2} readonly hideNumber iconClassName="w-3.5 h-3.5" />
                      </div>
                    )}
                  </div>

                  <div className="flex items-center gap-1 shrink-0 opacity-80 group-hover:opacity-100">
                    {onUpdateLogStartDate && log.finished_date_precision === 'day' && (
                      <DatePicker
                        value={log.started_rome_date || ''}
                        onChange={(next) => {
                          setEditingStartLogId(null);
                          void onUpdateLogStartDate(log.id, next || null);
                        }}
                        isOpen={editingStartLogId === log.id}
                        onClose={() => setEditingStartLogId(null)}
                        onToggle={() =>
                          setEditingStartLogId((cur) => (cur === log.id ? null : log.id))
                        }
                        usePortal={true}
                        customTrigger={
                          <button
                            type="button"
                            className="p-1.5 rounded-lg text-gray-400 hover:text-blue-600 hover:bg-blue-50 transition-colors cursor-pointer"
                            title={
                              log.started_rome_date
                                ? `Correggi data di inizio (${formatItalianDate(log.started_rome_date)})`
                                : 'Imposta data di inizio'
                            }
                            aria-label="Correggi data di inizio lettura"
                          >
                            <Calendar className="w-3.5 h-3.5" />
                          </button>
                        }
                      />
                    )}
                    <button
                      type="button"
                      onClick={() => onEditLog(log)}
                      className="p-1.5 rounded-lg text-gray-400 hover:text-blue-600 hover:bg-blue-50 transition-colors cursor-pointer"
                      title="Modifica lettura"
                      aria-label="Modifica lettura"
                    >
                      <Pencil className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => onDeleteLog(log)}
                      className="p-1.5 rounded-lg text-gray-400 hover:text-red-600 hover:bg-red-50 transition-colors cursor-pointer"
                      title="Elimina lettura"
                      aria-label="Elimina lettura"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* TENTATIVI ABBANDONATI */}
      {abandonedAttempts.length > 0 && (
        <div className="bg-white rounded-2xl border border-red-200/70 shadow-xs p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-extrabold text-red-700 uppercase tracking-wider">
              Tentativi abbandonati
            </h3>
            <span className="text-xs font-bold text-red-700 bg-red-50 px-2 py-0.5 rounded-full">
              {abandonedAttempts.length}
            </span>
          </div>

          <div className="divide-y divide-gray-100">
            {abandonedAttempts.map((att) => {
              const isAudio = att.reading_format === 'audiobook';
              const qtyLabel = isAudio
                ? att.stopped_minutes > 0
                  ? formatAudioMinutes(att.stopped_minutes)
                  : `${Math.round(att.stopped_percent || 0)}%`
                : att.stopped_page > 0
                ? `${att.stopped_page} pag.`
                : `${Math.round(att.stopped_percent || 0)}%`;

              return (
                <div key={att.id} className="py-2.5 flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2 flex-wrap text-xs">
                    <span className="font-bold text-gray-800">
                      {att.dropped_rome_date
                        ? `Abbandonato il ${formatItalianDate(att.dropped_rome_date)}`
                        : 'Tentativo interrotto'}
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-red-50 text-[10px] font-bold text-red-700">
                      {getBookFormatLabel(att.reading_format)}
                    </span>
                    <span className="text-gray-500">Fermato a {qtyLabel}</span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </>
  );
};
