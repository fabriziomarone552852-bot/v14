// src/hooks/mutations/bookProgressQueue.ts
// Coda FIFO per singolo libro (`v15.10.0` Blocco 6C):
// - Invia sempre la posizione assoluta con la data italiana (`Europe/Rome`) di quando l'utente ha agito.
// - Tocchi ravvicinati sullo stesso libro nello STESSO giorno italiano e con la stessa modalità
//   (`record_session`, `unit`) si riducono all'ultima posizione utile, SENZA mai perdere sessioni
//   di giorni diversi.
// - Libri diversi non si bloccano mai a vicenda.
// - In caso di errore (anche a metà raffica), annulla solo l'azione fallita e conserva le successive.
// - Risposte in ritardo non sovrascrivono mai uno stato ottimistico più recente ancora in coda.
import type { QueryClient } from '@tanstack/react-query';
import { booksApi } from '@/api/booksApi';
import { ApiHttpError } from '@/api/apiService';
import { bookKeys } from '@/hooks/queries/bookKeys';
import { useBookSyncConflictStore } from '@/offline/bookSyncConflictStore';
import { formatRomeDateIso } from '@/utils/bookIsbnUtils';
import {
  applyCanonicalBookMutation,
  isOfflineQueuedBookResponse,
} from './bookCacheUpdates';
import {
  isStaleProgressConflictDetail,
  type BookMutationResponse,
  type BookProgressUpdateRequest,
  type BookSummaryItem,
  type BookWorkDetailResponse,
} from '@/types/books';

interface QueuedProgressJob {
  seq: number;
  workId: number;
  payload: BookProgressUpdateRequest;
  coalesceKey: string;
  previousSummary: BookSummaryItem | undefined;
  previousDetail: BookWorkDetailResponse | undefined;
  resolvers: Array<{
    resolve: (res: BookMutationResponse | null) => void;
    reject: (err: unknown) => void;
  }>;
}

interface PerBookQueueState {
  running: boolean;
  pendingJobs: QueuedProgressJob[];
  latestSeq: number;
}

const queuesByWorkId = new Map<number, PerBookQueueState>();
let globalJobSeq = 0;

function buildCoalesceKey(payload: BookProgressUpdateRequest, romeDate: string): string {
  const rec = payload.record_session !== false ? 'sess' : 'corr';
  const noteFlag = payload.note && payload.note.trim() ? `note:${payload.note.trim()}` : 'nonote';
  return `${romeDate}|${payload.unit}|${rec}|${noteFlag}`;
}

function getOrCreateQueue(workId: number): PerBookQueueState {
  let q = queuesByWorkId.get(workId);
  if (!q) {
    q = { running: false, pendingJobs: [], latestSeq: 0 };
    queuesByWorkId.set(workId, q);
  }
  return q;
}

