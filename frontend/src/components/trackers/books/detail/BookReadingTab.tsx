// src/components/trackers/books/detail/BookReadingTab.tsx
// Tab "Lettura" della scheda Libro (equivalente di "Stagioni ed Episodi" delle Serie TV):
// - Azioni chiare per ogni stato: Da leggere, In lettura, In pausa, Abbandonato, Letto.
// - Sezioni storiche delegate a BookReadingHistorySections (sessioni paginate, letture, abbandoni).
import React, { useState } from 'react';
import { AlertTriangle, BookOpen, CheckCircle2, Play, RotateCcw } from 'lucide-react';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import {
  getBookFormatLabel,
  type BookAbandonedAttemptItem,
  type BookLogDetailItem,
  type BookSessionPageItem,
  type BookTrackingDetailState,
} from '@/types/books';
import { formatAudioMinutes, getTodayRomeDateString } from '@/utils/bookDisplayUtils';
import { getMediaStatusConfig } from '@/utils/mediaStatusTheme';
import { BookReadingHistorySections, formatItalianDate } from './BookReadingHistorySections';

export interface BookReadingTabProps {
  tracking: BookTrackingDetailState;
  sessions: ReadonlyArray<BookSessionPageItem>;
  hasMoreSessions: boolean;
  isFetchingMoreSessions: boolean;
  onLoadMoreSessions: () => void;
  logs: ReadonlyArray<BookLogDetailItem>;
  abandonedAttempts: ReadonlyArray<BookAbandonedAttemptItem>;
  positionMismatchNotice: string | null;
  isBusy: boolean;
  onStartReading: (startedRomeDate: string) => Promise<void>;
  onUpdateCurrentStartDate?: (startedRomeDate: string | null) => Promise<void>;
  onUpdateLogStartDate?: (logId: number, startedRomeDate: string | null) => Promise<void>;
  onOpenProgress: () => void;
  onOpenReadComplete: () => void;
  onResumeReading: () => Promise<void>;
  onRestartAfterDrop: () => Promise<void>;
  onStartReread: () => Promise<void>;
  onEditSession: (session: BookSessionPageItem) => void;
  onDeleteSession: (session: BookSessionPageItem) => void;
  onEditLog: (log: BookLogDetailItem) => void;
  onDeleteLog: (log: BookLogDetailItem) => void;
}

function formatCurrentPosition(tracking: BookTrackingDetailState): string {
  const fmt = tracking.preferred_format || 'paper';
  const pct = Math.round(tracking.progress_percent || 0);
  if (fmt === 'audiobook' || tracking.progress_unit === 'minutes') {
    const cur = formatAudioMinutes(tracking.current_minutes);
    if (tracking.effective_total_minutes) {
      return `${pct}% · ${cur} / ${formatAudioMinutes(tracking.effective_total_minutes)}`;
    }
    return tracking.current_minutes > 0 ? `${pct}% · ${cur}` : `${pct}%`;
  }
  if (tracking.effective_total_pages) {
    return `${pct}% · ${tracking.current_page}/${tracking.effective_total_pages} pag.`;
  }
  if (tracking.current_page > 0) return `${tracking.current_page} pag.`;
  return `${pct}%`;
}

