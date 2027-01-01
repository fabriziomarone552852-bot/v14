// src/components/trackers/books/detail/useBookReviewFormState.ts
// Stato e salvataggio del form inline unificato Recensione / "L'ho letto" / Inserimento Storico (Blocco 7B-4):
// - Stessa riga di Film: Edizione (che decide il formato), Data fine con DatePicker + X (vuoto = sconosciuta), Privacy.
// - Una lettura già salvata con solo anno conserva l'anno se si modificano altri campi senza toccare la data.
import { useCallback, useState } from 'react';
import { useBookMutations } from '@/hooks/mutations/useBookMutations';
import { showTrackerToast } from '@/components/trackers/shared/TrackerToast';
import { extractApiErrorMessage } from '@/utils/apiErrorUtils';
import { getTodayRomeDateString } from '@/utils/bookDisplayUtils';
import { resolveDefaultReviewEditionId } from '@/utils/bookEditionLabelUtils';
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
  const [finishDate, setFinishDateRaw] = useState<string>(getTodayRomeDateString);
  const [preservedYear, setPreservedYear] = useState<number | null>(null);
  const [selectedEditionId, setSelectedEditionId] = useState<number | null>(null);
  const [readingFormat, setReadingFormat] = useState<BookFormat>(defaultFormat);
  const [visibility, setVisibility] = useState<BookReviewVisibility>('friends_only');
  const [rating, setRating] = useState<number>(0);
  const [review, setReview] = useState<string>('');
  const [selectedTagIds, setSelectedTagIds] = useState<number[]>([]);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSavingReview, setIsSavingReview] = useState(false);

  const setFinishDate = useCallback((nextDate: string) => {
    setPreservedYear(null);
    setFinishDateRaw(nextDate);
  }, []);

  const handleSelectEdition = useCallback(
    (editionId: number | null, fallbackFormat?: BookFormat) => {
      setSelectedEditionId(editionId);
      if (editionId != null) {
        const matched = detail?.editions.find((e) => e.id === editionId);
        if (matched && (matched.format === 'paper' || matched.format === 'ebook' || matched.format === 'audiobook')) {
          setReadingFormat(matched.format);
          return;
        }
      }
      if (fallbackFormat) {
        setReadingFormat(fallbackFormat);
      }
    },
    [detail?.editions]
  );

  const openEditReview = useCallback(
    (log: BookLogDetailItem) => {
      setEditingLogId(log.id);
      setCreateAsReread(false);
      if (log.finished_date_precision === 'year' && log.finished_year != null) {
        setPreservedYear(log.finished_year);
        setFinishDateRaw('');
      } else if (log.finished_date_precision === 'unknown') {
        setPreservedYear(null);
        setFinishDateRaw('');
      } else {
        setPreservedYear(null);
        setFinishDateRaw(log.finished_rome_date || getTodayRomeDateString());
      }
      setSelectedEditionId(log.edition_id ?? null);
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
      setPreservedYear(null);
      setFinishDateRaw(isHistoric ? '' : getTodayRomeDateString());

      const defaultEdId = resolveDefaultReviewEditionId(
        detail?.editions ?? [],
        detail?.ownerships ?? [],
        detail?.tracking?.edition_id
      );
      setSelectedEditionId(defaultEdId);
      const matchedEd = defaultEdId != null ? detail?.editions.find((e) => e.id === defaultEdId) : null;
      const derivedFmt =
        matchedEd && (matchedEd.format === 'paper' || matchedEd.format === 'ebook' || matchedEd.format === 'audiobook')
          ? matchedEd.format
          : defaultFormat;
      setReadingFormat(derivedFmt);

      setVisibility('friends_only');
      setRating(0);
      setReview('');
      setSelectedTagIds([]);
      setFormError(null);
      onOpenForm();
    },
    [detail?.tracking?.status, detail?.tracking?.edition_id, detail?.editions, detail?.ownerships, logsCount, defaultFormat, onOpenForm]
  );

  const handleSaveReview = useCallback(async () => {
    if (isSavingReview) return;
    setFormError(null);

    let precision: BookDatePrecision;
    let effFinishDate: string | null = null;
    let effYear: number | null = null;

    if (preservedYear !== null) {
      precision = 'year';
      effYear = preservedYear;
    } else if (finishDate.trim()) {
      precision = 'day';
      effFinishDate = finishDate.trim();
    } else {
      precision = 'unknown';
    }

    setIsSavingReview(true);
    try {
      if (editingLogId) {
        await mutations.updateLogAsync({
          logId: editingLogId,
          payload: {
            edition_id: selectedEditionId,
            reading_format: readingFormat,
            rating: rating > 0 ? Math.round(rating * 2) : null,
            notes: review.trim() || null,
            review_visibility: visibility,
            tag_ids: selectedTagIds,
            finished_date_precision: precision,
            finished_rome_date: effFinishDate,
            finished_year: effYear,
          },
        });
      } else {
        const cycle = detail?.tracking?.current_cycle_number ?? 1;
        await mutations.completeReadAsync({
          workId,
          payload: {
            edition_id: selectedEditionId,
            finished_date_precision: precision,
            finished_rome_date: effFinishDate,
            finished_year: effYear,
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
    preservedYear,
    finishDate,
    editingLogId,
    mutations,
    selectedEditionId,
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
    preservedYear,
    selectedEditionId,
    handleSelectEdition,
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
