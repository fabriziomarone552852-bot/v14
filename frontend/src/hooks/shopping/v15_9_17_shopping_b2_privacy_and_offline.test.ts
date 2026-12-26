import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios';
import { apiClient } from '@/api/client';
import {
  deleteInventoryBatch,
  fetchPagedInventoryBatches,
  updateInventoryBatch,
} from '@/api/shopping/shoppingInventoryApi';
import { computePriceStatistics } from '@/components/shared/shopping/shoppingPriceUtils';
import { useOutboxStore } from '@/offline/outboxStore';
import { useNetworkStore } from '@/offline/networkManager';
import { processOutboxQueue } from '@/offline/syncEngine';
import {
  formatCatalogShortDate,
  formatToItalianShortDate,
  isFullIsoDate,
  resolveEditablePurchaseDate,
} from '@/utils/dateUtils';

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

function makeNetworkAxiosError(config: InternalAxiosRequestConfig): AxiosError {
  return new AxiosError('Network Error', 'ERR_NETWORK', config);
}

describe('v15.9.17 Blocco B2 — Privacy Date YYYY-MM, Permessi UI & Eliminazione Offline', () => {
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

  it('formatta correttamente le date anonime YYYY-MM (solo mese/anno) senza mai inventare il giorno', () => {
    expect(formatToItalianShortDate('2026-11')).toBe('11/2026');
    expect(formatToItalianShortDate('2026-11-19')).toBe('19/11/2026');
    expect(formatCatalogShortDate('2026-11')).toBe('11/2026');
    expect(isFullIsoDate('2026-11')).toBe(false);
    expect(isFullIsoDate('2026-11-19')).toBe(true);

    // Un campo di modifica data non riceve mai "2026-11": ripiega su una data completa valida
    const resolved = resolveEditablePurchaseDate('2026-11', null, '2026-10-05');
    expect(resolved).toBe('2026-10-05');
    const fallbackToday = resolveEditablePurchaseDate('2026-11');
    expect(isFullIsoDate(fallbackToday)).toBe(true);
  });

  it('computePriceStatistics confronta le date anonime YYYY-MM a granularità mensile senza scartare il mese limite', () => {
    const cutoff = new Date(Date.UTC(2025, 11, 26)); // 26 dicembre 2025
    const stats = computePriceStatistics(
      [
        { unitPrice: 1.9, purchaseDate: '2025-12', supplierName: 'Coop', isOnSale: true },
        { unitPrice: 2.4, purchaseDate: '2026-03-14', supplierName: 'Conad', isOnSale: false },
        { unitPrice: 1.5, purchaseDate: '2025-11', supplierName: 'Vecchio', isOnSale: false },
      ],
      cutoff
    );
    expect(stats.count).toBe(2);
    expect(stats.bestPrice).toBe(1.9);
    expect(stats.bestDate).toBe('2025-12');
    expect(stats.latestPrice).toBe(2.4);
    expect(stats.latestDate).toBe('2026-03-14');
  });

  it('fetchPagedInventoryBatches propaga admin_view=true e mappa isOwn / canManage / personalCount', async () => {
    const origAdapter = apiClient.defaults.adapter;
    let capturedParams: Record<string, unknown> = {};
    apiClient.defaults.adapter = async (cfg) => {
      capturedParams = (cfg.params ?? {}) as Record<string, unknown>;
      return {
        status: 200,
        statusText: 'OK',
        headers: {},
        config: cfg,
        data: {
          items: [
            {
              id: -741852963,
              product_id: 10,
              product_name: 'latte',
              purchase_date: '2026-12',
              quantity_purchased: '1',
              purchase_price: '1.49',
              unit_price: '1.49',
              supplier_id: 2,
              supplier_name: 'coop',
              unit_name: 'l',
              list_name: null,
              notes: null,
              is_seed: null,
              is_own: false,
              can_manage: false,
              is_on_sale: true,
            },
          ],
          next_cursor: null,
          has_more: false,
          summary: {
            total_count: 1,
            personal_count: 0,
            unfiltered_total_count: 1,
            total_amount: '0.00',
            anomalies_count: 0,
            offers_count: 1,
          },
        },
      };
    };

    try {
      const res = await fetchPagedInventoryBatches({ adminView: true, limit: 25 });
      expect(capturedParams.admin_view).toBe(true);
      expect(res.summary.personalCount).toBe(0);
      expect(res.summary.totalAmount).toBe(0);
      expect(res.items[0].id).toBe(-741852963);
      expect(res.items[0].purchaseDate).toBe('2026-12');
      expect(res.items[0].isOwn).toBe(false);
      expect(res.items[0].canManage).toBe(false);
      expect(res.items[0].isSeed).toBe(false);
    } finally {
      apiClient.defaults.adapter = origAdapter;
    }
  });

  it('accoda e sincronizza offline sia DELETE /shopping/items/{id} singolo sia POST /shopping/items/bulk-delete senza toccare /inventory-batches', async () => {
    const origAdapter = apiClient.defaults.adapter;
    apiClient.defaults.adapter = async (cfg) => {
      throw makeNetworkAxiosError(cfg);
    };

    try {
      await apiClient.delete('/shopping/items/501');
      await apiClient.post('/shopping/items/bulk-delete', {
        shopping_list_id: 7,
        item_ids: [502, 503],
        client_operation_id: 'b2_offline_bdel',
      });
    } finally {
      apiClient.defaults.adapter = origAdapter;
    }

    expect(useOutboxStore.getState().items).toHaveLength(2);
    vi.spyOn(useNetworkStore.getState(), 'checkReachability').mockResolvedValue(true);

    const syncedCalls: Array<{ method: string; url: string }> = [];
    const origGlobal = axios.defaults.adapter;
    axios.defaults.adapter = async (cfg) => {
      syncedCalls.push({
        method: String(cfg.method || 'GET').toUpperCase(),
        url: String(cfg.url),
      });
      if (String(cfg.url).includes('/bulk-delete')) {
        return {
          status: 200,
          statusText: 'OK',
          headers: {},
          config: cfg,
          data: { deleted_ids: [502, 503], already_deleted_ids: [], deleted_count: 2 },
        };
      }
      return { status: 204, statusText: 'No Content', headers: {}, config: cfg, data: null };
    };

    try {
      const flush = await processOutboxQueue();
      expect(flush.succeeded).toBe(2);
      expect(useOutboxStore.getState().items).toHaveLength(0);
      expect(syncedCalls).toHaveLength(2);
      expect(syncedCalls[0]).toEqual({
        method: 'DELETE',
        url: expect.stringContaining('/shopping/items/501'),
      });
      expect(syncedCalls[1]).toEqual({
        method: 'POST',
        url: expect.stringContaining('/shopping/items/bulk-delete'),
      });
      expect(syncedCalls.some((c) => c.url.includes('inventory-batches'))).toBe(false);
    } finally {
      axios.defaults.adapter = origGlobal;
    }
  });

  it('blocca lato client updateInventoryBatch e deleteInventoryBatch su ID negativi o > MAX_SAFE_INTEGER senza mai accodarli in Outbox', async () => {
    const origAdapter = apiClient.defaults.adapter;
    let networkCalled = false;
    apiClient.defaults.adapter = async (cfg) => {
      networkCalled = true;
      throw makeNetworkAxiosError(cfg);
    };

    try {
      for (const badId of [-1, -741852963, 0, Number.MAX_SAFE_INTEGER + 1]) {
        await expect(updateInventoryBatch(badId, { purchasePrice: 1.99 })).rejects.toThrow(
          /anonime o non valide/i
        );
        await expect(deleteInventoryBatch(badId)).rejects.toThrow(/anonime o non valide/i);
      }
      expect(networkCalled).toBe(false);
      expect(useOutboxStore.getState().items).toHaveLength(0);
    } finally {
      apiClient.defaults.adapter = origAdapter;
    }
  });

  it('syncEngine non scambia mai /shopping/inventory-batches/-<id> per un ID temporaneo offline su errore 500, mentre scarta i veri temp ID /tasks/-<ts>', async () => {
    await useOutboxStore.getState().enqueue({
      method: 'PATCH',
      url: '/shopping/inventory-batches/-741852963',
      data: { purchase_price: 2.5 },
    });
    await useOutboxStore.getState().enqueue({
      method: 'PATCH',
      url: '/tasks/-1766000000000',
      data: { title: 'temp offline' },
    });
    expect(useOutboxStore.getState().items).toHaveLength(2);

    vi.spyOn(useNetworkStore.getState(), 'checkReachability').mockResolvedValue(true);
    const origGlobal = axios.defaults.adapter;
    axios.defaults.adapter = async (cfg) => {
      throw new AxiosError('Server Error', 'ERR_BAD_RESPONSE', cfg, undefined, {
        status: 500,
        statusText: 'Internal Server Error',
        headers: {},
        config: cfg,
        data: { detail: 'Boom' },
      });
    };

    try {
      await processOutboxQueue();
      const remaining = useOutboxStore.getState().items;
      expect(remaining).toHaveLength(1);
      expect(remaining[0].url).toBe('/shopping/inventory-batches/-741852963');
      expect(remaining[0].status).toBe('failed');
    } finally {
      axios.defaults.adapter = origGlobal;
    }
  });

  it('fetchPagedInventoryBatches mappa cursor_reset=true quando il server fa ripartire dalla prima pagina', async () => {
    const origAdapter = apiClient.defaults.adapter;
    apiClient.defaults.adapter = async (cfg) => ({
      status: 200,
      statusText: 'OK',
      headers: {},
      config: cfg,
      data: {
        items: [],
        next_cursor: null,
        has_more: false,
        cursor_reset: true,
        summary: {
          total_count: 0,
          personal_count: 0,
          unfiltered_total_count: 0,
          total_amount: '0.00',
          anomalies_count: 0,
          offers_count: 0,
        },
      },
    });

    try {
      const res = await fetchPagedInventoryBatches({ cursor: 'stale_cursor_token' });
      expect(res.cursorReset).toBe(true);
    } finally {
      apiClient.defaults.adapter = origAdapter;
    }
  });
});