export const BookReadingTab: React.FC<BookReadingTabProps> = ({
  tracking,
  sessions,
  hasMoreSessions,
  isFetchingMoreSessions,
  onLoadMoreSessions,
  logs,
  abandonedAttempts,
  positionMismatchNotice,
  isBusy,
  onStartReading,
  onUpdateCurrentStartDate,
  onUpdateLogStartDate,
  onOpenProgress,
  onOpenReadComplete,
  onResumeReading,
  onRestartAfterDrop,
  onStartReread,
  onEditSession,
  onDeleteSession,
  onEditLog,
  onDeleteLog,
}) => {
  const [startDate, setStartDate] = useState(getTodayRomeDateString());
  const [isStartPickerOpen, setIsStartPickerOpen] = useState(false);
  const [isCurrentStartPickerOpen, setIsCurrentStartPickerOpen] = useState(false);

  const statusConfig = getMediaStatusConfig(tracking.status, 'Book');
  const pct = Math.min(100, Math.max(0, Math.round(tracking.progress_percent || 0)));

  return (
    <div className="flex flex-col gap-5 animate-fadeIn text-left pb-4">
      {/* CARD STATO CORRENTE & AZIONI */}
      <div className="bg-white rounded-2xl border border-gray-200/80 shadow-xs p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <span
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-extrabold border ${statusConfig.badgeBg} ${statusConfig.badgeText} ${statusConfig.badgeBorder}`}
            >
              <span className={`w-2 h-2 rounded-full ${statusConfig.dotColor}`} />
              {statusConfig.labels.books}
            </span>
            {tracking.preferred_format && (
              <span className="text-xs font-semibold text-gray-500">
                {getBookFormatLabel(tracking.preferred_format)}
              </span>
            )}
          </div>
          {tracking.status !== 'to_read' && tracking.status !== 'read' && (
            <div className="flex items-center gap-1.5">
              {onUpdateCurrentStartDate ? (
                <DatePicker
                  value={tracking.started_rome_date || ''}
                  onChange={(next) => {
                    setIsCurrentStartPickerOpen(false);
                    void onUpdateCurrentStartDate(next || null);
                  }}
                  isOpen={isCurrentStartPickerOpen}
                  onClose={() => setIsCurrentStartPickerOpen(false)}
                  onToggle={() => setIsCurrentStartPickerOpen((v) => !v)}
                  usePortal={true}
                  customTrigger={
                    <button
                      type="button"
                      onClick={() => setIsCurrentStartPickerOpen((v) => !v)}
                      className="text-xs text-gray-500 hover:text-blue-600 font-medium hover:underline cursor-pointer"
                      title="Correggi data di inizio"
                    >
                      {tracking.started_rome_date
                        ? `Iniziato il ${formatItalianDate(tracking.started_rome_date)}`
                        : 'Imposta data di inizio'}
                    </button>
                  }
                />
              ) : (
                tracking.started_rome_date && (
                  <span className="text-xs text-gray-400 font-medium">
                    Iniziato il {formatItalianDate(tracking.started_rome_date)}
                  </span>
                )
              )}
            </div>
          )}
        </div>

        {(tracking.status === 'reading' ||
          tracking.status === 'on_hold' ||
          tracking.status === 'dropped') && (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-bold text-gray-800">{formatCurrentPosition(tracking)}</span>
              <span className="font-semibold text-gray-400">{pct}%</span>
            </div>
            <div className="h-2.5 w-full rounded-full bg-gray-100 overflow-hidden">
              <div
                className={`h-full rounded-full transition-all duration-300 ${
                  tracking.status === 'dropped'
                    ? 'bg-red-400'
                    : tracking.status === 'on_hold'
                    ? 'bg-orange-400'
                    : 'bg-blue-500'
                }`}
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
        )}

        {tracking.status === 'to_read' && (
          <div className="flex flex-col sm:flex-row sm:items-end gap-3 pt-1">
            <div className="flex-1 min-w-0">
              <label className="block text-[11px] font-bold text-gray-500 uppercase mb-1">
                Data di inizio
              </label>
              <DatePicker
                value={startDate}
                onChange={setStartDate}
                isOpen={isStartPickerOpen}
                onClose={() => setIsStartPickerOpen(false)}
                onToggle={() => setIsStartPickerOpen((v) => !v)}
                usePortal={true}
              />
            </div>
            <button
              type="button"
              disabled={isBusy}
              onClick={() => void onStartReading(startDate)}
              className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-sm font-bold shadow-xs cursor-pointer shrink-0"
            >
              <BookOpen className="w-4 h-4" />
              Inizia a leggere
            </button>
          </div>
        )}

        {tracking.status === 'reading' && (
          <div className="flex flex-wrap items-center gap-2.5 pt-1">
            <button
              type="button"
              disabled={isBusy}
              onClick={onOpenProgress}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-sm font-bold shadow-xs cursor-pointer"
            >
              Aggiorna
            </button>
            <button
              type="button"
              disabled={isBusy}
              onClick={onOpenReadComplete}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-sm font-bold shadow-xs cursor-pointer"
            >
              <CheckCircle2 className="w-4 h-4" />
              L’ho letto
            </button>
          </div>
        )}

        {tracking.status === 'on_hold' && (
          <div className="flex flex-wrap items-center gap-2.5 pt-1">
            <button
              type="button"
              disabled={isBusy}
              onClick={() => void onResumeReading()}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-sm font-bold shadow-xs cursor-pointer"
            >
              <Play className="w-4 h-4" />
              Riprendi
            </button>
          </div>
        )}

        {tracking.status === 'dropped' && (
          <div className="flex flex-wrap items-center gap-2.5 pt-1">
            <button
              type="button"
              disabled={isBusy}
              onClick={() => void onResumeReading()}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-sm font-bold shadow-xs cursor-pointer"
            >
              <Play className="w-4 h-4" />
              Riprendi
            </button>
            <button
              type="button"
              disabled={isBusy}
              onClick={() => void onRestartAfterDrop()}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-white border border-gray-300 hover:bg-gray-50 disabled:opacity-50 text-gray-800 text-sm font-bold cursor-pointer"
            >
              <RotateCcw className="w-4 h-4" />
              Ricomincia da capo
            </button>
          </div>
        )}

        {tracking.status === 'read' && (
          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <p className="text-xs text-gray-500">
              {logs.length === 1 ? 'Letto 1 volta.' : `Letto ${logs.length} volte.`}
            </p>
            <button
              type="button"
              disabled={isBusy}
              onClick={() => void onStartReread()}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-sm font-bold shadow-xs cursor-pointer"
            >
              <RotateCcw className="w-4 h-4" />
              Avvia rilettura
            </button>
          </div>
        )}

        {positionMismatchNotice && (
          <div className="flex items-start gap-2 p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
            <span>{positionMismatchNotice}</span>
          </div>
        )}
      </div>

      <BookReadingHistorySections
        currentCycleNumber={tracking.current_cycle_number}
        sessions={sessions}
        hasMoreSessions={hasMoreSessions}
        isFetchingMoreSessions={isFetchingMoreSessions}
        onLoadMoreSessions={onLoadMoreSessions}
        logs={logs}
        abandonedAttempts={abandonedAttempts}
        onEditSession={onEditSession}
        onDeleteSession={onDeleteSession}
        onEditLog={onEditLog}
        onDeleteLog={onDeleteLog}
        onUpdateLogStartDate={onUpdateLogStartDate}
      />
    </div>
  );
};
