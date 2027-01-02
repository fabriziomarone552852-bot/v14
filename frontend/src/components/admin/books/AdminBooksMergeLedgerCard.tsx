// src/components/admin/books/AdminBooksMergeLedgerCard.tsx
// Sotto-componente Registro unioni e separazioni per AdminBooksDuplicatesTab.
import React from 'react';
import type { AdminBookLedgerSummary } from '@/api/adminBooksApi';

export interface AdminBooksMergeLedgerCardProps {
  ledger: AdminBookLedgerSummary[];
  working: boolean;
  onRequestRevert: (entry: AdminBookLedgerSummary) => void;
}

export const AdminBooksMergeLedgerCard: React.FC<AdminBooksMergeLedgerCardProps> = ({
  ledger,
  working,
  onRequestRevert,
}) => (
  <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-4 space-y-3">
    <h4 className="text-sm font-extrabold text-slate-900">Registro unioni e separazioni</h4>
    {ledger.length === 0 ? (
      <p className="text-slate-400 font-semibold py-3 text-center">Nessuna operazione registrata.</p>
    ) : (
      <div className="divide-y divide-slate-100">
        {ledger.map((entry) => (
          <div key={entry.id} className="py-2.5 flex items-center justify-between gap-3">
            <div>
              <div className="font-bold text-slate-800">
                #{entry.id} · {entry.operation_type === 'split' ? 'Separazione' : 'Unione'}: Opera #
                {entry.source_work_id ?? '—'} → #{entry.target_work_id}
              </div>
              <div className="text-[11px] text-slate-500">
                {new Date(entry.performed_at).toLocaleString('it-IT')} · {entry.moved_trackings_count} librerie ·{' '}
                {entry.moved_logs_count} letture · {entry.moved_sessions_count} sessioni
              </div>
            </div>
            {entry.reverted_at ? (
              <span className="px-2.5 py-1 rounded-lg bg-slate-100 text-slate-500 font-bold">Annullata</span>
            ) : (
              <button
                type="button"
                disabled={working}
                onClick={() => onRequestRevert(entry)}
                className="px-3 py-1.5 rounded-xl border border-rose-200 bg-rose-50 text-rose-700 font-bold hover:bg-rose-100 disabled:opacity-50 cursor-pointer"
              >
                Annulla
              </button>
            )}
          </div>
        ))}
      </div>
    )}
  </div>
);

export default AdminBooksMergeLedgerCard;
