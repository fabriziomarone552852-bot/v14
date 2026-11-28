// frontend/src/api/quotesApi.ts
import { api } from '@/api/apiService';
import type {
  DailyQuoteResponse,
  PersonalQuote,
  PersonalQuoteCreatePayload,
  PersonalQuoteUpdatePayload,
  PersonalQuotesOverviewResponse,
} from '@/types/quotes';

const unwrap = <T>(result: T | null, label: string): T => {
  if (result === null) {
    throw new Error(`Risposta vuota inattesa dal server (${label})`);
  }
  return result;
};

export const quotesApi = {
  getDaily: async (quoteDate: string): Promise<DailyQuoteResponse> =>
    unwrap(
      await api.get<DailyQuoteResponse>(
        `/api/v1/quotes/daily?quote_date=${encodeURIComponent(quoteDate)}`
      ),
      'getDaily'
    ),

  listPersonal: async (): Promise<PersonalQuotesOverviewResponse> =>
    unwrap(
      await api.get<PersonalQuotesOverviewResponse>('/api/v1/quotes/personal'),
      'listPersonal'
    ),

  createPersonal: async (
    payload: PersonalQuoteCreatePayload
  ): Promise<PersonalQuote> =>
    unwrap(
      await api.post<PersonalQuote, PersonalQuoteCreatePayload>(
        '/api/v1/quotes/personal',
        payload
      ),
      'createPersonal'
    ),

  updatePersonal: async (
    quoteId: number,
    payload: PersonalQuoteUpdatePayload
  ): Promise<PersonalQuote> =>
    unwrap(
      await api.patch<PersonalQuote, PersonalQuoteUpdatePayload>(
        `/api/v1/quotes/personal/${quoteId}`,
        payload
      ),
      'updatePersonal'
    ),

  deletePersonal: async (quoteId: number): Promise<void> => {
    await api.delete<void>(`/api/v1/quotes/personal/${quoteId}`);
  },
};
