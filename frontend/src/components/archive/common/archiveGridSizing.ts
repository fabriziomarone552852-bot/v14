// src/components/archive/common/archiveGridSizing.ts

const resolveViewportWidth = (containerWidth: number): number =>
  typeof window !== 'undefined' ? window.innerWidth : containerWidth;

/** Colonne per griglie archivio a 1/2/3 colonne (`grid-cols-1 md:grid-cols-2 lg:grid-cols-3`). */
export const getArchiveThreeColGridColumns = (containerWidth: number): number => {
  const vw = resolveViewportWidth(containerWidth);
  return vw >= 1024 ? 3 : vw >= 768 ? 2 : 1;
};

/** Padding verticale effettivo al netto del gap finale (`p-4 sm:p-5` - `16px`). */
export const getArchiveGridVerticalOffset = (containerWidth: number): number =>
  resolveViewportWidth(containerWidth) >= 640 ? 24 : 16;

/** Altezza riga + gap per card Countdown e Routine (`h-32 sm:h-44 md:h-48` + `gap-4`). */
export const getMediaCardRowHeight = (containerWidth: number): number => {
  const vw = resolveViewportWidth(containerWidth);
  return vw >= 768 ? 208 : vw >= 640 ? 192 : 144;
};

/** Colonne per griglia Abitudini (`grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4`). */
export const getHabitCardGridColumns = (containerWidth: number): number => {
  const vw = resolveViewportWidth(containerWidth);
  return vw >= 1024 ? 4 : vw >= 768 ? 3 : vw >= 640 ? 2 : 1;
};

/** Altezza riga + gap per card Habit (`h-28 sm:h-40 md:h-44` + `gap-4`). */
export const getHabitCardRowHeight = (containerWidth: number): number => {
  const vw = resolveViewportWidth(containerWidth);
  return vw >= 768 ? 192 : vw >= 640 ? 176 : 128;
};
