// frontend/src/components/trackers/shared/detail/DesktopTrackerReviewTagBar.tsx
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useMediaReviewTags } from '@/hooks/trackers/useMediaReviewTags';
import { HorizontalTagStrip } from '@/components/shared/form/HorizontalTagStrip';
import type { Category } from '@/types/categories';

export interface DesktopTrackerReviewTagBarProps {
  selectedTagIds: number[];
  onChangeTagIds: (nextIds: number[]) => void;
}

/**
 * Barra desktop dei tag associati alla recensione (Film & Serie TV).
 * Riprende struttura e interazione di ReviewTagBar delle review mensili/annuali:
 * tag assegnati con rimozione rapida "×" e pulsante "+ Tag" con ricerca/creazione inline.
 */
export const DesktopTrackerReviewTagBar: React.FC<DesktopTrackerReviewTagBarProps> = ({
  selectedTagIds,
  onChangeTagIds,
}) => {
  const { mediaTags, createMediaTag } = useMediaReviewTags();
  const [isAdding, setIsAdding] = useState(false);
  const [search, setSearch] = useState('');
  const [optimisticTags, setOptimisticTags] = useState<Category[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (isAdding && inputRef.current) {
      inputRef.current.focus();
    }
  }, [isAdding]);

  useEffect(() => {
    if (!isAdding) return;
    const handleClickOutside = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setIsAdding(false);
        setSearch('');
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [isAdding]);

  const allKnownTags = useMemo(() => {
    const byId = new Map<number, Category>();
    for (const tag of mediaTags) byId.set(tag.id, tag);
    for (const tag of optimisticTags) {
      if (!byId.has(tag.id)) byId.set(tag.id, tag);
    }
    return Array.from(byId.values()).sort((a, b) =>
      a.category_name.localeCompare(b.category_name, 'it')
    );
  }, [mediaTags, optimisticTags]);

  const selectedTags = useMemo(() => {
    const tagById = new Map(allKnownTags.map((t) => [t.id, t]));
    return selectedTagIds
      .map((id) => tagById.get(id))
      .filter((t): t is Category => Boolean(t));
  }, [allKnownTags, selectedTagIds]);

  const selectedSet = useMemo(() => new Set(selectedTagIds), [selectedTagIds]);

  const suggestions = useMemo(() => {
    const available = allKnownTags.filter((t) => !selectedSet.has(t.id));
    const q = search.trim().replace(/^#+/, '').toLowerCase();
    if (!q) return available;
    return available.filter((t) => t.category_name.toLowerCase().includes(q));
  }, [allKnownTags, search, selectedSet]);

  const nameAlreadyExists = useMemo(() => {
    const q = search.trim().replace(/^#+/, '').toLowerCase();
    if (!q) return false;
    return allKnownTags.some((t) => t.category_name.toLowerCase() === q);
  }, [allKnownTags, search]);

  const handleSelect = (tagId: number) => {
    if (!selectedSet.has(tagId)) {
      onChangeTagIds([...selectedTagIds, tagId]);
    }
    setSearch('');
    setIsAdding(false);
  };

  const handleRemove = (tagId: number) => {
    onChangeTagIds(selectedTagIds.filter((id) => id !== tagId));
  };

  const handleCreateNew = async () => {
    const cleanName = search.trim().replace(/^#+/, '').trim();
    if (!cleanName) return;
    setSearch('');
    setIsAdding(false);
    try {
      const created = await createMediaTag(cleanName);
      if (created) {
        setOptimisticTags((prev) =>
          prev.some((t) => t.id === created.id) ? prev : [...prev, created]
        );
        if (!selectedSet.has(created.id)) {
          onChangeTagIds([...selectedTagIds, created.id]);
        }
      }
    } catch {
      // Gestito dal layer mutazione
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      if (suggestions.length > 0) {
        handleSelect(suggestions[0].id);
      } else if (search.trim().replace(/^#+/, '').trim()) {
        void handleCreateNew();
      }
    } else if (e.key === 'Escape') {
      setIsAdding(false);
      setSearch('');
    }
  };

  const cleanSearch = search.trim().replace(/^#+/, '').trim();

  return (
    <div className="w-full min-w-0 flex items-center gap-2 px-1 py-2 min-h-[40px] shrink-0 relative z-30 overflow-visible">
      {isAdding ? (
        <div ref={dropdownRef} className="relative shrink-0">
          <input
            ref={inputRef}
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Cerca o crea tag..."
            className="text-xs px-3 py-1 rounded-full border border-indigo-300 bg-white focus:ring-2 focus:ring-indigo-300 focus:border-indigo-400 outline-none w-44"
          />
          {(suggestions.length > 0 || cleanSearch.length > 0) && (
            <div className="absolute bottom-full left-0 mb-1 w-52 bg-white rounded-lg shadow-xl border border-gray-200 max-h-44 overflow-y-auto z-50">
              {suggestions.map((tag) => (
                <button
                  key={tag.id}
                  type="button"
                  onClick={() => handleSelect(tag.id)}
                  className="w-full text-left px-3 py-2 text-xs hover:bg-indigo-50 transition-colors text-gray-700 font-medium cursor-pointer"
                >
                  #{tag.category_name}
                </button>
              ))}
              {cleanSearch.length > 0 && !nameAlreadyExists && (
                <button
                  type="button"
                  onClick={() => void handleCreateNew()}
                  className="w-full text-left px-3 py-2 text-xs hover:bg-green-50 transition-colors text-green-700 font-bold border-t border-gray-100 cursor-pointer"
                >
                  + Crea &quot;#{cleanSearch}&quot;
                </button>
              )}
            </div>
          )}
        </div>
      ) : (
        <button
          type="button"
          onClick={() => setIsAdding(true)}
          className="inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-bold bg-gray-100 text-gray-500 border border-dashed border-gray-300 hover:bg-indigo-50 hover:text-indigo-600 hover:border-indigo-300 transition-all cursor-pointer shrink-0 whitespace-nowrap"
        >
          + Tag
        </button>
      )}

      {selectedTags.length > 0 && (
        <HorizontalTagStrip itemsKey={selectedTags.map((t) => t.id).join(',')}>
          {selectedTags.map((tag) => (
            <span
              key={tag.id}
              className="inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-bold bg-indigo-100 text-indigo-700 border border-indigo-200 transition-all hover:bg-indigo-200 shrink-0 whitespace-nowrap"
            >
              <span>#{tag.category_name}</span>
              <button
                type="button"
                onClick={() => handleRemove(tag.id)}
                className="ml-0.5 text-indigo-400 hover:text-red-500 transition-colors focus:outline-none cursor-pointer shrink-0"
                title="Rimuovi tag"
              >
                ×
              </button>
            </span>
          ))}
        </HorizontalTagStrip>
      )}
    </div>
  );
};

export default DesktopTrackerReviewTagBar;
