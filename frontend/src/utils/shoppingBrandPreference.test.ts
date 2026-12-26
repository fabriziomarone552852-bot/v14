import { describe, expect, it } from 'vitest';
import {
  formatBrandPreference,
  getBrandJudgmentForDisplay,
  parseBrandPreference,
} from './shoppingBrandPreference';
import type { ShoppingProductOption } from '@/types/shopping';

describe('shoppingBrandPreference (v15.9.18 personal judgments)', () => {
  it('legge prioritariamente sentiment e comment strutturati dal backend', () => {
    const res = getBrandJudgmentForDisplay({
      productId: 10,
      brandId: 20,
      sentiment: 'positive',
      comment: 'Ottima tenuta',
      notes: '👍 Ottima tenuta',
    });
    expect(res).toEqual({
      sentiment: 'positive',
      comment: 'Ottima tenuta',
      rawNotes: '👍 Ottima tenuta',
    });
  });

  it('risolve il giudizio personale dal catalogo prodotti in RAM con sentiment/comment', () => {
    const products: ShoppingProductOption[] = [
      {
        id: 10,
        nameNormalized: 'pasta',
        displayName: 'pasta',
        productBrands: [
          {
            id: 1,
            productId: 10,
            brandId: 20,
            notes: '👎 Troppo scotta',
            sentiment: 'negative',
            comment: 'Troppo scotta',
            brand: { id: 20, nameNormalized: 'marca test', typeCode: 2 },
          },
          {
            id: 2,
            productId: 10,
            brandId: 21,
            notes: null,
            sentiment: null,
            comment: null,
            brand: { id: 21, nameNormalized: 'senza giudizio', typeCode: 2 },
          },
        ],
      },
    ];

    expect(
      getBrandJudgmentForDisplay({
        products,
        productId: 10,
        brandId: 20,
      })
    ).toEqual({
      sentiment: 'negative',
      comment: 'Troppo scotta',
      rawNotes: '👎 Troppo scotta',
    });

    expect(
      getBrandJudgmentForDisplay({
        products,
        productId: 10,
        brandId: 21,
      })
    ).toBeNull();
  });

  it('mantiene il fallback retrocompatibile su stringa notes legacy', () => {
    const legacy = getBrandJudgmentForDisplay({
      notes: '👍 Consigliato',
    });
    expect(legacy).toEqual({
      sentiment: 'positive',
      comment: '',
      rawNotes: '👍 Consigliato',
    });
    expect(formatBrandPreference('positive', '')).toBe('👍 Consigliato');
    expect(parseBrandPreference('👎 Da evitare')).toEqual({
      sentiment: 'negative',
      comment: '',
      rawNotes: '👎 Da evitare',
    });
  });
});
