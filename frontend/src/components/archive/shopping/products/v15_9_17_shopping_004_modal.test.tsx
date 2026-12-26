import fs from 'node:fs';
import path from 'node:path';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider, QueryObserver } from '@tanstack/react-query';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '@/api/apiService';
import { fetchProductPriceInsights, shoppingQueryKeys } from '@/api/shoppingApi';
import { shouldPersistQuery } from '@/offline/indexedDbPersister';
import {
  computeWatchCalendarLoadGuardState,
  executeWatchCalendarRetry,
} from '@/hooks/trackers/useWatchCalendarLoadGuard';
import { getBrandJudgmentForDisplay } from '@/utils/shoppingBrandPreference';
import type { ProductPriceInsightsResult, ShoppingProductOption } from '@/types/shopping';
import { ProductPriceInsightsPanel } from './ProductPriceInsightsPanel';
import {
  getProductPriceInsightsLoadIssueMessage,
  readSavedPriceScope,
  savePriceScopePreference,
  SHOPPING_PRICE_SCOPE_STORAGE_KEY,
} from './useProductPriceInsights';

function collectTsFiles(dir: string): string[] {
  const entries = fs.readdirSync(dir, { withFileTypes: true });
  const files: string[] = [];
  for (const entry of entries) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...collectTsFiles(full));
    } else if (
      (entry.name.endsWith('.ts') || entry.name.endsWith('.tsx')) &&
      !entry.name.endsWith('.test.ts') &&
      !entry.name.endsWith('.test.tsx')
    ) {
      files.push(full);
    }
  }
  return files;
}

function renderWithQuery(node: React.ReactElement): string {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return renderToStaticMarkup(<QueryClientProvider client={qc}>{node}</QueryClientProvider>);
}

const SAMPLE_COMMUNITY_INSIGHTS: ProductPriceInsightsResult = {
  overallSummary: {
    productId: 69,
    productName: 'pasta',
    scope: 'community',
    totalBatches: 4,
    unfilteredTotalBatches: 4,
    personalUnfilteredBatches: 2,
    communityUnfilteredBatches: 4,
    validPriceCount: 3,
    personalBatches: 2,
    brandsCount: 2,
    primaryUnit: 'kg',
    hasMixedUnits: true,
    distinctUnits: ['conf', 'kg'],
    lowestPrice: 1.78,
    lowestSupplier: 'famila',
    lowestDate: '2026-12-10',
    lowestUnit: 'kg',
    avgPrice: 1.84,
    latestPrice: 1.9,
    latestSupplier: 'coop',
    latestDate: '2026-12',
    latestBrandName: 'de cecco',
    latestUnit: 'kg',
  },
  brands: [
    {
      brandKey: 'brand:73',
      brandId: 73,
      brandName: 'de cecco',
      isUnbranded: false,
      brandNotes: '👍 molto buono',
      batchCount: 4,
      validPriceCount: 3,
      personalBatchCount: 2,
      primaryUnit: 'kg',
      hasMixedUnits: true,
      distinctUnits: ['conf', 'kg'],
      lowestPrice: 1.78,
      lowestSupplier: 'famila',
      lowestDate: '2026-12-10',
      lowestUnit: 'kg',
      avgPrice: 1.84,
      latestPrice: 1.9,
      latestSupplier: 'coop',
      latestDate: '2026-12',
      latestUnit: 'kg',
      previewBatches: [
        {
          id: 501,
          productId: 69,
          productName: 'pasta',
          brandId: 73,
          brandName: 'de cecco',
          purchaseDate: '2026-12-10',
          quantityPurchased: 0.5,
          purchasePrice: 0.89,
          unitPrice: 1.78,
          supplierId: 4,
          supplierName: 'famila',
          unitName: 'kg',
          listName: 'Spesa Settimanale',
          notes: 'formato rigatoni trafilati',
          isOwn: true,
          isAccessible: true,
          canManage: true,
          isOnSale: true,
        },
        {
          id: 503,
          productId: 69,
          productName: 'pasta',
          brandId: 73,
          brandName: 'de cecco',
          purchaseDate: '2026-12-08',
          quantityPurchased: 1,
          purchasePrice: 1.85,
          unitPrice: 1.85,
          supplierId: 4,
          supplierName: 'famila',
          unitName: 'kg',
          listName: 'Lista Famiglia',
          notes: 'comprata da altro membro',
          isOwn: false,
          isAccessible: true,
          canManage: false,
          isOnSale: false,
        },
        {
          id: -482910384756,
          productId: 69,
          productName: 'pasta',
          brandId: 73,
          brandName: 'de cecco',
          purchaseDate: '2026-11',
          quantityPurchased: 1,
          purchasePrice: 1.9,
          unitPrice: 1.9,
          supplierId: 1,
          supplierName: 'coop',
          unitName: 'kg',
          listName: null,
          notes: null,
          isOwn: false,
          isAccessible: false,
          canManage: false,
          isOnSale: false,
        },
        {
          id: 502,
          productId: 69,
          productName: 'pasta',
          brandId: 73,
          brandName: 'de cecco',
          purchaseDate: '2026-12-26',
          quantityPurchased: 2,
          purchasePrice: 0,
          unitPrice: 0,
          supplierId: 4,
          supplierName: 'famila',
          unitName: 'kg',
          listName: 'Omaggi',
          notes: null,
          isOwn: true,
          isAccessible: true,
          canManage: true,
          isOnSale: false,
        },
      ],
      hasMoreBatches: false,
      nextCursor: null,
    },
  ],
  chronologicalPage: {
    items: [
      {
        id: 501,
        productId: 69,
        productName: 'pasta',
        brandId: 73,
        brandName: 'de cecco',
        purchaseDate: '2026-12-10',
        quantityPurchased: 0.5,
        purchasePrice: 0.89,
        unitPrice: 1.78,
        supplierId: 4,
        supplierName: 'famila',
        unitName: 'kg',
        listName: 'Spesa Settimanale',
        notes: 'formato rigatoni trafilati',
        isOwn: true,
        isAccessible: true,
        canManage: true,
        isOnSale: true,
      },
      {
        id: -482910384756,
        productId: 69,
        productName: 'pasta',
        brandId: 73,
        brandName: 'de cecco',
        purchaseDate: '2026-11',
        quantityPurchased: 1,
        purchasePrice: 1.9,
        unitPrice: 1.9,
        supplierId: 1,
        supplierName: 'coop',
        unitName: 'kg',
        listName: null,
        notes: null,
        isOwn: false,
        isAccessible: false,
        canManage: false,
        isOnSale: false,
      },
    ],
    nextCursor: null,
    hasMore: false,
    cursorReset: false,
  },
};