function applyOptimisticBookProgress(
  queryClient: QueryClient,
  workId: number,
  payload: BookProgressUpdateRequest,
  romeDate: string
): {
  previousSummary: BookSummaryItem | undefined;
  previousDetail: BookWorkDetailResponse | undefined;
} {
  const summaryList = queryClient.getQueryData<BookSummaryItem[]>(bookKeys.summary());
  const previousSummary = summaryList?.find((b) => b.work_id === workId);
  const previousDetail = queryClient.getQueryData<BookWorkDetailResponse>(bookKeys.detail(workId));

  const effPages =
    payload.total_pages_override ??
    previousSummary?.effective_total_pages ??
    previousDetail?.tracking?.effective_total_pages ??
    null;
  const effMins =
    payload.total_minutes_override ??
    previousSummary?.effective_total_minutes ??
    previousDetail?.tracking?.effective_total_minutes ??
    null;

  const computeNext = (
    curPage: number,
    curMins: number,
    curPct: number
  ): { page: number; mins: number; pct: number } => {
    if (payload.unit === 'pages') {
      const page = Math.max(0, Math.round(payload.value));
      const pct = effPages && effPages > 0 ? Math.min(100, Math.round((page / effPages) * 10000) / 100) : curPct;
      return { page, mins: curMins, pct };
    }
    if (payload.unit === 'minutes') {
      const mins = Math.max(0, Math.round(payload.value));
      const pct = effMins && effMins > 0 ? Math.min(100, Math.round((mins / effMins) * 10000) / 100) : curPct;
      return { page: curPage, mins, pct };
    }
    const pct = Math.max(0, Math.min(100, Math.round(payload.value * 100) / 100));
    const page = effPages && effPages > 0 ? Math.round((pct / 100) * effPages) : curPage;
    const mins = effMins && effMins > 0 ? Math.round((pct / 100) * effMins) : curMins;
    return { page, mins, pct };
  };

  if (previousSummary) {
    const next = computeNext(
      previousSummary.current_page,
      previousSummary.current_minutes,
      previousSummary.progress_percent
    );
    const nextStatus =
      previousSummary.status === 'to_read' && payload.value > 0
        ? 'reading'
        : previousSummary.status;
    queryClient.setQueryData<BookSummaryItem[]>(bookKeys.summary(), (old) =>
      old
        ? old.map((b) =>
            b.work_id === workId
              ? {
                  ...b,
                  status: nextStatus,
                  progress_unit: payload.unit,
                  current_page: next.page,
                  current_minutes: next.mins,
                  progress_percent: next.pct,
                  started_rome_date: b.started_rome_date ?? payload.started_rome_date ?? romeDate,
                  total_pages_override: payload.total_pages_override ?? b.total_pages_override,
                  total_minutes_override: payload.total_minutes_override ?? b.total_minutes_override,
                  effective_total_pages: effPages,
                  effective_total_minutes: effMins,
                }
              : b
          )
        : old
    );
  }

  if (previousDetail?.tracking) {
    const tr = previousDetail.tracking;
    const next = computeNext(tr.current_page, tr.current_minutes, tr.progress_percent);
    const nextStatus = tr.status === 'to_read' && payload.value > 0 ? 'reading' : tr.status;
    queryClient.setQueryData<BookWorkDetailResponse>(bookKeys.detail(workId), {
      ...previousDetail,
      tracking: {
        ...tr,
        status: nextStatus,
        progress_unit: payload.unit,
        current_page: next.page,
        current_minutes: next.mins,
        progress_percent: next.pct,
        started_rome_date: tr.started_rome_date ?? payload.started_rome_date ?? romeDate,
        total_pages_override: payload.total_pages_override ?? tr.total_pages_override,
        total_minutes_override: payload.total_minutes_override ?? tr.total_minutes_override,
        effective_total_pages: effPages,
        effective_total_minutes: effMins,
      },
    });
  }

  return { previousSummary, previousDetail };
}

function rollbackSingleBookProgress(
  queryClient: QueryClient,
  job: QueuedProgressJob
): void {
  if (job.previousSummary) {
    const prev = job.previousSummary;
    queryClient.setQueryData<BookSummaryItem[]>(bookKeys.summary(), (old) =>
      old ? old.map((b) => (b.work_id === job.workId ? prev : b)) : old
    );
  }
  if (job.previousDetail) {
    queryClient.setQueryData<BookWorkDetailResponse>(
      bookKeys.detail(job.workId),
      job.previousDetail
    );
  }
}

async function drainBookProgressQueue(
  queryClient: QueryClient,
  workId: number
): Promise<void> {
  const queue = queuesByWorkId.get(workId);
  if (!queue || queue.running) return;
  queue.running = true;

  try {
    while (queue.pendingJobs.length > 0) {
      const job = queue.pendingJobs.shift()!;
      try {
        const res = await booksApi.updateProgress(workId, job.payload);
        const hasNewerQueued = queue.pendingJobs.length > 0 || queue.latestSeq > job.seq;

        // Se è già in coda un aggiornamento più recente per questo libro, NON sovrascrivere
        // lo stato ottimistico con la risposta precedente (zero lampeggio), ma aggiorna stats_delta!
        if (!isOfflineQueuedBookResponse(res)) {
          if (!hasNewerQueued) {
            applyCanonicalBookMutation(queryClient, res);
          } else if (res.stats_delta) {
            queryClient.setQueryData(bookKeys.stats(), res.stats_delta);
          }
        }

        for (const r of job.resolvers) {
          r.resolve(res);
        }
      } catch (err: unknown) {
        const hasNewerQueued = queue.pendingJobs.length > 0;
        // Annulla solo questa azione se non ci sono già azioni più recenti sullo stesso libro
        if (!hasNewerQueued) {
          rollbackSingleBookProgress(queryClient, job);
        }

        if (
          err instanceof ApiHttpError &&
          err.status === 409 &&
          isStaleProgressConflictDetail(err.detail)
        ) {
          useBookSyncConflictStore.getState().addConflict({
            id: `live_${workId}_${job.seq}`,
            workId,
            conflict: err.detail,
            originalPayload: job.payload,
          });
        }

        for (const r of job.resolvers) {
          r.reject(err);
        }
      }
    }
  } finally {
    queue.running = false;
    if (queue.pendingJobs.length === 0) {
      queuesByWorkId.delete(workId);
    }
  }
}

