// src/components/admin/books/AdminBooksSourcesTab.tsx
// Tab "Fonti esterne" Admin Libri: rimuovi o aggiorna trama/copertina di una singola fonte con anteprima conteggi + conferma.
import React, { useState } from 'react';
import ConfirmDialog from '@/components/shared/dialog/ConfirmDialog';
import {
  adminBooksApi,
  type AdminBookPurgePreview,
  type AdminBookPurgeResponse,
} from '@/api/adminBooksApi';
import { extractErrorMessage } from '@/utils/errorUtils';

export const AdminBooksSourcesTab: React.FC = () => {
  const [source, setSource] = useState<'apple_books' | 'open_library'>('apple_books');
  const [action, setAction] = useState<'clear' | 'update'>('clear');
  const [targetOverview, setTargetOverview] = useState(true);
  const [targetCover, setTargetCover] = useState(true);
  const [workIdStr, setWorkIdStr] = useState('');
  const [newOverview, setNewOverview] = useState('');
  const [newCoverUrl, setNewCoverUrl] = useState('');

  const [preview, setPreview] = useState<AdminBookPurgePreview | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [result, setResult] = useState<AdminBookPurgeResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const parsedWorkId = workIdStr.trim() ? Number(workIdStr.trim()) : undefined;

  const handlePreview = async () => {
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const p = await adminBooksApi.previewPurgeSource({
        source,
        action,
        work_id: parsedWorkId,
        target_overview: targetOverview,
        target_cover: targetCover,
      });
      setPreview(p);
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Errore nel calcolo anteprima fonte.'));
    } finally {
      setLoading(false);
    }
  };

  const handleExecute = async () => {
    setConfirmOpen(false);
    setLoading(true);
    setError(null);
    try {
      const res = await adminBooksApi.executePurgeSource({
        source,
        action,
        confirm: true,
        work_id: parsedWorkId,
        target_overview: targetOverview,
        target_cover: targetCover,
        new_overview: action === 'update' ? newOverview.trim() || null : undefined,
        new_cover_url: action === 'update' ? newCoverUrl.trim() || null : undefined,
      });
      setResult(res);
      setPreview(null);
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Errore durante la pulizia contenuti fonte.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-5 space-y-4 text-xs text-left">
      <div>
        <h4 className="text-sm font-extrabold text-slate-900">Contenuti da fonti esterne</h4>
        <p className="text-slate-500 mt-0.5">
          Rimuove o aggiorna trame e copertine provenienti da una singola fonte. Non tocca mai le copertine scelte dagli utenti né i dati inseriti a mano.
        </p>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 font-semibold text-rose-700">
          {error}
        </div>
      )}

      {result && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 font-semibold text-emerald-800">
          ✓ Operazione completata su {result.distinct_works_updated} libri (trame: {result.works_overview_updated}, copertine opere: {result.works_cover_updated}, copertine edizioni: {result.editions_cover_updated}).
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <label className="flex flex-col gap-1 font-bold text-slate-700">
          Fonte
          <select value={source} onChange={(e) => setSource(e.target.value as 'apple_books' | 'open_library')} className="border border-slate-200 rounded-xl px-3 py-2 bg-slate-50 font-medium">
            <option value="apple_books">Apple Books</option>
            <option value="open_library">Open Library</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 font-bold text-slate-700">
          Azione
          <select value={action} onChange={(e) => setAction(e.target.value as 'clear' | 'update')} className="border border-slate-200 rounded-xl px-3 py-2 bg-slate-50 font-medium">
            <option value="clear">Rimuovi contenuti</option>
            <option value="update">Sostituisci con testo/URL</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 font-bold text-slate-700">
          ID Opera (facoltativo: vuoto = tutte)
          <input type="text" inputMode="numeric" value={workIdStr} onChange={(e) => setWorkIdStr(e.target.value.replace(/[^0-9]/g, ''))} placeholder="Tutte le opere" className="border border-slate-200 rounded-xl px-3 py-2 bg-slate-50 font-medium" />
        </label>
      </div>

      <div className="flex flex-wrap gap-4">
        <label className="inline-flex items-center gap-2 font-bold text-slate-700 cursor-pointer">
          <input type="checkbox" checked={targetOverview} onChange={(e) => setTargetOverview(e.target.checked)} />
          Trama
        </label>
        <label className="inline-flex items-center gap-2 font-bold text-slate-700 cursor-pointer">
          <input type="checkbox" checked={targetCover} onChange={(e) => setTargetCover(e.target.checked)} />
          Copertina
        </label>
      </div>

      {action === 'update' && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {targetOverview && (
            <label className="flex flex-col gap-1 font-bold text-slate-700">
              Nuova trama
              <textarea rows={2} value={newOverview} onChange={(e) => setNewOverview(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
            </label>
          )}
          {targetCover && (
            <label className="flex flex-col gap-1 font-bold text-slate-700">
              Nuovo URL copertina
              <input value={newCoverUrl} onChange={(e) => setNewCoverUrl(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
            </label>
          )}
        </div>
      )}

      <div className="flex items-center gap-3">
        <button
          type="button"
          disabled={loading || (!targetOverview && !targetCover)}
          onClick={() => void handlePreview()}
          className="px-4 py-2 rounded-xl bg-slate-900 text-white font-bold hover:bg-slate-800 disabled:opacity-50 cursor-pointer"
        >
          {loading ? 'Calcolo...' : 'Calcola anteprima'}
        </button>

        {preview && (
          <button
            type="button"
            disabled={loading || preview.distinct_works_affected === 0}
            onClick={() => setConfirmOpen(true)}
            className="px-4 py-2 rounded-xl bg-rose-600 text-white font-bold hover:bg-rose-700 disabled:opacity-40 cursor-pointer"
          >
            Applica su {preview.distinct_works_affected} {preview.distinct_works_affected === 1 ? 'libro' : 'libri'}
          </button>
        )}
      </div>

      {preview && (
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 font-semibold text-slate-700">
          Anteprima: <strong>{preview.distinct_works_affected}</strong> libri coinvolti
          {' '}({preview.works_overview_affected} trame, {preview.works_cover_affected} copertine opere, {preview.editions_cover_affected} copertine edizioni).
        </div>
      )}

      <ConfirmDialog
        isOpen={confirmOpen}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={() => void handleExecute()}
        title="Conferma operazione su fonte esterna"
        message={`Confermi di voler ${action === 'clear' ? 'rimuovere' : 'aggiornare'} i contenuti di ${source === 'apple_books' ? 'Apple Books' : 'Open Library'} su ${preview?.distinct_works_affected ?? 0} libri? Le scelte personali degli utenti e i dati manuali resteranno intatti.`}
        confirmText="Conferma"
        cancelText="Annulla"
        isDestructive={action === 'clear'}
      />
    </div>
  );
};

export default AdminBooksSourcesTab;
