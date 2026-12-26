// src/utils/shoppingBrandPreference.ts
import type { ShoppingProductOption } from '@/types/shopping';

export type BrandSentiment = 'positive' | 'negative' | 'neutral';

export interface BrandPreference {
  sentiment: BrandSentiment;
  comment: string;
  rawNotes: string;
}

export interface ResolveBrandJudgmentParams {
  productId?: number | null;
  productName?: string | null;
  brandId?: number | null;
  brandName?: string | null;
  notes?: string | null;
  sentiment?: BrandSentiment | null;
  comment?: string | null;
  products?: ReadonlyArray<ShoppingProductOption>;
}

/**
 * Analizza le note associate al legame Prodotto-Brand (shopping_product_brands.notes)
 * ed estrae il sentiment (👍 Gradito, 👎 Da evitare, ⚪ Neutro) e il commento pulito.
 */
export function parseBrandPreference(notes?: string | null): BrandPreference | null {
  if (!notes || !notes.trim()) return null;
  const raw = notes.trim();

  // 1. Riconoscimento esplicito prefisso / emoji positiva
  if (
    raw.startsWith('👍') ||
    raw.startsWith('[+]') ||
    raw.toLowerCase().startsWith('consigliato') ||
    raw.toLowerCase().startsWith('gradito')
  ) {
    const cleanComment = raw
      .replace(/^(\ud83d\udc4d|\[\+\]|consigliato:?|gradito:?)\s*/i, '')
      .replace(/^[-–—:]\s*/, '')
      .trim();
    const comment =
      cleanComment.toLowerCase() === 'consigliato' || cleanComment.toLowerCase() === 'gradito'
        ? ''
        : cleanComment;
    return {
      sentiment: 'positive',
      comment,
      rawNotes: raw,
    };
  }

  // 2. Riconoscimento esplicito prefisso / emoji negativa
  if (
    raw.startsWith('👎') ||
    raw.startsWith('[-]') ||
    raw.toLowerCase().startsWith('sconsigliato') ||
    raw.toLowerCase().startsWith('da evitare') ||
    raw.toLowerCase().startsWith('non comprare') ||
    raw.toLowerCase().startsWith('non ricomprare')
  ) {
    const cleanComment = raw
      .replace(/^(\ud83d\udc4e|\[-\]|sconsigliato:?|da evitare:?|non comprare:?|non ricomprare:?)\s*/i, '')
      .replace(/^[-–—:]\s*/, '')
      .trim();
    const isDefaultLabel =
      cleanComment.toLowerCase() === 'da evitare' ||
      cleanComment.toLowerCase() === 'sconsigliato' ||
      cleanComment.toLowerCase() === 'non comprare' ||
      cleanComment.toLowerCase() === 'non ricomprare';
    const comment = isDefaultLabel ? '' : cleanComment;
    return {
      sentiment: 'negative',
      comment,
      rawNotes: raw,
    };
  }

  // 3. Riconoscimento da parole chiave nel corpo della nota
  const lower = raw.toLowerCase();
  const isNegative =
    lower.includes('non ricomprare') ||
    lower.includes('non comprare') ||
    lower.includes('non buono') ||
    lower.includes('pessimo') ||
    lower.includes('sconsigliato') ||
    lower.includes('da evitare') ||
    lower.includes('sgradevole') ||
    lower.includes('troppo acido') ||
    lower.includes('scadente');

  if (isNegative) {
    return {
      sentiment: 'negative',
      comment: raw,
      rawNotes: raw,
    };
  }

  const isPositive =
    lower.includes('da ricomprare') ||
    lower.includes('buono') ||
    lower.includes('buona') ||
    lower.includes('ottimo') ||
    lower.includes('ottima') ||
    lower.includes('consigliato') ||
    lower.includes('consigliata') ||
    lower.includes('preferito') ||
    lower.includes('gradito');

  if (isPositive) {
    return {
      sentiment: 'positive',
      comment: raw,
      rawNotes: raw,
    };
  }

  return {
    sentiment: 'neutral',
    comment: raw,
    rawNotes: raw,
  };
}

/**
 * Compone la stringa formattata da salvare nel DB a partire dal sentiment e dal commento opzionale.
 */
export function formatBrandPreference(
  sentiment: BrandSentiment,
  comment?: string | null
): string | null {
  const cleanComment = (comment || '').trim();

  if (sentiment === 'positive') {
    return cleanComment ? `👍 ${cleanComment}` : '👍 Consigliato';
  }
  if (sentiment === 'negative') {
    return cleanComment ? `👎 ${cleanComment}` : '👎 Da evitare';
  }
  return cleanComment || null;
}

/**
 * Unico punto di accesso centralizzato per risolvere e mostrare in UI il giudizio
 * personale dell'utente corrente (👍 Gradito, 👎 Da evitare, ⚪ Neutro + testo personale).
 * Legge prioritariamente i campi strutturati (`sentiment` / `comment`) provenienti dalla
 * tabella personale `shopping_user_brand_judgments` con fallback automatico su `notes`.
 */
export function getBrandJudgmentForDisplay(
  params: ResolveBrandJudgmentParams
): BrandPreference | null {
  let resolvedNotes = params.notes;
  let resolvedSentiment = params.sentiment;
  let resolvedComment = params.comment;

  if (
    resolvedSentiment === undefined &&
    resolvedNotes === undefined &&
    params.products &&
    params.products.length > 0
  ) {
    const targetPid = params.productId && params.productId > 0 ? params.productId : null;
    const pName = (params.productName || '').trim().toLowerCase();
    const targetBid = params.brandId && params.brandId > 0 ? params.brandId : null;
    const bName = (params.brandName || '').trim().toLowerCase();

    if ((targetPid !== null || pName) && (targetBid !== null || bName)) {
      const matchedProduct = params.products.find((p) => {
        if (targetPid !== null && p.id === targetPid) return true;
        return Boolean(pName && (p?.displayName || p?.nameNormalized || '').trim().toLowerCase() === pName);
      });

      const matchedBrandLink = matchedProduct?.productBrands?.find((pb) => {
        if (targetBid !== null && pb.brandId === targetBid) return true;
        const linkBName = (pb.brand?.nameNormalized || '').trim().toLowerCase();
        return Boolean(bName && linkBName === bName);
      });

      resolvedNotes = matchedBrandLink?.notes ?? null;
      resolvedSentiment = matchedBrandLink?.sentiment ?? null;
      resolvedComment = matchedBrandLink?.comment ?? null;
    }
  }

  if (resolvedSentiment) {
    const cleanComment = (resolvedComment || '').trim();
    const formatted = formatBrandPreference(resolvedSentiment, cleanComment);
    if (!formatted) return null;
    return {
      sentiment: resolvedSentiment,
      comment: cleanComment,
      rawNotes: (resolvedNotes && resolvedNotes.trim()) || formatted,
    };
  }

  return parseBrandPreference(resolvedNotes);
}

/**
 * Cerca se per il dato prodotto e marchio esiste già una valutazione salvata in memoria (RAM).
 */
export function findBrandPreferenceInProducts(
  products: ShoppingProductOption[],
  productName?: string | null,
  brandName?: string | null
): BrandPreference | null {
  return getBrandJudgmentForDisplay({
    products,
    productName,
    brandName,
  });
}
