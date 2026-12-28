// src/mobile/components/trackers/series/diary/hooks/diaryScrollRules.ts
export const TOP_FETCH_THRESHOLD_PX = 80;
export const MIN_UPWARD_SCROLL_TRAVEL_PX = 48;
export const APP_RESUME_REANCHOR_MS = 60_000;
export const INERTIA_SETTLE_MS = 350;
export const RECENT_USER_INPUT_WINDOW_MS = 800;

export function shouldReanchorOnAppResume(awayMs: number): boolean {
  return Number.isFinite(awayMs) && awayMs >= APP_RESUME_REANCHOR_MS;
}

export interface GenuineManualScrollParams {
  isProgrammaticScroll: boolean;
  isPointerActive: boolean;
  hasRecentUserInput: boolean;
  currentScrollTop: number;
  lastProgrammaticScrollTop: number | null;
}

/**
 * Distingue uno scroll reale dell'utente da un evento `scroll` asincrono emesso dalla WebView
 * dopo `alignToAnchor()` / `requestAnimationFrame`, che altrimenti avvelenerebbe lo stato di ancoraggio.
 */
export function isGenuineManualDiaryScroll(params: GenuineManualScrollParams): boolean {
  if (params.isProgrammaticScroll) return false;
  if (
    !params.isPointerActive &&
    !params.hasRecentUserInput &&
    params.lastProgrammaticScrollTop !== null &&
    Math.abs(params.currentScrollTop - params.lastProgrammaticScrollTop) <= 4
  ) {
    return false;
  }
  return true;
}

export function canPerformProgrammaticReanchor(params: {
  isPointerActive: boolean;
  isUserScrollingOrInertia: boolean;
}): boolean {
  return !params.isPointerActive && !params.isUserScrollingOrInertia;
}

export function isDiaryContainerScrollableUpwards(
  scrollHeight: number,
  clientHeight: number,
  anchorOffsetTop: number
): boolean {
  const maxScrollTop = scrollHeight - clientHeight;
  const availableUpwardTravel = Math.min(anchorOffsetTop, maxScrollTop);
  return availableUpwardTravel >= MIN_UPWARD_SCROLL_TRAVEL_PX;
}

export interface DiaryAutoFillCheckParams {
  activePageIndex: number;
  isDataReady: boolean;
  isAlignedReady: boolean;
  hasOlderHistory: boolean;
  isFetchingOlderHistory: boolean;
  isFetchOlderHistoryError: boolean;
  scrollHeight: number;
  clientHeight: number;
  anchorOffsetTop: number;
}

export function shouldAutoFillDiaryOlderHistory(params: DiaryAutoFillCheckParams): boolean {
  if (params.activePageIndex !== 1 || !params.isDataReady || !params.isAlignedReady) {
    return false;
  }
  if (
    !params.hasOlderHistory ||
    params.isFetchingOlderHistory ||
    params.isFetchOlderHistoryError
  ) {
    return false;
  }
  return !isDiaryContainerScrollableUpwards(
    params.scrollHeight,
    params.clientHeight,
    params.anchorOffsetTop
  );
}
