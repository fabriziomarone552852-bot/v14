// src/components/admin/health/AdminSeriesProgressCard.tsx
import React from 'react';
import type { AdminSeriesProgressStatus, SeriesProgressMode } from '@/api/adminSeriesProgressApi';
import { useAdminSeriesProgress } from './useAdminSeriesProgress';

export const SERIES_PROGRESS_MODE_LABELS: Record<
  SeriesProgressMode,
  { title: string; badge: string; desc: string }
> = {
  shadow: {
    title: 'Shadow (Confronto Sicuro)',
    badge: 'bg-amber-100 text-amber-800 border-amber-200',
    desc: 'Risponde col calcolo v15.9.10 e verifica in parallelo la tabella user_series_progress a now_utc condiviso.',
  },
  table: {
    title: 'Table O(1) (Veloce + Fallback)',
    badge: 'bg-emerald-100 text-emerald-800 border-emerald-200',
    desc: 'Legge direttamente user_series_progress in O(1), con fallback automatico a v15.9.10 in caso di qualsiasi errore.',
  },
  legacy: {
    title: 'Legacy v15.9.10',
    badge: 'bg-slate-100 text-slate-700 border-slate-200',
    desc: 'Usa solo il calcolo completo sugli episodi (i trigger DB restano attivi per mantenere aggiornati i dirty).',
  },
};

