// frontend/src/hooks/useDailyQuote.ts
import { useState, useEffect, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { quotesApi } from '@/api/quotesApi';
import { useAuth } from '@/context/AuthContext';
import { DEFAULT_FALLBACK_QUOTE, toLocalDateKey } from '@/utils/quoteUtils';
import type { Quote } from '@/types/quotes';

export interface UseDailyQuoteReturn {
  quote: Quote;
  isTodayQuote: boolean;
}

interface DailyQuoteCacheEntry {
  quote_date: string;
  quote: Quote;
}

const CACHE_PREFIX = 'vita_daily_quote_cache_v1_';

const readCachedDailyQuote = (userId: number | undefined, dateKey: string): Quote | undefined => {
  if (!userId) return undefined;
  try {
    const raw = localStorage.getItem(`${CACHE_PREFIX}${userId}`);
    if (!raw) return undefined;
    const parsed = JSON.parse(raw) as Partial<DailyQuoteCacheEntry>;
    if (
      parsed.quote_date === dateKey &&
      parsed.quote &&
      typeof parsed.quote.text === 'string' &&
      typeof parsed.quote.author === 'string'
    ) {
      return parsed.quote;
    }
  } catch {
    // Ignora errori localStorage
  }
  return undefined;
};

const writeCachedDailyQuote = (
  userId: number | undefined,
  dateKey: string,
  quote: Quote
): void => {
  if (!userId) return;
  try {
    const entry: DailyQuoteCacheEntry = { quote_date: dateKey, quote };
    localStorage.setItem(`${CACHE_PREFIX}${userId}`, JSON.stringify(entry));
  } catch {
    // Ignora errori storage
  }
};

/**
 * Custom Hook per la citazione del giorno sincronizzata dal backend.
 * Usa React Query + cache locale istantanea per evitare layout shift all'avvio
 * e aggiorna automaticamente allo scoccare della mezzanotte locale.
 */
export const useDailyQuote = (): UseDailyQuoteReturn => {
  const { user, isAuthenticated } = useAuth();
  const [dateKey, setDateKey] = useState<string>(() => toLocalDateKey());

  useEffect(() => {
    const timer = window.setInterval(() => {
      const nextDateKey = toLocalDateKey();
      setDateKey((prev) => (prev !== nextDateKey ? nextDateKey : prev));
    }, 60 * 1000);

    return () => window.clearInterval(timer);
  }, []);

  const cachedQuote = useMemo(
    () => readCachedDailyQuote(user?.id, dateKey),
    [user?.id, dateKey]
  );

  const { data } = useQuery<Quote>({
    queryKey: ['dailyQuote', user?.id, dateKey],
    queryFn: async () => {
      const response = await quotesApi.getDaily(dateKey);
      writeCachedDailyQuote(user?.id, dateKey, response);
      return response;
    },
    enabled: isAuthenticated && Boolean(user?.id),
    staleTime: 1000 * 60 * 15,
    placeholderData: cachedQuote,
  });

  return {
    quote: data ?? cachedQuote ?? DEFAULT_FALLBACK_QUOTE,
    isTodayQuote: true,
  };
};
