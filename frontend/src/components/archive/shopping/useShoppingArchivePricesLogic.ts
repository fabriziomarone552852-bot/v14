// src/components/archive/shopping/useShoppingArchivePricesLogic.ts
import { useState, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  fetchProductPriceSummaries,
  shoppingQueryKeys,
} from '@/api/shoppingApi';
import type {
  ItemBatchRecord,
  ProductPriceSummaryRecord,
  ShoppingProductOption,
} from '@/types/shopping';
import { useDynamicPageSize } from '@/hooks/useDynamicPageSize';
import { useQueryLoadGuard } from '@/hooks/ui/useQueryLoadGuard';
import { formatDateString } from '@/utils/dateUtils';
import type {
  ShoppingProductSortField,
  ShoppingProductSortDirection,
} from './ShoppingPriceTableHeader';
import type { ProductPriceSummary } from './ShoppingPriceTableRow';
import type { ShoppingPriceFilterState } from './ShoppingPriceFilterModal';
import { computeCutoffDate } from '@/components/shared/shopping/shoppingPriceUtils';

interface UseShoppingArchivePricesLogicOptions {
  batches?: ItemBatchRecord[];
  products?: ShoppingProductOption[];
  filterState: ShoppingPriceFilterState;
}

export const useShoppingArchivePricesLogic = ({
  filterState,
}: UseShoppingArchivePricesLogicOptions) => {
  const [selectedProductForModal, setSelectedProductForModal] =
    useState<ProductPriceSummary | null>(null);

  // Ordinamento & Paginazione
  const [sortField, setSortField] = useState<ShoppingProductSortField>('product');
  const [sortDirection, setSortDirection] =
    useState<ShoppingProductSortDirection>('asc');
  const [currentPage, setCurrentPage] = useState<number>(1);

  // Calcolo automatico della dimensione della pagina in base all'altezza dello schermo
  const { containerRef, pageSize } = useDynamicPageSize({
    rowHeight: 44,
    defaultPageSize: 8,
    minItems: 3,
    maxItems: 25,
  });

  // Calcolo data di cutoff in base al selettore di lookback (YYYY-MM-DD in fuso locale)
  const minDateStr = useMemo(() => {
    const cutoff = computeCutoffDate(filterState.lookbackValue, filterState.lookbackUnit);
    return formatDateString(cutoff);
  }, [filterState.lookbackValue, filterState.lookbackUnit]);

  const summariesQueryKey = useMemo(
    () => shoppingQueryKeys.priceSummaries(minDateStr),
    [minDateStr]
  );

  const {
    data: serverSummaries,
    isPending: summariesPending,
    isFetching: summariesFetching,
    isError: summariesError,
    fetchStatus: summariesFetchStatus,
    refetch: refetchSummariesRaw,
  } = useQuery<ProductPriceSummaryRecord[]>({
    queryKey: summariesQueryKey,
    queryFn: ({ signal }) => fetchProductPriceSummaries(minDateStr, signal),
    staleTime: 30_000,
  });

  const summariesGuard = useQueryLoadGuard({
    enabled: true,
    queryKey: summariesQueryKey,
    isPending: summariesPending,
    isFetching: summariesFetching,
    isPlaceholderData: false,
    isError: summariesError && !serverSummaries,
    isPaused: summariesFetchStatus === 'paused',
    refetch: refetchSummariesRaw,
    messages: {
      error: 'Impossibile caricare lo storico prezzi dei prodotti.',
      paused: 'Connessione in attesa. Tocca Riprova per caricare i prezzi.',
      timeout: 'Il caricamento dello storico prezzi sta impiegando più del previsto.',
    },
  });

  const productSummaries = useMemo<ProductPriceSummary[]>(() => {
    return (serverSummaries ?? []).map((s) => ({
      productId: s.productId,
      productName: s.productName,
      batchCount: s.batchCount,
      lowestPrice: s.lowestPrice,
      lowestSupplier: s.lowestSupplier,
      lowestDate: s.lowestDate,
      avgPrice: s.avgPrice,
      latestPrice: s.latestPrice,
      latestSupplier: s.latestSupplier,
      latestDate: s.latestDate,
      latestBrandName: s.latestBrandName,
      unitName: s.unitName,
    }));
  }, [serverSummaries]);

  // Filtraggio dei prodotti per parola chiave nel nome (in RAM)
  const filteredProducts = useMemo(() => {
    return productSummaries.filter((p) => {
      if (filterState.keyword.trim()) {
        const q = filterState.keyword.toLowerCase().trim();
        const matchProd = p.productName.toLowerCase().includes(q);
        if (!matchProd) return false;
      }
      return true;
    });
  }, [productSummaries, filterState.keyword]);

  // Ordinamento (in RAM)
  const sortedProducts = useMemo(() => {
    const list = [...filteredProducts];
    list.sort((a, b) => {
      let comparison = 0;
      if (sortField === 'product') {
        comparison = a.productName.localeCompare(b.productName);
      } else if (sortField === 'lowest') {
        comparison = (a.lowestPrice ?? 0) - (b.lowestPrice ?? 0);
      } else if (sortField === 'avg') {
        comparison = (a.avgPrice ?? 0) - (b.avgPrice ?? 0);
      } else if (sortField === 'latest') {
        comparison = (a.latestPrice ?? 0) - (b.latestPrice ?? 0);
      }
      return sortDirection === 'asc' ? comparison : -comparison;
    });
    return list;
  }, [filteredProducts, sortField, sortDirection]);

  // Paginazione (in RAM)
  const totalPages = Math.max(1, Math.ceil(sortedProducts.length / pageSize));
  const paginatedProducts = useMemo(() => {
    const start = (currentPage - 1) * pageSize;
    return sortedProducts.slice(start, start + pageSize);
  }, [sortedProducts, currentPage, pageSize]);

  const handleSort = (field: ShoppingProductSortField) => {
    if (sortField === field) {
      setSortDirection((prev) => (prev === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortField(field);
      setSortDirection('asc');
    }
    setCurrentPage(1);
  };

  const hasActiveFilters =
    Boolean(filterState.keyword.trim()) ||
    filterState.lookbackValue !== 1 ||
    filterState.lookbackUnit !== 'years';

  // Prodotto selezionato aggiornato in tempo reale ad ogni modifica di batch/prezzi
  const activeProductSummary = useMemo(() => {
    if (!selectedProductForModal) return null;
    return (
      productSummaries.find(
        (p) =>
          (selectedProductForModal.productId > 0 &&
            p.productId === selectedProductForModal.productId) ||
          p.productName.toLowerCase().trim() ===
            selectedProductForModal.productName.toLowerCase().trim()
      ) || selectedProductForModal
    );
  }, [selectedProductForModal, productSummaries]);

  return {
    sortField,
    sortDirection,
    handleSort,
    currentPage,
    setCurrentPage,
    totalPages,
    containerRef,
    productSummaries,
    paginatedProducts,
    summariesLoading: summariesGuard.isLoading,
    summariesError: summariesGuard.hasLoadIssue,
    summariesErrorMessage: summariesGuard.loadIssueMessage,
    refetchSummaries: summariesGuard.retry,
    hasActiveFilters,
    selectedProductForModal,
    setSelectedProductForModal,
    activeProductSummary,
  };
};