function formatIsoShort(iso: string | null | undefined): string {
  if (!iso) return 'Mai eseguito';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString('it-IT', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export interface AdminSeriesProgressCardViewProps {
  status: AdminSeriesProgressStatus | null;
  loading: boolean;
  actionBusy: boolean;
  error: string | null;
  feedback: string | null;
  pendingMode: SeriesProgressMode | null;
  onRefresh: () => void;
  onRunCheckNow: () => void;
  onRequestModeChange: (mode: SeriesProgressMode) => void;
  onCancelModeChange: () => void;
  onConfirmModeChange: () => void;
}

export const AdminSeriesProgressCardView: React.FC<AdminSeriesProgressCardViewProps> = ({
  status,
  loading,
  actionBusy,
  error,
  feedback,
  pendingMode,
  onRefresh,
  onRunCheckNow,
  onRequestModeChange,
  onCancelModeChange,
  onConfirmModeChange,
}) => {
  const currentModeInfo = status ? SERIES_PROGRESS_MODE_LABELS[status.mode] : null;
  const lastRun = status?.last_check_run ?? null;

  return (
    <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h4 className="text-sm font-extrabold text-slate-900">📺 Progressi Serie TV (user_series_progress)</h4>
            {status && currentModeInfo && (
              <span
                data-testid="series-progress-mode-badge"
                className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${currentModeInfo.badge}`}
              >
                Modalità: {status.mode.toUpperCase()}
              </span>
            )}
            {status && (
              <span
                data-testid="series-progress-triggers-badge"
                className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
                  status.triggers.all_enabled
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                    : 'border-rose-200 bg-rose-50 text-rose-700'
                }`}
              >
                Trigger DB: {status.triggers.enabled_count}/{status.triggers.total_expected} attivi
              </span>
            )}
          </div>
          <p className="text-xs text-slate-500">
            {currentModeInfo ? currentModeInfo.desc : 'Caricamento stato tabella progressi e trigger...'}
            {status && status.mode === 'legacy' && ` — ${status.triggers.active_in_legacy_note}.`}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onRunCheckNow}
            disabled={actionBusy || loading}
            className="rounded-xl bg-indigo-600 px-3 py-1.5 text-xs font-bold text-white shadow-xs hover:bg-indigo-700 transition disabled:opacity-50 cursor-pointer"
          >
            {actionBusy ? 'Operazione...' : '⚡ Popola / Verifica Ora'}
          </button>
          <button
            type="button"
            onClick={onRefresh}
            disabled={loading || actionBusy}
            className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-bold text-slate-700 hover:bg-slate-50 transition disabled:opacity-50 cursor-pointer"
          >
            {loading ? '...' : '🔄 Aggiorna'}
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-3 text-xs font-semibold text-rose-800">
          ❌ {error}
        </div>
      )}

      {feedback && (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-3 text-xs font-semibold text-emerald-800">
          ✅ {feedback}
        </div>
      )}

      {status && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            <div className="rounded-2xl border border-slate-100 bg-slate-50 p-3 space-y-1">
              <span className="text-[11px] font-bold uppercase text-slate-500">Copertura Tabella</span>
              <div className="text-base font-extrabold text-slate-900">
                {status.progress_rows_count} / {status.tracked_pairs_count}
              </div>
              <div className="text-[11px] text-slate-600">Dirty in coda: {status.dirty_rows_count}</div>
            </div>

            <div className="rounded-2xl border border-slate-100 bg-slate-50 p-3 space-y-1">
              <span className="text-[11px] font-bold uppercase text-slate-500">Differenze in Shadow</span>
              <div
                className={`text-base font-extrabold ${
                  status.shadow_mismatches_last_7d === 0 ? 'text-emerald-700' : 'text-amber-700'
                }`}
              >
                {status.shadow_mismatches_last_7d} (ultimi 7 gg)
              </div>
              <div className="text-[11px] text-slate-600">Totale storico (30 gg): {status.shadow_mismatches_total}</div>
              <div
                data-testid="series-progress-shadow-skipped"
                className="text-[11px] text-slate-500"
              >
                Confronti saltati: {status.shadow_skipped_last_7d} (7 gg) · {status.shadow_skipped_total} tot.
              </div>
            </div>

            <div className="rounded-2xl border border-slate-100 bg-slate-50 p-3 space-y-1">
              <span className="text-[11px] font-bold uppercase text-slate-500">Fallback / Errori</span>
              <div
                className={`text-base font-extrabold ${
                  status.fallback_errors_last_7d === 0 ? 'text-emerald-700' : 'text-rose-700'
                }`}
              >
                {status.fallback_errors_last_7d} (ultimi 7 gg)
              </div>
              <div className="text-[11px] text-slate-600">Totale storico: {status.fallback_errors_total}</div>
            </div>

            <div className="rounded-2xl border border-slate-100 bg-slate-50 p-3 space-y-1">
              <span className="text-[11px] font-bold uppercase text-slate-500">Ultimo Controllo (04:15 / Manuale)</span>
              <div className="text-xs font-extrabold text-slate-900">
                {lastRun ? `${formatIsoShort(lastRun.finished_at)} (${lastRun.trigger_source})` : 'Nessun controllo'}
              </div>
              <div className="text-[11px] text-slate-600">
                {lastRun
                  ? `${lastRun.checked_series} serie · ${lastRun.mismatches_fixed} corrette · ${lastRun.orphans_cleaned} orfani`
                  : 'Premi "Popola / Verifica Ora"'}
              </div>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-100 bg-slate-50/70 p-3.5 space-y-2">
            <div className="text-xs font-extrabold text-slate-800">
              Checklist passaggio Shadow → Table (criteri di promozione)
            </div>
            <ul className="space-y-1.5 text-xs">
              {status.promotion_checklist.map((item) => (
                <li
                  key={item.key}
                  data-testid="series-progress-checklist-item"
                  className="flex flex-wrap items-baseline justify-between gap-2"
                >
                  <span className="font-medium text-slate-800">
                    {item.met ? '🟢' : '🟡'} {item.label}
                  </span>
                  <span className="font-mono text-[11px] text-slate-500">{item.detail}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
            <span className="text-xs font-bold text-slate-700">Cambia modalità runtime (senza deploy):</span>
            <div className="flex flex-wrap gap-2">
              {(['shadow', 'table', 'legacy'] as const).map((m) => {
                const isActive = status.mode === m;
                return (
                  <button
                    key={m}
                    type="button"
                    disabled={isActive || actionBusy}
                    onClick={() => onRequestModeChange(m)}
                    className={`rounded-xl border px-3 py-1.5 text-xs font-bold transition cursor-pointer disabled:cursor-default ${
                      isActive
                        ? 'border-indigo-600 bg-indigo-50 text-indigo-700'
                        : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                    }`}
                  >
                    {m.toUpperCase()}
                  </button>
                );
              })}
            </div>
          </div>

          {pendingMode && (
            <div
              data-testid="series-progress-confirm-banner"
              className="rounded-2xl border border-amber-300 bg-amber-50 p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs"
            >
              <div className="space-y-0.5 text-amber-950">
                <div className="font-extrabold">
                  Confermi il passaggio da {status.mode.toUpperCase()} a {pendingMode.toUpperCase()}?
                </div>
                <div className="text-amber-800">{SERIES_PROGRESS_MODE_LABELS[pendingMode].desc}</div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={onCancelModeChange}
                  disabled={actionBusy}
                  className="rounded-xl border border-amber-300 bg-white px-3 py-1.5 font-bold text-slate-700 hover:bg-slate-50 cursor-pointer"
                >
                  Annulla
                </button>
                <button
                  type="button"
                  onClick={onConfirmModeChange}
                  disabled={actionBusy}
                  className="rounded-xl bg-amber-600 px-3 py-1.5 font-bold text-white hover:bg-amber-700 cursor-pointer disabled:opacity-50"
                >
                  Conferma {pendingMode.toUpperCase()}
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
};

export const AdminSeriesProgressCard: React.FC = () => {
  const state = useAdminSeriesProgress();
  return (
    <AdminSeriesProgressCardView
      status={state.status}
      loading={state.loading}
      actionBusy={state.actionBusy}
      error={state.error}
      feedback={state.feedback}
      pendingMode={state.pendingMode}
      onRefresh={() => void state.loadStatus()}
      onRunCheckNow={() => void state.runCheckNow()}
      onRequestModeChange={state.requestModeChange}
      onCancelModeChange={state.cancelModeChange}
      onConfirmModeChange={() => void state.confirmModeChange()}
    />
  );
};

export default AdminSeriesProgressCard;
