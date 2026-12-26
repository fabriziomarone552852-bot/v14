// src/components/admin/shopping/useAdminShoppingDataGridLogic.ts
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type {
  InventoryBatchesSummary,
  ItemBatchRecord,
  ShoppingProductOption,
  ShoppingSupplierOption,
} from '@/types/shopping';
import { fetchPagedInventoryBatches } from '@/api/shopping/shoppingInventoryApi';
import { fetchShoppingProducts } from '@/api/shopping/shoppingConfigApi';
import {
  fetchShoppingBrands,
  fetchShoppingSuppliers,
} from '@/api/shopping/shoppingSuppliersApi';
import { formatDateString } from '@/utils/dateUtils';
import { extractErrorMessage } from '@/utils/errorUtils';
import { useAdminShoppingDataGridMutations } from './useAdminShoppingDataGridMutations';

export type DataGridDatePreset = 'today' | '7days' | 'month' | 'year' | 'all' | 'custom';
export type DataGridSortField =
  | 'purchaseDate'
  | 'productName'
  | 'purchasePrice'
  | 'unitPrice'
  | 'quantityPurchased';

const PAGE_LIMIT = 60;

export interface UseAdminShoppingDataGridLogicReturn {
  loading: boolean;
  loadingMore: boolean;
  hasMore: boolean;
  saving: boolean;
  message: { text: string; type: 'success' | 'error' } | null;
  setMessage: (msg: { text: string; type: 'success' | 'error' } | null) => void;
  products: ShoppingProductOption[];
  suppliers: ShoppingSupplierOption[];
  brands: ShoppingSupplierOption[];
  datePreset: DataGridDatePreset;
  setDatePreset: (preset: DataGridDatePreset) => void;
  startDate: string;
  setStartDate: (d: string) => void;
  endDate: string;
  setEndDate: (d: string) => void;
  selectedSupplierId: number | 'all';
  setSelectedSupplierId: (id: number | 'all') => void;
  selectedBrandId: number | 'all';
  setSelectedBrandId: (id: number | 'all') => void;
  searchQuery: string;
  setSearchQuery: (q: string) => void;
  onlyAnomalies: boolean;
  setOnlyAnomalies: (val: boolean) => void;
  onlyOffers: boolean;
  setOnlyOffers: (val: boolean) => void;
  sortField: DataGridSortField;
  sortDirection: 'asc' | 'desc';
  handleSort: (field: DataGridSortField) => void;
  filteredBatches: ItemBatchRecord[];
  totalBatchesCount: number;
  filteredSummary: { count: number; totalAmount: number; anomaliesCount: number };
  drafts: Record<number, Partial<ItemBatchRecord>>;
  pendingCount: number;
  hasRowChanges: (batchId: number) => boolean;
  getEffectiveBatch: (batch: ItemBatchRecord) => ItemBatchRecord;
  handleCellChange: (batchId: number, field: keyof ItemBatchRecord, value: unknown) => void;
  handleRevertRow: (batchId: number) => void;
  handleSaveRow: (batchId: number) => Promise<void>;
  handleSaveAllPending: () => Promise<void>;
  handleRevertAllPending: () => void;
  handleDeleteBatch: (batchId: number, productName?: string | null) => Promise<void>;
  loadMoreBatches: () => Promise<void>;
  loadAllData: () => Promise<void>;
}

