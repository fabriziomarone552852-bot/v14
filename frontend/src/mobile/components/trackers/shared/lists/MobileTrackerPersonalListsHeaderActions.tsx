// src/mobile/components/trackers/shared/lists/MobileTrackerPersonalListsHeaderActions.tsx
import React from 'react';
import type { MediaList } from '@/types/trackers';
import { EditIcon, TrashIcon } from '@/components/shared/utils/Icons';

export interface MobileTrackerPersonalListsHeaderActionsProps {
  isMovie: boolean;
  selectedList: MediaList | null;
  selectedItemCount: number;
  selectedListCount: number;
  hasActiveSortOrFilter: boolean;
  onOpenSortModal: () => void;
  onOpenCreateModal: () => void;
  onOpenEditSelectedList: () => void;
  onOpenDeleteConfirm: (type: 'lists' | 'items') => void;
}

export function getPersonalListsHeaderTitle(params: {
  isMovie: boolean;
  selectedList: MediaList | null;
  selectedItemCount: number;
  selectedListCount: number;
}): string {
  const { isMovie, selectedList, selectedItemCount, selectedListCount } = params;
  if (selectedList) {
    if (selectedItemCount > 0) {
      const suffix = isMovie
        ? selectedItemCount === 1
          ? 'o'
          : 'i'
        : selectedItemCount === 1
        ? 'a'
        : 'e';
      return `${selectedItemCount} selezionat${suffix}`;
    }
    return selectedList.name;
  }
  if (selectedListCount > 0) {
    return `${selectedListCount} selezionat${selectedListCount === 1 ? 'a' : 'e'}`;
  }
  return 'Le mie liste';
}

export const MobileTrackerPersonalListsHeaderActions: React.FC<
  MobileTrackerPersonalListsHeaderActionsProps
> = ({
  selectedList,
  selectedItemCount,
  selectedListCount,
  hasActiveSortOrFilter,
  onOpenSortModal,
  onOpenCreateModal,
  onOpenEditSelectedList,
  onOpenDeleteConfirm,
}) => {
  const renderSortButton = () => (
    <button
      type="button"
      onClick={onOpenSortModal}
      className={`relative w-9 h-9 rounded-xl active:scale-95 transition-all cursor-pointer flex items-center justify-center ${
        hasActiveSortOrFilter
          ? 'bg-blue-50 text-blue-600 font-bold'
          : 'text-gray-700 hover:text-gray-900 hover:bg-gray-100'
      }`}
      title="Filtra e ordina"
      aria-label="Filtra e ordina"
    >
      <svg
        className="w-5 h-5 text-gray-800"
        fill="none"
        viewBox="0 0 24 24"
        stroke="currentColor"
        strokeWidth={2}
      >
        <path
          strokeLinecap="round"
          strokeLinejoin="round"
          d="M3 7.5L7.5 3m0 0L12 7.5M7.5 3v13.5m13.5 0L16.5 21m0 0L12 16.5m4.5 4.5V7.5"
        />
      </svg>
      {hasActiveSortOrFilter && (
        <span className="absolute top-1.5 right-1.5 w-2 h-2 bg-blue-600 rounded-full border border-white" />
      )}
    </button>
  );

  if (selectedList) {
    if (selectedItemCount > 0) {
      return (
        <div className="flex items-center gap-1 animate-fadeIn">
          <button
            type="button"
            onClick={() => onOpenDeleteConfirm('items')}
            className="p-2 text-red-600 hover:text-red-700 hover:bg-red-50 rounded-xl active:scale-95 transition-all cursor-pointer flex items-center justify-center"
            title="Rimuovi dalla lista"
            aria-label="Rimuovi dalla lista"
          >
            <TrashIcon className="h-5 w-5" />
          </button>
        </div>
      );
    }
    return <div className="flex items-center gap-1">{renderSortButton()}</div>;
  }

  if (selectedListCount > 0) {
    return (
      <div className="flex items-center gap-1 animate-fadeIn">
        {selectedListCount === 1 && (
          <button
            type="button"
            onClick={onOpenEditSelectedList}
            className="p-2 text-gray-700 hover:text-blue-600 hover:bg-blue-50 rounded-xl active:scale-95 transition-all cursor-pointer flex items-center justify-center"
            title="Modifica lista"
            aria-label="Modifica lista"
          >
            <EditIcon className="h-5 w-5" />
          </button>
        )}
        <button
          type="button"
          onClick={() => onOpenDeleteConfirm('lists')}
          className="p-2 text-red-600 hover:text-red-700 hover:bg-red-50 rounded-xl active:scale-95 transition-all cursor-pointer flex items-center justify-center"
          title="Elimina lista selezionata"
          aria-label="Elimina lista selezionata"
        >
          <TrashIcon className="h-5 w-5" />
        </button>
      </div>
    );
  }

  return (
    <div className="flex items-center gap-1">
      {renderSortButton()}
      <button
        type="button"
        onClick={onOpenCreateModal}
        className="w-9 h-9 rounded-xl text-gray-700 hover:text-gray-900 hover:bg-gray-100 active:scale-95 transition-all focus:outline-none cursor-pointer flex items-center justify-center"
        title="Crea nuova lista"
        aria-label="Crea nuova lista"
      >
        <svg
          className="w-5 h-5"
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          strokeWidth={2}
        >
          <path strokeLinecap="round" strokeLinejoin="round" d="M12 4v16m8-8H4" />
        </svg>
      </button>
    </div>
  );
};
