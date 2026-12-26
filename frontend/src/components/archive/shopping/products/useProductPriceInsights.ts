// src/components/archive/shopping/products/useProductPriceInsights.ts
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { fetchProductPriceInsights, shoppingQueryKeys } from '@/api/shoppingApi';
import {
  useWatchCalendarLoadGuard,
  type WatchCalendarLoadIssueReason,
} from '@/hooks/trackers/useWatchCalendarLoadGuard';
import type {
  ItemBatchRecord,
  ProductBrandPriceGroup,
  ProductPriceInsightsResult,
  ProductPriceInsightsScope,
  ProductPriceInsightsViewMode,
} from '@/types/shopping';

const SEARCH_DEBOUNCE_MS = 220;
const INSIGHTS_STALE_TIME_MS = 30_000;
const CHRONO_PAGE_LIMIT = 40;
const BRAND_MORE_LIMIT = 30;
export const SHOPPING_PRICE_SCOPE_STORAGE_KEY = 'vita_shopping_price_scope';

export function readSavedPriceScope(): ProductPriceInsightsScope {
  if (typeof window === 'undefined') return 'personal';
  try {
    const saved = window.localStorage.getItem(SHOPPING_PRICE_SCOPE_STORAGE_KEY);
    return saved === 'community' ? 'community' : 'personal';
  } catch {
    return 'personal';
  }
}

export function savePriceScopePreference(scope: ProductPriceInsightsScope): void {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(SHOPPING_PRICE_SCOPE_STORAGE_KEY, scope);
  } catch {
    // Ignora in ambienti senza storage persistente
  }
}

export interface ExtraBatchesCursorState {
  initialized: boolean;
  items: ItemBatchRecord[];
  nextCursor: string | null;
  hasMore: boolean;
  isLoadingMore: boolean;
  loadMoreError: string | null;
}

const EMPTY_CURSOR_STATE: ExtraBatchesCursorState = {
  initialized: false,
  items: [],
  nextCursor: null,
  hasMore: false,
  isLoadingMore: false,
  loadMoreError: null,
};

export function getProductPriceInsightsLoadIssueMessage(
  reason: WatchCalendarLoadIssueReason | null
): string | null {
  if (reason === 'error') {
    return 'Impossibile caricare lo storico prezzi del prodotto.';
  }
  if (reason === 'paused') {
    return 'Connessione in attesa. Tocca Riprova per caricare i prezzi.';
  }
  if (reason === 'timeout') {
    return 'Il caricamento dei prezzi sta impiegando più del previsto.';
  }
  return null;
}

function mergeUniqueBatches(
  baseItems: ReadonlyArray<ItemBatchRecord>,
  extraItems: ReadonlyArray<ItemBatchRecord>
): ItemBatchRecord[] {
  if (extraItems.length === 0) return [...baseItems];
  const seen = new Set<number>();
  const out: ItemBatchRecord[] = [];
  for (const row of [...baseItems, ...extraItems]) {
    if (seen.has(row.id)) continue;
    seen.add(row.id);
    out.push(row);
  }
  return out;
}

export interface UseProductPriceInsightsOptions {
  isOpen: boolean;
  productId: number;
  slowTimeoutMs?: number;
  idleStallTimeoutMs?: number;
}

