// src/mobile/hooks/useMobileMonthLogic.ts
import { useState, useMemo, useCallback } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { format } from 'date-fns';
import { it } from 'date-fns/locale';

// Logica e Hooks Centralizzati
import { useMonthPageLogic } from '@/hooks/uiMonth/useMonthPageLogic';
import { useDay } from '@/context/DayContext';
import { useCategories } from '@/hooks/useCategories';
import { useEventModals } from '@/context/EventModalContext';
import { useTaskModals } from '@/context/TaskModalContext';
import { useMobileSwipeTransition } from './useMobileSwipeTransition';
import { useMobileHorizontalSlidePages } from './useMobileHorizontalSlidePages';
import { mapDbEventsToCalendarEvents } from '@/utils/eventUtils';
import { mapDbTaskToUITask } from '@/utils/taskUtils';
import type { DbTask, TaskSummary } from '@/types';

export const useMobileMonthLogic = () => {
  const queryClient = useQueryClient();
  const { changeDate: setTargetDate } = useDay();
  const { openEventDetail } = useEventModals();
  const { openTaskDetail } = useTaskModals();
  const { data: dbCategories = [] } = useCategories();

  const { state, apiData, handlers, review } = useMonthPageLogic();

  // 1. TITOLO MENSILE
  const monthTitle = useMemo(() => {
    return format(state.monthTargetDate, 'MMMM yyyy', { locale: it }).toUpperCase();
  }, [state.monthTargetDate]);

  const isCurrentMonth = useMemo(() => {
    const now = new Date();
    return (
      now.getMonth() === state.monthTargetDate.getMonth() &&
      now.getFullYear() === state.monthTargetDate.getFullYear()
    );
  }, [state.monthTargetDate]);

  // 2. MAPPATURA EVENTI MENSILI
  const mappedEvents = useMemo(() => {
    return mapDbEventsToCalendarEvents(apiData?.events || [], state.startStr);
  }, [apiData?.events, state.startStr]);

  // 3. STATO SLIDING CIRCOLARE & GESTURE TOUCH (0 = Grafici, 1 = Calendario, 2 = Eventi Emotivi)
  const { swipeDirection, triggerSwipeDown, triggerSwipeUp } = useMobileSwipeTransition();

  const handlePrevMonth = useCallback(() => {
    triggerSwipeDown(() => {
      handlers.handlePrevMonth();
    });
  }, [triggerSwipeDown, handlers]);

  const handleNextMonth = useCallback(() => {
    triggerSwipeUp(() => {
      handlers.handleNextMonth();
    });
  }, [triggerSwipeUp, handlers]);

  const {
    activePageIndex,
    setActivePageIndex,
    getSlideClass,
    handleTouchStart,
    handleTouchEnd,
    handleTouchCancel,
  } = useMobileHorizontalSlidePages<0 | 1 | 2>({
    pageCount: 3,
    initialPage: 1,
    circular: true,
    onVerticalSwipeDown: handlePrevMonth,
    onVerticalSwipeUp: handleNextMonth,
  });

  // 4. STATO MODALE TASK ESPANSE (quando si clicca sul badge task di un giorno)
  const [expandedTasksDay, setExpandedTasksDay] = useState<{
    dateStr: string;
    tasks: DbTask[];
  } | null>(null);

  const handleToggleTask = async (id: number, currentStatus: boolean, e?: React.MouseEvent) => {
    e?.stopPropagation();
    const allTasks = apiData?.tasks || [];
    const targetTask = allTasks.find((t) => t.id === id);
    if (targetTask) {
      await handlers.handleToggleTaskGrid(targetTask, !currentStatus);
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

  const handleToggleTaskFromCalendar = async (task: DbTask, newStatus: boolean) => {
    await handlers.handleToggleTaskGrid(task, newStatus);
    if (expandedTasksDay) {
      setExpandedTasksDay((prev) =>
        prev
          ? {
              ...prev,
              tasks: prev.tasks.map((t) =>
                t.id === task.id ? { ...t, fatto: newStatus } : t
              ),
            }
          : null
      );
    }
  };

  const handleSelectDbTask = (task: DbTask) => {
    openTaskDetail(mapDbTaskToUITask(task));
  };

  const handleSelectTaskSummary = (task: TaskSummary) => {
    openTaskDetail(task);
  };

  return {
    queryClient,
    setTargetDate,
    openEventDetail,
    dbCategories,
    state,
    apiData,
    handlers,
    review,
    monthTitle,
    isCurrentMonth,
    mappedEvents,
    activePageIndex,
    setActivePageIndex,
    getSlideClass,
    expandedTasksDay,
    setExpandedTasksDay,
    handleToggleTask,
    handleToggleTaskFromCalendar,
    handleSelectDbTask,
    handleSelectTaskSummary,
    handleTouchStart,
    handleTouchEnd,
    handleTouchCancel,
    swipeDirection,
    handlePrevMonth,
    handleNextMonth,
  };
};

export default useMobileMonthLogic;
