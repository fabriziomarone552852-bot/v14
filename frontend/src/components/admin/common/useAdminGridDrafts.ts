// src/components/admin/common/useAdminGridDrafts.ts
import { useCallback, useMemo, useState } from 'react';
import { extractErrorMessage } from '@/utils/errorUtils';
import { isAdminLockedMaskedField } from './adminGridUtils';

export interface AdminGridRowBase {
  id: number;
  is_text_masked?: boolean;
}

export interface UseAdminGridDraftsParams<TItem extends AdminGridRowBase, TPayload extends object> {
  items: TItem[];
  entityLabel: string;
  entityPlural: string;
  sanitizePayload: (draft: Partial<TItem>, isTextMasked: boolean) => TPayload;
  saveItem: (id: number, payload: TPayload) => Promise<unknown>;
  onSaved: () => Promise<void>;
  setSaving: (v: boolean) => void;
  setMessage: (msg: { text: string; type: 'success' | 'error' } | null) => void;
}

export function useAdminGridDrafts<TItem extends AdminGridRowBase, TPayload extends object>({
  items,
  entityLabel,
  entityPlural,
  sanitizePayload,
  saveItem,
  onSaved,
  setSaving,
  setMessage,
}: UseAdminGridDraftsParams<TItem, TPayload>) {
  const [drafts, setDrafts] = useState<Record<number, Partial<TItem>>>({});

  const hasRowChanges = useCallback(
    (id: number) => Boolean(drafts[id] && Object.keys(drafts[id]).length > 0),
    [drafts]
  );

  const pendingCount = useMemo(
    () =>
      Object.keys(drafts).filter((id) => {
        const d = drafts[Number(id)];
        return Boolean(d && Object.keys(d).length > 0);
      }).length,
    [drafts]
  );

  const getEffectiveItem = useCallback(
    (item: TItem): TItem => {
      const draft = drafts[item.id];
      return draft ? { ...item, ...draft } : item;
    },
    [drafts]
  );

  const handleCellChange = useCallback(
    (id: number, field: keyof TItem, value: unknown) => {
      const original = items.find((item) => item.id === id);
      if (original?.is_text_masked && isAdminLockedMaskedField(String(field))) {
        return;
      }
      setDrafts((prev) => {
        const existing = prev[id] || {};
        if (original && original[field] === value) {
          const updated = { ...existing };
          delete updated[field];
          if (Object.keys(updated).length === 0) {
            const next = { ...prev };
            delete next[id];
            return next;
          }
          return { ...prev, [id]: updated };
        }
        return { ...prev, [id]: { ...existing, [field]: value } };
      });
    },
    [items]
  );

  const handleRevertRow = useCallback((id: number) => {
    setDrafts((prev) => {
      const next = { ...prev };
      delete next[id];
      return next;
    });
  }, []);

  const handleRevertAllPending = useCallback(() => setDrafts({}), []);

  const clearDraftIds = useCallback((ids: number[]) => {
    setDrafts((prev) => {
      const next = { ...prev };
      for (const id of ids) delete next[id];
      return next;
    });
  }, []);

  const handleSaveRow = useCallback(
    async (id: number) => {
      const draft = drafts[id];
      const original = items.find((item) => item.id === id);
      if (!draft || !original) return;
      const payload = sanitizePayload(draft, Boolean(original.is_text_masked));
      if (Object.keys(payload).length === 0) {
        handleRevertRow(id);
        return;
      }
      setSaving(true);
      setMessage(null);
      try {
        await saveItem(id, payload);
        handleRevertRow(id);
        await onSaved();
        setMessage({ type: 'success', text: `${entityLabel} #${id} aggiornato con successo.` });
      } catch (err: unknown) {
        setMessage({
          type: 'error',
          text: extractErrorMessage(err, `Errore nel salvataggio di ${entityLabel} #${id}.`),
        });
      } finally {
        setSaving(false);
      }
    },
    [drafts, entityLabel, handleRevertRow, items, onSaved, sanitizePayload, saveItem, setMessage, setSaving]
  );

  const handleSaveAllPending = useCallback(async () => {
    const pendingIds = Object.keys(drafts)
      .map(Number)
      .filter((id) => drafts[id] && Object.keys(drafts[id]).length > 0);
    if (pendingIds.length === 0) return;

    setSaving(true);
    setMessage(null);
    let successCount = 0;
    const errors: string[] = [];

    for (const id of pendingIds) {
      const original = items.find((item) => item.id === id);
      const payload = sanitizePayload(drafts[id], Boolean(original?.is_text_masked));
      if (Object.keys(payload).length === 0) {
        handleRevertRow(id);
        continue;
      }
      try {
        await saveItem(id, payload);
        handleRevertRow(id);
        successCount++;
      } catch (err: unknown) {
        errors.push(`${entityLabel} #${id}: ${extractErrorMessage(err)}`);
      }
    }

    await onSaved();
    setSaving(false);
    if (errors.length === 0) {
      setMessage({
        type: 'success',
        text: `Salvate con successo ${successCount} modifiche (${entityPlural}).`,
      });
    } else {
      setMessage({
        type: 'error',
        text: `Salvate ${successCount} righe. Errori su ${errors.length}: ${errors.join(', ')}`,
      });
    }
  }, [drafts, entityLabel, entityPlural, handleRevertRow, items, onSaved, sanitizePayload, saveItem, setMessage, setSaving]);

  return {
    pendingCount,
    hasRowChanges,
    getEffectiveItem,
    handleCellChange,
    handleRevertRow,
    handleSaveRow,
    handleSaveAllPending,
    handleRevertAllPending,
    clearDraftIds,
  };
}
