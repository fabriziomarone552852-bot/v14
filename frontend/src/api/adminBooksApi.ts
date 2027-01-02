// src/api/adminBooksApi.ts
// Client API tipizzato (zero any) per il Pannello Admin Libri (Blocco 7C, solo SuperUser).
import { apiClient as api } from './client';
import type {
  AdminBookEditionUpdatePayload,
  AdminBookMergeActionResponse,
  AdminBookMergeLedgerPage,
  AdminBookMergePreview,
  AdminBookMergeProposalItem,
  AdminBookMergeProposalsPage,
  AdminBookPurgePreview,
  AdminBookPurgeResponse,
  AdminBookSagaDetail,
  AdminBookSagaSummaryItem,
  AdminBookSagaUpdatePayload,
  AdminBooksOverviewCounts,
  AdminBookSplitPreview,
  AdminBookWorkBrief,
  AdminBookWorkDetailItem,
  AdminBookWorksPage,
  AdminBookWorkUpdatePayload,
} from '@/types/adminBooks';

export type * from '@/types/adminBooks';

export const adminBooksApi = {
  getOverviewCounts: async (signal?: AbortSignal): Promise<AdminBooksOverviewCounts> => {
    const { data } = await api.get<AdminBooksOverviewCounts>('/admin/books/overview-counts', { signal });
    return data;
  },
  listWorks: async (params: { q?: string; cursor?: string | null; limit?: number; signal?: AbortSignal }) => {
    const { data } = await api.get<AdminBookWorksPage>('/admin/books/works', {
      params: { q: params.q || undefined, cursor: params.cursor || undefined, limit: params.limit ?? 20 },
      signal: params.signal,
    });
    return data;
  },
  getWorkDetail: async (workId: number, signal?: AbortSignal): Promise<AdminBookWorkDetailItem> => {
    const { data } = await api.get<AdminBookWorkDetailItem>(`/admin/books/works/${workId}`, { signal });
    return data;
  },
  updateWork: async (workId: number, payload: AdminBookWorkUpdatePayload): Promise<AdminBookWorkDetailItem> => {
    const { data } = await api.patch<AdminBookWorkDetailItem>(`/admin/books/works/${workId}`, payload);
    return data;
  },
  updateEdition: async (editionId: number, payload: AdminBookEditionUpdatePayload): Promise<AdminBookWorkDetailItem> => {
    const { data } = await api.patch<AdminBookWorkDetailItem>(`/admin/books/editions/${editionId}`, payload);
    return data;
  },
  setSagaAutoLinkBlocked: async (workId: number, blocked: boolean): Promise<AdminBookWorkBrief> => {
    const { data } = await api.patch<AdminBookWorkBrief>(`/admin/books/works/${workId}/saga-auto-link`, { blocked });
    return data;
  },
  listProposals: async (params: { status?: string; cursor?: string | null; limit?: number; signal?: AbortSignal }) => {
    const { data } = await api.get<AdminBookMergeProposalsPage>('/admin/books/merge-proposals', {
      params: { status: params.status ?? 'pending', cursor: params.cursor || undefined, limit: params.limit ?? 20 },
      signal: params.signal,
    });
    return data;
  },
  approveProposal: async (proposalId: number, targetWorkId?: number): Promise<AdminBookMergeActionResponse> => {
    const { data } = await api.post<AdminBookMergeActionResponse>(
      `/admin/books/merge-proposals/${proposalId}/approve`,
      targetWorkId ? { target_work_id: targetWorkId } : {}
    );
    return data;
  },
  dismissProposal: async (proposalId: number): Promise<AdminBookMergeProposalItem> => {
    const { data } = await api.post<AdminBookMergeProposalItem>(
      `/admin/books/merge-proposals/${proposalId}/dismiss`
    );
    return data;
  },
  previewMerge: async (sourceWorkId: number, targetWorkId: number): Promise<AdminBookMergePreview> => {
    const { data } = await api.get<AdminBookMergePreview>('/admin/books/works/merge-preview', {
      params: { source_work_id: sourceWorkId, target_work_id: targetWorkId },
    });
    return data;
  },
  mergeWorks: async (sourceWorkId: number, targetWorkId: number): Promise<AdminBookMergeActionResponse> => {
    const { data } = await api.post<AdminBookMergeActionResponse>('/admin/books/works/merge', {
      source_work_id: sourceWorkId,
      target_work_id: targetWorkId,
    });
    return data;
  },
  previewSplit: async (sourceWorkId: number, editionIds: number[]): Promise<AdminBookSplitPreview> => {
    const { data } = await api.get<AdminBookSplitPreview>('/admin/books/works/split-preview', {
      params: { source_work_id: sourceWorkId, edition_ids: editionIds },
      paramsSerializer: { indexes: null },
    });
    return data;
  },
  splitEdition: async (
    sourceWorkId: number,
    editionIds: number[],
    newCanonicalTitle?: string
  ): Promise<AdminBookMergeActionResponse> => {
    const { data } = await api.post<AdminBookMergeActionResponse>('/admin/books/works/split-edition', {
      source_work_id: sourceWorkId,
      edition_ids: editionIds,
      new_canonical_title: newCanonicalTitle?.trim() || undefined,
    });
    return data;
  },
  listLedger: async (params: { cursor?: string | null; limit?: number; signal?: AbortSignal }) => {
    const { data } = await api.get<AdminBookMergeLedgerPage>('/admin/books/merge-ledger', {
      params: { cursor: params.cursor || undefined, limit: params.limit ?? 20 },
      signal: params.signal,
    });
    return data;
  },
  revertLedger: async (ledgerId: number): Promise<AdminBookMergeActionResponse> => {
    const { data } = await api.post<AdminBookMergeActionResponse>(`/admin/books/merge-ledger/${ledgerId}/revert`);
    return data;
  },
  listSagas: async (q?: string, signal?: AbortSignal): Promise<AdminBookSagaSummaryItem[]> => {
    const { data } = await api.get<AdminBookSagaSummaryItem[]>('/admin/books/sagas', {
      params: { q: q || undefined },
      signal,
    });
    return data;
  },
  getSagaDetail: async (sagaId: number, signal?: AbortSignal): Promise<AdminBookSagaDetail> => {
    const { data } = await api.get<AdminBookSagaDetail>(`/admin/books/sagas/${sagaId}`, { signal });
    return data;
  },
  updateSaga: async (sagaId: number, payload: AdminBookSagaUpdatePayload): Promise<AdminBookSagaSummaryItem> => {
    const { data } = await api.patch<AdminBookSagaSummaryItem>(`/admin/books/sagas/${sagaId}`, payload);
    return data;
  },
  mergeSagas: async (targetSagaId: number, sourceSagaId: number): Promise<AdminBookSagaSummaryItem> => {
    const { data } = await api.post<AdminBookSagaSummaryItem>(`/admin/books/sagas/${targetSagaId}/merge`, {
      source_saga_id: sourceSagaId,
    });
    return data;
  },
  previewPurgeSource: async (params: {
    source: 'apple_books' | 'open_library';
    action: 'clear' | 'update';
    work_id?: number;
    target_overview: boolean;
    target_cover: boolean;
  }): Promise<AdminBookPurgePreview> => {
    const { data } = await api.get<AdminBookPurgePreview>('/admin/books/purge-source-content/preview', { params });
    return data;
  },
  executePurgeSource: async (payload: {
    source: 'apple_books' | 'open_library';
    action: 'clear' | 'update';
    confirm: true;
    work_id?: number;
    target_overview: boolean;
    target_cover: boolean;
    new_overview?: string | null;
    new_cover_url?: string | null;
  }): Promise<AdminBookPurgeResponse> => {
    const { data } = await api.post<AdminBookPurgeResponse>('/admin/books/purge-source-content', payload);
    return data;
  },
};
