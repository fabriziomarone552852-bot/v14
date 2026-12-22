// src/components/admin/health/useAdminSeriesProgress.ts
import { useCallback, useEffect, useState } from 'react';
import {
  fetchAdminSeriesProgressStatus,
  triggerAdminSeriesProgressCheck,
  updateAdminSeriesProgressMode,
  type AdminSeriesProgressStatus,
  type SeriesProgressMode,
} from '@/api/adminSeriesProgressApi';
import { extractErrorMessage } from '@/utils/errorUtils';

export function useAdminSeriesProgress() {
  const [status, setStatus] = useState<AdminSeriesProgressStatus | null>(null);
  const [loading, setLoading] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [pendingMode, setPendingMode] = useState<SeriesProgressMode | null>(null);

  const loadStatus = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchAdminSeriesProgressStatus();
      setStatus(data);
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Impossibile leggere la diagnostica Progressi Serie TV.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  const requestModeChange = (nextMode: SeriesProgressMode) => {
    if (status && nextMode === status.mode) {
      setPendingMode(null);
      return;
    }
    setFeedback(null);
    setError(null);
    setPendingMode(nextMode);
  };

  const cancelModeChange = () => {
    setPendingMode(null);
  };

  const confirmModeChange = async () => {
    if (!pendingMode) return;
    setActionBusy(true);
    setError(null);
    setFeedback(null);
    try {
      const updated = await updateAdminSeriesProgressMode(pendingMode);
      setStatus(updated);
      setFeedback(`Modalità progressi Serie TV aggiornata a "${updated.mode.toUpperCase()}".`);
      setPendingMode(null);
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Errore durante il cambio modalità.'));
    } finally {
      setActionBusy(false);
    }
  };

  const runCheckNow = async () => {
    setActionBusy(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await triggerAdminSeriesProgressCheck();
      setStatus(res.status);
      setFeedback(res.message);
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Errore durante la verifica / backfill dei progressi.'));
    } finally {
      setActionBusy(false);
    }
  };

  return {
    status,
    loading,
    actionBusy,
    error,
    feedback,
    pendingMode,
    loadStatus,
    requestModeChange,
    cancelModeChange,
    confirmModeChange,
    runCheckNow,
  };
}
