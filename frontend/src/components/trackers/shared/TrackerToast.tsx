// src/components/trackers/shared/TrackerToast.tsx
// Componente globale per avvisi non bloccanti di errore/avvertimento (`warning`)
// e banner foreground per notifiche push Android (`push`).
// REGOLA GLOBALE (v15.10.0 Blocco 7B-3-BIS): VIETATI toast di successo o informazione su tutta l'app.
import React, { useState, useEffect, useCallback } from 'react';
import { Bell, AlertTriangle } from 'lucide-react';

export type TrackerToastType = 'warning' | 'push';

export interface TrackerToastPayload {
  message: string;
  type?: TrackerToastType;
  duration?: number;
}

type ToastListener = (payload: TrackerToastPayload) => void;
const listeners = new Set<ToastListener>();

/**
 * Mostra un avviso temporaneo non bloccante per errori/avvertimenti (`warning`)
 * o per notifiche push in primo piano (`push`). Mai usare per conferme di successo o info.
 */
export const showTrackerToast = (
  message: string,
  type: TrackerToastType = 'warning',
  duration: number = 2500
) => {
  listeners.forEach((listener) => listener({ message, type, duration }));
};

export const TrackerToast: React.FC = () => {
  const [toast, setToast] = useState<TrackerToastPayload | null>(null);
  const [isVisible, setIsVisible] = useState(false);

  const handleShowToast = useCallback((payload: TrackerToastPayload) => {
    setToast(payload);
    setIsVisible(true);
  }, []);

  useEffect(() => {
    listeners.add(handleShowToast);
    return () => {
      listeners.delete(handleShowToast);
    };
  }, [handleShowToast]);

  useEffect(() => {
    if (!isVisible || !toast) return;

    const timer = setTimeout(() => {
      setIsVisible(false);
    }, toast.duration || 2500);

    return () => clearTimeout(timer);
  }, [isVisible, toast]);

  if (!toast || !isVisible) return null;

  const getIcon = () => {
    if (toast.type === 'push') {
      return <Bell className="w-4 h-4 text-blue-400 shrink-0" />;
    }
    return <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />;
  };

  return (
    <div
      role="status"
      aria-live="polite"
      className="fixed top-[calc(var(--vita-safe-top)+4rem)] left-1/2 -translate-x-1/2 z-[10070] pointer-events-none transition-all duration-300 ease-out transform animate-fadeIn max-w-[90vw] sm:max-w-md"
    >
      <div className="flex items-center gap-2.5 px-4 py-2.5 rounded-2xl bg-gray-900/95 text-white text-xs sm:text-sm font-medium shadow-2xl backdrop-blur-md border border-white/10 select-none">
        {getIcon()}
        <span className="line-clamp-2 break-words">{toast.message}</span>
      </div>
    </div>
  );
};
