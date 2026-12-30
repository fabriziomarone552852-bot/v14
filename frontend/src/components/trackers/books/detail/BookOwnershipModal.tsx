// src/components/trackers/books/detail/BookOwnershipModal.tsx
// Modale "Segna come posseduto" / "Rimuovi da posseduti" multi-formato (Carta, eBook, Audiolibro anche insieme).
import React, { useEffect, useState } from 'react';
import { BookOpen, Check, Headphones, Tablet } from 'lucide-react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import { parseDecimalValue, sanitizeDecimalString } from '@/utils/decimalUtils';
import {
  BOOK_FORMAT_OPTIONS,
  type BookFormat,
  type BookOwnershipItem,
} from '@/types/books';
import type { BookOwnershipUpsertRequest } from '@/types/bookSocial';

export interface BookOwnershipModalProps {
  isOpen: boolean;
  onClose: () => void;
  workId: number;
  bookTitle: string;
  ownerships: ReadonlyArray<BookOwnershipItem>;
  onUpsertOwnership: (workId: number, payload: BookOwnershipUpsertRequest) => Promise<unknown>;
  onDeleteOwnership: (workId: number, ownedFormat: BookFormat) => Promise<unknown>;
}

interface FormatState {
  selected: boolean;
  copiesStr: string;
}

const FORMAT_ICONS: Record<BookFormat, React.ReactNode> = {
  paper: <BookOpen className="w-4 h-4" />,
  ebook: <Tablet className="w-4 h-4" />,
  audiobook: <Headphones className="w-4 h-4" />,
};

export const BookOwnershipModal: React.FC<BookOwnershipModalProps> = ({
  isOpen,
  onClose,
  workId,
  bookTitle,
  ownerships,
  onUpsertOwnership,
  onDeleteOwnership,
}) => {
  const [formatsState, setFormatsState] = useState<Record<BookFormat, FormatState>>({
    paper: { selected: false, copiesStr: '1' },
    ebook: { selected: false, copiesStr: '1' },
    audiobook: { selected: false, copiesStr: '1' },
  });
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    const byFmt = new Map<string, BookOwnershipItem>();
    for (const item of ownerships) byFmt.set(item.owned_format, item);

    const build = (fmt: BookFormat): FormatState => {
      const existing = byFmt.get(fmt);
      return {
        selected: Boolean(existing),
        copiesStr: String(existing?.copies_count ?? 1),
      };
    };
    setFormatsState({
      paper: build('paper'),
      ebook: build('ebook'),
      audiobook: build('audiobook'),
    });
    setError(null);
  }, [isOpen, ownerships]);

  const toggleFormat = (fmt: BookFormat) => {
    setFormatsState((prev) => ({
      ...prev,
      [fmt]: { ...prev[fmt], selected: !prev[fmt].selected },
    }));
  };

  const setCopies = (fmt: BookFormat, raw: string) => {
    setFormatsState((prev) => ({
      ...prev,
      [fmt]: { ...prev[fmt], copiesStr: sanitizeDecimalString(raw) },
    }));
  };

  const handleSave = async () => {
    setError(null);
    const existingByFmt = new Map<string, BookOwnershipItem>();
    for (const item of ownerships) existingByFmt.set(item.owned_format, item);

    const toUpsert: Array<{ fmt: BookFormat; copies: number }> = [];
    const toDelete: BookFormat[] = [];

    for (const opt of BOOK_FORMAT_OPTIONS) {
      const fmt = opt.value;
      const st = formatsState[fmt];
      const existing = existingByFmt.get(fmt);
      if (st.selected) {
        const parsed = parseDecimalValue(st.copiesStr);
        const copies = parsed !== null && Number.isFinite(parsed) ? Math.max(1, Math.round(parsed)) : 1;
        if (!existing || existing.copies_count !== copies) {
          toUpsert.push({ fmt, copies });
        }
      } else if (existing) {
        toDelete.push(fmt);
      }
    }

    setIsSaving(true);
    try {
      for (const item of toUpsert) {
        await onUpsertOwnership(workId, {
          owned_format: item.fmt,
          copies_count: item.copies,
        });
      }
      for (const fmt of toDelete) {
        await onDeleteOwnership(workId, fmt);
      }
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Impossibile aggiornare i formati posseduti.');
    } finally {
      setIsSaving(false);
    }
  };

  const anySelected = Object.values(formatsState).some((s) => s.selected);

  return (
    <BaseModal
      isOpen={isOpen}
      onClose={onClose}
      title={ownerships.length > 0 ? 'Formati posseduti' : 'Segna come posseduto'}
      maxWidthClass="max-w-md"
      zIndexClass="z-[10050]"
      onConfirm={() => void handleSave()}
      confirmText={isSaving ? 'Salvataggio...' : anySelected ? 'Salva possesso' : 'Rimuovi da posseduti'}
      isLoading={isSaving}
    >
      <div className="space-y-4">
        <p className="text-xs text-gray-500">
          Scegli quali formati possiedi per <strong className="text-gray-800">{bookTitle}</strong>. Puoi
          selezionarne anche più di uno insieme.
        </p>

        <div className="space-y-2.5">
          {BOOK_FORMAT_OPTIONS.map((opt) => {
            const st = formatsState[opt.value];
            return (
              <div
                key={opt.value}
                className={`rounded-xl border p-3 transition-all flex items-center justify-between gap-3 ${
                  st.selected
                    ? 'border-blue-500 bg-blue-50/50'
                    : 'border-gray-200 bg-white hover:border-gray-300'
                }`}
              >
                <button
                  type="button"
                  onClick={() => toggleFormat(opt.value)}
                  className="flex items-center gap-3 flex-1 min-w-0 text-left cursor-pointer"
                >
                  <span
                    className={`w-5 h-5 rounded-md border flex items-center justify-center shrink-0 ${
                      st.selected
                        ? 'bg-blue-600 border-blue-600 text-white'
                        : 'bg-white border-gray-300 text-transparent'
                    }`}
                  >
                    <Check className="w-3.5 h-3.5 stroke-[3]" />
                  </span>
                  <span className={st.selected ? 'text-blue-600' : 'text-gray-400'}>
                    {FORMAT_ICONS[opt.value]}
                  </span>
                  <span className="text-sm font-bold text-gray-900">{opt.label}</span>
                </button>

                {st.selected && (
                  <div className="flex items-center gap-1.5 shrink-0">
                    <label
                      htmlFor={`copies-${opt.value}`}
                      className="text-[11px] font-semibold text-gray-500"
                    >
                      Copie
                    </label>
                    <input
                      id={`copies-${opt.value}`}
                      type="text"
                      inputMode="decimal"
                      value={st.copiesStr}
                      onChange={(e) => setCopies(opt.value, e.target.value)}
                      className="w-12 px-2 py-1 text-center text-xs font-bold bg-white border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                    />
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {error && (
          <div role="alert" className="p-2.5 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
            {error}
          </div>
        )}
      </div>
    </BaseModal>
  );
};
