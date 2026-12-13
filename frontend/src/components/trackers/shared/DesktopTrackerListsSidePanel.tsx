// src/components/trackers/shared/DesktopTrackerListsSidePanel.tsx
import React, { useMemo } from 'react';
import { CheckCircleIcon } from '@/components/shared/utils/Icons';
import type { MediaList, TrackerMediaType } from '@/types/trackers';
import { filterListItemsByMediaType, filterListsByMediaType } from '@/utils/trackerListUtils';

export interface DesktopTrackerListsSidePanelProps {
  myLists?: MediaList[];
  mediaType: TrackerMediaType;
  selectedListIds: readonly number[];
  onToggleList: (listId: number) => void;
  onClearSelection: () => void;
  allLabel: string;
  emptyForTypeLabel: string;
}

export const DesktopTrackerListsSidePanel: React.FC<DesktopTrackerListsSidePanelProps> = ({
  myLists,
  mediaType,
  selectedListIds,
  onToggleList,
  onClearSelection,
  allLabel,
  emptyForTypeLabel,
}) => {
  const filteredLists = useMemo(
    () => filterListsByMediaType(myLists, mediaType),
    [myLists, mediaType]
  );

  return (
    <div className="bg-white rounded-2xl shadow-2xl border border-gray-100 overflow-hidden flex flex-col h-full">
      <div className="px-4 py-3 border-b border-gray-100 flex justify-between items-center bg-gray-50 shrink-0">
        <h4 className="text-sm font-extrabold text-gray-800 uppercase tracking-wider">
          Le Mie Liste
        </h4>
        {selectedListIds.length > 0 && (
          <button
            type="button"
            onClick={onClearSelection}
            className="text-[11px] font-extrabold text-red-500 hover:text-red-700 cursor-pointer"
          >
            Azzera
          </button>
        )}
      </div>
      <div className="flex-1 overflow-y-auto custom-scrollbar p-3 flex flex-col gap-2 max-h-[60vh]">
        {filteredLists.length === 0 ? (
          <div className="text-center py-4 text-xs text-gray-400">
            {!myLists || myLists.length === 0 ? 'Nessuna lista creata.' : emptyForTypeLabel}
          </div>
        ) : (
          <>
            <button
              type="button"
              onClick={onClearSelection}
              className={`text-left px-3 py-2 rounded-xl text-sm font-bold transition-all cursor-pointer flex items-center justify-between ${
                selectedListIds.length === 0
                  ? 'bg-blue-50 text-blue-700'
                  : 'text-gray-600 hover:bg-gray-50'
              }`}
            >
              <span>{allLabel}</span>
              {selectedListIds.length === 0 && (
                <CheckCircleIcon className="w-4 h-4 text-blue-600 shrink-0" />
              )}
            </button>
            {filteredLists.map((list) => {
              const isSelected = selectedListIds.includes(list.id);
              const itemsCount = filterListItemsByMediaType(list, mediaType).length;
              return (
                <button
                  key={list.id}
                  type="button"
                  onClick={() => onToggleList(list.id)}
                  className={`text-left flex items-center justify-between px-3 py-2 rounded-xl text-sm transition-all cursor-pointer ${
                    isSelected
                      ? 'bg-blue-50 text-blue-700 font-bold border border-blue-100 shadow-xs'
                      : 'text-gray-600 hover:bg-gray-50 font-medium border border-transparent'
                  }`}
                >
                  <span className="truncate">{list.name}</span>
                  <div className="flex items-center gap-1.5 ml-2 shrink-0">
                    <span className="text-[10px] bg-white border border-gray-200 text-gray-500 px-1.5 py-0.5 rounded-full shadow-sm">
                      {itemsCount}
                    </span>
                    {isSelected && (
                      <CheckCircleIcon className="w-3.5 h-3.5 text-blue-600 shrink-0" />
                    )}
                  </div>
                </button>
              );
            })}
          </>
        )}
      </div>
    </div>
  );
};

export default DesktopTrackerListsSidePanel;
