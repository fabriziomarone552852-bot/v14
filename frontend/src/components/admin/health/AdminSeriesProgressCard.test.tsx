import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { apiClient } from '@/api/client';
import {
  fetchAdminSeriesProgressStatus,
  triggerAdminSeriesProgressCheck,
  updateAdminSeriesProgressMode,
  type AdminSeriesProgressStatus,
} from '@/api/adminSeriesProgressApi';
import { AdminSeriesProgressCardView } from './AdminSeriesProgressCard';

function makeSampleStatus(overrides: Partial<AdminSeriesProgressStatus> = {}): AdminSeriesProgressStatus {
  return {
    mode: 'shadow',
    triggers: {
      total_expected: 10,
      installed_count: 10,
      enabled_count: 10,
      all_enabled: true,
      active_in_legacy_note: 'Trigger DB attivi (continuano a marcare i dirty anche in legacy)',
    },
    tracked_pairs_count: 257,
    progress_rows_count: 257,
    dirty_rows_count: 0,
    shadow_mismatches_total: 0,
    shadow_mismatches_last_7d: 0,
    shadow_skipped_total: 0,
    shadow_skipped_last_7d: 0,
    fallback_errors_total: 0,
    fallback_errors_last_7d: 0,
    last_check_run: {
      id: 4,
      trigger_source: 'nightly',
      started_at: '2026-12-21T03:15:01Z',
      finished_at: '2026-12-21T03:15:02Z',
      checked_users: 4,
      checked_series: 257,
      mismatches_fixed: 0,
      orphans_cleaned: 1,
    },
    recent_samples: [],
    promotion_checklist: [
      {
        key: 'clean_10_14_days',
        label: '10–14 giorni consecutivi con 0 differenze in shadow e 0 fallback',
        met: true,
        detail: '12 gg puliti osservati (0 eventi negli ultimi 14 gg)',
      },
      {
        key: 'newly_aired_episode',
        label: 'Almeno 1 nuovo episodio uscito per una serie seguita (ultimi 14 gg)',
        met: true,
        detail: '3 episodi usciti su serie seguite',
      },
      {
        key: 'tmdb_episode_sync',
        label: 'Almeno 1 sync TMDB su serie seguite (ultimi 14 gg)',
        met: true,
        detail: '18 serie sincronizzate con TMDB',
      },
      {
        key: 'watch_and_unwatch',
        label: 'Almeno 1 spunta visto e 1 rimozione di spunta nel periodo',
        met: true,
        detail: '24 spunte registrate negli ultimi 14 gg (verificare anche 1 rimozione)',
      },
      {
        key: 'clean_nightly_check',
        label: 'Almeno 1 controllo notturno (04:15) completato senza discrepanze',
        met: true,
        detail: '12 controlli notturni 04:15 con 0 discrepanze',
      },
    ],
    ...overrides,
  };
}

describe('AdminSeriesProgressCardView & API', () => {
  it('renders shadow mode metrics, nightly check summary, and all 5 promotion checklist items', () => {
    const html = renderToStaticMarkup(
      <AdminSeriesProgressCardView
        status={makeSampleStatus()}
        loading={false}
        actionBusy={false}
        error={null}
        feedback={null}
        pendingMode={null}
        onRefresh={() => {}}
        onRunCheckNow={() => {}}
        onRequestModeChange={() => {}}
        onCancelModeChange={() => {}}
        onConfirmModeChange={() => {}}
      />
    );

    expect(html).toContain('Modalità: SHADOW');
    expect(html).toContain('Trigger DB: 10/10 attivi');
    expect(html).toContain('257 / 257');
    expect(html).toContain('257 serie · 0 corrette · 1 orfani');
    expect((html.match(/data-testid="series-progress-checklist-item"/g) || []).length).toBe(5);
    expect(html).not.toContain('data-testid="series-progress-confirm-banner"');
  });

  it('shows inline confirmation banner for pending mode switch and explicit trigger note in legacy mode', () => {
    const confirmHtml = renderToStaticMarkup(
      <AdminSeriesProgressCardView
        status={makeSampleStatus()}
        loading={false}
        actionBusy={false}
        error={null}
        feedback={null}
        pendingMode="table"
        onRefresh={() => {}}
        onRunCheckNow={() => {}}
        onRequestModeChange={() => {}}
        onCancelModeChange={() => {}}
        onConfirmModeChange={() => {}}
      />
    );
    expect(confirmHtml).toContain('data-testid="series-progress-confirm-banner"');
    expect(confirmHtml).toContain('Confermi il passaggio da SHADOW a TABLE?');

    const legacyHtml = renderToStaticMarkup(
      <AdminSeriesProgressCardView
        status={makeSampleStatus({
          mode: 'legacy',
          shadow_skipped_last_7d: 3,
          shadow_skipped_total: 5,
          fallback_errors_total: 2,
          fallback_errors_last_7d: 1,
        })}
        loading={false}
        actionBusy={false}
        error={null}
        feedback="Modalità aggiornata"
        pendingMode={null}
        onRefresh={() => {}}
        onRunCheckNow={() => {}}
        onRequestModeChange={() => {}}
        onCancelModeChange={() => {}}
        onConfirmModeChange={() => {}}
      />
    );
    expect(legacyHtml).toContain('Modalità: LEGACY');
    expect(legacyHtml).toContain('continuano a marcare i dirty anche in legacy');
    expect(legacyHtml).toContain('1 (ultimi 7 gg)');
    expect(legacyHtml).toContain('Totale storico: 2');
    expect(legacyHtml).toContain('data-testid="series-progress-shadow-skipped"');
    expect(legacyHtml).toContain('Confronti saltati: 3 (7 gg) · 5 tot.');
  });

  it('calls the 3 Admin Series Progress endpoints with strict typed payloads', async () => {
    const sample = makeSampleStatus({ mode: 'table' });
    const getSpy = vi.spyOn(apiClient, 'get').mockResolvedValueOnce({ data: sample });
    const patchSpy = vi.spyOn(apiClient, 'patch').mockResolvedValueOnce({ data: sample });
    const postSpy = vi.spyOn(apiClient, 'post').mockResolvedValueOnce({
      data: {
        message: 'Verifica completata',
        reconciled_or_populated: 0,
        check_run: sample.last_check_run,
        status: sample,
      },
    });

    const fetched = await fetchAdminSeriesProgressStatus();
    expect(getSpy).toHaveBeenCalledWith('/admin/system/series-progress');
    expect(fetched.mode).toBe('table');

    const updated = await updateAdminSeriesProgressMode('table');
    expect(patchSpy).toHaveBeenCalledWith('/admin/system/series-progress/mode', { mode: 'table' });
    expect(updated.mode).toBe('table');

    const checkRes = await triggerAdminSeriesProgressCheck();
    expect(postSpy).toHaveBeenCalledWith('/admin/system/series-progress/check');
    expect(checkRes.message).toBe('Verifica completata');

    getSpy.mockRestore();
    patchSpy.mockRestore();
    postSpy.mockRestore();
  });
});
