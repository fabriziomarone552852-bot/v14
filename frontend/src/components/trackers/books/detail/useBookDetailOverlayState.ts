// src/components/trackers/books/detail/useBookDetailOverlayState.ts
// Stato compatto dei modali secondari, drawer e long-press di BookDetailModal.
import { useCallback, useEffect, useRef, useState } from 'react';
import type {
  BookDatePrecision,
  BookLogDetailItem,
  BookSearchResult,
  BookSearchVisualGroup,
  BookSessionPageItem,
} from '@/types/books';

export function useBookDetailOverlayState(params: {
  isTracked: boolean;
  canonicalWorkId: number | null;
}) {
  const { isTracked, canonicalWorkId } = params;
  const [showListsPanel, setShowListsPanel] = useState(false);
  const [isListManagerOpen, setIsListManagerOpen] = useState(false);
  const [listDetailId, setListDetailId] = useState<number | null>(null);
  const [isImageModalOpen, setIsImageModalOpen] = useState(false);
  const [isOwnershipModalOpen, setIsOwnershipModalOpen] = useState(false);
  const [isEditionAndSagaOpen, setIsEditionAndSagaOpen] = useState(false);
  const [isRemoveConfirmOpen, setIsRemoveConfirmOpen] = useState(false);
  const [isProgressModalOpen, setIsProgressModalOpen] = useState(false);
  const [readCompleteState, setReadCompleteState] = useState<{
    open: boolean;
    precision: BookDatePrecision;
    includeReviewFields?: boolean;
    asReread?: boolean;
  }>({ open: false, precision: 'day', includeReviewFields: false, asReread: false });
  const [editingSession, setEditingSession] = useState<BookSessionPageItem | null>(null);
  const [editingLog, setEditingLog] = useState<BookLogDetailItem | null>(null);
  const [addChoiceState, setAddChoiceState] = useState<{
    group: BookSearchVisualGroup;
    initialItem: BookSearchResult;
  } | null>(null);
  const [isActionBusy, setIsActionBusy] = useState(false);

  const [isPressing, setIsPressing] = useState(false);
  const pressTimerRef = useRef<number | null>(null);
  const didLongPressRef = useRef(false);

  const clearPressTimer = useCallback(() => {
    if (pressTimerRef.current !== null) {
      window.clearTimeout(pressTimerRef.current);
      pressTimerRef.current = null;
    }
    setIsPressing(false);
  }, []);

  const startLongPress = useCallback(() => {
    if (!isTracked || !canonicalWorkId) return;
    didLongPressRef.current = false;
    setIsPressing(true);
    pressTimerRef.current = window.setTimeout(() => {
      didLongPressRef.current = true;
      setIsPressing(false);
      setReadCompleteState({ open: true, precision: 'day' });
    }, 650);
  }, [isTracked, canonicalWorkId]);

  useEffect(() => () => clearPressTimer(), [clearPressTimer]);

  const runBusyAction = useCallback(async (fn: () => Promise<void>) => {
    setIsActionBusy(true);
    try {
      await fn();
    } finally {
      setIsActionBusy(false);
    }
  }, []);

  return {
    showListsPanel,
    setShowListsPanel,
    isListManagerOpen,
    setIsListManagerOpen,
    listDetailId,
    setListDetailId,
    isImageModalOpen,
    setIsImageModalOpen,
    isOwnershipModalOpen,
    setIsOwnershipModalOpen,
    isEditionAndSagaOpen,
    setIsEditionAndSagaOpen,
    isRemoveConfirmOpen,
    setIsRemoveConfirmOpen,
    isProgressModalOpen,
    setIsProgressModalOpen,
    readCompleteState,
    setReadCompleteState,
    editingSession,
    setEditingSession,
    editingLog,
    setEditingLog,
    addChoiceState,
    setAddChoiceState,
    isActionBusy,
    runBusyAction,
    isPressing,
    didLongPressRef,
    startLongPress,
    clearPressTimer,
  };
}
