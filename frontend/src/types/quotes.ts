// frontend/src/types/quotes.ts

export interface Quote {
  id: number;
  text: string;
  author: string;
  quote_date?: string;
  is_personal?: boolean;
  base_count?: number;
  personal_count?: number;
}

export interface DailyQuoteResponse {
  id: number;
  text: string;
  author: string;
  quote_date: string;
  is_personal: boolean;
  base_count: number;
  personal_count: number;
}

export interface PersonalQuote {
  id: number;
  text: string;
  author: string | null;
  display_author: string;
  created_at: string;
  updated_at: string | null;
}

export interface BaseQuoteItem {
  ref_id: string;
  text: string;
  author: string;
}

export interface PersonalQuotesOverviewResponse {
  items: PersonalQuote[];
  base_items: BaseQuoteItem[];
  base_count: number;
  personal_count: number;
}

export type QuoteSourceFilter = 'all' | 'personal' | 'base';

export type ArchiveQuoteItem =
  | {
      key: string;
      source: 'personal';
      text: string;
      author: string;
      createdAt: string;
      personalQuote: PersonalQuote;
    }
  | {
      key: string;
      source: 'base';
      refId: string;
      text: string;
      author: string;
    };

export interface AuthorSummaryItem {
  author: string;
  totalCount: number;
  personalCount: number;
  baseCount: number;
}

export type QuotesArchiveTab = 'quotes' | 'authors';
export type AuthorSortField = 'author' | 'count';
export type AuthorSortDirection = 'asc' | 'desc';

export interface PersonalQuoteCreatePayload {
  text: string;
  author?: string | null;
}

export interface PersonalQuoteUpdatePayload {
  text?: string;
  author?: string | null;
}