const SAMPLE_EMPTY_PERSONAL_WITH_JUDGED_BRAND: ProductPriceInsightsResult = {
  overallSummary: {
    productId: 69,
    productName: 'pasta',
    scope: 'personal',
    totalBatches: 0,
    unfilteredTotalBatches: 0,
    personalUnfilteredBatches: 0,
    communityUnfilteredBatches: 4,
    validPriceCount: 0,
    personalBatches: 0,
    brandsCount: 1,
    primaryUnit: null,
    hasMixedUnits: false,
    distinctUnits: [],
    lowestPrice: null,
    lowestSupplier: null,
    lowestDate: null,
    lowestUnit: null,
    avgPrice: null,
    latestPrice: null,
    latestSupplier: null,
    latestDate: null,
    latestBrandName: null,
    latestUnit: null,
  },
  brands: [
    {
      brandKey: 'brand:99',
      brandId: 99,
      brandName: 'garofalo',
      isUnbranded: false,
      brandNotes: '👍 da provare',
      batchCount: 0,
      validPriceCount: 0,
      personalBatchCount: 0,
      primaryUnit: null,
      hasMixedUnits: false,
      distinctUnits: [],
      lowestPrice: null,
      lowestSupplier: null,
      lowestDate: null,
      lowestUnit: null,
      avgPrice: null,
      latestPrice: null,
      latestSupplier: null,
      latestDate: null,
      latestUnit: null,
      previewBatches: [],
      hasMoreBatches: false,
      nextCursor: null,
    },
  ],
  chronologicalPage: {
    items: [],
    nextCursor: null,
    hasMore: false,
    cursorReset: false,
  },
};