export function useProductPriceInsights({
  isOpen,
  productId,
  slowTimeoutMs,
  idleStallTimeoutMs,
}: UseProductPriceInsightsOptions) {
  const [scope, setScopeState] = useState<ProductPriceInsightsScope>(() => readSavedPriceScope());
  const [viewMode, setViewMode] = useState<ProductPriceInsightsViewMode>('by_brand');
  const [searchInput, setSearchInput] = useState<string>('');
  const [debouncedSearch, setDebouncedSearch] = useState<string>('');
  const [expandedBrandKeys, setExpandedBrandKeys] = useState<Record<string, boolean>>({});
  const [userToggledScope, setUserToggledScope] = useState<string>('');
  const [extraChrono, setExtraChrono] = useState<ExtraBatchesCursorState>(EMPTY_CURSOR_STATE);
  const [extraByBrand, setExtraByBrand] = useState<Record<string, ExtraBatchesCursorState>>({});

  const setScope = useCallback((nextScope: ProductPriceInsightsScope) => {
    setScopeState(nextScope);
    savePriceScopePreference(nextScope);
    setExpandedBrandKeys({});
    setUserToggledScope('');
    setExtraChrono(EMPTY_CURSOR_STATE);
    setExtraByBrand({});
  }, []);

  useEffect(() => {
    if (!isOpen) return;
    setScopeState(readSavedPriceScope());
    setViewMode('by_brand');
    setSearchInput('');
    setDebouncedSearch('');
    setExpandedBrandKeys({});
    setUserToggledScope('');
    setExtraChrono(EMPTY_CURSOR_STATE);
    setExtraByBrand({});
  }, [isOpen, productId]);

  useEffect(() => {
    const trimmed = searchInput.trim();
    if (!trimmed) {
      setDebouncedSearch('');
      return;
    }
    const timer = setTimeout(() => {
      setDebouncedSearch(trimmed);
    }, SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const enabled = isOpen && productId > 0;
  const queryKey = shoppingQueryKeys.productPriceInsights(productId, scope, debouncedSearch);

  const {
    data: rawData,
    dataUpdatedAt,
    isPending,
    isFetching,
    isPlaceholderData,
    isError,
    fetchStatus,
    refetch,
  } = useQuery<ProductPriceInsightsResult>({
    queryKey,
    queryFn: ({ signal }) =>
      fetchProductPriceInsights(
        productId,
        { scope, search: debouncedSearch || undefined, limit: CHRONO_PAGE_LIMIT },
        signal
      ),
    enabled,
    staleTime: INSIGHTS_STALE_TIME_MS,
    refetchOnWindowFocus: false,
    placeholderData: (previousData) =>
      previousData?.overallSummary.productId === productId ? previousData : undefined,
  });

  const visibleInsights =
    rawData && rawData.overallSummary.productId === productId ? rawData : undefined;

  const isSearchDebouncing = searchInput.trim() !== debouncedSearch;

  const loadGuard = useWatchCalendarLoadGuard({
    enabled,
    queryKey,
    isPending: isPending || visibleInsights === undefined,
    isFetching,
    isPlaceholderData,
    isError,
    isPaused: fetchStatus === 'paused',
    refetch,
    slowTimeoutMs,
    idleStallTimeoutMs,
  });

  // Reset delle pagine successive a cursore quando cambia la risposta primaria (nuova ricerca, scope o modifica/delete)
  useEffect(() => {
    setExtraChrono(EMPTY_CURSOR_STATE);
    setExtraByBrand({});
  }, [productId, scope, debouncedSearch, dataUpdatedAt]);

  // Espande automaticamente la prima marca con prezzi registrati alla prima apertura o cambio scope/ricerca
  const currentScopeKey = `${productId}::${scope}::${debouncedSearch}`;
  useEffect(() => {
    if (!visibleInsights || isPlaceholderData) return;
    if (visibleInsights.overallSummary.scope !== scope) return;
    if (userToggledScope === currentScopeKey) return;
    const firstWithBatches = visibleInsights.brands.find((b) => b.batchCount > 0);
    if (firstWithBatches) {
      setExpandedBrandKeys({ [firstWithBatches.brandKey]: true });
    } else {
      setExpandedBrandKeys({});
    }
  }, [visibleInsights, isPlaceholderData, scope, currentScopeKey, userToggledScope]);

  const toggleBrandExpanded = useCallback(
    (brandKey: string) => {
      setUserToggledScope(currentScopeKey);
      setExpandedBrandKeys((prev) => ({
        ...prev,
        [brandKey]: !prev[brandKey],
      }));
    },
    [currentScopeKey]
  );

  const chronologicalItems = useMemo<ItemBatchRecord[]>(() => {
    if (!visibleInsights) return [];
    return mergeUniqueBatches(visibleInsights.chronologicalPage.items, extraChrono.items);
  }, [visibleInsights, extraChrono.items]);

  const hasMoreChronological = extraChrono.initialized
    ? extraChrono.hasMore
    : Boolean(visibleInsights?.chronologicalPage.hasMore);

  const loadMoreChronological = useCallback(async () => {
    if (!visibleInsights || extraChrono.isLoadingMore) return;
    const cursor = extraChrono.initialized
      ? extraChrono.nextCursor
      : visibleInsights.chronologicalPage.nextCursor;
    if (!cursor) return;

    setExtraChrono((prev) => ({ ...prev, isLoadingMore: true, loadMoreError: null }));
    try {
      const next = await fetchProductPriceInsights(productId, {
        scope,
        search: debouncedSearch || undefined,
        cursor,
        limit: CHRONO_PAGE_LIMIT,
      });
      setExtraChrono((prev) => ({
        initialized: true,
        items: next.chronologicalPage.cursorReset
          ? next.chronologicalPage.items
          : mergeUniqueBatches(prev.items, next.chronologicalPage.items),
        nextCursor: next.chronologicalPage.nextCursor,
        hasMore: next.chronologicalPage.hasMore,
        isLoadingMore: false,
        loadMoreError: null,
      }));
    } catch {
      setExtraChrono((prev) => ({
        ...prev,
        isLoadingMore: false,
        loadMoreError: 'Impossibile caricare le rilevazioni successive.',
      }));
    }
  }, [visibleInsights, extraChrono, productId, scope, debouncedSearch]);

  const loadMoreForBrand = useCallback(
    async (group: ProductBrandPriceGroup) => {
      const currentExtra = extraByBrand[group.brandKey] ?? EMPTY_CURSOR_STATE;
      if (currentExtra.isLoadingMore) return;
      const cursor = currentExtra.initialized ? currentExtra.nextCursor : group.nextCursor;
      if (!cursor) return;

      setExtraByBrand((prev) => ({
        ...prev,
        [group.brandKey]: { ...currentExtra, isLoadingMore: true, loadMoreError: null },
      }));
      try {
        const next = await fetchProductPriceInsights(productId, {
          scope,
          search: debouncedSearch || undefined,
          brandKey: group.brandKey,
          cursor,
          limit: BRAND_MORE_LIMIT,
        });
        setExtraByBrand((prev) => {
          const prevState = prev[group.brandKey] ?? EMPTY_CURSOR_STATE;
          return {
            ...prev,
            [group.brandKey]: {
              initialized: true,
              items: next.chronologicalPage.cursorReset
                ? next.chronologicalPage.items
                : mergeUniqueBatches(prevState.items, next.chronologicalPage.items),
              nextCursor: next.chronologicalPage.nextCursor,
              hasMore: next.chronologicalPage.hasMore,
              isLoadingMore: false,
              loadMoreError: null,
            },
          };
        });
      } catch {
        setExtraByBrand((prev) => {
          const prevState = prev[group.brandKey] ?? EMPTY_CURSOR_STATE;
          return {
            ...prev,
            [group.brandKey]: {
              ...prevState,
              isLoadingMore: false,
              loadMoreError: 'Impossibile caricare altre rilevazioni per questa marca.',
            },
          };
        });
      }
    },
    [extraByBrand, productId, scope, debouncedSearch]
  );

  const getBrandBatches = useCallback(
    (group: ProductBrandPriceGroup): ItemBatchRecord[] => {
      const ext = extraByBrand[group.brandKey];
      if (!ext || ext.items.length === 0) return group.previewBatches;
      return mergeUniqueBatches(group.previewBatches, ext.items);
    },
    [extraByBrand]
  );

  const getBrandPaginationState = useCallback(
    (group: ProductBrandPriceGroup) => {
      const ext = extraByBrand[group.brandKey] ?? EMPTY_CURSOR_STATE;
      return {
        hasMore: ext.initialized ? ext.hasMore : group.hasMoreBatches,
        isLoadingMore: ext.isLoadingMore,
        loadMoreError: ext.loadMoreError,
      };
    },
    [extraByBrand]
  );

  return {
    scope,
    setScope,
    viewMode,
    setViewMode,
    searchInput,
    setSearchInput,
    debouncedSearch,
    insights: visibleInsights,
    hasLoadedInsights: visibleInsights !== undefined && visibleInsights.overallSummary.scope === scope,
    isLoading: loadGuard.isLoading || (isSearchDebouncing && !loadGuard.hasLoadIssue),
    hasLoadIssue: loadGuard.hasLoadIssue,
    loadIssueMessage: getProductPriceInsightsLoadIssueMessage(loadGuard.loadIssueReason),
    retryInsights: loadGuard.retryMonth,
    expandedBrandKeys,
    toggleBrandExpanded,
    chronologicalItems,
    hasMoreChronological,
    isLoadingMoreChrono: extraChrono.isLoadingMore,
    chronoLoadMoreError: extraChrono.loadMoreError,
    loadMoreChronological,
    getBrandBatches,
    getBrandPaginationState,
    loadMoreForBrand,
  };
}
