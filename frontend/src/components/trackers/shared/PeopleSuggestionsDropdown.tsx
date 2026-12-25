import React from 'react';
import { Loader2, User } from 'lucide-react';
import type { TMDBPersonSearchItem } from '@/types/people';
import type { DropdownPositionCoords } from '@/hooks/useDropdownPosition';
import { formatPersonDepartment } from '@/utils/trackerPeopleUtils';

export interface PeopleSuggestionsDropdownProps {
  dropdownRef: React.RefObject<HTMLDivElement | null>;
  usePortal: boolean;
  openUpwards: boolean;
  coords: DropdownPositionCoords;
  isFetching: boolean;
  suggestions: TMDBPersonSearchItem[];
  highlightedIndex: number;
  onSelectPerson: (person: TMDBPersonSearchItem) => void;
}

export const PeopleSuggestionsDropdown: React.FC<PeopleSuggestionsDropdownProps> = ({
  dropdownRef,
  usePortal,
  openUpwards,
  coords,
  isFetching,
  suggestions,
  highlightedIndex,
  onSelectPerson,
}) => {
  return (
    <div
      ref={dropdownRef}
      data-testid="people-autocomplete-dropdown"
      style={
        usePortal
          ? {
              position: 'fixed',
              left: `${coords.left}px`,
              width: `${Math.max(coords.width, 240)}px`,
              ...(openUpwards
                ? { bottom: `${coords.bottom + 4}px` }
                : { top: `${coords.top + 4}px` }),
              zIndex: 10050,
            }
          : undefined
      }
      className={`${
        usePortal ? '' : 'absolute left-0 right-0 top-full mt-1 z-[10050]'
      } bg-white rounded-xl shadow-2xl border border-gray-200 overflow-hidden max-h-64 overflow-y-auto modal-scrollbar animate-fadeIn`}
    >
      {isFetching && suggestions.length === 0 ? (
        <div className="px-3 py-3 text-xs text-gray-500 flex items-center gap-2">
          <Loader2 className="w-3.5 h-3.5 animate-spin text-blue-600" />
          <span>Ricerca persone su TMDB...</span>
        </div>
      ) : (
        <ul className="divide-y divide-gray-100">
          {suggestions.map((person, index) => {
            const isHighlighted = index === highlightedIndex;
            const deptLabel = formatPersonDepartment(person.known_for_department);
            const knownFor = (person.known_for_titles || []).slice(0, 2).join(' · ');

            return (
              <li key={person.id} data-suggestion-index={index}>
                <button
                  type="button"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    onSelectPerson(person);
                  }}
                  className={`w-full text-left px-3 py-2 flex items-center gap-2.5 transition-colors cursor-pointer ${
                    isHighlighted ? 'bg-blue-50' : 'hover:bg-gray-50 active:bg-blue-50'
                  }`}
                >
                  {person.profile_path ? (
                    <img
                      src={`https://image.tmdb.org/t/p/w185${person.profile_path}`}
                      alt={person.name}
                      className="w-8 h-8 rounded-full object-cover bg-gray-100 shrink-0 border border-gray-200"
                    />
                  ) : (
                    <div className="w-8 h-8 rounded-full bg-gray-100 text-gray-400 flex items-center justify-center shrink-0 border border-gray-200">
                      <User className="w-4 h-4" />
                    </div>
                  )}

                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="text-xs font-bold text-gray-900 truncate">
                        {person.name}
                      </span>
                      {deptLabel && (
                        <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 shrink-0">
                          {deptLabel}
                        </span>
                      )}
                    </div>
                    {knownFor && (
                      <p className="text-[11px] text-gray-500 truncate mt-0.5">{knownFor}</p>
                    )}
                  </div>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
};

export default PeopleSuggestionsDropdown;
