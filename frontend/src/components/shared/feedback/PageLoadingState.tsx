// src/components/shared/feedback/PageLoadingState.tsx
// Stato di caricamento condiviso per tutte le pagine (Web e Mobile, primo caricamento incluso):
// - Mostra lo spinner con messaggi a rotazione finché il caricamento è nei tempi normali.
// - Se il server è bloccato/lento oltre `slowTimeoutMs` (default: DEFAULT_QUERY_SLOW_TIMEOUT_MS = 7000ms),
//   mostra `QueryLoadIssueBanner` con il pulsante "Riprova" senza mai lasciare uno spinner infinito,
//   mantenendo però attiva la richiesta in sottofondo per reti lente (se arriva la risposta la pagina si apre).
import React, { useState, useEffect, useCallback, useRef, useContext } from 'react';
import { QueryClient, QueryClientContext, onlineManager } from '@tanstack/react-query';
import { LoadingIcon } from '@/components/shared/utils/Icons';
import { DEFAULT_QUERY_SLOW_TIMEOUT_MS } from '@/hooks/ui/useQueryLoadGuard';
import { QueryLoadIssueBanner } from './QueryLoadIssueBanner';

export async function retryActiveQueries(
  queryClient: QueryClient | null | undefined,
  onRetry?: () => void | Promise<unknown>
): Promise<void> {
  if (typeof navigator === 'undefined' || navigator.onLine !== false) {
    onlineManager.setOnline(true);
  }
  if (onRetry) {
    await onRetry();
  } else if (queryClient) {
    await queryClient.cancelQueries({ type: 'active' });
    await queryClient.refetchQueries({ type: 'active' });
  }
}

interface PageLoadingStateProps {
  /** Array di frasi a rotazione da mostrare sotto lo spinner */
  messages: string[];
  /** Intervallo in ms tra una frase e l'altra (default: 2500ms) */
  intervalMs?: number;
  /** Tempo massimo in ms prima di mostrare il pulsante "Riprova" (default: 7000ms) */
  slowTimeoutMs?: number;
  /** Callback opzionale di retry; se omessa annulla le query bloccate e rilancia il refetch attivo */
  onRetry?: () => void | Promise<unknown>;
}

const PageLoadingState: React.FC<PageLoadingStateProps> = ({
  messages,
  intervalMs = 2500,
  slowTimeoutMs = DEFAULT_QUERY_SLOW_TIMEOUT_MS,
  onRetry,
}) => {
  const queryClient = useContext(QueryClientContext);
  const [currentIndex, setCurrentIndex] = useState<number>(0);
  const [isVisible, setIsVisible] = useState<boolean>(true);
  const [isTimedOut, setIsTimedOut] = useState<boolean>(false);
  const [isRetrying, setIsRetrying] = useState<boolean>(false);
  const [attempt, setAttempt] = useState<number>(0);
  const timeoutRef = useRef<number | null>(null);

  const cycleMessage = useCallback(() => {
    setIsVisible(false);
    if (timeoutRef.current !== null) {
      window.clearTimeout(timeoutRef.current);
    }
    timeoutRef.current = window.setTimeout(() => {
      setCurrentIndex((prev) => (prev + 1) % messages.length);
      setIsVisible(true);
    }, 300);
  }, [messages.length]);

  useEffect(() => {
    if (messages.length <= 1 || isTimedOut) return;

    const interval = window.setInterval(() => {
      cycleMessage();
    }, intervalMs);

    return () => {
      window.clearInterval(interval);
      if (timeoutRef.current !== null) {
        window.clearTimeout(timeoutRef.current);
      }
    };
  }, [cycleMessage, intervalMs, messages.length, isTimedOut]);

  useEffect(() => {
    setIsTimedOut(false);
    const guardTimer = window.setTimeout(() => {
      setIsTimedOut(true);
    }, slowTimeoutMs);
    return () => window.clearTimeout(guardTimer);
  }, [slowTimeoutMs, attempt]);

  const handleRetry = useCallback(async () => {
    if (isRetrying) return;
    setIsRetrying(true);
    setIsTimedOut(false);
    setAttempt((prev) => prev + 1);
    try {
      await retryActiveQueries(queryClient, onRetry);
    } finally {
      setIsRetrying(false);
    }
  }, [isRetrying, onRetry, queryClient]);

  if (isTimedOut) {
    return (
      <div className="flex flex-col items-center justify-center h-full p-6 select-none">
        <QueryLoadIssueBanner
          message="Il server sta impiegando troppo tempo a rispondere. Verifica la connessione o tocca Riprova."
          onRetry={() => void handleRetry()}
          isRetrying={isRetrying}
        />
      </div>
    );
  }

  const currentMessage = messages[currentIndex] ?? '';

  return (
    <div className="flex flex-col items-center justify-center h-full gap-4 select-none">
      <LoadingIcon className="w-8 h-8 text-blue-500 animate-spin" />
      <p
        className={`text-sm font-medium text-gray-500 text-center max-w-sm transition-all duration-300 ease-in-out ${
          isVisible ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-1'
        }`}
      >
        {currentMessage}
      </p>
    </div>
  );
};

export default PageLoadingState;
