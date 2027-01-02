// src/components/admin/books/AdminBooksSagaAddVolumeBox.tsx
// Box per aggiungere un volume a una saga (cercando nel catalogo Vita oppure inserendolo manualmente).
import React, { useState } from 'react';
import { adminBooksApi, type AdminBookWorkDetailItem } from '@/api/adminBooksApi';

export interface AdminBooksSagaAddVolumeBoxProps {
  working: boolean;
  onError: (msg: string) => void;
  onLinkCatalogWork: (workId: number, position: string | null) => void;
  onAddManualVolume: (title: string, position: string | null, year: number | null) => void;
}

export const AdminBooksSagaAddVolumeBox: React.FC<AdminBooksSagaAddVolumeBoxProps> = ({
  working,
  onError,
  onLinkCatalogWork,
  onAddManualVolume,
}) => {
  const [volSearch, setVolSearch] = useState('');
  const [volResults, setVolResults] = useState<AdminBookWorkDetailItem[]>([]);
  const [manualTitle, setManualTitle] = useState('');
  const [manualPos, setManualPos] = useState('');
  const [manualYear, setManualYear] = useState('');

  const handleSearch = async () => {
    if (!volSearch.trim()) return;
    try {
      const res = await adminBooksApi.listWorks({ q: volSearch.trim(), limit: 10 });
      setVolResults(res.items);
    } catch {
      onError('Errore ricerca libri nel catalogo.');
    }
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 space-y-3">
      <div className="font-extrabold text-slate-800">Aggiungi un volume alla saga</div>
      <div className="flex gap-2">
        <input
          value={volSearch}
          onChange={(e) => setVolSearch(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && void handleSearch()}
          placeholder="Cerca un libro già in Vita da collegare..."
          className="flex-1 border border-slate-200 rounded-xl px-3 py-1.5 bg-white"
        />
        <button
          type="button"
          onClick={() => void handleSearch()}
          className="px-3 py-1.5 rounded-xl bg-slate-800 text-white font-bold cursor-pointer"
        >
          Cerca
        </button>
      </div>
      {volResults.length > 0 && (
        <div className="space-y-1 max-h-36 overflow-y-auto custom-scrollbar">
          {volResults.map((w) => (
            <div
              key={w.id}
              className="flex items-center justify-between gap-2 bg-white p-2 rounded-lg border border-slate-100"
            >
              <span className="truncate font-semibold text-slate-800">
                #{w.id} · {w.canonical_title} ({(w.authors || []).join(', ')})
              </span>
              <button
                type="button"
                disabled={working}
                onClick={() => onLinkCatalogWork(w.id, manualPos.trim() || null)}
                className="px-2.5 py-1 rounded-lg bg-blue-600 text-white font-bold shrink-0 cursor-pointer"
              >
                Collega
              </button>
            </div>
          ))}
        </div>
      )}

      <div className="pt-2 border-t border-slate-200 grid grid-cols-1 sm:grid-cols-12 gap-2">
        <input
          value={manualTitle}
          onChange={(e) => setManualTitle(e.target.value)}
          placeholder="Oppure titolo volume mancante..."
          className="sm:col-span-6 border border-slate-200 rounded-xl px-3 py-1.5 bg-white"
        />
        <input
          value={manualPos}
          onChange={(e) => setManualPos(e.target.value)}
          placeholder="N°"
          className="sm:col-span-2 border border-slate-200 rounded-xl px-2.5 py-1.5 bg-white"
        />
        <input
          type="text"
          inputMode="numeric"
          value={manualYear}
          onChange={(e) => setManualYear(e.target.value.replace(/[^0-9]/g, ''))}
          placeholder="Anno"
          className="sm:col-span-2 border border-slate-200 rounded-xl px-2.5 py-1.5 bg-white"
        />
        <button
          type="button"
          disabled={working || !manualTitle.trim()}
          onClick={() => {
            onAddManualVolume(
              manualTitle.trim(),
              manualPos.trim() || null,
              manualYear.trim() ? Number(manualYear.trim()) : null
            );
            setManualTitle('');
            setManualPos('');
            setManualYear('');
          }}
          className="sm:col-span-2 px-3 py-1.5 rounded-xl bg-emerald-600 text-white font-bold disabled:opacity-40 cursor-pointer"
        >
          Aggiungi
        </button>
      </div>
    </div>
  );
};

export default AdminBooksSagaAddVolumeBox;