/**
 * Accoda un aggiornamento di progresso per il singolo libro `workId`:
 * - applica subito lo stato ottimistico a `0ms`;
 * - allega automaticamente `session_rome_date` (e `session_date` UTC se l'utente registra "ora")
 *   così anche offline si preserva la data italiana del momento dell'azione;
 * - allega `client_base_updated_at` e `expected_cycle_number` per rilevare conflitti multi-dispositivo;
 * - coalesce i tocchi ravvicinati dello stesso giorno/modalità senza perdere giorni diversi.
 */
export function enqueueBookProgressUpdate(
  queryClient: QueryClient,
  workId: number,
  rawPayload: BookProgressUpdateRequest,
  nowDate: Date = new Date()
): Promise<BookMutationResponse | null> {
  const romeDate = rawPayload.session_rome_date ?? formatRomeDateIso(nowDate);
  const summaryList = queryClient.getQueryData<BookSummaryItem[]>(bookKeys.summary());
  const existingSummary = summaryList?.find((b) => b.work_id === workId);
  const existingDetail = queryClient.getQueryData<BookWorkDetailResponse>(bookKeys.detail(workId));

  const enrichedPayload: BookProgressUpdateRequest = {
    ...rawPayload,
    session_rome_date: romeDate,
    session_date:
      rawPayload.session_date !== undefined
        ? rawPayload.session_date
        : rawPayload.session_rome_date
          ? null
          : nowDate.toISOString(),
    client_base_updated_at:
      rawPayload.client_base_updated_at !== undefined
        ? rawPayload.client_base_updated_at
        : existingSummary?.updated_at ?? existingDetail?.tracking?.updated_at ?? null,
    expected_cycle_number:
      rawPayload.expected_cycle_number !== undefined
        ? rawPayload.expected_cycle_number
        : existingSummary?.current_cycle_number ??
          existingDetail?.tracking?.current_cycle_number ??
          null,
  };

  const { previousSummary, previousDetail } = applyOptimisticBookProgress(
    queryClient,
    workId,
    enrichedPayload,
    romeDate
  );

  const queue = getOrCreateQueue(workId);
  const seq = ++globalJobSeq;
  queue.latestSeq = seq;
  const coalesceKey = buildCoalesceKey(enrichedPayload, romeDate);

  return new Promise<BookMutationResponse | null>((resolve, reject) => {
    const lastPending = queue.pendingJobs[queue.pendingJobs.length - 1];
    if (lastPending && lastPending.coalesceKey === coalesceKey) {
      // Riduce i tocchi ravvicinati dello STESSO giorno/modalità all'ultima posizione utile
      lastPending.seq = seq;
      lastPending.payload = enrichedPayload;
      lastPending.resolvers.push({ resolve, reject });
    } else {
      queue.pendingJobs.push({
        seq,
        workId,
        payload: enrichedPayload,
        coalesceKey,
        previousSummary,
        previousDetail,
        resolvers: [{ resolve, reject }],
      });
    }

    void drainBookProgressQueue(queryClient, workId);
  });
}

export function getBookProgressQueuePendingCount(workId: number): number {
  const q = queuesByWorkId.get(workId);
  if (!q) return 0;
  return q.pendingJobs.length + (q.running ? 1 : 0);
}

export function resetBookProgressQueues(): void {
  queuesByWorkId.clear();
  globalJobSeq = 0;
}
