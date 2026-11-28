// src/components/time-capsules/useTimeCapsulePageLogic.ts
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { format, addDays, addMonths, addYears } from 'date-fns';
import { it } from 'date-fns/locale';
import { useTimeCapsules } from '@/hooks/useTimeCapsules';
import { useConfirm } from '@/context/ConfirmContext';
import { timeCapsulesApi } from '@/api/timeCapsulesApi';
import type { TimeCapsuleResponse } from '@/types/timeCapsule';

export type TimeCapsulePresetId = '1w' | '1m' | '3m' | '6m' | '1y' | '5y' | 'custom';

export interface TimeCapsulePresetOption {
  id: TimeCapsulePresetId;
  label: string;
}

export const TIME_CAPSULE_PRESETS: TimeCapsulePresetOption[] = [
  { id: '1w', label: 'Tra 1 settimana' },
  { id: '1m', label: 'Tra 1 mese' },
  { id: '3m', label: 'Tra 3 mesi' },
  { id: '6m', label: 'Tra 6 mesi' },
  { id: '1y', label: 'Tra 1 anno' },
  { id: '5y', label: 'Tra 5 anni' },
];

const formatDateInput = (date: Date): string => format(date, 'yyyy-MM-dd');

const computePresetDate = (preset: Exclude<TimeCapsulePresetId, 'custom'>): Date => {
  const base = new Date();
  switch (preset) {
    case '1w':
      return addDays(base, 7);
    case '1m':
      return addMonths(base, 1);
    case '3m':
      return addMonths(base, 3);
    case '6m':
      return addMonths(base, 6);
    case '1y':
      return addYears(base, 1);
    case '5y':
      return addYears(base, 5);
  }
};

export interface ToastFeedback {
  type: 'success' | 'error';
  message: string;
}

