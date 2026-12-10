// src/mobile/components/month/MobileMonthMoodSlide.tsx
import React from 'react';
import type { MoodEventType } from '@/types';
import type { MoodEvent } from '../MobileMoodEventCard';
import MobileMoodEventsBoard from '../MobileMoodEventsBoard';

interface MobileMonthMoodSlideProps {
  activePageIndex: 0 | 1 | 2;
  slideClassName?: string;
  positiveEvents: MoodEvent[];
  negativeEvents: MoodEvent[];
  onAddMoodEvent: (tipo: MoodEventType, title: string) => void;
  onUpdateMoodEvent: (id: number, newTitle: string) => void;
  onDeleteMoodEvent: (id: number) => void;
}

export const MobileMonthMoodSlide: React.FC<MobileMonthMoodSlideProps> = ({
  activePageIndex,
  slideClassName,
  positiveEvents,
  negativeEvents,
  onAddMoodEvent,
  onUpdateMoodEvent,
  onDeleteMoodEvent,
}) => {
  const positionClass =
    slideClassName ??
    (activePageIndex === 2
      ? 'translate-x-0 pointer-events-auto'
      : activePageIndex === 1
      ? 'translate-x-full pointer-events-none'
      : 'translate-x-[200%] pointer-events-none');

  return (
    <div
      className={`absolute inset-0 w-full h-full flex flex-col gap-2.5 overflow-hidden ${positionClass}`}
    >
      <MobileMoodEventsBoard
        positiveEvents={positiveEvents}
        negativeEvents={negativeEvents}
        periodLabel="questo mese"
        onAddMoodEvent={onAddMoodEvent}
        onUpdateMoodEvent={onUpdateMoodEvent}
        onDeleteMoodEvent={onDeleteMoodEvent}
      />
    </div>
  );
};

export default MobileMonthMoodSlide;
