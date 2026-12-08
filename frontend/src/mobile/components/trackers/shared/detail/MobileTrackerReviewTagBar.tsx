// src/mobile/components/trackers/shared/detail/MobileTrackerReviewTagBar.tsx
import React, { useMemo, useState } from 'react';
import { useMediaReviewTags } from '@/hooks/trackers/useMediaReviewTags';
import { MobileReviewTagInput } from '@/mobile/components/modals/review/shared/MobileReviewTagInput';
import type { Category } from '@/types/categories';

export interface MobileTrackerReviewTagBarProps {
  selectedTagIds: number[];
  onChangeTagIds: (nextIds: number[]) => void;
}

/**
 * Riga singola a scorrimento orizzontale per i tag della recensione (Film & Serie TV),
 * con pulsante "+ Tag" e suggerimenti fuori dall'area scorrevole per evitare clipping.
 */
export const MobileTrackerReviewTagBar: React.FC<MobileTrackerReviewTagBarProps> = ({
  selectedTagIds,
  onChangeTagIds,
}) => {
  const { mediaTags, createMediaTag } = useMediaReviewTags();
  const [isAdding, setIsAdding] = useState(false);
  const [search, setSearch] = useState('');
  const [optimisticTags, setOptimisticTags] = useState<Category[]>([]);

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

  const handleSelectTag = (tagId: number) => {
    if (!selectedSet.has(tagId)) {
      onChangeTagIds([...selectedTagIds, tagId]);
    }
    setSearch('');
    setIsAdding(false);
  };

  const handleRemoveTag = (tagId: number) => {
    onChangeTagIds(selectedTagIds.filter((id) => id !== tagId));
  };

  const handleCreateTag = async () => {
    const clean = search.trim().replace(/^#+/, '').trim();
    if (!clean) return;
    setSearch('');
    setIsAdding(false);
    try {
      const created = await createMediaTag(clean);
      if (created) {
        setOptimisticTags((prev) =>
          prev.some((t) => t.id === created.id) ? prev : [...prev, created]
        );
        if (!selectedSet.has(created.id)) {
          onChangeTagIds([...selectedTagIds, created.id]);
        }
      }
    } catch {
      // Gestito da mutazione
    }
  };

  return (
    <div className="shrink-0 flex items-center gap-1.5 py-1.5 px-0.5 relative z-30 overflow-visible">
      <div className="shrink-0 relative">
        {isAdding ? (
          <MobileReviewTagInput
            search={search}
            onSearchChange={setSearch}
            suggestions={suggestions}
            nameAlreadyExists={nameAlreadyExists}
            onSelectTag={handleSelectTag}
            onCreateTag={handleCreateTag}
            dropdownAlign="left"
            onClose={() => {
              setIsAdding(false);
              setSearch('');
            }}
          />
        ) : (
          <button
            type="button"
            onClick={() => setIsAdding(true)}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-bold bg-white text-gray-600 border border-dashed border-gray-300 hover:bg-indigo-50 hover:text-indigo-600 hover:border-indigo-300 transition-all shrink-0 cursor-pointer shadow-2xs"
          >
            + Tag
          </button>
        )}
      </div>

      {selectedTags.length > 0 && (
        <div className="flex-1 min-w-0 flex items-center gap-1.5 overflow-x-auto no-scrollbar py-0.5">
          {selectedTags.map((tag) => (
            <span
              key={tag.id}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-bold bg-indigo-100 text-indigo-700 border border-indigo-200 shrink-0 shadow-2xs"
            >
              <span>#{tag.category_name}</span>
              <button
                type="button"
                onClick={() => handleRemoveTag(tag.id)}
                className="ml-0.5 text-indigo-400 hover:text-red-500 font-black focus:outline-none cursor-pointer"
                title="Rimuovi tag"
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}
    </div>
  );
};

export default MobileTrackerReviewTagBar;