export const useTimeCapsulePageLogic = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const { confirm } = useConfirm();
  const {
    sealedCount,
    unlockedCapsules,
    unreadUnlockedCount,
    hasUnreadUnlocked,
    isLoading,
    isError,
    refetch,
    sealCapsule,
    markAsRead,
    deleteCapsule,
  } = useTimeCapsules();
  const { mutate: markAsReadMutate } = markAsRead;

  const initialTarget = useMemo(() => computePresetDate('3m'), []);

  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [selectedPreset, setSelectedPreset] = useState<TimeCapsulePresetId>('3m');
  const [unlockDate, setUnlockDate] = useState<string>(() => formatDateInput(initialTarget));
  const [isDatePickerOpen, setIsDatePickerOpen] = useState(false);

  const [selectedCapsule, setSelectedCapsule] = useState<TimeCapsuleResponse | null>(null);
  const [feedback, setFeedback] = useState<ToastFeedback | null>(null);

  const handleOpenCapsule = useCallback(
    (capsule: TimeCapsuleResponse) => {
      setSelectedCapsule(capsule);
      if (!capsule.read_at) {
        markAsReadMutate(capsule.id);
      }
    },
    [markAsReadMutate]
  );

  const showFeedback = useCallback((type: 'success' | 'error', message: string) => {
    setFeedback({ type, message });
  }, []);

  useEffect(() => {
    if (!feedback) return undefined;
    const timer = window.setTimeout(() => setFeedback(null), 4500);
    return () => window.clearTimeout(timer);
  }, [feedback]);

  // Deep-link da notifica (?capsuleId=123)
  useEffect(() => {
    const rawId = searchParams.get('capsuleId');
    if (!rawId) return undefined;

    const parsedId = Number(rawId);
    if (!Number.isFinite(parsedId) || parsedId <= 0) {
      const next = new URLSearchParams(searchParams);
      next.delete('capsuleId');
      setSearchParams(next, { replace: true });
      return undefined;
    }

    const foundLocal = unlockedCapsules.find((c) => c.id === parsedId);
    if (foundLocal) {
      handleOpenCapsule(foundLocal);
      const next = new URLSearchParams(searchParams);
      next.delete('capsuleId');
      setSearchParams(next, { replace: true });
      return undefined;
    }

    if (!isLoading) {
      let cancelled = false;
      timeCapsulesApi
        .getById(parsedId)
        .then((res) => {
          if (!cancelled && res) {
            handleOpenCapsule(res);
          }
        })
        .catch(() => {
          if (!cancelled) {
            showFeedback('error', 'Questa capsula non è più disponibile o non è ancora sbloccata.');
          }
        })
        .finally(() => {
          if (!cancelled) {
            const next = new URLSearchParams(searchParams);
            next.delete('capsuleId');
            setSearchParams(next, { replace: true });
          }
        });

      return () => {
        cancelled = true;
      };
    }

    return undefined;
  }, [searchParams, setSearchParams, unlockedCapsules, isLoading, showFeedback, handleOpenCapsule]);

  const handleSelectPreset = (preset: Exclude<TimeCapsulePresetId, 'custom'>) => {
    const target = computePresetDate(preset);
    setSelectedPreset(preset);
    setUnlockDate(formatDateInput(target));
    setIsDatePickerOpen(false);
  };

  const handleSelectCustomDate = (dateStr: string) => {
    if (!dateStr) return;
    setSelectedPreset('custom');
    setUnlockDate(dateStr);
    setIsDatePickerOpen(false);
    const candidate = new Date(`${dateStr}T00:00:00`);
    if (Number.isNaN(candidate.getTime()) || candidate.getTime() <= Date.now()) {
      showFeedback('error', 'Scegli una data futura (da domani in poi) per lo sblocco.');
    }
  };

  const targetUnlockDateObj = useMemo(() => {
    if (!unlockDate) return null;
    if (selectedPreset === 'custom') {
      const candidate = new Date(`${unlockDate}T00:00:00`);
      return Number.isNaN(candidate.getTime()) ? null : candidate;
    }
    const now = new Date();
    const hh = String(now.getHours()).padStart(2, '0');
    const mm = String(now.getMinutes()).padStart(2, '0');
    const candidate = new Date(`${unlockDate}T${hh}:${mm}:00`);
    return Number.isNaN(candidate.getTime()) ? null : candidate;
  }, [unlockDate, selectedPreset]);

  const unlockDateItalianLong = useMemo(() => {
    if (!targetUnlockDateObj) return '';
    return format(targetUnlockDateObj, 'EEEE d MMMM yyyy', { locale: it });
  }, [targetUnlockDateObj]);

  const customDateShortLabel = useMemo(() => {
    if (selectedPreset !== 'custom' || !unlockDate) return null;
    const [yyyy, mm, dd] = unlockDate.split('-');
    if (!yyyy || !mm || !dd) return null;
    return `${dd}/${mm}/${yyyy}`;
  }, [selectedPreset, unlockDate]);

  const isFutureTarget = useMemo(() => {
    if (!targetUnlockDateObj) return false;
    return targetUnlockDateObj.getTime() > Date.now();
  }, [targetUnlockDateObj]);

  const executeSeal = async (): Promise<boolean> => {
    const trimmedContent = content.trim();
    if (!trimmedContent) {
      showFeedback('error', 'Scrivi qualcosa prima di sigillare la capsula.');
      return false;
    }

    if (!targetUnlockDateObj || targetUnlockDateObj.getTime() <= Date.now()) {
      showFeedback('error', 'Scegli una data futura per lo sblocco.');
      return false;
    }

    try {
      await sealCapsule.mutateAsync({
        title: title.trim() || null,
        content: trimmedContent,
        unlock_at: targetUnlockDateObj.toISOString(),
      });

      setTitle('');
      setContent('');
      return true;
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Impossibile sigillare la capsula.';
      showFeedback('error', msg);
      return false;
    }
  };

  const handleDeleteCapsule = (capsule: TimeCapsuleResponse) => {
    const label = capsule.title?.trim() || `del ${format(new Date(capsule.created_at), 'dd/MM/yyyy')}`;
    confirm({
      title: 'Elimina capsula sbloccata',
      message: `Vuoi eliminare definitivamente la lettera "${label}"? L'azione non è reversibile.`,
      confirmText: 'Elimina',
      cancelText: 'Annulla',
      isDestructive: true,
      onConfirm: async () => {
        try {
          await deleteCapsule.mutateAsync(capsule.id);
          if (selectedCapsule?.id === capsule.id) {
            setSelectedCapsule(null);
          }
          showFeedback('success', 'Capsula eliminata definitivamente.');
        } catch {
          showFeedback('error', 'Errore durante l\'eliminazione della capsula.');
        }
      },
    });
  };

  return {
    sealedCount,
    unlockedCapsules,
    unreadUnlockedCount,
    hasUnreadUnlocked,
    isLoading,
    isError,
    refetch,
    title,
    setTitle,
    content,
    setContent,
    selectedPreset,
    unlockDate,
    isDatePickerOpen,
    setIsDatePickerOpen,
    unlockDateItalianLong,
    customDateShortLabel,
    isFutureTarget,
    isSealing: sealCapsule.isPending,
    selectedCapsule,
    setSelectedCapsule,
    handleOpenCapsule,
    feedback,
    setFeedback,
    showFeedback,
    handleSelectPreset,
    handleSelectCustomDate,
    executeSeal,
    handleDeleteCapsule,
  };
};
