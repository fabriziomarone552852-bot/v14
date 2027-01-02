// src/utils/numberFormatUtils.ts
// Funzione comune riutilizzabile per formattare i numeri grandi in statistiche e obiettivi
// (Libri ora; riutilizzabile in futuro da Film e Serie TV senza duplicazioni):
// - fino a 9.999: numero intero con separatore italiano delle migliaia (es. 7.200, 9.999);
// - da 10.000 in su: formato compatto con virgola e al massimo 1 decimale, SEMPRE arrotondato
//   per difetto (es. 10.000 -> "10K", 10.099 -> "10K", 10.250 -> "10,2K", 125.000 -> "125K"),
//   così un obiettivo non sembra mai raggiunto prima del tempo.

/** Formatta un intero completo con separatore delle migliaia italiano (es. 7.200, 10.250). */
export function formatItalianFullInt(value: number): string {
  if (!Number.isFinite(value)) return '0';
  return Math.round(value).toLocaleString('it-IT', { useGrouping: 'always' });
}

/**
 * Formatta un conteggio per statistiche e obiettivi:
 * - |n| < 10.000: intero completo con punto delle migliaia (es. 9.999, 7.200);
 * - |n| >= 10.000: compatto con K, virgola italiana, max 1 decimale, sempre arrotondato per difetto
 *   (es. 10.000 -> "10K", 10.099 -> "10K", 10.250 -> "10,2K", 125.000 -> "125K").
 */
export function formatCompactCount(value: number): string {
  if (!Number.isFinite(value)) return '0';
  const sign = value < 0 ? '-' : '';
  const absInt = Math.floor(Math.abs(value));
  if (absInt < 10_000) {
    return `${sign}${absInt.toLocaleString('it-IT', { useGrouping: 'always' })}`;
  }
  // Arrotondamento per difetto al decimo di migliaio (es. 10.299 -> 102 -> 10,2K; 10.099 -> 100 -> 10K)
  const tenthsOfK = Math.floor(absInt / 100);
  const wholeK = Math.floor(tenthsOfK / 10);
  const fracDigit = tenthsOfK % 10;
  if (fracDigit === 0) {
    return `${sign}${wholeK}K`;
  }
  return `${sign}${wholeK},${fracDigit}K`;
}
