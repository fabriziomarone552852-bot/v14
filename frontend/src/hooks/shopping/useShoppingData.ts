import { useEffect, useMemo, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '@/context/AuthContext';

import {
  fetchShoppingConfig,
  fetchShoppingGroups,
  fetchShoppingListItems,
  fetchShoppingLists,
  fetchShoppingProducts,
  fetchShoppingSuppliers,
  fetchShoppingBrands,
  shoppingQueryKeys,
} from '@/api/shoppingApi';

import type {
  ShoppingConfigBundle,
  ShoppingGroupSummary,
  ShoppingListItem,
  ShoppingListSummary,
  ShoppingProductOption,
  ShoppingSupplierOption,
  UseShoppingDataResult,
} from '@/types/shopping';

export const useShoppingData = (): UseShoppingDataResult => {
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const userId = user?.id ?? 0;
  const [activeListId, setActiveListId] = useState<number | null>(null);

  // Reset dell'attiva lista quando cambia utente
  useEffect(() => {
    setActiveListId(null);
  }, [userId]);

  const listsQuery = useQuery<ShoppingListSummary[]>({
    queryKey: [...shoppingQueryKeys.lists(), userId],
    queryFn: ({ signal }) => fetchShoppingLists(signal),
    staleTime: 10_000,
    gcTime: 10 * 60_000,
  });

  const groupsQuery = useQuery<ShoppingGroupSummary[]>({
    queryKey: [...shoppingQueryKeys.groups(), userId],
    queryFn: ({ signal }) => fetchShoppingGroups(signal),
    staleTime: 10_000,
    gcTime: 30 * 60_000,
  });

  const configQuery = useQuery<ShoppingConfigBundle>({
    queryKey: shoppingQueryKeys.config(),
    queryFn: ({ signal }) => fetchShoppingConfig(signal),
    staleTime: 30 * 60_000,
    gcTime: 60 * 60_000,
    refetchOnWindowFocus: false,
  });

  // Priorità alle 3 viste primarie entro le 6 connessioni dell'APK Android:
  // i cataloghi secondari partono appena `groups` o `lists` sono pronti (`0 ms` se già in cache).
  const canLoadSecondaryCatalogs = !groupsQuery.isLoading || !listsQuery.isLoading;

  const suppliersQuery = useQuery<ShoppingSupplierOption[]>({
    queryKey: [...shoppingQueryKeys.suppliers(), userId],
    queryFn: ({ signal }) => fetchShoppingSuppliers(signal),
    enabled: canLoadSecondaryCatalogs,
    staleTime: 60_000,
    gcTime: 30 * 60_000,
    refetchOnWindowFocus: false,
  });

  const brandsQuery = useQuery<ShoppingSupplierOption[]>({
    queryKey: [...shoppingQueryKeys.brands(), userId],
    queryFn: ({ signal }) => fetchShoppingBrands(signal),
    enabled: canLoadSecondaryCatalogs,
    staleTime: 60_000,
    gcTime: 30 * 60_000,
    refetchOnWindowFocus: false,
  });

  const productsQuery = useQuery<ShoppingProductOption[]>({
    queryKey: [...shoppingQueryKeys.products(), userId],
    queryFn: ({ signal }) => fetchShoppingProducts(signal),
    enabled: canLoadSecondaryCatalogs,
    staleTime: 60_000,
    gcTime: 30 * 60_000,
    refetchOnWindowFocus: false,
  });

  const hasActiveList = activeListId !== null;

  const itemsQuery = useQuery<ShoppingListItem[]>({
    queryKey: [...shoppingQueryKeys.items(activeListId), userId],
    queryFn: ({ signal }) =>
      fetchShoppingListItems(activeListId as number, signal),
    enabled: hasActiveList,
    staleTime: 0,
    gcTime: 10 * 60_000,
  });

  const lists = listsQuery.data ?? [];
  const suppliers = suppliersQuery.data ?? [];
  const brands = brandsQuery.data ?? [];
  const products = productsQuery.data ?? [];
  const groups = groupsQuery.data ?? [];
  const config = configQuery.data ?? null;

  const items = useMemo(() => {
    if (activeListId == null) return [];
    const rawItems = itemsQuery.data ?? [];
    return rawItems.filter((item) => item.shoppingListId === activeListId);
  }, [itemsQuery.data, activeListId]);

  const activeList = useMemo(
    () => lists.find((list) => list.id === activeListId) ?? null,
    [lists, activeListId]
  );

  const isInitialLoading =
    listsQuery.isLoading ||
    groupsQuery.isLoading ||
    configQuery.isLoading;

  const isError =
    listsQuery.isError ||
    groupsQuery.isError ||
    configQuery.isError;

  const isPrimaryPaused =
    (listsQuery.isPending && listsQuery.fetchStatus === 'paused') ||
    (groupsQuery.isPending && groupsQuery.fetchStatus === 'paused') ||
    (configQuery.isPending && configQuery.fetchStatus === 'paused');

  const isPrimaryFetching =
    listsQuery.isFetching ||
    groupsQuery.isFetching ||
    configQuery.isFetching;

  const productsError = productsQuery.isError;
  const productsPaused = productsQuery.isPending && productsQuery.fetchStatus === 'paused';
  const productsFetching = productsQuery.isFetching;

  const refreshLists = async () => {
    await queryClient.invalidateQueries({
      queryKey: shoppingQueryKeys.lists(),
    });
  };

  const refreshGroups = async () => {
    await queryClient.invalidateQueries({
      queryKey: shoppingQueryKeys.groups(),
    });
  };

  const refreshItems = async (listId?: number | null) => {
    const targetListId = listId ?? activeListId;
    if (targetListId === null) return;

    await queryClient.invalidateQueries({
      queryKey: shoppingQueryKeys.items(targetListId),
    });
  };

  const refreshSuppliers = async () => {
    await queryClient.invalidateQueries({
      queryKey: shoppingQueryKeys.suppliers(),
    });
  };

  const refreshBrands = async () => {
    await queryClient.invalidateQueries({
      queryKey: shoppingQueryKeys.brands(),
    });
  };

  const refreshConfig = async () => {
    await queryClient.invalidateQueries({
      queryKey: shoppingQueryKeys.config(),
    });
  };

  const refreshProducts = async () => {
    await productsQuery.refetch({ cancelRefetch: true });
  };

  const refetchArchivePrimary = async () => {
    await Promise.all([
      listsQuery.refetch({ cancelRefetch: true }),
      groupsQuery.refetch({ cancelRefetch: true }),
      configQuery.refetch({ cancelRefetch: true }),
      productsQuery.refetch({ cancelRefetch: true }),
    ]);
  };

  return {
    lists,
    groups,
    activeListId,
    activeList,
    items,
    suppliers,
    brands,
    products,
    config,
    listsLoading: listsQuery.isLoading,
    groupsLoading: groupsQuery.isLoading,
    itemsLoading: itemsQuery.isLoading,
    suppliersLoading: suppliersQuery.isLoading,
    brandsLoading: brandsQuery.isLoading,
    productsLoading: productsQuery.isLoading,
    configLoading: configQuery.isLoading,
    isInitialLoading,
    isError,
    isPrimaryPaused,
    isPrimaryFetching,
    productsError,
    productsPaused,
    productsFetching,
    setActiveListId,
    refreshLists,
    refreshGroups,
    refreshItems,
    refreshSuppliers,
    refreshBrands,
    refreshConfig,
    refreshProducts,
    refetchArchivePrimary,
  };
};