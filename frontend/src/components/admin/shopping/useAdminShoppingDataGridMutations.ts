// src/components/admin/shopping/useAdminShoppingDataGridMutations.ts
import { useCallback, useMemo, useState } from 'react';
import type {
  InventoryBatchCreatePayload,
  ItemBatchRecord,
  ShoppingSupplierOption,
} from '@/types/shopping';

export function isAdminShoppingBatchNotesProtected(batch: ItemBatchRecord): boolean {
  return Boolean(batch.isNotesMasked || batch.isAccessible === false);
}

export function buildAdminShoppingBatchUpdatePayload(
  effective: ItemBatchRecord
): Partial<InventoryBatchCreatePayload> {
  const payload: Partial<InventoryBatchCreatePayload> = {
    purchasePrice: effective.purchasePrice,
    purchaseDate: effective.purchaseDate,
    quantity: effective.quantityPurchased,
    supplierId: effective.supplierId,
    isOnSale: effective.isOnSale,
    productName: effective.productName ?? undefined,
    productId: effective.productId ?? undefined,
    brandId: effective.brandId ?? undefined,
  };
  if (!isAdminShoppingBatchNotesProtected(effective)) {
    payload.notes = effective.notes ?? undefined;
  }
  return payload;
}
import {
  deleteInventoryBatch,
  updateInventoryBatch,
} from '@/api/shopping/shoppingInventoryApi';
import { saveProductBrandPreference } from '@/api/shopping/shoppingConfigApi';
import {
  createShoppingBrand,
  createShoppingSupplier,
} from '@/api/shopping/shoppingSuppliersApi';
import { extractErrorMessage } from '@/utils/errorUtils';
import { useConfirm } from '@/context/ConfirmContext';

interface UseAdminShoppingDataGridMutationsParams {
  batches: ItemBatchRecord[];
  setBatches: React.Dispatch<React.SetStateAction<ItemBatchRecord[]>>;
  setBrands: React.Dispatch<React.SetStateAction<ShoppingSupplierOption[]>>;
  setSuppliers: React.Dispatch<React.SetStateAction<ShoppingSupplierOption[]>>;
  setMessage: (msg: { text: string; type: 'success' | 'error' } | null) => void;
  onBatchMutated?: () => void;
}

