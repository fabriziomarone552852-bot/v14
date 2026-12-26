// src/components/shared/shopping/shoppingPriceUtils.ts
import type { ItemBatchRecord, CommunityPriceRecord } from '@/types/shopping';
import type { LookbackUnit } from './LookbackUnitSelect';

export interface GenericPriceRecord {
  unitPrice?: number | null;
  purchasePrice?: number | null;
  supplierName?: string | null;
  purchaseDate?: string | null;
  unitName?: string | null;
  isOnSale?: boolean;
  listName?: string | null;
}

export interface ComputedPriceStats {
  avg: number | null;
  bestPrice: number | null;
  bestSupplier?: string | null;
  bestDate?: string | null;
  bestUnit?: string | null;
  latestPrice: number | null;
  latestSupplier?: string | null;
  latestDate?: string | null;
  latestUnit?: string | null;
  count: number;
}

/**
 * Calcola la data di cutoff a ritroso nel tempo in base a valore e unità (giorni, mesi, anni)
 */
export function computeCutoffDate(
  lookbackValue: number,
  lookbackUnit: LookbackUnit
): Date {
  const d = new Date();
  const val = Math.max(1, lookbackValue || 1);
  if (lookbackUnit === 'years') {
    d.setFullYear(d.getFullYear() - val);
  } else if (lookbackUnit === 'months') {
    d.setMonth(d.getMonth() - val);
  } else {
    d.setDate(d.getDate() - val);
  }
  return d;
}

function parsePriceRecordTimestamp(raw?: string | null): { ts: number; monthOnly: boolean } {
  if (!raw) return { ts: 0, monthOnly: false };
  const datePart = raw.split('T')[0];
  if (/^\d{4}-\d{2}$/.test(datePart)) {
    const [y, m] = datePart.split('-').map(Number);
    return { ts: Date.UTC(y, m - 1, 1), monthOnly: true };
  }
  const d = new Date(raw);
  return { ts: Number.isNaN(d.getTime()) ? 0 : d.getTime(), monthOnly: false };
}

/**
 * Calcola statistiche di prezzo (minimo, medio, più recente) su un insieme di rilevazioni,
 * filtrando opzionalmente per data limite (cutoffDate) e gestendo a livello mensile le date anonime `YYYY-MM`.
 */
export function computePriceStatistics(
  records: (ItemBatchRecord | CommunityPriceRecord | GenericPriceRecord)[],
  cutoffDate?: Date | null
): ComputedPriceStats {
  const cutoffMonthTs = cutoffDate
    ? Date.UTC(cutoffDate.getFullYear(), cutoffDate.getMonth(), 1)
    : null;

  const valid = records.filter((r) => {
    const p = r.unitPrice != null ? r.unitPrice : ('purchasePrice' in r ? r.purchasePrice : null);
    if (p == null || p <= 0) return false;
    if (cutoffDate && r.purchaseDate) {
      const { ts, monthOnly } = parsePriceRecordTimestamp(r.purchaseDate);
      if (ts > 0) {
        if (monthOnly && cutoffMonthTs != null) {
          if (ts < cutoffMonthTs) return false;
        } else if (ts < cutoffDate.getTime()) {
          return false;
        }
      }
    }
    return true;
  });

  if (valid.length === 0) {
    return {
      avg: null,
      bestPrice: null,
      latestPrice: null,
      count: 0,
    };
  }

  let sum = 0;
  let best = valid[0];
  let latest = valid[0];

  for (const r of valid) {
    const p = r.unitPrice != null ? r.unitPrice : ('purchasePrice' in r ? (r.purchasePrice ?? 0) : 0);
    const bestP = best.unitPrice != null ? best.unitPrice : ('purchasePrice' in best ? (best.purchasePrice ?? 0) : 0);

    if (p < bestP) {
      best = r;
    }

    const curT = parsePriceRecordTimestamp(r.purchaseDate).ts;
    const latT = parsePriceRecordTimestamp(latest.purchaseDate).ts;
    if (curT > latT) {
      latest = r;
    }

    sum += p;
  }

  const bestPrice = best.unitPrice != null ? best.unitPrice : ('purchasePrice' in best ? best.purchasePrice ?? null : null);
  const latestPrice = latest.unitPrice != null ? latest.unitPrice : ('purchasePrice' in latest ? latest.purchasePrice ?? null : null);

  return {
    avg: sum / valid.length,
    bestPrice,
    bestSupplier: best.supplierName,
    bestDate: best.purchaseDate,
    bestUnit: best.unitName,
    latestPrice,
    latestSupplier: latest.supplierName,
    latestDate: latest.purchaseDate,
    latestUnit: latest.unitName,
    count: valid.length,
  };
}
