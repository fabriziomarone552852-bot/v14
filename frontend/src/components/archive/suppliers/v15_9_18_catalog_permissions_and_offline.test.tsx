import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import axios, { AxiosError, type AxiosAdapter, type InternalAxiosRequestConfig } from 'axios';

vi.mock('react-dom', async () => {
  const actual = await vi.importActual<typeof import('react-dom')>('react-dom');
  return {
    ...actual,
    createPortal: (children: React.ReactNode) => children,
  };
});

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
  };
});

import { SupplierDetailModal } from './SupplierDetailModal';
import { BrandDetailModal } from './BrandDetailModal';
import { MobileSupplierDetailModal } from '@/mobile/components/modals/shopping/MobileSupplierDetailModal';
import { MobileBrandDetailModal } from '@/mobile/components/modals/shopping/MobileBrandDetailModal';
import type { EnrichedSupplier } from '@/hooks/useSupplierArchiveData';
import type { EnrichedBrand } from '@/hooks/useBrandArchiveData';
import { useOutboxStore } from '@/offline/outboxStore';
import { useNetworkStore } from '@/offline/networkManager';
import { processOutboxQueue } from '@/offline/syncEngine';
import * as trackerToastModule from '@/components/trackers/shared/TrackerToast';

const SAMPLE_SUPPLIER: EnrichedSupplier = {
  id: 10,
  name: 'esselunga',
  nameNormalized: 'esselunga',
  typeCode: 1,
  isActive: true,
  statusLabel: 'Attivo',
  purchaseCount: 2,
  lastPurchaseDate: '2026-12-10',
  batches: [],
};

const SAMPLE_BRAND: EnrichedBrand = {
  id: 20,
  name: 'de cecco',
  nameNormalized: 'de cecco',
  typeCode: 2,
  isActive: true,
  purchaseCount: 3,
  lastPurchaseDate: '2026-12-12',
  batches: [],
};

