// src/components/admin/books/AdminBooksDuplicatesTab.tsx
// Tab "Possibili doppioni" Admin Libri:
// - Proposte con due copertine e dati a confronto ("Unisci" scegliendo quale resta / "Sono libri diversi")
// - Unione manuale cercando due libri
// - Registro unioni/separazioni con "Annulla", anteprima con soli conteggi e protezione doppio clic.
import React, { useCallback, useEffect, useState } from 'react';
import ConfirmDialog from '@/components/shared/dialog/ConfirmDialog';
import AdminBooksMergeLedgerCard from './AdminBooksMergeLedgerCard';
import {
  adminBooksApi,
  type AdminBookLedgerSummary,
  type AdminBookMergePreview,
  type AdminBookMergeProposalItem,
  type AdminBookWorkDetailItem,
} from '@/api/adminBooksApi';
import { extractErrorMessage } from '@/utils/errorUtils';

export interface AdminBooksDuplicatesTabProps {
  refreshToken: number;
  initialManualMerge?: { sourceWorkId: number; targetWorkId: number } | null;
  onClearInitialManualMerge?: () => void;
  onDataChanged: () => void;
}

export const AdminBooksDuplicatesTab: React.FC<AdminBooksDuplicatesTabProps> = ({
  refreshToken,
  initialManualMerge,
  onClearInitialManualMerge,
  onDataChanged,
}) => {
  const [proposals, setProposals] = useState<AdminBookMergeProposalItem[]>([]);
  const [ledger, setLedger] = useState<AdminBookLedgerSummary[]>([]);
  const [selectedTargetByProp, setSelectedTargetByProp] = useState<Record<number, number>>({});
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Unione manuale
  const [manualQuery, setManualQuery] = useState('');
  const [manualResults, setManualResults] = useState<AdminBookWorkDetailItem[]>([]);
  const [manualSourceId, setManualSourceId] = useState<number | null>(null);
  const [manualTargetId, setManualTargetId] = useState<number | null>(null);

  // Conferme
  const [pendingMerge, setPendingMerge] = useState<{
    proposalId?: number;
    preview: AdminBookMergePreview;
  } | null>(null);
  const [pendingRevert, setPendingRevert] = useState<AdminBookLedgerSummary | null>(null);

  const loadAll = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const [propsPage, ledPage] = await Promise.all([
        adminBooksApi.listProposals({ status: 'pending', limit: 30, signal }),
        adminBooksApi.listLedger({ limit: 25, signal }),
      ]);
      setProposals(propsPage.items);
      setLedger(ledPage.items);
      const defaults: Record<number, number> = {};
      for (const p of propsPage.items) defaults[p.id] = p.left_work_id;
      setSelectedTargetByProp(defaults);
    } catch (err: unknown) {
      if (!signal?.aborted) setError(extractErrorMessage(err, 'Errore caricamento doppioni e registro.'));
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadAll(controller.signal);
    return () => controller.abort();
  }, [loadAll, refreshToken]);

  useEffect(() => {
    if (!initialManualMerge) return;
    setManualSourceId(initialManualMerge.sourceWorkId);
    setManualTargetId(initialManualMerge.targetWorkId);
    void (async () => {
      try {
        const preview = await adminBooksApi.previewMerge(
          initialManualMerge.sourceWorkId,
          initialManualMerge.targetWorkId
        );
        setPendingMerge({ preview });
      } catch (err: unknown) {
        setError(extractErrorMessage(err, 'Impossibile aprire anteprima unione.'));
      } finally {
        onClearInitialManualMerge?.();
      }
    })();
  }, [initialManualMerge, onClearInitialManualMerge]);

  const handleSearchManual = async () => {
    if (!manualQuery.trim()) return;
    setError(null);
    try {
      const page = await adminBooksApi.listWorks({ q: manualQuery.trim(), limit: 15 });
      setManualResults(page.items);
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Errore ricerca libri per unione manuale.'));
    }
  };

  const handleOpenProposalMergePreview = async (p: AdminBookMergeProposalItem) => {
    if (working) return;
    const targetId = selectedTargetByProp[p.id] ?? p.left_work_id;
    const sourceId = targetId === p.left_work_id ? p.right_work_id : p.left_work_id;
    setError(null);
    try {
      const preview = await adminBooksApi.previewMerge(sourceId, targetId);
      setPendingMerge({ proposalId: p.id, preview });
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Errore nel calcolo anteprima unione.'));
    }
  };

  const handleOpenManualMergePreview = async () => {
    if (!manualSourceId || !manualTargetId || manualSourceId === manualTargetId || working) return;
    setError(null);
    try {
      const preview = await adminBooksApi.previewMerge(manualSourceId, manualTargetId);
      setPendingMerge({ preview });
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Errore nel calcolo anteprima unione manuale.'));
    }
  };

  const handleConfirmMerge = async () => {
    if (!pendingMerge || working) return;
    setWorking(true);
    setError(null);
    try {
      if (pendingMerge.proposalId) {
        await adminBooksApi.approveProposal(pendingMerge.proposalId, pendingMerge.preview.target_work.id);
      } else {
        await adminBooksApi.mergeWorks(pendingMerge.preview.source_work.id, pendingMerge.preview.target_work.id);
      }
      setPendingMerge(null);
      setManualSourceId(null);
      setManualTargetId(null);
      await loadAll();
      onDataChanged();
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Errore durante l\'unione dei libri.'));
    } finally {
      setWorking(false);
    }
  };

  const handleDismiss = async (proposalId: number) => {
    if (working) return;
    setWorking(true);
    setError(null);
    try {
      await adminBooksApi.dismissProposal(proposalId);
      await loadAll();
      onDataChanged();
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Errore durante il rifiuto della proposta.'));
    } finally {
      setWorking(false);
    }
  };

  const handleConfirmRevert = async () => {
    if (!pendingRevert || working) return;
    setWorking(true);
    setError(null);
    try {
      await adminBooksApi.revertLedger(pendingRevert.id);
      setPendingRevert(null);
      await loadAll();
      onDataChanged();
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Impossibile annullare questa operazione.'));
    } finally {
      setWorking(false);
    }
  };

  return (
    <div className="space-y-5 text-xs text-left">
      {error && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 font-semibold text-rose-700">
          {error}
        </div>
      )}

      {/* 1. Proposte di unione pendenti */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-4 space-y-3">
        <h4 className="text-sm font-extrabold text-slate-900">
          Proposte di possibili doppioni ({proposals.length})
        </h4>
        {loading ? (
          <p className="text-slate-400 font-semibold py-4 text-center">Caricamento proposte...</p>
        ) : proposals.length === 0 ? (
          <p className="text-slate-400 font-semibold py-4 text-center">Nessuna proposta in attesa.</p>
        ) : (
          <div className="space-y-3">
            {proposals.map((p) => {
              const targetId = selectedTargetByProp[p.id] ?? p.left_work_id;
              return (
                <div key={p.id} className="rounded-xl border border-slate-200 p-3.5 bg-slate-50/50 space-y-3">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {[p.left_work, p.right_work].map((side, idx) => {
                      const wid = idx === 0 ? p.left_work_id : p.right_work_id;
                      const isTarget = targetId === wid;
                      return (
                        <label
                          key={wid}
                          className={`flex items-center gap-3 p-2.5 rounded-xl border cursor-pointer transition ${
                            isTarget ? 'border-blue-500 bg-blue-50/60' : 'border-slate-200 bg-white'
                          }`}
                        >
                          <input
                            type="radio"
                            name={`target-${p.id}`}
                            checked={isTarget}
                            onChange={() => setSelectedTargetByProp((prev) => ({ ...prev, [p.id]: wid }))}
                          />
                          {side?.default_cover_url ? (
                            <img src={side.default_cover_url} alt="" className="w-10 h-14 object-cover rounded border border-slate-200 shrink-0" />
                          ) : (
                            <div className="w-10 h-14 rounded bg-slate-100 border border-slate-200 shrink-0 flex items-center justify-center text-[10px] text-slate-400">—</div>
                          )}
                          <div className="min-w-0 flex-1">
                            <div className="font-bold text-slate-900 truncate">
                              #{wid} · {side?.canonical_title ?? 'Opera'}
                            </div>
                            <div className="text-[11px] text-slate-500 truncate">
                              {(side?.authors || []).join(', ') || 'Autore n/d'}
                              {side?.first_published_year ? ` · ${side.first_published_year}` : ''}
                              {side ? ` · ${side.editions_count} ed.` : ''}
                            </div>
                            {isTarget && (
                              <span className="inline-block mt-1 text-[10px] font-extrabold text-blue-700">
                                Libro che resta
                              </span>
                            )}
                          </div>
                        </label>
                      );
                    })}
                  </div>
                  <div className="flex items-center justify-end gap-2">
                    <button
                      type="button"
                      disabled={working}
                      onClick={() => void handleDismiss(p.id)}
                      className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white font-bold text-slate-700 hover:bg-slate-50 cursor-pointer"
                    >
                      Sono libri diversi
                    </button>
                    <button
                      type="button"
                      disabled={working}
                      onClick={() => void handleOpenProposalMergePreview(p)}
                      className="px-3.5 py-1.5 rounded-xl bg-blue-600 text-white font-bold hover:bg-blue-700 disabled:opacity-50 cursor-pointer"
                    >
                      Unisci
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* 2. Unione manuale */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-4 space-y-3">
        <h4 className="text-sm font-extrabold text-slate-900">Unione manuale di due libri</h4>
        <div className="flex gap-2">
          <input
            value={manualQuery}
            onChange={(e) => setManualQuery(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && void handleSearchManual()}
            placeholder="Cerca per titolo, autore o ISBN..."
            className="flex-1 border border-slate-200 rounded-xl px-3 py-2 bg-slate-50"
          />
          <button
            type="button"
            onClick={() => void handleSearchManual()}
            className="px-4 py-2 rounded-xl bg-slate-900 text-white font-bold hover:bg-slate-800 cursor-pointer"
          >
            Cerca
          </button>
        </div>
        {manualResults.length > 0 && (
          <div className="space-y-1.5 max-h-56 overflow-y-auto custom-scrollbar">
            {manualResults.map((w) => (
              <div key={w.id} className="flex items-center justify-between gap-2 p-2 rounded-xl border border-slate-100 bg-slate-50/70">
                <span className="font-bold text-slate-800 truncate">
                  #{w.id} · {w.canonical_title} ({(w.authors || []).join(', ')})
                </span>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => setManualSourceId(w.id)}
                    className={`px-2 py-1 rounded-lg font-bold cursor-pointer ${
                      manualSourceId === w.id ? 'bg-amber-600 text-white' : 'bg-white border border-slate-200 text-slate-700'
                    }`}
                  >
                    Da unire (sparisce)
                  </button>
                  <button
                    type="button"
                    onClick={() => setManualTargetId(w.id)}
                    className={`px-2 py-1 rounded-lg font-bold cursor-pointer ${
                      manualTargetId === w.id ? 'bg-blue-600 text-white' : 'bg-white border border-slate-200 text-slate-700'
                    }`}
                  >
                    Resta
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
        <div className="flex items-center justify-between pt-1">
          <span className="text-slate-500">
            Da unire: <strong>{manualSourceId ? `#${manualSourceId}` : '—'}</strong> → Resta:{' '}
            <strong>{manualTargetId ? `#${manualTargetId}` : '—'}</strong>
          </span>
          <button
            type="button"
            disabled={!manualSourceId || !manualTargetId || manualSourceId === manualTargetId || working}
            onClick={() => void handleOpenManualMergePreview()}
            className="px-3.5 py-1.5 rounded-xl bg-blue-600 text-white font-bold hover:bg-blue-700 disabled:opacity-40 cursor-pointer"
          >
            Anteprima unione
          </button>
        </div>
      </div>

      <AdminBooksMergeLedgerCard ledger={ledger} working={working} onRequestRevert={setPendingRevert} />

      <ConfirmDialog
        isOpen={Boolean(pendingMerge)}
        onCancel={() => setPendingMerge(null)}
        onConfirm={() => void handleConfirmMerge()}
        title="Conferma unione libri"
        message={
          pendingMerge
            ? `Unire «${pendingMerge.preview.source_work.canonical_title}» (#${pendingMerge.preview.source_work.id}) dentro «${pendingMerge.preview.target_work.canonical_title}» (#${pendingMerge.preview.target_work.id})? Coinvolti: ${pendingMerge.preview.counts.users_affected} utenti (${pendingMerge.preview.counts.overlapping_users} in comune), ${pendingMerge.preview.counts.editions_count} edizioni, ${pendingMerge.preview.counts.logs_count} letture, ${pendingMerge.preview.counts.sessions_count} sessioni, ${pendingMerge.preview.counts.quotes_count} citazioni.`
            : ''
        }
        confirmText={working ? 'Unione...' : 'Conferma unione'}
        cancelText="Annulla"
      />

      <ConfirmDialog
        isOpen={Boolean(pendingRevert)}
        onCancel={() => setPendingRevert(null)}
        onConfirm={() => void handleConfirmRevert()}
        title="Conferma annullamento"
        message={
          pendingRevert
            ? `Vuoi annullare l'operazione #${pendingRevert.id}? Tutti i dati creati o modificati dopo l'operazione verranno conservati.`
            : ''
        }
        confirmText={working ? 'Annullamento...' : 'Annulla operazione'}
        cancelText="Chiudi"
        isDestructive
      />
    </div>
  );
};

export default AdminBooksDuplicatesTab;