export const useAdminShoppingDataGridLogic = (): UseAdminShoppingDataGridLogicReturn => {
  const [batches, setBatches] = useState<ItemBatchRecord[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [serverSummary, setServerSummary] = useState<InventoryBatchesSummary>({
    totalCount: 0,
    unfilteredTotalCount: 0,
    totalAmount: 0,
    anomaliesCount: 0,
    offersCount: 0,
  });

  const [products, setProducts] = useState<ShoppingProductOption[]>([]);
  const [suppliers, setSuppliers] = useState<ShoppingSupplierOption[]>([]);
  const [brands, setBrands] = useState<ShoppingSupplierOption[]>([]);

  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [message, setMessage] = useState<{ text: string; type: 'success' | 'error' } | null>(null);

  const [datePreset, setDatePreset] = useState<DataGridDatePreset>('month');
  const [startDate, setStartDate] = useState<string>('');
  const [endDate, setEndDate] = useState<string>('');
  const [selectedSupplierId, setSelectedSupplierId] = useState<number | 'all'>('all');
  const [selectedBrandId, setSelectedBrandId] = useState<number | 'all'>('all');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [debouncedSearch, setDebouncedSearch] = useState<string>('');
  const [onlyAnomalies, setOnlyAnomalies] = useState<boolean>(false);
  const [onlyOffers, setOnlyOffers] = useState<boolean>(false);

  const [sortField, setSortField] = useState<DataGridSortField>('purchaseDate');
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('desc');

  const requestSeqRef = useRef(0);

  useEffect(() => {
    const t = setTimeout(() => setDebouncedSearch(searchQuery.trim()), 200);
    return () => clearTimeout(t);
  }, [searchQuery]);

  const dateBounds = useMemo(() => {
    const today = new Date();
    const todayStr = formatDateString(today);
    if (datePreset === 'all' || datePreset === 'today') return { start: '', end: '' };
    if (datePreset === '7days') {
      const d = new Date(today);
      d.setDate(d.getDate() - 7);
      return { start: formatDateString(d), end: todayStr };
    }
    if (datePreset === 'month') {
      return {
        start: formatDateString(new Date(today.getFullYear(), today.getMonth(), 1)),
        end: todayStr,
      };
    }
    if (datePreset === 'year') {
      return {
        start: formatDateString(new Date(today.getFullYear(), 0, 1)),
        end: todayStr,
      };
    }
    if (datePreset === 'custom') return { start: startDate, end: endDate };
    return { start: '', end: '' };
  }, [datePreset, startDate, endDate]);

  const buildFilterParams = useCallback(
    (cursor?: string | null) => ({
      cursor: cursor ?? null,
      limit: PAGE_LIMIT,
      sortBy: sortField,
      sortOrder: sortDirection,
      search: debouncedSearch || undefined,
      todayRome: datePreset === 'today',
      startDate: dateBounds.start || undefined,
      endDate: dateBounds.end || undefined,
      supplierId: selectedSupplierId === 'all' ? null : selectedSupplierId,
      brandId: selectedBrandId === 'all' ? null : selectedBrandId,
      onlyOffers,
      onlyAnomalies,
      adminView: true,
    }),
    [
      sortField,
      sortDirection,
      debouncedSearch,
      datePreset,
      dateBounds.start,
      dateBounds.end,
      selectedSupplierId,
      selectedBrandId,
      onlyOffers,
      onlyAnomalies,
    ]
  );

  const loadFirstPage = useCallback(async () => {
    const seq = ++requestSeqRef.current;
    setLoading(true);
    try {
      const res = await fetchPagedInventoryBatches(buildFilterParams(null));
      if (seq !== requestSeqRef.current) return;
      setBatches(res.items);
      setNextCursor(res.nextCursor);
      setHasMore(res.hasMore);
      setServerSummary(res.summary);
    } catch (err: unknown) {
      if (seq !== requestSeqRef.current) return;
      setMessage({
        type: 'error',
        text: extractErrorMessage(err, 'Errore nel caricamento paginato degli scontrini.'),
      });
    } finally {
      if (seq === requestSeqRef.current) setLoading(false);
    }
  }, [buildFilterParams]);

  const loadCatalogs = useCallback(async () => {
    try {
      const [allProducts, allSuppliers, allBrands] = await Promise.all([
        fetchShoppingProducts(),
        fetchShoppingSuppliers(),
        fetchShoppingBrands(),
      ]);
      setProducts(allProducts);
      setSuppliers(allSuppliers);
      setBrands(allBrands);
    } catch (err: unknown) {
      setMessage({
        type: 'error',
        text: extractErrorMessage(err, 'Errore nel caricamento dei cataloghi spesa.'),
      });
    }
  }, []);

  useEffect(() => {
    void loadCatalogs();
  }, [loadCatalogs]);

  useEffect(() => {
    void loadFirstPage();
  }, [loadFirstPage]);

  const loadMoreBatches = useCallback(async () => {
    if (!hasMore || !nextCursor || loadingMore || loading) return;
    setLoadingMore(true);
    try {
      const res = await fetchPagedInventoryBatches(buildFilterParams(nextCursor));
      if (res.cursorReset) {
        setBatches(res.items);
      } else {
        setBatches((prev) => {
          const seen = new Set(prev.map((b) => b.id));
          const extra = res.items.filter((b) => !seen.has(b.id));
          return [...prev, ...extra];
        });
      }
      setNextCursor(res.nextCursor);
      setHasMore(res.hasMore);
      setServerSummary(res.summary);
    } catch (err: unknown) {
      setMessage({
        type: 'error',
        text: extractErrorMessage(err, 'Errore nel caricamento della pagina successiva.'),
      });
    } finally {
      setLoadingMore(false);
    }
  }, [hasMore, nextCursor, loadingMore, loading, buildFilterParams]);

  const mutations = useAdminShoppingDataGridMutations({
    batches,
    setBatches,
    setBrands,
    setSuppliers,
    setMessage,
    onBatchMutated: () => {
      void loadFirstPage();
    },
  });

  const loadAllData = useCallback(async () => {
    setMessage(null);
    mutations.resetDrafts();
    await Promise.all([loadCatalogs(), loadFirstPage()]);
  }, [loadCatalogs, loadFirstPage, mutations]);

  const handleSort = useCallback(
    (field: DataGridSortField) => {
      if (sortField === field) {
        setSortDirection((prev) => (prev === 'asc' ? 'desc' : 'asc'));
      } else {
        setSortField(field);
        setSortDirection('desc');
      }
    },
    [sortField]
  );

  return {
    loading,
    loadingMore,
    hasMore,
    saving: mutations.saving,
    message,
    setMessage,
    products,
    suppliers,
    brands,
    datePreset,
    setDatePreset,
    startDate,
    setStartDate,
    endDate,
    setEndDate,
    selectedSupplierId,
    setSelectedSupplierId,
    selectedBrandId,
    setSelectedBrandId,
    searchQuery,
    setSearchQuery,
    onlyAnomalies,
    setOnlyAnomalies,
    onlyOffers,
    setOnlyOffers,
    sortField,
    sortDirection,
    handleSort,
    filteredBatches: batches,
    totalBatchesCount: serverSummary.unfilteredTotalCount,
    filteredSummary: {
      count: serverSummary.totalCount,
      totalAmount: serverSummary.totalAmount,
      anomaliesCount: serverSummary.anomaliesCount,
    },
    drafts: mutations.drafts,
    pendingCount: mutations.pendingCount,
    hasRowChanges: mutations.hasRowChanges,
    getEffectiveBatch: mutations.getEffectiveBatch,
    handleCellChange: mutations.handleCellChange,
    handleRevertRow: mutations.handleRevertRow,
    handleSaveRow: mutations.handleSaveRow,
    handleSaveAllPending: mutations.handleSaveAllPending,
    handleRevertAllPending: mutations.handleRevertAllPending,
    handleDeleteBatch: mutations.handleDeleteBatch,
    loadMoreBatches,
    loadAllData,
  };
};
