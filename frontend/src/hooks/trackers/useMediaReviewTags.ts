// src/hooks/trackers/useMediaReviewTags.ts
import { useMemo, useCallback } from 'react';
import { CategoryGenre, type Category } from '@/types/categories';
import { useCategories, useCreateCategory } from '@/hooks/useCategories';

/**
 * Gestisce l'anagrafica dei tag media (CategoryGenre.MEDIA_TAG = 6) in RAM
 * e la creazione rapida di nuovi tag dal form recensione.
 */
export function useMediaReviewTags() {
  const { data: rawCategories = [] } = useCategories();
  const createCategoryMutation = useCreateCategory();

  const mediaTags = useMemo<Category[]>(
    () =>
      rawCategories
        .filter((c) => c.genre === CategoryGenre.MEDIA_TAG)
        .sort((a, b) => a.category_name.localeCompare(b.category_name, 'it')),
    [rawCategories]
  );

  const createMediaTag = useCallback(
    async (rawName: string): Promise<Category | null> => {
      const cleaned = rawName.trim().replace(/^#+/, '').trim();
      if (!cleaned) return null;

      const normalized = cleaned.toLowerCase();
      const existing = mediaTags.find(
        (t) => t.category_name.toLowerCase() === normalized
      );
      if (existing) {
        return existing;
      }

      const created = await createCategoryMutation.mutateAsync({
        category_name: cleaned,
        colore: '#3B82F6',
        genre: CategoryGenre.MEDIA_TAG,
      });
      return created;
    },
    [createCategoryMutation, mediaTags]
  );

  return {
    mediaTags,
    createMediaTag,
    isCreatingMediaTag: createCategoryMutation.isPending,
  };
}
