// src/mobile/hooks/useMobileWeekLogic.ts
import { useState, useMemo, useCallback } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { format } from 'date-fns';
import { it } from 'date-fns/locale';

// Logica e Hooks Centralizzati
import { useWeekPageLogic } from '@/hooks/uiWeek/useWeekPageLogic';
import { useMobileSwipeTransition } from './useMobileSwipeTransition';
import { useMobileHorizontalSlidePages } from './useMobileHorizontalSlidePages';
import type { DbTask, TaskSummary } from '@/types';

export const useMobileWeekLogic = () => {
  const queryClient = useQueryClient();
  const { state, data, moodBoard, handlers, goals } = useWeekPageLogic();

  // 1. FORMATTAZIONE TITOLO & SOTTOTITOLO SETTIMANALE
  const formattedPeriodTitle = useMemo(() => {
    const startStr = format(state.monday, 'd MMM', { locale: it });
    const endStr = format(state.sunday, 'd MMM yyyy', { locale: it });
    return `${startStr} - ${endStr}`;
  }, [state.monday, state.sunday]);

  const subtitleStr = useMemo(() => {
    return state.isCurrentWeek
      ? `QUESTA SETTIMANA • SETT. ${state.weekNumber}`
      : `SETTIMANA ${state.weekNumber}`;
  }, [state.isCurrentWeek, state.weekNumber]);

  // 2. STATO SLIDING CIRCOLARE & GESTURE TOUCH (0 = Calendario, 1 = Mood Events)
  const { swipeDirection, triggerSwipeDown, triggerSwipeUp } = useMobileSwipeTransition();

  const handlePrevWeek = useCallback(() => {
    triggerSwipeDown(() => {
      handlers.handlePrevWeek();
    });
  }, [triggerSwipeDown, handlers]);

  const handleNextWeek = useCallback(() => {
    triggerSwipeUp(() => {
      handlers.handleNextWeek();
    });
  }, [triggerSwipeUp, handlers]);

  const {
    activePageIndex,
    setActivePageIndex,
    getSlideClass,
    handleTouchStart,
    handleTouchEnd,
    handleTouchCancel,
  } = useMobileHorizontalSlidePages<0 | 1>({
    pageCount: 2,
    initialPage: 0,
    circular: true,
    onVerticalSwipeDown: handlePrevWeek,
    onVerticalSwipeUp: handleNextWeek,
  });

  // 3. STATO MODALE TASK ESPANSE (quando un giorno ha > 1 task)
  const [expandedTasksDay, setExpandedTasksDay] = useState<{
    dateStr: string;
    tasks: DbTask[];
  } | null>(null);

  const handleToggleTask = async (id: number, currentStatus: boolean, e?: React.MouseEvent) => {
    e?.stopPropagation();
    const targetTask = data.filteredTasks.find((t) => t.id === id);
    if (targetTask) {
      await handlers.handleToggleTaskFromGrid(targetTask, !currentStatus);
      if (expandedTasksDay) {
        setExpandedTasksDay((prev) =>
          prev
            ? {
                ...prev,
                tasks: prev.tasks.map((t) =>
                  t.id === id ? { ...t, fatto: !currentStatus } : t
                ),
              }
            : null
        );
      }
    }
  };

  const handleSelectTaskSummary = (task: TaskSummary) => {
    handlers.handleSelectTask(task);
  };

  return {
    queryClient,
    state,
    data,
    moodBoard,
    handlers,
    goals,
    formattedPeriodTitle,
    subtitleStr,
    activePageIndex,
    setActivePageIndex,
    getSlideClass,
    expandedTasksDay,
    setExpandedTasksDay,
    handleToggleTask,
    handleSelectTaskSummary,
    handleTouchStart,
    handleTouchEnd,
    handleTouchCancel,
    swipeDirection,
    handlePrevWeek,
    handleNextWeek,
  };
};

export default useMobileWeekLogic;
