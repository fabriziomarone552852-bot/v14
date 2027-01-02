// src/components/admin/books/AdminBooksCatalogTab.tsx
// Tab "Catalogo" Admin Libri: ricerca a cursore, correzione Opera/Edizioni, separazione edizione e riattivazione auto-link saga.
import React, { useCallback, useEffect, useState } from 'react';
import ConfirmDialog from '@/components/shared/dialog/ConfirmDialog';
import {
  adminBooksApi,
  type AdminBookSplitPreview,
  type AdminBookWorkDetailItem,
} from '@/api/adminBooksApi';
import { extractErrorMessage } from '@/utils/errorUtils';

export interface AdminBooksCatalogTabProps {
  searchQuery: string;
  refreshToken: number;
  onEditWork: (workId: number) => void;
  onDataChanged: () => void;
}

export const AdminBooksCatalogTab: React.FC<AdminBooksCatalogTabProps> = ({
  searchQuery,
  refreshToken,
  onEditWork,
  onDataChanged,
}) => {
  const [items, setItems] = useState<AdminBookWorkDetailItem[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [splitPreview, setSplitPreview] = useState<AdminBookSplitPreview | null>(null);
  const [splitWorking, setSplitWorking] = useState(false);

  const loadFirst = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const page = await adminBooksApi.listWorks({ q: searchQuery.trim() || undefined, limit: 20, signal });
      setItems(page.items);
      setNextCursor(page.next_cursor);
      setHasMore(page.has_more);
      setTotalCount(page.total_count);
    } catch (err: unknown) {
      if (!signal?.aborted) setError(extractErrorMessage(err, 'Errore caricamento catalogo libri.'));
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [searchQuery]);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => void loadFirst(controller.signal), 200);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadFirst, refreshToken]);

  const handleLoadMore = async () => {
    if (!hasMore || !nextCursor || loadingMore) return;
    setLoadingMore(true);
    try {
      const page = await adminBooksApi.listWorks({
        q: searchQuery.trim() || undefined,
        cursor: nextCursor,
        limit: 20,
      });
      setItems((prev) => [...prev, ...page.items]);
      setNextCursor(page.next_cursor);
      setHasMore(page.has_more);
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Errore caricamento pagina successiva.'));
    } finally {
      setLoadingMore(false);
    }
  };

  const handleToggleAutoLink = async (work: AdminBookWorkDetailItem) => {
    try {
      await adminBooksApi.setSagaAutoLinkBlocked(work.id, !work.saga_auto_link_blocked);
      setItems((prev) =>
        prev.map((w) =>
          w.id === work.id ? { ...w, saga_auto_link_blocked: !w.saga_auto_link_blocked } : w
        )
      );
      onDataChanged();
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Impossibile aggiornare il blocco saga.'));
    }
  };

  const handleRequestSplit = async (workId: number, editionId: number) => {
    setError(null);
    try {
      const prev = await adminBooksApi.previewSplit(workId, [editionId]);
      setSplitPreview(prev);
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Impossibile calcolare anteprima separazione.'));
    }
  };

  const handleConfirmSplit = async () => {
    if (!splitPreview || splitWorking) return;
    setSplitWorking(true);
    try {
      await adminBooksApi.splitEdition(splitPreview.source_work.id, splitPreview.edition_ids);
      setSplitPreview(null);
      await loadFirst();
      onDataChanged();
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Errore durante la separazione edizione.'));
    } finally {
      setSplitWorking(false);
    }
  };

  return (
    <div className="space-y-3">
      {error && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs font-semibold text-rose-700">
          {error}
        </div>
      )}

      <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs overflow-hidden">
        <div className="px-4 py-2.5 border-b border-slate-100 flex items-center justify-between text-xs text-slate-500 font-semibold">
          <span>Opere in catalogo: {totalCount}</span>
          <span>Solo metadati catalogo e conteggi (zero testi privati)</span>
        </div>

        {loading ? (
          <div className="p-10 text-center text-xs font-bold text-slate-400">Caricamento catalogo libri...</div>
        ) : items.length === 0 ? (
          <div className="p-10 text-center text-xs font-semibold text-slate-400">Nessun libro trovato.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-100 text-[11px] uppercase tracking-wider text-slate-400 font-extrabold bg-slate-50/70">
                  <th className="py-2.5 px-3"># ID</th>
                  <th className="py-2.5 px-3">Libro</th>
                  <th className="py-2.5 px-3">Edizioni</th>
                  <th className="py-2.5 px-3">Coinvolti</th>
                  <th className="py-2.5 px-3">Saga</th>
                  <th className="py-2.5 px-3 text-right">Azioni</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((w) => (
                  <tr key={w.id} className="hover:bg-slate-50/60">
                    <td className="py-3 px-3 font-mono text-slate-400">#{w.id}</td>
                    <td className="py-3 px-3">
                      <div className="flex items-center gap-3">
                        {w.default_cover_url ? (
                          <img src={w.default_cover_url} alt="" className="w-9 h-13 object-cover rounded-md border border-slate-200 shrink-0" />
                        ) : (
                          <div className="w-9 h-13 rounded-md bg-slate-100 border border-slate-200 shrink-0 flex items-center justify-center text-[10px] text-slate-400 font-bold">
                            —
                          </div>
                        )}
                        <div className="min-w-0">
                          <div className="font-bold text-slate-900 truncate max-w-xs">{w.canonical_title}</div>
                          <div className="text-[11px] text-slate-500 truncate max-w-xs">
                            {(w.authors || []).join(', ') || 'Autore n/d'}
                            {w.first_published_year ? ` · ${w.first_published_year}` : ''}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td className="py-3 px-3">
                      <div className="space-y-1">
                        <span className="inline-flex px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 font-bold">
                          {w.editions_count} {w.editions_count === 1 ? 'edizione' : 'edizioni'}
                        </span>
                        {w.editions.length > 1 && (
                          <div className="flex flex-wrap gap-1">
                            {w.editions.slice(0, 3).map((ed) => (
                              <button
                                key={ed.id}
                                type="button"
                                onClick={() => void handleRequestSplit(w.id, ed.id)}
                                className="text-[10px] font-bold text-amber-700 bg-amber-50 border border-amber-200 rounded px-1.5 py-0.5 hover:bg-amber-100 cursor-pointer"
                                title={`Separa edizione #${ed.id} in una nuova Opera`}
                              >
                                Separa #{ed.id}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    </td>
                    <td className="py-3 px-3">
                      <span className="inline-flex px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 font-bold border border-emerald-200">
                        {w.users_count} {w.users_count === 1 ? 'utente' : 'utenti'} · {w.logs_count}{' '}
                        {w.logs_count === 1 ? 'lettura' : 'letture'}
                      </span>
                    </td>
                    <td className="py-3 px-3">
                      <div className="flex flex-col gap-1 items-start">
                        {w.sagas.length > 0 ? (
                          w.sagas.map((s) => (
                            <span key={s.saga_id} className="text-[11px] font-bold text-indigo-700">
                              {s.saga_name}{s.position ? ` #${s.position}` : ''}
                            </span>
                          ))
                        ) : (
                          <span className="text-[11px] text-slate-400">Nessuna</span>
                        )}
                        {w.saga_auto_link_blocked && (
                          <button
                            type="button"
                            onClick={() => void handleToggleAutoLink(w)}
                            className="text-[10px] font-bold text-blue-600 hover:underline cursor-pointer"
                          >
                            Riattiva auto-link saga
                          </button>
                        )}
                      </div>
                    </td>
                    <td className="py-3 px-3 text-right">
                      <button
                        type="button"
                        onClick={() => onEditWork(w.id)}
                        className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-700 hover:bg-slate-50 cursor-pointer"
                      >
                        Correggi dati
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {hasMore && (
          <div className="p-3 border-t border-slate-100 text-center">
            <button
              type="button"
              disabled={loadingMore}
              onClick={() => void handleLoadMore()}
              className="px-4 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-700 hover:bg-slate-50 disabled:opacity-50 cursor-pointer"
            >
              {loadingMore ? 'Caricamento...' : 'Carica altri libri'}
            </button>
          </div>
        )}
      </div>

      <ConfirmDialog
        isOpen={Boolean(splitPreview)}
        onCancel={() => setSplitPreview(null)}
        onConfirm={() => void handleConfirmSplit()}
        title="Conferma separazione edizione"
        message={
          splitPreview
            ? `Vuoi separare l'edizione #${splitPreview.edition_ids.join(', ')} da «${splitPreview.source_work.canonical_title}» in una nuova Opera? Coinvolti: ${splitPreview.counts.users_affected} utenti, ${splitPreview.counts.logs_count} letture, ${splitPreview.counts.sessions_count} sessioni.`
            : ''
        }
        confirmText={splitWorking ? 'Separazione...' : 'Separa edizione'}
        cancelText="Annulla"
      />
    </div>
  );
};

export default AdminBooksCatalogTab;
