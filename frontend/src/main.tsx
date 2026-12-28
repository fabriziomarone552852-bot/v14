// src/main.tsx
import React from 'react';
import ReactDOM from 'react-dom/client';
import App from '@/App';
import './index.css';

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ReactQueryDevtools } from '@tanstack/react-query-devtools';
import {
  attachOptimisticQueryPersistence,
  cleanupLegacyMonolithicCache,
  createPerQueryIndexedDBPersister,
} from '@/offline/indexedDbPersister';
import { initNetworkManager } from '@/offline/networkManager';
import { processOutboxQueue, registerQueryClientForSync } from '@/offline/syncEngine';
import { useOutboxStore } from '@/offline/outboxStore';
import { reconcileInterruptedSeriesBurstsOnStartup } from '@/hooks/mutations/seriesBurstReconcile';

// 1. Persister IndexedDB per singola query (avvio istantaneo Home/Spesa, nessun blob unico)
const queryPersister = createPerQueryIndexedDBPersister();
void cleanupLegacyMonolithicCache();

// 2. Istanza React Query con persistenza fine-grained per-query (7 giorni di gcTime offline)
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      networkMode: 'offlineFirst', // Legge sempre prima IndexedDB anche all'avvio in Modalità Aereo
      refetchOnWindowFocus: false, // Gestito in modo selettivo da useCrossDeviceResumeSync (>= 60s)
      staleTime: 1000 * 60 * 5, // 5 minuti
      gcTime: 1000 * 60 * 60 * 24 * 7, // 7 giorni di conservazione per consultazione offline
      retry: 1,
      persister: queryPersister.persisterFn,
    },
  },
});

// Garantisce la persistenza su IndexedDB anche per aggiornamenti ottimistici e patch `setQueryData`
attachOptimisticQueryPersistence(queryClient, queryPersister);
registerQueryClientForSync(queryClient);

// 3. Inizializzazione Outbox Store & Listener Connettività Ibrida
void useOutboxStore.getState().init().then(() => {
  initNetworkManager(() => {
    void processOutboxQueue(queryClient);
  });
  // Avvia sincronizzazione di eventuali code residue e riallinea eventuali raffiche interrotte
  void processOutboxQueue(queryClient).finally(() => {
    void reconcileInterruptedSeriesBurstsOnStartup(queryClient);
  });
});

// 4. Bootstrap React
const rootEl = document.getElementById('root');
if (!rootEl) throw new Error('Root element #root not found in document');
ReactDOM.createRoot(rootEl).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
      <ReactQueryDevtools initialIsOpen={false} buttonPosition="bottom-right" />
    </QueryClientProvider>
  </React.StrictMode>
);
