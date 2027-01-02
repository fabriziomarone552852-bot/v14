// src/components/admin/books/AdminBooksSagasTab.tsx
// Tab "Saghe" Admin Libri: rinomina, nascondi/ripristina volume, aggiungi volume (da catalogo o a mano),
// cambia numero, unisci due saghe uguali, collega/scollega libro e riattiva auto-link.
import React, { useCallback, useEffect, useState } from 'react';
import ConfirmDialog from '@/components/shared/dialog/ConfirmDialog';
import {
  adminBooksApi,
  type AdminBookSagaDetail,
  type AdminBookSagaSummaryItem,
} from '@/api/adminBooksApi';
import { extractErrorMessage } from '@/utils/errorUtils';
import { AdminBooksSagaAddVolumeBox } from './AdminBooksSagaAddVolumeBox';

export interface AdminBooksSagasTabProps {
  searchQuery: string;
  refreshToken: number;
  onDataChanged: () => void;
}

export const AdminBooksSagasTab: React.FC<AdminBooksSagasTabProps> = ({
  searchQuery,
  refreshToken,
  onDataChanged,
}) => {
  const [sagas, setSagas] = useState<AdminBookSagaSummaryItem[]>([]);
  const [selectedSagaId, setSelectedSagaId] = useState<number | null>(null);
  const [detail, setDetail] = useState<AdminBookSagaDetail | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedInline, setSavedInline] = useState<string | null>(null);

  const [renameValue, setRenameValue] = useState('');
  const [posDrafts, setPosDrafts] = useState<Record<string, string>>({});
  const [mergeSourceSagaId, setMergeSourceSagaId] = useState<number | null>(null);
  const [confirmMergeOpen, setConfirmMergeOpen] = useState(false);

  const loadSagas = useCallback(async (signal?: AbortSignal) => {
    setLoadingList(true);
    setError(null);
    try {
      const list = await adminBooksApi.listSagas(searchQuery.trim() || undefined, signal);
      setSagas(list);
      setSelectedSagaId((prev) => (prev && list.some((s) => s.id === prev) ? prev : list[0]?.id ?? null));
    } catch (err: unknown) {
      if (!signal?.aborted) setError(extractErrorMessage(err, 'Errore caricamento saghe.'));
    } finally {
      if (!signal?.aborted) setLoadingList(false);
    }
  }, [searchQuery]);

  const loadDetail = useCallback(async (sagaId: number, signal?: AbortSignal) => {
    setLoadingDetail(true);
    setError(null);
    try {
      const d = await adminBooksApi.getSagaDetail(sagaId, signal);
      setDetail(d);
      setRenameValue(d.name);
      const drafts: Record<string, string> = {};
      for (const v of d.volumes) drafts[v.item_key] = v.position ?? '';
      setPosDrafts(drafts);
    } catch (err: unknown) {
      if (!signal?.aborted) setError(extractErrorMessage(err, 'Errore caricamento dettaglio saga.'));
    } finally {
      if (!signal?.aborted) setLoadingDetail(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadSagas(controller.signal);
    return () => controller.abort();
  }, [loadSagas, refreshToken]);

  useEffect(() => {
    if (!selectedSagaId) {
      setDetail(null);
      return;
    }
    const controller = new AbortController();
    void loadDetail(selectedSagaId, controller.signal);
    return () => controller.abort();
  }, [selectedSagaId, loadDetail]);

  const applySagaPatch = async (payload: Parameters<typeof adminBooksApi.updateSaga>[1], okMsg: string) => {
    if (!detail || working) return;
    setWorking(true);
    setError(null);
    setSavedInline(null);
    try {
      await adminBooksApi.updateSaga(detail.id, payload);
      await loadDetail(detail.id);
      await loadSagas();
      onDataChanged();
      setSavedInline(okMsg);
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Errore aggiornamento saga.'));
    } finally {
      setWorking(false);
    }
  };

  const handleConfirmMergeSagas = async () => {
    if (!detail || !mergeSourceSagaId || working) return;
    setConfirmMergeOpen(false);
    setWorking(true);
    setError(null);
    try {
      await adminBooksApi.mergeSagas(detail.id, mergeSourceSagaId);
      setMergeSourceSagaId(null);
      await loadDetail(detail.id);
      await loadSagas();
      onDataChanged();
      setSavedInline('✓ Saghe unite');
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Errore unione saghe.'));
    } finally {
      setWorking(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 text-xs text-left">
      {/* Colonna Sinistra: Elenco Saghe */}
      <div className="lg:col-span-4 bg-white rounded-2xl border border-slate-200 shadow-2xs p-3 space-y-2 max-h-[680px] overflow-y-auto custom-scrollbar">
        <div className="px-1 text-[11px] font-extrabold uppercase tracking-wider text-slate-400">
          Saghe ({sagas.length})
        </div>
        {loadingList ? (
          <p className="text-slate-400 p-4 text-center">Caricamento saghe...</p>
        ) : sagas.length === 0 ? (
          <p className="text-slate-400 p-4 text-center">Nessuna saga trovata.</p>
        ) : (
          sagas.map((s) => (
            <button
              key={s.id}
              type="button"
              onClick={() => {
                setSelectedSagaId(s.id);
                setSavedInline(null);
              }}
              className={`w-full text-left p-2.5 rounded-xl border transition cursor-pointer ${
                selectedSagaId === s.id
                  ? 'border-indigo-300 bg-indigo-50/70 text-indigo-950'
                  : 'border-slate-100 hover:bg-slate-50 text-slate-800'
              }`}
            >
              <div className="font-bold truncate">{s.name}</div>
              <div className="text-[11px] text-slate-500 mt-0.5 flex items-center gap-2 flex-wrap">
                <span>{s.works_count} opere</span>
                {s.hidden_count > 0 && <span className="text-amber-700">{s.hidden_count} nascosti</span>}
                {s.added_count > 0 && <span className="text-emerald-700">+{s.added_count} aggiunti</span>}
              </div>
            </button>
          ))
        )}
      </div>

      {/* Colonna Destra: Editor Saga */}
      <div className="lg:col-span-8 bg-white rounded-2xl border border-slate-200 shadow-2xs p-4 space-y-4">
        {error && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 font-semibold text-rose-700">
            {error}
          </div>
        )}

        {!detail ? (
          <p className="text-slate-400 text-center py-10">
            {loadingDetail ? 'Caricamento saga...' : 'Seleziona una saga per gestirla.'}
          </p>
        ) : (
          <>
            {/* Rinomina + Unisci con altra saga */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2 flex-1 min-w-[220px]">
                <input
                  value={renameValue}
                  onChange={(e) => setRenameValue(e.target.value)}
                  className="flex-1 border border-slate-200 rounded-xl px-3 py-1.5 font-bold text-slate-900"
                />
                <button
                  type="button"
                  disabled={working || !renameValue.trim() || renameValue.trim() === detail.name}
                  onClick={() => void applySagaPatch({ name: renameValue.trim() }, '✓ Nome saga aggiornato')}
                  className="px-3 py-1.5 rounded-xl bg-blue-600 text-white font-bold hover:bg-blue-700 disabled:opacity-40 cursor-pointer"
                >
                  Rinomina
                </button>
              </div>
              {savedInline && <span className="text-xs font-bold text-emerald-600">{savedInline}</span>}
            </div>

            {sagas.length > 1 && (
              <div className="flex flex-wrap items-center gap-2 bg-slate-50 p-2.5 rounded-xl border border-slate-100">
                <span className="font-bold text-slate-600">Unisci un&apos;altra saga dentro questa:</span>
                <select
                  value={mergeSourceSagaId ?? ''}
                  onChange={(e) => setMergeSourceSagaId(e.target.value ? Number(e.target.value) : null)}
                  className="border border-slate-200 rounded-lg px-2.5 py-1 bg-white text-slate-700 font-semibold"
                >
                  <option value="">Scegli saga da assorbire...</option>
                  {sagas
                    .filter((s) => s.id !== detail.id)
                    .map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name} ({s.works_count} opere)
                      </option>
                    ))}
                </select>
                <button
                  type="button"
                  disabled={!mergeSourceSagaId || working}
                  onClick={() => setConfirmMergeOpen(true)}
                  className="px-3 py-1 rounded-lg bg-slate-900 text-white font-bold disabled:opacity-40 cursor-pointer"
                >
                  Unisci saghe
                </button>
              </div>
            )}

            {/* Elenco volumi (Wikidata + Catalogo + Aggiunti, inclusi i nascosti) */}
            <div className="space-y-2">
              <div className="font-extrabold text-slate-700">Volumi della saga ({detail.volumes.length})</div>
              <div className="divide-y divide-slate-100 border border-slate-100 rounded-xl overflow-hidden">
                {detail.volumes.map((v) => (
                  <div
                    key={v.item_key}
                    className={`p-2.5 flex flex-wrap items-center justify-between gap-2 ${
                      v.is_hidden ? 'bg-slate-100/80 opacity-65' : 'bg-white'
                    }`}
                  >
                    <div className="min-w-0 flex-1">
                      <div className="font-bold text-slate-900 truncate">
                        {v.title} {v.published_year ? `(${v.published_year})` : ''}
                      </div>
                      <div className="text-[11px] text-slate-500">
                        {v.origin === 'wikidata' ? 'Wikidata' : v.origin === 'manual_override' ? 'Aggiunto a mano' : 'In catalogo'}
                        {v.is_hidden ? ' · Nascosto' : ''}
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5">
                      <input
                        type="text"
                        value={posDrafts[v.item_key] ?? ''}
                        onChange={(e) => setPosDrafts((p) => ({ ...p, [v.item_key]: e.target.value }))}
                        placeholder="#"
                        className="w-14 border border-slate-200 rounded-lg px-2 py-1 text-center font-bold"
                      />
                      <button
                        type="button"
                        disabled={working}
                        onClick={() =>
                          void applySagaPatch(
                            { position_overrides: { [v.item_key]: (posDrafts[v.item_key] ?? '').trim() || null } },
                            '✓ Numero salvato'
                          )
                        }
                        className="px-2 py-1 rounded-lg border border-slate-200 bg-white font-bold text-slate-700 hover:bg-slate-50 cursor-pointer"
                      >
                        Salva #
                      </button>
                      <button
                        type="button"
                        disabled={working}
                        onClick={() =>
                          void applySagaPatch(
                            v.is_hidden ? { restore_keys: [v.item_key] } : { hide_keys: [v.item_key] },
                            v.is_hidden ? '✓ Volume ripristinato' : '✓ Volume nascosto'
                          )
                        }
                        className="px-2 py-1 rounded-lg border border-amber-200 bg-amber-50 text-amber-800 font-bold hover:bg-amber-100 cursor-pointer"
                      >
                        {v.is_hidden ? 'Ripristina' : 'Nascondi'}
                      </button>
                      {v.is_manual_added && (
                        <button
                          type="button"
                          disabled={working}
                          onClick={() => void applySagaPatch({ remove_added_key: v.item_key }, '✓ Volume rimosso')}
                          className="px-2 py-1 rounded-lg border border-rose-200 bg-rose-50 text-rose-700 font-bold cursor-pointer"
                        >
                          Rimuovi
                        </button>
                      )}
                      {v.work_id && !v.is_manual_added && (
                        <button
                          type="button"
                          disabled={working}
                          onClick={() => void applySagaPatch({ unlink_work_id: v.work_id! }, '✓ Opera scollegata')}
                          className="px-2 py-1 rounded-lg border border-rose-200 bg-rose-50 text-rose-700 font-bold cursor-pointer"
                        >
                          Scollega
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <AdminBooksSagaAddVolumeBox
              working={working}
              onError={setError}
              onLinkCatalogWork={(workId, pos) =>
                void applySagaPatch({ link_work_id: workId, link_position: pos }, '✓ Libro collegato alla saga')
              }
              onAddManualVolume={(title, pos, year) =>
                void applySagaPatch(
                  { add_volume: { title, position: pos, published_year: year } },
                  '✓ Volume aggiunto'
                )
              }
            />
          </>
        )}
      </div>

      <ConfirmDialog
        isOpen={confirmMergeOpen}
        onCancel={() => setConfirmMergeOpen(false)}
        onConfirm={() => void handleConfirmMergeSagas()}
        title="Conferma unione saghe"
        message="Vuoi unire la saga selezionata dentro questa saga? Tutti i libri collegati e le correzioni verranno spostati senza duplicati."
        confirmText="Unisci saghe"
        cancelText="Annulla"
      />
    </div>
  );
};

export default AdminBooksSagasTab;
