// src/components/admin/common/useAdminGridSelection.ts
import { useCallback, useEffect, useMemo, useState } from 'react';

export function useAdminGridSelection(loadedIds: number[], resetKey: string) {
  const [selectedIds, setSelectedIds] = useState<number[]>([]);

  useEffect(() => {
    setSelectedIds([]);
  }, [resetKey]);

  const loadedIdSet = useMemo(() => new Set(loadedIds), [loadedIds]);

  const effectiveSelectedIds = useMemo(
    () => selectedIds.filter((id) => loadedIdSet.has(id)),
    [selectedIds, loadedIdSet]
  );

  const selectedSet = useMemo(() => new Set(effectiveSelectedIds), [effectiveSelectedIds]);

  const toggleSelectRow = useCallback((id: number) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  }, []);

  const allLoadedSelected =
    loadedIds.length > 0 && effectiveSelectedIds.length === loadedIds.length;

  const toggleSelectAllLoaded = useCallback(() => {
    setSelectedIds((prev) => {
      const activePrev = prev.filter((id) => loadedIdSet.has(id));
      if (loadedIds.length > 0 && activePrev.length === loadedIds.length) {
        return [];
      }
      return [...loadedIds];
    });
  }, [loadedIds, loadedIdSet]);

  const clearSelection = useCallback(() => {
    setSelectedIds([]);
  }, []);

  const removeFromSelection = useCallback((idsToRemove: number[]) => {
    const removeSet = new Set(idsToRemove);
    setSelectedIds((prev) => prev.filter((id) => !removeSet.has(id)));
  }, []);

  return {
    selectedIds: effectiveSelectedIds,
    selectedSet,
    selectedCount: effectiveSelectedIds.length,
    allLoadedSelected,
    toggleSelectRow,
    toggleSelectAllLoaded,
    clearSelection,
    removeFromSelection,
  };
}
