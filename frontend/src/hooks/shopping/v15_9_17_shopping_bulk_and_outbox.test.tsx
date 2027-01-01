import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { QueryClient, type Query } from '@tanstack/react-query';
import type { PersistedQuery } from '@tanstack/react-query-persist-client';
import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios';
import { apiClient } from '@/api/client';
import { shoppingQueryKeys } from '@/api/shoppingApi';
import {
  applyOptimisticBulkMoveOrCopy,
  formatBulkMoveOrCopyToastMessage,
  predictBulkMoveOrCopyDiff,
} from './shoppingBulkUtils';
import {
  IDB_OUTBOX_KEY,
  useOutboxStore,
} from '@/offline/outboxStore';
import { useNetworkStore } from '@/offline/networkManager';
import { processOutboxQueue } from '@/offline/syncEngine';
import {
  LEGACY_IDB_QUERY_CACHE_KEY,
  PER_QUERY_IDB_PREFIX,
  QUERY_CACHE_BUSTER,
  cleanupLegacyMonolithicCache,
  shouldPersistQuery,
  type PersisterKvAdapter,
} from '@/offline/indexedDbPersister';
import type { OutboxItem } from '@/offline/types';
import type { ShoppingListItem, ShoppingListSummary } from '@/types/shopping';

vi.mock('idb-keyval', () => {
  const mem = new Map<string, unknown>();
  return {
    get: vi.fn(async (k: string) => mem.get(k)),
    set: vi.fn(async (k: string, v: unknown) => {
      mem.set(k, v);
    }),
    del: vi.fn(async (k: string) => {
      mem.delete(k);
    }),
    entries: vi.fn(async () => Array.from(mem.entries())),
    __mem: mem,
  };
});

function makeItem(
  id: number,
  listId: number,
  name: string,
  overrides: Partial<ShoppingListItem> = {}
): ShoppingListItem {
  return {
    id,
    shoppingListId: listId,
    productId: id * 10,
    productName: name,
    nameNormalized: name.toLowerCase(),
    quantity: 1,
    unitId: null,
    unitName: null,
    brandId: null,
    brandName: null,
    notes: null,
    isPurchased: false,
    createdAt: '2026-12-20T10:00:00Z',
    updatedAt: undefined,
    inventoryBatches: [],
    ...overrides,
  };
}

function makeNetworkAxiosError(config: InternalAxiosRequestConfig): AxiosError {
  const err = new AxiosError('Network Error', 'ERR_NETWORK', config);
  return err;
}

function makeHttpStatusAxiosError(
  status: number,
  detail: string,
  url: string
): AxiosError {
  const cfg = { url, headers: {} } as InternalAxiosRequestConfig;
  return new AxiosError(
    `Request failed with status ${status}`,
    'ERR_BAD_REQUEST',
    cfg,
    {},
    {
      data: { detail },
      status,
      statusText: String(status),
      headers: {},
      config: cfg,
    }
  );
}