export const useAdminShoppingDataGridMutations = ({
  batches,
  setBatches,
  setBrands,
  setSuppliers,
  setMessage,
  onBatchMutated,
}: UseAdminShoppingDataGridMutationsParams) => {
  const { confirm } = useConfirm();
  const [saving, setSaving] = useState(false);
  const [drafts, setDrafts] = useState<Record<number, Partial<ItemBatchRecord>>>({});

  const resetDrafts = useCallback(() => {
    setDrafts({});
  }, []);

  const hasRowChanges = useCallback(
    (batchId: number): boolean => Boolean(drafts[batchId] && Object.keys(drafts[batchId]).length > 0),
    [drafts]
  );

  const pendingCount = useMemo(() => Object.keys(drafts).length, [drafts]);

  const getEffectiveBatch = useCallback(
    (batch: ItemBatchRecord): ItemBatchRecord => {
      const draft = drafts[batch.id];
      if (!draft) return batch;
      const merged = { ...batch, ...draft };
      const qty = merged.quantityPurchased ?? batch.quantityPurchased ?? 1;
      const price = merged.purchasePrice ?? batch.purchasePrice ?? 0;
      merged.unitPrice = qty > 0 ? Math.round((price / qty) * 100) / 100 : price;
      return merged;
    },
    [drafts]
  );

  const handleCellChange = useCallback(
    (batchId: number, field: keyof ItemBatchRecord, value: unknown) => {
      const original = batches.find((b) => b.id === batchId);
      if (field === 'notes' && original && isAdminShoppingBatchNotesProtected(original)) {
        return;
      }
      setDrafts((prev) => {
        const rowDraft = prev[batchId] ? { ...prev[batchId] } : {};
        (rowDraft as Record<string, unknown>)[field] = value;
        return { ...prev, [batchId]: rowDraft };
      });
    },
    [batches]
  );

  const handleRevertRow = useCallback((batchId: number) => {
    setDrafts((prev) => {
      const next = { ...prev };
      delete next[batchId];
      return next;
    });
  }, []);

  const persistSingleEffectiveRow = useCallback(
    async (batchId: number, rawEffective: ItemBatchRecord): Promise<ItemBatchRecord> => {
      let effective = rawEffective;

      if (effective.brandName && !effective.brandId) {
        const newBrand = await createShoppingBrand(effective.brandName);
        setBrands((prev) => (prev.some((b) => b.id === newBrand.id) ? prev : [...prev, newBrand]));
        effective = { ...effective, brandId: newBrand.id, brandName: newBrand.name };
      }

      if (effective.supplierName && !effective.supplierId) {
        const newSupplier = await createShoppingSupplier({
          name: effective.supplierName,
          typeCode: 1,
        });
        setSuppliers((prev) =>
          prev.some((s) => s.id === newSupplier.id) ? prev : [...prev, newSupplier]
        );
        effective = { ...effective, supplierId: newSupplier.id, supplierName: newSupplier.name };
      }

      const notesProtected = isAdminShoppingBatchNotesProtected(effective);

      await updateInventoryBatch(
        batchId,
        buildAdminShoppingBatchUpdatePayload(effective),
        { adminView: true }
      );

      if (!notesProtected && effective.productId && effective.brandId) {
        try {
          await saveProductBrandPreference({
            productId: effective.productId,
            brandId: effective.brandId,
            notes: effective.notes ?? null,
          });
        } catch {
          // Non bloccare se la nota brand non è sincronizzabile
        }
      }

      return effective;
    },
    [setBrands, setSuppliers]
  );

  const handleSaveRow = useCallback(
    async (batchId: number) => {
      const draft = drafts[batchId];
      if (!draft || Object.keys(draft).length === 0) return;
      const original = batches.find((b) => b.id === batchId);
      if (!original) return;

      setSaving(true);
      setMessage(null);
      try {
        const effective = await persistSingleEffectiveRow(batchId, getEffectiveBatch(original));
        setBatches((prev) => prev.map((b) => (b.id === batchId ? effective : b)));
        handleRevertRow(batchId);
        onBatchMutated?.();
        setMessage({
          type: 'success',
          text: `Lotto #${batchId} (${effective.productName || 'articolo'}) aggiornato con successo!`,
        });
      } catch (err: unknown) {
        setMessage({
          type: 'error',
          text: extractErrorMessage(err, `Errore durante il salvataggio del lotto #${batchId}.`),
        });
      } finally {
        setSaving(false);
      }
    },
    [drafts, batches, getEffectiveBatch, handleRevertRow, onBatchMutated, persistSingleEffectiveRow, setBatches, setMessage]
  );

  const handleSaveAllPending = useCallback(async () => {
    const dirtyIds = Object.keys(drafts).map(Number);
    if (dirtyIds.length === 0) return;

    setSaving(true);
    setMessage(null);
    let successCount = 0;
    const errors: string[] = [];

    for (const batchId of dirtyIds) {
      const original = batches.find((b) => b.id === batchId);
      if (!original) continue;
      try {
        const effective = await persistSingleEffectiveRow(batchId, getEffectiveBatch(original));
        successCount++;
        setBatches((prev) => prev.map((b) => (b.id === batchId ? effective : b)));
        handleRevertRow(batchId);
      } catch (err: unknown) {
        errors.push(`#${batchId}: ${extractErrorMessage(err, 'errore')}`);
      }
    }

    setSaving(false);
    if (successCount > 0) onBatchMutated?.();
    if (errors.length === 0) {
      setMessage({
        type: 'success',
        text: `Salvate con successo tutte le ${successCount} modifiche pendenti!`,
      });
    } else {
      setMessage({
        type: 'error',
        text: `Salvate ${successCount} righe su ${dirtyIds.length}. Errori: ${errors.join(', ')}`,
      });
    }
  }, [drafts, batches, getEffectiveBatch, handleRevertRow, onBatchMutated, persistSingleEffectiveRow, setBatches, setMessage]);

  const handleDeleteBatch = useCallback(
    async (batchId: number, productName?: string | null) => {
      confirm({
        title: 'Elimina Registrazione Prezzo',
        message: productName
          ? `Vuoi eliminare definitivamente la registrazione per "${productName}" (#${batchId})?`
          : `Vuoi eliminare definitivamente il lotto #${batchId}?`,
        confirmText: 'Elimina',
        isDestructive: true,
        onConfirm: async () => {
          setSaving(true);
          setMessage(null);
          try {
            await deleteInventoryBatch(batchId, { adminView: true });
            setBatches((prev) => prev.filter((b) => b.id !== batchId));
            handleRevertRow(batchId);
            onBatchMutated?.();
            setMessage({
              type: 'success',
              text: `Registrazione #${batchId} rimossa con successo.`,
            });
          } catch (err: unknown) {
            setMessage({
              type: 'error',
              text: extractErrorMessage(err, `Errore durante l'eliminazione del lotto #${batchId}.`),
            });
          } finally {
            setSaving(false);
          }
        },
      });
    },
    [confirm, handleRevertRow, onBatchMutated, setBatches, setMessage]
  );

  return {
    saving,
    drafts,
    pendingCount,
    resetDrafts,
    hasRowChanges,
    getEffectiveBatch,
    handleCellChange,
    handleRevertRow,
    handleRevertAllPending: resetDrafts,
    handleSaveRow,
    handleSaveAllPending,
    handleDeleteBatch,
  };
};
