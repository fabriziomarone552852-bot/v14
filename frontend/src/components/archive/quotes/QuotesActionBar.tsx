// frontend/src/components/archive/quotes/QuotesActionBar.tsx
import React from 'react';
import { ArchiveActionBar } from '@/components/shared/layout/ArchiveActionBar';
import { SegmentedTabs, type TabItem } from '@/components/shared/layout/SegmentedTabs';
import { QuoteIcon, TaskListIcon } from '@/components/shared/utils/Icons';
import type { QuotesArchiveTab } from '@/types/quotes';

interface QuotesActionBarProps {
  activeTab: QuotesArchiveTab;
  onTabChange: (tab: QuotesArchiveTab) => void;
  quotesCount: number;
  authorsCount: number;
  onOpenNew: () => void;
  onOpenSearch: () => void;
  activeFiltersCount: number;
  panelClass?: string;
}

export const QuotesActionBar: React.FC<QuotesActionBarProps> = ({
  activeTab,
  onTabChange,
  quotesCount,
  authorsCount,
  onOpenNew,
  onOpenSearch,
  activeFiltersCount,
  panelClass = '',
}) => {
  const tabs: TabItem<QuotesArchiveTab>[] = [
    {
      id: 'quotes',
      label: 'Citazioni',
      count: quotesCount,
      icon: <QuoteIcon className="w-3.5 h-3.5" />,
      badgeBg: 'bg-indigo-50 text-indigo-700 border border-indigo-200/70',
    },
    {
      id: 'authors',
      label: 'Autori',
      count: authorsCount,
      icon: <TaskListIcon className="w-3.5 h-3.5" />,
      badgeBg: 'bg-indigo-50 text-indigo-700 border border-indigo-200/70',
    },
  ];

  return (
    <ArchiveActionBar
      addLabel="Nuova Citazione"
      onAdd={onOpenNew}
      centerContent={
        <SegmentedTabs<QuotesArchiveTab>
          tabs={tabs}
          activeTab={activeTab}
          onChange={onTabChange}
        />
      }
      onOpenSearch={onOpenSearch}
      activeFiltersCount={activeFiltersCount}
      className={panelClass}
    />
  );
};

export default QuotesActionBar;