function renderWithQuery(ui: React.ReactElement): string {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return renderToStaticMarkup(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe('v15.9.18 Commit B — Permessi UI Negozi/Marche (Desktop & Mobile)', () => {
  beforeEach(() => {
    vi.stubGlobal('document', { body: {} });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('nasconde Modifica ed Elimina agli utenti non Admin in tutti e 4 i modali dettaglio', () => {
    const noop = vi.fn();

    const htmlSupDesktop = renderWithQuery(
      <SupplierDetailModal
        isOpen
        onClose={noop}
        supplier={SAMPLE_SUPPLIER}
        onEditClick={noop}
        onDeleteClick={noop}
        isSuperuser={false}
      />
    );
    expect(htmlSupDesktop).toContain('esselunga');
    expect(htmlSupDesktop).not.toContain('title="Modifica Fornitore"');
    expect(htmlSupDesktop).not.toContain('title="Elimina Fornitore"');

    const htmlSupMobile = renderWithQuery(
      <MobileSupplierDetailModal
        isOpen
        onClose={noop}
        supplier={SAMPLE_SUPPLIER}
        onEditClick={noop}
        onDeleteClick={noop}
        isSuperuser={false}
      />
    );
    expect(htmlSupMobile).toContain('esselunga');
    expect(htmlSupMobile).not.toContain('title="Modifica Negozio"');
    expect(htmlSupMobile).not.toContain('title="Elimina Negozio"');

    const htmlBrandDesktop = renderWithQuery(
      <BrandDetailModal
        isOpen
        onClose={noop}
        brand={SAMPLE_BRAND}
        onEditClick={noop}
        onDeleteClick={noop}
        isSuperuser={false}
      />
    );
    expect(htmlBrandDesktop).toContain('de cecco');
    expect(htmlBrandDesktop).not.toContain('title="Modifica Brand"');
    expect(htmlBrandDesktop).not.toContain('title="Elimina Brand"');

    const htmlBrandMobile = renderWithQuery(
      <MobileBrandDetailModal
        isOpen
        onClose={noop}
        brand={SAMPLE_BRAND}
        onEditClick={noop}
        onDeleteClick={noop}
        isSuperuser={false}
      />
    );
    expect(htmlBrandMobile).toContain('de cecco');
    expect(htmlBrandMobile).not.toContain('title="Modifica Brand"');
    expect(htmlBrandMobile).not.toContain('title="Elimina Brand"');
  });

  it('mostra Modifica ed Elimina agli Admin in Desktop e Mobile', () => {
    const noop = vi.fn();

    const htmlSupDesktop = renderWithQuery(
      <SupplierDetailModal
        isOpen
        onClose={noop}
        supplier={SAMPLE_SUPPLIER}
        onEditClick={noop}
        onDeleteClick={noop}
        isSuperuser
      />
    );
    expect(htmlSupDesktop).toContain('title="Modifica Fornitore"');
    expect(htmlSupDesktop).toContain('title="Elimina Fornitore"');

    const htmlSupMobile = renderWithQuery(
      <MobileSupplierDetailModal
        isOpen
        onClose={noop}
        supplier={SAMPLE_SUPPLIER}
        onEditClick={noop}
        onDeleteClick={noop}
        isSuperuser
      />
    );
    expect(htmlSupMobile).toContain('title="Modifica Negozio"');
    expect(htmlSupMobile).toContain('title="Elimina Negozio"');

    const htmlBrandDesktop = renderWithQuery(
      <BrandDetailModal
        isOpen
        onClose={noop}
        brand={SAMPLE_BRAND}
        onEditClick={noop}
        onDeleteClick={noop}
        isSuperuser
      />
    );
    expect(htmlBrandDesktop).toContain('title="Modifica Brand"');
    expect(htmlBrandDesktop).toContain('title="Elimina Brand"');

    const htmlBrandMobile = renderWithQuery(
      <MobileBrandDetailModal
        isOpen
        onClose={noop}
        brand={SAMPLE_BRAND}
        onEditClick={noop}
        onDeleteClick={noop}
        isSuperuser
      />
    );
    expect(htmlBrandMobile).toContain('title="Modifica Brand"');
    expect(htmlBrandMobile).toContain('title="Elimina Brand"');
  });
});

describe('v15.9.18 Commit B — Coda offline su operazione diventata vietata (403)', () => {
  let originalAdapter: AxiosAdapter | typeof axios.defaults.adapter;

  beforeEach(() => {
    originalAdapter = axios.defaults.adapter;
    vi.restoreAllMocks();
    useOutboxStore.setState({ items: [], isInitialized: true });
    useNetworkStore.setState({
      isOnline: true,
      isServerReachable: true,
      syncState: 'idle',
      pendingCount: 0,
      lastSyncError: null,
    });
    vi.spyOn(useNetworkStore.getState(), 'checkReachability').mockResolvedValue(true);
  });

  afterEach(() => {
    axios.defaults.adapter = originalAdapter;
  });

  it('rimuove l’azione 403 con toast chiaro, non blocca le successive e riallinea la cache', async () => {
    const qc = new QueryClient();
    const invalidateSpy = vi.spyOn(qc, 'invalidateQueries').mockResolvedValue(undefined);
    const toastSpy = vi.spyOn(trackerToastModule, 'showTrackerToast').mockImplementation(() => {});

    await useOutboxStore.getState().enqueue({
      url: '/shopping/suppliers/10',
      method: 'PATCH',
      data: { name: 'nuovo nome' },
    });
    await useOutboxStore.getState().enqueue({
      url: '/shopping/lists/1/items',
      method: 'POST',
      data: { product_name: 'latte' },
    });

    const adapterSpy = vi.fn(async (cfg: InternalAxiosRequestConfig) => {
      if (String(cfg.url).includes('/shopping/suppliers/10')) {
        throw new AxiosError('Forbidden', '403', cfg, undefined, {
          status: 403,
          statusText: 'Forbidden',
          headers: {},
          config: cfg,
          data: { detail: 'Solo gli amministratori possono modificare negozi o marche.' },
        });
      }
      return {
        status: 201,
        statusText: 'Created',
        headers: {},
        config: cfg,
        data: { id: 999 },
      };
    });
    axios.defaults.adapter = adapterSpy;

    const res = await processOutboxQueue(qc);
    expect(adapterSpy).toHaveBeenCalledTimes(2);
    expect(res).toEqual({ processed: 2, succeeded: 1, failed: 1 });
    expect(useOutboxStore.getState().items).toHaveLength(0);
    expect(toastSpy).toHaveBeenCalledWith(
      'Operazione non consentita: Solo gli amministratori possono modificare negozi o marche.',
      'warning',
      4500
    );
    expect(invalidateSpy).toHaveBeenCalled();
  });

  it('invalida le viste anche quando in coda c’è solo un’operazione 403 rifiutata', async () => {
    const qc = new QueryClient();
    const invalidateSpy = vi.spyOn(qc, 'invalidateQueries').mockResolvedValue(undefined);
    const toastSpy = vi.spyOn(trackerToastModule, 'showTrackerToast').mockImplementation(() => {});

    await useOutboxStore.getState().enqueue({
      url: '/shopping/suppliers/20',
      method: 'DELETE',
    });

    axios.defaults.adapter = vi.fn(async (cfg: InternalAxiosRequestConfig) => {
      throw new AxiosError('Forbidden', '403', cfg, undefined, {
        status: 403,
        statusText: 'Forbidden',
        headers: {},
        config: cfg,
        data: { detail: 'Solo gli amministratori possono eliminare negozi o marche.' },
      });
    });

    const res = await processOutboxQueue(qc);
    expect(res).toEqual({ processed: 1, succeeded: 0, failed: 1 });
    expect(useOutboxStore.getState().items).toHaveLength(0);
    expect(toastSpy).toHaveBeenCalledWith(
      'Operazione non consentita: Solo gli amministratori possono eliminare negozi o marche.',
      'warning',
      4500
    );
    expect(invalidateSpy).toHaveBeenCalled();
  });
});
