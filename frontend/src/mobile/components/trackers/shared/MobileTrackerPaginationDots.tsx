// src/mobile/components/trackers/shared/MobileTrackerPaginationDots.tsx

export interface MobileTrackerPaginationDotsProps<TPage extends number = number> {
  activePageIndex: TPage;
  onSelectPage: (index: TPage) => void;
  labels?: string[];
}

export const MobileTrackerPaginationDots = <TPage extends number = number>({
  activePageIndex,
  onSelectPage,
  labels = ['Uscite', 'Diario', 'Dashboard'],
}: MobileTrackerPaginationDotsProps<TPage>) => {
  return (
    <div
      data-testid="mobile-tracker-pagination-dots"
      className="shrink-0 w-full flex items-center justify-center gap-2 pt-1.5 pb-[calc(var(--vita-safe-bottom)+6px)] pl-[calc(var(--vita-safe-left)+8px)] pr-[calc(var(--vita-safe-right)+8px)] select-none bg-white/95 backdrop-blur-xs border-t border-gray-100"
    >
      {labels.map((label, idx) => {
        const isActive = activePageIndex === idx;
        return (
          <button
            key={idx}
            type="button"
            onClick={() => onSelectPage(idx as TPage)}
            className={`h-1.5 rounded-full transition-all duration-300 cursor-pointer ${
              isActive
                ? 'w-6 bg-blue-600 shadow-xs'
                : 'w-1.5 bg-gray-300 hover:bg-gray-400'
            }`}
            title={`Pagina ${idx + 1}: ${label}`}
            aria-label={`Pagina ${idx + 1}: ${label}`}
          />
        );
      })}
    </div>
  );
};

export default MobileTrackerPaginationDots;