describe('v15.9.17 (SHOPPING-004) — Personale/Community, Desktop Dropdown, Mobile Slider + Long-Press & Privacy', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('legge il giudizio sulla marca passando sempre dall’unica funzione getBrandJudgmentForDisplay in tutta l’app', () => {
    const srcRoot = path.resolve(__dirname, '../../../../');
    const allFiles = collectTsFiles(srcRoot);
    const directParseCallers = allFiles.filter((filePath) => {
      if (filePath.endsWith('shoppingBrandPreference.ts')) return false;
      const content = fs.readFileSync(filePath, 'utf-8');
      return content.includes('parseBrandPreference(');
    });
    expect(directParseCallers).toEqual([]);

    const catalog: ShoppingProductOption[] = [
      {
        id: 69,
        nameNormalized: 'pasta',
        displayName: 'pasta',
        productBrands: [
          {
            id: 134,
            productId: 69,
            brandId: 73,
            notes: '👍 molto buono',
            brand: { id: 73, nameNormalized: 'de cecco', typeCode: 2 },
          },
        ],
      },
    ];

    const resolved = getBrandJudgmentForDisplay({
      productId: 69,
      brandId: 73,
      products: catalog,
    });
    expect(resolved?.sentiment).toBe('positive');
    expect(resolved?.comment).toBe('molto buono');
  });

  it('ricorda l’ultima scelta Personale/Community in localStorage con default Personale', () => {
    const store = new Map<string, string>();
    const prevWindow = globalThis.window;
    Object.defineProperty(globalThis, 'window', {
      configurable: true,
      value: {
        localStorage: {
          getItem: (k: string) => store.get(k) ?? null,
          setItem: (k: string, v: string) => {
            store.set(k, v);
          },
        },
      },
    });
    try {
      expect(readSavedPriceScope()).toBe('personal');
      savePriceScopePreference('community');
      expect(store.get(SHOPPING_PRICE_SCOPE_STORAGE_KEY)).toBe('community');
      expect(readSavedPriceScope()).toBe('community');
      savePriceScopePreference('personal');
      expect(readSavedPriceScope()).toBe('personal');
    } finally {
      Object.defineProperty(globalThis, 'window', {
        configurable: true,
        value: prevWindow,
      });
    }
  });

  it('esegue 1 sola GET /shopping/products/{id}/price-insights con scope e la esclude da IndexedDB', async () => {
    const calls: Array<{ url: string; params?: Record<string, unknown> }> = [];
    vi.spyOn(api, 'get').mockImplementation((async (
      url: string,
      cfg?: { params?: Record<string, unknown> }
    ) => {
      calls.push({ url, params: cfg?.params });
      return {
        overall_summary: {
          product_id: 69,
          product_name: 'pasta',
          scope: 'personal',
          total_batches: 1,
          unfiltered_total_batches: 1,
          personal_unfiltered_batches: 1,
          community_unfiltered_batches: 4,
          valid_price_count: 1,
          personal_batches: 1,
          brands_count: 1,
          lowest_price: '1.78',
          lowest_supplier: 'famila',
          lowest_date: '2026-12-10',
          lowest_unit: 'kg',
          avg_price: '1.78',
          latest_price: '1.78',
          latest_supplier: 'famila',
          latest_date: '2026-12-10',
          latest_unit: 'kg',
        },
        brands: [],
        chronological_page: { items: [], next_cursor: null, has_more: false },
      };
    }) as typeof api.get);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const qKey = shoppingQueryKeys.productPriceInsights(69, 'personal', '');
    const obs = new QueryObserver(qc, {
      queryKey: qKey,
      queryFn: ({ signal }) => fetchProductPriceInsights(69, { scope: 'personal' }, signal),
    });
    const unsub = obs.subscribe(() => {});

    await vi.waitFor(() => {
      expect(obs.getCurrentResult().isSuccess).toBe(true);
    });

    expect(calls).toHaveLength(1);
    expect(calls[0].url).toBe('/shopping/products/69/price-insights');
    expect(calls[0].params?.scope).toBe('personal');
    const queryInCache = qc.getQueryCache().find({ queryKey: qKey })!;
    expect(shouldPersistQuery(queryInCache)).toBe(false);
    unsub();
  });

  it('non mostra mai falsi "0" durante il caricamento iniziale, usa spinner in sovraimpressione e recupera con "Riprova"', () => {
    const loadingHtml = renderWithQuery(
      <ProductPriceInsightsPanel
        productId={69}
        productName="pasta"
        productsCatalog={[]}
        scope="personal"
        onScopeChange={() => {}}
        isMobile={false}
        viewMode="by_brand"
        onViewModeChange={() => {}}
        searchInput=""
        onSearchInputChange={() => {}}
        debouncedSearch=""
        insights={undefined}
        isLoading={true}
        hasLoadIssue={false}
        loadIssueMessage={null}
        onRetry={() => {}}
        expandedBrandKeys={{}}
        onToggleBrand={() => {}}
        chronologicalItems={[]}
        hasMoreChronological={false}
        isLoadingMoreChrono={false}
        chronoLoadMoreError={null}
        onLoadMoreChronological={() => {}}
        getBrandBatches={(g) => g.previewBatches}
        getBrandPaginationState={() => ({ hasMore: false, isLoadingMore: false, loadMoreError: null })}
        onLoadMoreForBrand={() => {}}
      />
    );

    expect(loadingHtml).toContain('product-price-insights-loading-overlay');
    expect(loadingHtml).toContain('price-scope-dropdown-trigger');
    expect(loadingHtml).not.toContain('Personale (0)');
    expect(loadingHtml).not.toContain('Per Brand (0)');
    expect(loadingHtml).not.toContain('Cronologico (0)');

    const pausedGuard = computeWatchCalendarLoadGuardState({
      enabled: true,
      isPending: true,
      isPlaceholderData: false,
      isError: false,
      isPaused: true,
      isTimedOut: false,
    });
    const retryHtml = renderWithQuery(
      <ProductPriceInsightsPanel
        productId={69}
        productName="pasta"
        productsCatalog={[]}
        scope="personal"
        onScopeChange={() => {}}
        isMobile={false}
        viewMode="by_brand"
        onViewModeChange={() => {}}
        searchInput=""
        onSearchInputChange={() => {}}
        debouncedSearch=""
        insights={undefined}
        isLoading={pausedGuard.isLoading}
        hasLoadIssue={pausedGuard.hasLoadIssue}
        loadIssueMessage={getProductPriceInsightsLoadIssueMessage(pausedGuard.loadIssueReason)}
        onRetry={() => {}}
        expandedBrandKeys={{}}
        onToggleBrand={() => {}}
        chronologicalItems={[]}
        hasMoreChronological={false}
        isLoadingMoreChrono={false}
        chronoLoadMoreError={null}
        onLoadMoreChronological={() => {}}
        getBrandBatches={(g) => g.previewBatches}
        getBrandPaginationState={() => ({ hasMore: false, isLoadingMore: false, loadMoreError: null })}
        onLoadMoreForBrand={() => {}}
      />
    );

    expect(retryHtml).toContain('product-price-insights-retry-btn');
    expect(retryHtml).toContain('Riprova');
    expect(executeWatchCalendarRetry).toBeTypeOf('function');
  });

  it('Desktop: selettore a discesa Personale/Community, badge Tuo vs Lista condivisa vs Anonimo e pulsante Valuta', () => {
    const desktopHtml = renderWithQuery(
      <ProductPriceInsightsPanel
        productId={69}
        productName="pasta"
        productsCatalog={[]}
        scope="community"
        onScopeChange={() => {}}
        isMobile={false}
        viewMode="by_brand"
        onViewModeChange={() => {}}
        searchInput=""
        onSearchInputChange={() => {}}
        debouncedSearch=""
        insights={SAMPLE_COMMUNITY_INSIGHTS}
        isLoading={false}
        hasLoadIssue={false}
        loadIssueMessage={null}
        onRetry={() => {}}
        expandedBrandKeys={{ 'brand:73': true }}
        onToggleBrand={() => {}}
        chronologicalItems={SAMPLE_COMMUNITY_INSIGHTS.chronologicalPage.items}
        hasMoreChronological={false}
        isLoadingMoreChrono={false}
        chronoLoadMoreError={null}
        onLoadMoreChronological={() => {}}
        getBrandBatches={(g) => g.previewBatches}
        getBrandPaginationState={() => ({ hasMore: false, isLoadingMore: false, loadMoreError: null })}
        onLoadMoreForBrand={() => {}}
        onEditBatch={() => {}}
        onDeleteBatch={() => {}}
      />
    );

    expect(desktopHtml).toContain('price-scope-dropdown-trigger');
    expect(desktopHtml).toContain('Community (4)');
    expect(desktopHtml).not.toContain('mobile-price-scope-slider');
    // Pulsante Desktop per dare/modificare giudizio marca direttamente dal pannello prezzi
    expect(desktopHtml).toContain('rate-brand-btn-brand:73');
    expect(desktopHtml).toContain('molto buono');
    expect(desktopHtml).toContain('Confronto su kg');
    expect(desktopHtml).toContain('€1.78 / kg');
    expect(desktopHtml).toContain('0,00 € (omaggio)');
    // Proprio (#501): badge "Tuo", data completa GG/MM/AAAA, lista, note e pulsanti modifica/elimina
    expect(desktopHtml).toContain('batch-own-badge-501');
    expect(desktopHtml).toContain('10/12/2026');
    expect(desktopHtml).toContain('Spesa Settimanale');
    expect(desktopHtml).toContain('edit-batch-btn-501');
    // Lista condivisa di altro membro (#503): badge "Lista condivisa", dettagli completi, nessun edit se reader
    expect(desktopHtml).toContain('batch-shared-badge-503');
    expect(desktopHtml).toContain('08/12/2026');
    expect(desktopHtml).toContain('Lista Famiglia');
    expect(desktopHtml).toContain('comprata da altro membro');
    expect(desktopHtml).not.toContain('edit-batch-btn-503');
    // Acquisto altrui anonimo (-482910384756): solo MM/AAAA, Prezzo condiviso, zero pulsanti modifica/elimina
    expect(desktopHtml).toContain('11/2026');
    expect(desktopHtml).toContain('Prezzo condiviso');
    expect(desktopHtml).not.toContain('edit-batch-btn--482910384756');
    expect(desktopHtml).not.toContain('delete-batch-btn--482910384756');
  });

  it('Mobile: tab a sottolineatura Personale/Community, switcher Per Brand/Cronologico, stato vuoto con pulsante Community e marche giudicate senza acquisti (senza box hint grigio)', () => {
    const mobileHtml = renderWithQuery(
      <ProductPriceInsightsPanel
        productId={69}
        productName="pasta"
        productsCatalog={[]}
        scope="personal"
        onScopeChange={() => {}}
        isMobile={true}
        embedded={true}
        viewMode="by_brand"
        onViewModeChange={() => {}}
        searchInput=""
        onSearchInputChange={() => {}}
        debouncedSearch=""
        insights={SAMPLE_EMPTY_PERSONAL_WITH_JUDGED_BRAND}
        isLoading={false}
        hasLoadIssue={false}
        loadIssueMessage={null}
        onRetry={() => {}}
        expandedBrandKeys={{}}
        onToggleBrand={() => {}}
        chronologicalItems={[]}
        hasMoreChronological={false}
        isLoadingMoreChrono={false}
        chronoLoadMoreError={null}
        onLoadMoreChronological={() => {}}
        getBrandBatches={(g) => g.previewBatches}
        getBrandPaginationState={() => ({ hasMore: false, isLoadingMore: false, loadMoreError: null })}
        onLoadMoreForBrand={() => {}}
      />
    );

    // 1. Barra a due tab a sottolineatura: Personale [0] | Community [4] + Switcher: Per Brand (1) | Cronologico (0)
    expect(mobileHtml).toContain('mobile-price-scope-slider');
    expect(mobileHtml).toContain('border-b-2');
    expect(mobileHtml).toContain('border-blue-600 text-blue-700');
    expect(mobileHtml).toContain('>Personale<');
    expect(mobileHtml).toContain('>Community<');
    expect(mobileHtml).toContain('Per Brand (1)');
    expect(mobileHtml).toContain('Cronologico (0)');
    // 2. Stato vuoto Personale + pulsante per passare a Community
    expect(mobileHtml).toContain('Non hai ancora acquisti per questo prodotto');
    expect(mobileHtml).toContain('switch-to-community-btn');
    expect(mobileHtml).toContain('Passa a Community (4)');
    // 3. Nessun riquadro hint grigio "Tieni premuto...", ma marca giudicata mai comprata visibile con giudizio
    expect(mobileHtml).not.toContain('mobile-long-press-brand-hint');
    expect(mobileHtml).not.toContain('Tieni premuto su una marca per dare un giudizio');
    expect(mobileHtml).toContain('brand-price-group-brand:99');
    expect(mobileHtml).toContain('garofalo');
    expect(mobileHtml).toContain('da provare');
    expect(mobileHtml).not.toContain('rate-brand-btn-brand:99');
  });
});