describe('v15.9.17 Blocco B — Bulk Spesa per differenza & Offline Outbox', () => {
  beforeEach(async () => {
    const storageMap = new Map<string, string>();
    vi.stubGlobal('localStorage', {
      getItem: (k: string) => storageMap.get(k) ?? null,
      setItem: (k: string, v: string) => {
        storageMap.set(k, String(v));
      },
      removeItem: (k: string) => {
        storageMap.delete(k);
      },
      clear: () => {
        storageMap.clear();
      },
    });
    await useOutboxStore.getState().clear();
    useNetworkStore.setState({
      isOnline: true,
      isServerReachable: true,
      syncState: 'idle',
      pendingCount: 0,
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('formatta i messaggi toast esattamente secondo la specifica per differenza (silenzioso su successo pieno)', () => {
    const pureSuccess = formatBulkMoveOrCopyToastMessage({
      action: 'copy',
      processedCount: 3,
      skippedCount: 0,
      skippedItems: [],
    });
    expect(pureSuccess).toBeNull();

    const partial = formatBulkMoveOrCopyToastMessage({
      action: 'copy',
      processedCount: 12,
      skippedCount: 3,
      skippedItems: [
        { sourceItemId: 1, productName: 'latte', nameNormalized: 'latte', reason: 'already_open_in_target' },
        { sourceItemId: 2, productName: 'pane', nameNormalized: 'pane', reason: 'already_open_in_target' },
        { sourceItemId: 3, productName: 'uova', nameNormalized: 'uova', reason: 'already_open_in_target' },
      ],
    });
    expect(partial?.message).toBe('12 articoli copiati, 3 già presenti: latte, pane, uova');
    expect(partial?.type).toBe('warning');

    const manySkipped = formatBulkMoveOrCopyToastMessage({
      action: 'move',
      processedCount: 4,
      skippedCount: 5,
      skippedItems: ['latte', 'pane', 'uova', 'olio', 'sale'].map((n, idx) => ({
        sourceItemId: idx + 1,
        productName: n,
        nameNormalized: n,
        reason: 'already_open_in_target' as const,
      })),
    });
    expect(manySkipped?.message).toBe('4 articoli spostati, 5 già presenti: latte, pane, uova + altri 2');
    expect(manySkipped?.type).toBe('warning');

    const allSkipped = formatBulkMoveOrCopyToastMessage({
      action: 'copy',
      processedCount: 0,
      skippedCount: 2,
      skippedItems: [
        { sourceItemId: 1, productName: 'latte', nameNormalized: 'latte', reason: 'already_open_in_target' },
        { sourceItemId: 2, productName: 'pane', nameNormalized: 'pane', reason: 'already_open_in_target' },
      ],
    });
    expect(allSkipped?.message).toBe('Tutti gli articoli sono già nella lista');
    expect(allSkipped?.type).toBe('warning');
  });

  it('predice offline bulk-move per differenza lasciando i saltati nella lista di origine e intatti a destinazione', () => {
    const qc = new QueryClient();
    const srcItems = [
      makeItem(1, 10, 'latte'),
      makeItem(2, 10, 'pane', { quantity: 1, notes: 'da origine' }),
      makeItem(3, 10, 'uova'),
    ];
    const dstItems = [makeItem(20, 20, 'pane', { quantity: 5, notes: 'nota intatta' })];

    qc.setQueryData(shoppingQueryKeys.items(10), srcItems);
    qc.setQueryData(shoppingQueryKeys.items(20), dstItems);
    qc.setQueryData<ShoppingListSummary[]>(shoppingQueryKeys.lists(), [
      { id: 10, name: 'Origine', visibilityId: 1, statusId: 1, isCompleted: false, isDefault: false, canEdit: true, canDelete: true, openItemsCount: 3, purchasedItemsCount: 0, totalItemsCount: 3 },
      { id: 20, name: 'Destinazione', visibilityId: 1, statusId: 1, isCompleted: false, isDefault: false, canEdit: true, canDelete: true, openItemsCount: 1, purchasedItemsCount: 0, totalItemsCount: 1 },
    ]);

    const prediction = predictBulkMoveOrCopyDiff(qc, {
      action: 'move',
      sourceListId: 10,
      targetListId: 20,
      itemIds: [1, 2, 3, 1],
    });
    expect(prediction.processedIds).toEqual([1, 3]);
    expect(prediction.skippedCount).toBe(2);

    applyOptimisticBulkMoveOrCopy(qc, 10, prediction);

    const nextSrc = qc.getQueryData<ShoppingListItem[]>(shoppingQueryKeys.items(10)) ?? [];
    expect(nextSrc.map((x) => x.id)).toEqual([2]); // `pane` resta in origine!

    const nextDst = qc.getQueryData<ShoppingListItem[]>(shoppingQueryKeys.items(20)) ?? [];
    const targetPane = nextDst.find((x) => x.id === 20);
    expect(targetPane?.quantity).toBe(5);
    expect(targetPane?.notes).toBe('nota intatta');
  });

  it('Scenario Outbox 1 & 2: spunta offline seguita da bulk-delete offline — commit su 200 OK e ripristino spunta su 403', async () => {
    const origAdapter = apiClient.defaults.adapter;
    apiClient.defaults.adapter = async (config) => {
      throw makeNetworkAxiosError(config);
    };

    try {
      // Caso A: spunta offline su 101 + bulk-delete offline su [101, 102] -> 200 OK
      await apiClient.patch('/shopping/items/101', { is_purchased: true });
      await apiClient.post('/shopping/items/bulk-delete', {
        shopping_list_id: 10,
        item_ids: [101, 102],
        client_operation_id: 'op_bdel_ok',
      });

      const queuedA = useOutboxStore.getState().items;
      expect(queuedA).toHaveLength(2);
      expect(queuedA[0].supersededByBulkId).toBe(queuedA[1].id);
      expect(useNetworkStore.getState().pendingCount).toBe(1);

      vi.spyOn(useNetworkStore.getState(), 'checkReachability').mockResolvedValue(true);
      const sentUrlsA: string[] = [];
      vi.spyOn(axios, 'request');
      const axiosMockA = vi.fn(async (cfg: { url?: string }) => {
        sentUrlsA.push(String(cfg.url));
        return { status: 200, data: { deleted_ids: [101, 102], already_deleted_ids: [], deleted_count: 2 } };
      });
      // `syncEngine` invoca `axios({...})` (default export function): intercettiamo con adapter globale axios
      const origGlobalAdapter = axios.defaults.adapter;
      axios.defaults.adapter = async (cfg) => {
        const res = await axiosMockA({ url: cfg.url });
        return { data: res.data, status: res.status, statusText: 'OK', headers: {}, config: cfg };
      };

      try {
        const resA = await processOutboxQueue();
        expect(resA.succeeded).toBe(1);
        expect(sentUrlsA).toHaveLength(1);
        expect(sentUrlsA[0]).toContain('/shopping/items/bulk-delete');
        expect(useOutboxStore.getState().items).toHaveLength(0);
      } finally {
        axios.defaults.adapter = origGlobalAdapter;
      }

      // Caso B: spunta offline su 201 + bulk-delete offline su [201] -> server rifiuta bulk-delete con 403!
      // La spunta su 201 NON deve andare persa: viene ripristinata e sincronizzata subito dopo!
      await apiClient.patch('/shopping/items/201', { is_purchased: true });
      await apiClient.post('/shopping/items/bulk-delete', {
        shopping_list_id: 10,
        item_ids: [201],
        client_operation_id: 'op_bdel_403',
      });
      expect(useOutboxStore.getState().items).toHaveLength(2);

      const sentUrlsB: string[] = [];
      const origGlobalAdapterB = axios.defaults.adapter;
      axios.defaults.adapter = async (cfg) => {
        const u = String(cfg.url);
        sentUrlsB.push(u);
        if (u.includes('/shopping/items/bulk-delete')) {
          throw makeHttpStatusAxiosError(403, 'Solo owner può eliminare', u);
        }
        return { data: { id: 201, is_purchased: true }, status: 200, statusText: 'OK', headers: {}, config: cfg };
      };

      try {
        const resB = await processOutboxQueue();
        expect(resB.failed).toBe(1);
        expect(resB.succeeded).toBe(1);
        expect(sentUrlsB.some((u) => u.includes('/shopping/items/bulk-delete'))).toBe(true);
        expect(sentUrlsB.some((u) => u.includes('/shopping/items/201'))).toBe(true);
        expect(useOutboxStore.getState().items).toHaveLength(0);
      } finally {
        axios.defaults.adapter = origGlobalAdapterB;
      }
    } finally {
      apiClient.defaults.adapter = origAdapter;
    }
  });

  it('Scenario Outbox 3, 4 & 5: FIFO, bulk-move offline e retry dopo risposta persa (ECONNABORTED) con stesso client_operation_id', async () => {
    const origAdapter = apiClient.defaults.adapter;
    apiClient.defaults.adapter = async (config) => {
      throw makeNetworkAxiosError(config);
    };

    try {
      await apiClient.post('/shopping/items', { shopping_list_id: 10, product_name: 'biscotti' });
      const offlineMoveRes = await apiClient.post('/shopping/items/bulk-move', {
        source_list_id: 10,
        target_list_id: 20,
        item_ids: [11, 12],
        client_operation_id: 'op_move_retry_fixed',
      });
      expect((offlineMoveRes.data as { _offlineQueued?: boolean })._offlineQueued).toBe(true);
    } finally {
      apiClient.defaults.adapter = origAdapter;
    }

    vi.spyOn(useNetworkStore.getState(), 'checkReachability').mockResolvedValue(true);

    // 1° tentativo di sync: `/shopping/items` riesce, `/shopping/items/bulk-move` va in timeout `ECONNABORTED` (risposta persa)
    const seenOpIds: string[] = [];
    const seenOrder: string[] = [];
    const origGlobalAdapter = axios.defaults.adapter;
    let failBulkMoveOnce = true;
    axios.defaults.adapter = async (cfg) => {
      const u = String(cfg.url);
      seenOrder.push(u);
      if (u.includes('/shopping/items/bulk-move')) {
        const body = typeof cfg.data === 'string' ? JSON.parse(cfg.data) : cfg.data;
        seenOpIds.push(String((body as { client_operation_id?: string }).client_operation_id));
        if (failBulkMoveOnce) {
          failBulkMoveOnce = false;
          throw new AxiosError('timeout exceeded', 'ECONNABORTED', cfg);
        }
      }
      return { data: { ok: true }, status: 200, statusText: 'OK', headers: {}, config: cfg };
    };

    try {
      const firstFlush = await processOutboxQueue();
      expect(firstFlush.succeeded).toBe(1);
      expect(useOutboxStore.getState().items).toHaveLength(1);
      expect(useOutboxStore.getState().items[0].retryCount).toBe(1);

      // 2° tentativo di sync: rinvia lo STESSO `client_operation_id`, zero doppioni, coda svuotata
      const secondFlush = await processOutboxQueue();
      expect(secondFlush.succeeded).toBe(1);
      expect(useOutboxStore.getState().items).toHaveLength(0);
      expect(seenOpIds).toEqual(['op_move_retry_fixed', 'op_move_retry_fixed']);
      expect(seenOrder[0]).toContain('/shopping/items');
      expect(seenOrder[1]).toContain('/shopping/items/bulk-move');
    } finally {
      axios.defaults.adapter = origGlobalAdapter;
    }
  });

  it('Scenario Outbox 6: aggiornamento app (QUERY_CACHE_BUSTER v15.9.17) svuota le vecchie cache batches lasciando intatta IDB_OUTBOX_KEY', async () => {
    expect(QUERY_CACHE_BUSTER).toBe('v15.9.17');

    const fakeBatchQuery = {
      queryKey: ['shopping', 'batches', 'paged', {}],
      state: { status: 'success' },
    } as unknown as Query;
    const fakeListsQuery = {
      queryKey: ['shopping', 'lists'],
      state: { status: 'success' },
    } as unknown as Query;
    expect(shouldPersistQuery(fakeBatchQuery)).toBe(false);
    expect(shouldPersistQuery(fakeListsQuery)).toBe(true);

    const store = new Map<string, unknown>();
    const pendingOutbox: OutboxItem[] = [
      {
        id: 'outbox_upgrade_1',
        timestamp: Date.now(),
        url: '/shopping/items/bulk-move',
        method: 'POST',
        data: { source_list_id: 1, target_list_id: 2, item_ids: [9], client_operation_id: 'op_up_1' },
        retryCount: 0,
        status: 'pending',
      },
    ];
    store.set(LEGACY_IDB_QUERY_CACHE_KEY, { legacy: true });
    store.set(`${PER_QUERY_IDB_PREFIX}-["shopping","batches","all"]`, { oldBatches: [1, 2, 3] });
    store.set(`${PER_QUERY_IDB_PREFIX}-["shopping","batches","paged",{}]`, { page: 1 });
    store.set(`${PER_QUERY_IDB_PREFIX}-["shopping","lists"]`, { lists: [] });
    store.set(IDB_OUTBOX_KEY, pendingOutbox);

    const kv: PersisterKvAdapter = {
      get: async <T,>(k: string) => store.get(k) as T | undefined,
      set: async (k: string, v: PersistedQuery) => {
        store.set(k, v);
      },
      del: async (k: string) => {
        store.delete(k);
      },
      entries: async () => Array.from(store.entries()) as Array<[string, PersistedQuery]>,
    };

    await cleanupLegacyMonolithicCache(kv);

    expect(store.has(LEGACY_IDB_QUERY_CACHE_KEY)).toBe(false);
    expect(store.has(`${PER_QUERY_IDB_PREFIX}-["shopping","batches","all"]`)).toBe(false);
    expect(store.has(`${PER_QUERY_IDB_PREFIX}-["shopping","batches","paged",{}]`)).toBe(false);
    expect(store.has(`${PER_QUERY_IDB_PREFIX}-["shopping","lists"]`)).toBe(true);
    expect(store.get(IDB_OUTBOX_KEY)).toEqual(pendingOutbox);
  });
});
