// src/utils/timeCapsuleUtils.ts
import { format } from 'date-fns';
import { it } from 'date-fns/locale';
import type { TimeCapsuleResponse } from '@/types/timeCapsule';

export interface CapsuleReadMetadata {
  sealedHeaderStr: string;
  deliveredStr: string;
  displayTitle: string;
}

/**
 * Formatta le date e il titolo di fallback per la lettura di una capsula temporale sbloccata.
 */
export const formatCapsuleReadMetadata = (capsule: TimeCapsuleResponse): CapsuleReadMetadata => {
  const createdAt = new Date(capsule.created_at);
  const unlockedAt = new Date(capsule.unlock_at);

  return {
    sealedHeaderStr: format(createdAt, 'dd MMMM yyyy HH:mm', { locale: it }),
    deliveredStr: format(unlockedAt, "dd MMMM yyyy 'alle' HH:mm", { locale: it }),
    displayTitle:
      capsule.title?.trim() || `Lettera sigillata il ${format(createdAt, 'dd/MM/yyyy')}`,
  };
};
