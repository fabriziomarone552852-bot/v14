// src/components/trackers/books/detail/useBookReviewFormState.ts
// Stato e salvataggio del form inline unificato Recensione / "L'ho letto" / Inserimento Storico.
import { useCallback, useState } from 'react';
import { useBookMutations } from '@/hooks/mutations/useBookMutations';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { extractApiErrorMessage } from '@/utils/apiErrorUtils';
import { parseDecimalValue } from '@/utils/decimalUtils';
import { getTodayRomeDateString } from '@/utils/bookDisplayUtils';
import type {
  BookDatePrecision,
  BookFormat,
  BookLogDetailItem,
  BookReviewVisibility,
  BookWorkDetailResponse,
} from '@/types/books';
import type { BookReviewFormPreset } from './useBookReviewTabLogic';

interface UseBookReviewFormStateParams {
  workId: number;
  detail: BookWorkDetailResponse | null;
  logsCount: number;
  defaultFormat: BookFormat;
  onOpenForm: () => void;
  onSaved: () => void;
}

export function useBookReviewFormState({
  workId,
  detail,
  logsCount,
  defaultFormat,
  onOpenForm,
  onSaved,
}: UseBookReviewFormStateParams) {
  const mutations = useBookMutations();

  const [editingLogId, setEditingLogId] = useState<number | null>(null);
  const [createAsReread, setCreateAsReread] = useState<boolean>(false);
  const [finishDate, setFinishDate] = useState<string>(getTodayRomeDateString);
  const [startDate, setStartDate] = useState<string>('');
  const [dontRememberDay, setDontRememberDay] = useState<boolean>(false);
  const [yearStr, setYearStr] = useState<string>('');
  const [readingFormat, setReadingFormat] = useState<BookFormat>(defaultFormat);
  const [visibility, setVisibility] = useState<BookReviewVisibility>('friends_only');
  const [rating, setRating] = useState<number>(0);
  const [review, setReview] = useState<string>('');
  const [selectedTagIds, setSelectedTagIds] = useState<number[]>([]);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSavingReview, setIsSavingReview] = useState(false);

  const openEditReview = useCallback(
    (log: BookLogDetailItem) => {
      setEditingLogId(log.id);
      setCreateAsReread(false);
      const isNoDay = log.finished_date_precision === 'year' || log.finished_date_precision === 'unknown';
      setDontRememberDay(isNoDay);
      setFinishDate(log.finished_rome_date || getTodayRomeDateString());
      setStartDate(log.started_rome_date || '');
      setYearStr(log.finished_year != null ? String(log.finished_year) : '');
      setReadingFormat((log.reading_format as BookFormat) || defaultFormat);
      setVisibility((log.review_visibility as BookReviewVisibility) || 'friends_only');
      setRating(typeof log.rating === 'number' && log.rating > 0 ? log.rating / 2 : 0);
      setReview(log.notes || '');
      setSelectedTagIds((log.tags || []).map((t) => t.id));
      setFormError(null);
      onOpenForm();
    },
    [defaultFormat, onOpenForm]
  );

  const openCreateForm = useCallback(
    (preset: BookReviewFormPreset = 'standard') => {
      setEditingLogId(null);
      const isReadAlready = detail?.tracking?.status === 'read' && logsCount > 0;
      setCreateAsReread(preset === 'reread' || isReadAlready);
      const isHistoric = preset === 'historic';
      setDontRememberDay(isHistoric);
      setFinishDate(getTodayRomeDateString());
      setStartDate(!isHistoric && detail?.tracking?.started_rome_date ? detail.tracking.started_rome_date : '');
      setYearStr('');
      setReadingFormat(defaultFormat);
      setVisibility('friends_only');
      setRating(0);
      setReview('');
      setSelectedTagIds([]);
      setFormError(null);
      onOpenForm();
    },
    [detail?.tracking?.status, detail?.tracking?.started_rome_date, logsCount, defaultFormat, onOpenForm]
  );

  const handleSaveReview = useCallback(async () => {
    if (isSavingReview) return;
    setFormError(null);

    let precision: BookDatePrecision = 'day';
    let effFinishDate: string | null = null;
    let effStartDate: string | null = null;
    let effYear: number | null = null;

    if (!dontRememberDay) {
      precision = 'day';
      effFinishDate = finishDate || getTodayRomeDateString();
      effStartDate = startDate || null;
      if (effStartDate && effStartDate > effFinishDate) {
        setFormError('La data di inizio non può essere successiva alla data di fine.');
        return;
      }
    } else if (yearStr.trim()) {
      const parsed = parseDecimalValue(yearStr.trim());
      const curYear = new Date().getFullYear();
      if (parsed === null || !Number.isInteger(parsed) || parsed < 1900 || parsed > curYear) {
        setFormError('Inserisci un anno valido (non futuro).');
        return;
      }
      precision = 'year';
      effYear = parsed;
    } else {
      precision = 'unknown';
    }

    setIsSavingReview(true);
    try {
      if (editingLogId) {
        await mutations.updateLogAsync({
          logId: editingLogId,
          payload: {
            reading_format: readingFormat,
            rating: rating > 0 ? Math.round(rating * 2) : null,
            notes: review.trim() || null,
            review_visibility: visibility,
            tag_ids: selectedTagIds,
            finished_date_precision: precision,
            finished_rome_date: effFinishDate,
            finished_year: effYear,
            started_rome_date: effStartDate,
          },
        });
      } else {
        const cycle = detail?.tracking?.current_cycle_number ?? 1;
        await mutations.completeReadAsync({
          workId,
          payload: {
            finished_date_precision: precision,
            finished_rome_date: effFinishDate,
            finished_year: effYear,
            started_rome_date: effStartDate,
            reading_format: readingFormat,
            rating: rating > 0 ? Math.round(rating * 2) : null,
            notes: review.trim() || null,
            review_visibility: visibility,
            tag_ids: selectedTagIds,
            as_reread: createAsReread,
            idempotency_key: `read_${workId}_${cycle}_${Date.now()}`,
          },
        });
      }
      setEditingLogId(null);
      onSaved();
    } catch (err: unknown) {
      const msg = extractApiErrorMessage(err, 'Impossibile salvare la recensione.');
      setFormError(msg);
      showTrackerToast(msg, 'warning');
    } finally {
      setIsSavingReview(false);
    }
  }, [
    isSavingReview,
    dontRememberDay,
    finishDate,
    startDate,
    yearStr,
    editingLogId,
    mutations,
    readingFormat,
    rating,
    review,
    visibility,
    selectedTagIds,
    detail?.tracking?.current_cycle_number,
    workId,
    createAsReread,
    onSaved,
  ]);

  return {
    editingLogId,
    finishDate,
    setFinishDate,
    startDate,
    setStartDate,
    dontRememberDay,
    setDontRememberDay,
    yearStr,
    setYearStr,
    readingFormat,
    setReadingFormat,
    visibility,
    setVisibility,
    rating,
    setRating,
    review,
    setReview,
    selectedTagIds,
    setSelectedTagIds,
    formError,
    isSavingReview,
    openCreateForm,
    openEditReview,
    handleSaveReview,
  };
}
