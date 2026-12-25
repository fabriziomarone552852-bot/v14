// src/mobile/components/modals/review/sections/MonthReviewQuestionsSection.tsx
import React from 'react';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import { REVIEW_QUESTIONS } from '../monthReview.utils';
import { AutoExpandingReviewTextarea } from '../shared/AutoExpandingReviewTextarea';
import type { DbMonthlyEntry, MonthlyType } from '@/types/monthlyentries';

export interface MonthReviewQuestionsSectionProps {
  entries: DbMonthlyEntry[];
  onSaveAnswer: (code: MonthlyType, text: string, existingId?: number) => void;
}

export const MonthReviewQuestionsSection: React.FC<MonthReviewQuestionsSectionProps> = ({
  entries,
  onSaveAnswer,
}) => {
  const { handleScroll, scrollbarClass } = useFadeScrollbar();

  return (
    <div
      onScroll={handleScroll}
      className={`flex-1 min-h-0 overflow-y-auto p-3 space-y-4 ${scrollbarClass}`}
    >
      {REVIEW_QUESTIONS.map(({ code, text }) => {
        const existing = entries.find((e) => e.monthly_type === code);
        const currentText = existing?.monthly_field ?? '';
        const existingId = existing?.id;

        return (
          <div
            key={code}
            className="bg-gray-50/70 border border-gray-200/90 rounded-2xl p-3 flex flex-col gap-2 shadow-2xs"
          >
            <p className="text-xs sm:text-sm font-bold text-gray-800 whitespace-pre-line leading-relaxed">
              {text}
            </p>

            <AutoExpandingReviewTextarea
              key={`${code}-${existingId || 'empty'}`}
              initialValue={currentText}
              onSave={(val) => onSaveAnswer(code, val, existingId)}
            />
          </div>
        );
      })}
    </div>
  );
};
