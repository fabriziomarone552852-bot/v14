// src/components/trackers/books/stats/BookStatsInfoHint.tsx
// Piccola icona ⓘ discreta per le brevi spiegazioni nelle Statistiche Libri (zero testi lunghi in pagina).
import React, { useEffect, useRef, useState } from 'react';
import { Info } from 'lucide-react';

export interface BookStatsInfoHintProps {
  text: string;
  label?: string;
}

export const BookStatsInfoHint: React.FC<BookStatsInfoHintProps> = ({
  text,
  label = 'Informazioni sul calcolo',
}) => {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', onDown);
    return () => document.removeEventListener('mousedown', onDown);
  }, [open]);

  return (
    <div ref={wrapRef} className="relative inline-flex items-center">
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          setOpen((v) => !v);
        }}
        title={text}
        aria-label={label}
        aria-expanded={open}
        className="p-0.5 rounded-full text-slate-400 hover:text-blue-600 hover:bg-blue-50 transition-colors cursor-pointer"
      >
        <Info className="w-3.5 h-3.5" />
      </button>
      {open && (
        <div
          role="tooltip"
          onClick={(e) => e.stopPropagation()}
          className="absolute right-0 top-6 z-40 w-64 rounded-xl border border-slate-200 bg-white p-3 text-xs font-medium text-slate-600 shadow-lg leading-relaxed text-left"
        >
          {text}
        </div>
      )}
    </div>
  );
};

export default BookStatsInfoHint;
