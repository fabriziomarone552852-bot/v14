// src/components/admin/books/AdminBookEditionFormFields.tsx
// Sotto-componente campi form Edizione per AdminBookEditModal (solo SuperUser).
import React from 'react';
import type { AdminBookEditionItem } from '@/api/adminBooksApi';

const cleanIntInput = (raw: string): string => raw.replace(/[^0-9]/g, '');

export interface AdminBookEditionFormFieldsProps {
  editions: AdminBookEditionItem[];
  selectedEdId: number | null;
  activeEdition: AdminBookEditionItem | null;
  onSelectEdition: (edition: AdminBookEditionItem | null) => void;
  edTitle: string;
  setEdTitle: (v: string) => void;
  edPublisher: string;
  setEdPublisher: (v: string) => void;
  edLanguage: string;
  setEdLanguage: (v: string) => void;
  edFormat: 'paper' | 'ebook' | 'audiobook';
  setEdFormat: (v: 'paper' | 'ebook' | 'audiobook') => void;
  edBinding: string;
  setEdBinding: (v: string) => void;
  edIsbn13: string;
  setEdIsbn13: (v: string) => void;
  edYear: string;
  setEdYear: (v: string) => void;
  edPages: string;
  setEdPages: (v: string) => void;
  edDuration: string;
  setEdDuration: (v: string) => void;
  edCoverUrl: string;
  setEdCoverUrl: (v: string) => void;
}

export const AdminBookEditionFormFields: React.FC<AdminBookEditionFormFieldsProps> = ({
  editions,
  selectedEdId,
  activeEdition,
  onSelectEdition,
  edTitle,
  setEdTitle,
  edPublisher,
  setEdPublisher,
  edLanguage,
  setEdLanguage,
  edFormat,
  setEdFormat,
  edBinding,
  setEdBinding,
  edIsbn13,
  setEdIsbn13,
  edYear,
  setEdYear,
  edPages,
  setEdPages,
  edDuration,
  setEdDuration,
  edCoverUrl,
  setEdCoverUrl,
}) => (
  <div className="space-y-3 text-xs">
    {editions.length > 0 && (
      <select
        value={selectedEdId ?? ''}
        onChange={(e) => {
          const found = editions.find((x) => x.id === Number(e.target.value)) ?? null;
          onSelectEdition(found);
        }}
        className="w-full border border-slate-200 rounded-xl px-3 py-2 bg-slate-50 font-bold text-slate-800"
      >
        {editions.map((ed) => (
          <option key={ed.id} value={ed.id}>
            #{ed.id} · {ed.format} · {(ed.language || '?').toUpperCase()} · {ed.publisher || 'Editore n/d'} ·{' '}
            {ed.isbn_13 || 'senza ISBN'}
          </option>
        ))}
      </select>
    )}
    {activeEdition && (
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <label className="sm:col-span-2 flex flex-col gap-1 font-bold text-slate-700">
          Titolo edizione *
          <input value={edTitle} onChange={(e) => setEdTitle(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
        </label>
        <label className="flex flex-col gap-1 font-bold text-slate-700">
          Editore
          <input value={edPublisher} onChange={(e) => setEdPublisher(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
        </label>
        <label className="flex flex-col gap-1 font-bold text-slate-700">
          Lingua (es. it, en)
          <input value={edLanguage} onChange={(e) => setEdLanguage(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
        </label>
        <label className="flex flex-col gap-1 font-bold text-slate-700">
          Formato
          <select value={edFormat} onChange={(e) => setEdFormat(e.target.value as 'paper' | 'ebook' | 'audiobook')} className="border border-slate-200 rounded-xl px-3 py-2 font-medium bg-white">
            <option value="paper">Carta</option>
            <option value="ebook">eBook</option>
            <option value="audiobook">Audiolibro</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 font-bold text-slate-700">
          Rilegatura (facoltativa)
          <input value={edBinding} onChange={(e) => setEdBinding(e.target.value)} placeholder="paperback / hardcover" className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
        </label>
        <label className="flex flex-col gap-1 font-bold text-slate-700">
          ISBN (10 o 13)
          <input value={edIsbn13} onChange={(e) => setEdIsbn13(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
        </label>
        <label className="flex flex-col gap-1 font-bold text-slate-700">
          Anno edizione
          <input type="text" inputMode="numeric" value={edYear} onChange={(e) => setEdYear(cleanIntInput(e.target.value))} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
        </label>
        <label className="flex flex-col gap-1 font-bold text-slate-700">
          Pagine
          <input type="text" inputMode="numeric" value={edPages} onChange={(e) => setEdPages(cleanIntInput(e.target.value))} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
        </label>
        <label className="flex flex-col gap-1 font-bold text-slate-700">
          Durata audiolibro (minuti)
          <input type="text" inputMode="numeric" value={edDuration} onChange={(e) => setEdDuration(cleanIntInput(e.target.value))} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
        </label>
        <label className="sm:col-span-2 flex flex-col gap-1 font-bold text-slate-700">
          URL copertina edizione
          <input value={edCoverUrl} onChange={(e) => setEdCoverUrl(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
        </label>
      </div>
    )}
  </div>
);

export default AdminBookEditionFormFields;
