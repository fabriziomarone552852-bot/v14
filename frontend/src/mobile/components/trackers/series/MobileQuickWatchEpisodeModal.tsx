// src/mobile/components/trackers/series/MobileQuickWatchEpisodeModal.tsx
import React, { useState, useMemo } from 'react';
import { createPortal } from 'react-dom';
import { Calendar, Check, Tv, X } from 'lucide-react';
import { StarRating } from '@/components/trackers/shared/detail/StarRating';
import { DatePicker } from '@/components/shared/utils/DatePicker/DatePicker';
import { ReviewVisibilityIcon } from '@/components/trackers/shared/detail/ReviewVisibilityBadge';
import { SelectModalDialog } from '@/components/shared/form/SelectModalDialog';
import { TrackerPlatformSelectModal } from '@/components/trackers/shared/TrackerPlatformSelectModal';
import { useTVPlatforms } from '@/hooks/queries/useTrackersQueries';
import { buildUnifiedPlatforms } from '@/components/trackers/shared/platformUtils';
import type { EpisodeLogMutationPayload } from '@/hooks/mutations/useEpisodeLogMutations';
import type { TMDBEpisode } from '@/types/trackers';
import { getTodayIsoDate } from '@/components/trackers/series/detail/seasonDetailUtils';
import { resolveEpisodeWatchedAtOnSave } from '@/utils/reviewDateUtils';
import { resolveImageUrl } from '@/utils/imageUtils';
import { useBackHandler } from '@/utils/backButtonManager';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';

export interface QuickWatchEpisodeTarget {
  episodeId: number;
  seriesTitle: string;
  seasonNumber: number;
  episodeNumber: number;
  episodeTitle?: string | null;
  backdropPath?: string | null;
}

export interface SeriesQuickWatchTarget extends QuickWatchEpisodeTarget {
  seriesTmdbId: number;
  enableRewatchSeriesOnSave?: boolean;
}

/**
 * Costruisce il payload target per aprire la finestra rapida di visione episodio
 * da Diario o vista Stagioni ed Episodi.
 */
export const buildSeriesQuickWatchTarget = (
  seriesTitle: string,
  seriesTmdbId: number,
  seriesBackdropPath: string | null | undefined,
  episode: TMDBEpisode,
  enableRewatchSeriesOnSave = false
): SeriesQuickWatchTarget => ({
  episodeId: episode.id,
  seriesTmdbId,
  seriesTitle,
  seasonNumber: episode.season_number,
  episodeNumber: episode.episode_number,
  episodeTitle: episode.title,
  backdropPath: episode.still_path || seriesBackdropPath,
  enableRewatchSeriesOnSave,
});

export interface MobileQuickWatchEpisodeModalProps {
  target: QuickWatchEpisodeTarget | null;
  onClose: () => void;
  onSave: (payload: EpisodeLogMutationPayload) => void;
}

const PRIVACY_OPTIONS = [
  { value: 'private', label: 'Solo io', desc: 'Visibile solo a te' },
  { value: 'friends_only', label: 'Amici', desc: 'Visibile solo ai tuoi amici' },
  { value: 'public', label: 'Pubblico', desc: 'Visibile a tutta la community' },
] as const;

const resolveBackdropUrl = (rawPath?: string | null): string | null => {
  if (!rawPath) return null;
  if (rawPath.startsWith('http') || rawPath.startsWith('data:')) return rawPath;
  if (rawPath.startsWith('/uploads')) return resolveImageUrl(rawPath);
  return `https://image.tmdb.org/t/p/w780${rawPath}`;
};

/**
 * Finestra modale centrale compatta (non a tutto schermo) per segnare un episodio come visto
 * su Mobile (Diario, Prossime Uscite e Stagioni ed Episodi) abbinando subito voto, commento,
 * data, piattaforma e privacy in un'unica entry/recensione.
 */
interface MobileQuickWatchEpisodeModalInnerProps {
  target: QuickWatchEpisodeTarget;
  onClose: () => void;
  onSave: (payload: EpisodeLogMutationPayload) => void;
}

const MobileQuickWatchEpisodeModalInner: React.FC<MobileQuickWatchEpisodeModalInnerProps> = ({
  target,
  onClose,
  onSave,
}) => {
  const [rating, setRating] = useState<number>(0);
  const [notes, setNotes] = useState<string>('');
  const [reviewDate, setReviewDate] = useState<string>(getTodayIsoDate);
  const [platform, setPlatform] = useState<string>('');
  const [visibility, setVisibility] = useState<string>('friends_only');

  const [isDatePickerOpen, setIsDatePickerOpen] = useState<boolean>(false);
  const [isPlatformModalOpen, setIsPlatformModalOpen] = useState<boolean>(false);
  const [isPrivacyModalOpen, setIsPrivacyModalOpen] = useState<boolean>(false);
  const bodyScroll = useFadeScrollbar();
  const textareaScroll = useFadeScrollbar();

  const { data: dbPlatforms = [] } = useTVPlatforms();
  const allPlatforms = useMemo(() => buildUnifiedPlatforms(dbPlatforms), [dbPlatforms]);

  useBackHandler(
    true,
    () => {
      onClose();
      return true;
    },
    10
  );

  const backdropUrl = resolveBackdropUrl(target.backdropPath);
  const seasonEpCode = `S${String(target.seasonNumber).padStart(2, '0')} E${String(
    target.episodeNumber
  ).padStart(2, '0')}`;
  const displayTitle =
    target.episodeTitle && target.episodeTitle.trim().length > 0
      ? target.episodeTitle.trim()
      : `Episodio ${target.episodeNumber}`;

  const handleConfirmSave = () => {
    const payloadRating = rating > 0 ? Math.round(rating * 2) : null;
    const watchedAtDecision = resolveEpisodeWatchedAtOnSave({
      isEditing: false,
      reviewDate,
      initialReviewDate: '',
      todayIsoDate: getTodayIsoDate(),
    });

    const payload: EpisodeLogMutationPayload = {
      rating: payloadRating,
      notes: notes.trim(),
      review_visibility: visibility,
      viewing_platform_name: platform || null,
      watched_at: watchedAtDecision.includeField ? watchedAtDecision.value : null,
    };

    onSave(payload);
    onClose();
  };

  const modalContent = (
    <div
      className="fixed inset-0 z-[10040] bg-black/60 backdrop-blur-xs flex items-center justify-center safe-dialog-viewport select-none animate-fadeIn"
      onClick={onClose}
    >
      <div
        className="w-full max-w-sm h-[74dvh] max-h-[600px] bg-white rounded-3xl shadow-2xl overflow-hidden flex flex-col border border-gray-100 animate-scaleUp"
        onClick={(e) => e.stopPropagation()}
      >
        {/* 1. BANNER SUPERIORE CON BACKDROP DELL'EPISODIO E TITOLO SOVRAPPOSTO */}
        <div className="relative w-full h-44 sm:h-48 shrink-0 bg-gray-900 overflow-hidden">
          {backdropUrl ? (
            <img
              src={backdropUrl}
              alt={displayTitle}
              className="w-full h-full object-cover"
            />
          ) : (
            <div className="w-full h-full flex items-center justify-center bg-gray-950 text-gray-600">
              <Tv className="w-12 h-12 opacity-30" />
            </div>
          )}
          <div className="absolute inset-0 bg-gradient-to-t from-gray-950/95 via-gray-950/35 to-black/25 pointer-events-none" />

          <div className="absolute bottom-3.5 left-4 right-4 z-10 flex flex-col gap-0.5">
            <span className="text-[10px] font-black uppercase tracking-wider text-blue-200/95 truncate drop-shadow-xs">
              {target.seriesTitle} • {seasonEpCode}
            </span>
            <h3 className="text-base sm:text-lg font-black text-white leading-tight line-clamp-2 drop-shadow-md">
              {displayTitle}
            </h3>
          </div>
        </div>

        {/* CORPO CENTRALE (STELLE, COMMENTO ESPANSIBILE, DATA/PIATTAFORMA/PRIVACY) */}
        <div
          onScroll={bodyScroll.handleScroll}
          className={`flex-1 min-h-0 overflow-y-auto px-4 pt-3.5 pb-4 flex flex-col gap-3.5 ${bodyScroll.scrollbarClass}`}
        >
          {/* 2. STELLE CENTRATE ORIZZONTALMENTE */}
          <div className="flex flex-col items-center justify-center py-1.5 border-b border-gray-100 pb-3.5 shrink-0">
            <StarRating
              value={rating}
              onChange={setRating}
              hideNumber
              iconClassName="w-9 h-9"
              gapClassName="gap-2.5"
            />
          </div>

          {/* 3. SPAZIO PER IL COMMENTO */}
          <textarea
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            onScroll={textareaScroll.handleScroll}
            placeholder="Cosa ne pensi di questo episodio?"
            className={`w-full flex-1 min-h-[96px] p-3.5 bg-gray-50/70 border border-gray-200/90 rounded-2xl outline-none resize-none text-xs sm:text-sm text-gray-800 placeholder-gray-400 focus:bg-white focus:border-blue-400 focus:ring-2 focus:ring-blue-100 transition-all leading-relaxed shadow-2xs overflow-y-auto ${textareaScroll.scrollbarClass}`}
          />

          {/* 4. DATA, DOVE L'HAI VISTO (PIATTAFORMA) E PRIVACY */}
          <div className="grid grid-cols-3 gap-2 w-full shrink-0">
            {/* Data */}
            <div className="relative">
              <DatePicker
                value={reviewDate}
                onChange={setReviewDate}
                isOpen={isDatePickerOpen}
                onClose={() => setIsDatePickerOpen(false)}
                onToggle={() => setIsDatePickerOpen((prev) => !prev)}
                overlay={true}
                align="center"
                customTrigger={
                  <button
                    type="button"
                    className="w-full h-10 px-1.5 border border-gray-200 bg-white rounded-xl text-xs font-semibold flex items-center justify-center gap-1 hover:border-gray-300 active:scale-95 transition-all shadow-2xs cursor-pointer select-none"
                    title="Data visione"
                  >
                    <Calendar className="w-3.5 h-3.5 text-gray-500 shrink-0" />
                    <span
                      className={`truncate ${
                        reviewDate ? 'text-gray-700' : 'text-gray-400 italic'
                      }`}
                    >
                      {reviewDate
                        ? new Date(`${reviewDate}T00:00:00`).toLocaleDateString('it-IT', {
                            day: 'numeric',
                            month: 'short',
                          })
                        : 'Senza data'}
                    </span>
                  </button>
                }
              />
              {Boolean(reviewDate) && (
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    setReviewDate('');
                  }}
                  className="absolute -top-1.5 -right-1.5 w-5 h-5 bg-gray-600 hover:bg-red-500 text-white rounded-full flex items-center justify-center shadow-xs transition-colors cursor-pointer z-10"
                  title="Rimuovi data"
                  aria-label="Rimuovi data"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>

            {/* Dove l'hai visto (Piattaforma) */}
            <button
              type="button"
              onClick={() => setIsPlatformModalOpen(true)}
              className="w-full h-10 px-1.5 border border-gray-200 bg-white rounded-xl text-xs text-gray-700 font-semibold flex items-center justify-center gap-1 hover:border-gray-300 active:scale-95 transition-all shadow-2xs cursor-pointer select-none truncate"
              title="Dove l'hai visto"
            >
              <Tv className="w-3.5 h-3.5 text-gray-500 shrink-0" />
              <span className="truncate">{platform || 'Dove'}</span>
            </button>

            {/* Privacy */}
            <button
              type="button"
              onClick={() => setIsPrivacyModalOpen(true)}
              className="w-full h-10 px-1.5 border border-gray-200 bg-white rounded-xl text-xs text-gray-700 font-semibold flex items-center justify-center gap-1 hover:border-gray-300 active:scale-95 transition-all shadow-2xs cursor-pointer select-none truncate"
              title="Visibilità recensione"
            >
              <ReviewVisibilityIcon
                visibility={visibility}
                className="w-3.5 h-3.5 text-gray-500 shrink-0"
              />
              <span className="truncate">
                {visibility === 'private' && 'Solo io'}
                {visibility === 'friends_only' && 'Amici'}
                {visibility === 'public' && 'Pubblico'}
              </span>
            </button>
          </div>
        </div>

        {/* 5. FOOTER CON TASTI ANNULLA E SALVA */}
        <div className="grid grid-cols-2 gap-2.5 px-4 py-3.5 bg-gray-50/90 border-t border-gray-100 shrink-0">
          <button
            type="button"
            onClick={onClose}
            className="w-full h-11 rounded-xl bg-white hover:bg-gray-100 border border-gray-200 text-gray-700 font-bold text-xs active:scale-95 transition-all cursor-pointer"
          >
            Annulla
          </button>
          <button
            type="button"
            onClick={handleConfirmSave}
            className="w-full h-11 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs shadow-xs active:scale-95 transition-all cursor-pointer"
          >
            Salva
          </button>
        </div>
      </div>

      {/* Modale Privacy (centrale, zIndex > 10040) */}
      <SelectModalDialog
        isOpen={isPrivacyModalOpen}
        onClose={() => setIsPrivacyModalOpen(false)}
        title="Visibilità Recensione"
        maxWidthClass="max-w-xs"
        zIndex={10060}
      >
        <div className="space-y-1.5 py-1">
          {PRIVACY_OPTIONS.map((opt) => {
            const isSel = visibility === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => {
                  setVisibility(opt.value);
                  setIsPrivacyModalOpen(false);
                }}
                className={`w-full p-3 rounded-2xl flex items-center justify-between text-xs font-bold transition-all cursor-pointer ${
                  isSel
                    ? 'bg-blue-600 text-white shadow-xs'
                    : 'bg-gray-50 hover:bg-gray-100 text-gray-700 active:scale-[0.99]'
                }`}
              >
                <div className="flex items-center gap-2.5">
                  <ReviewVisibilityIcon
                    visibility={opt.value}
                    className={`w-4 h-4 ${isSel ? 'text-white' : 'text-gray-500'}`}
                  />
                  <div className="flex flex-col text-left">
                    <span>{opt.label}</span>
                    <span
                      className={`text-[10px] font-normal ${
                        isSel ? 'text-blue-100' : 'text-gray-400'
                      }`}
                    >
                      {opt.desc}
                    </span>
                  </div>
                </div>
                {isSel && <Check className="w-4 h-4 text-white shrink-0" />}
              </button>
            );
          })}
        </div>
      </SelectModalDialog>

      {/* Modale Piattaforma (centrale, zIndex > 10040) */}
      <TrackerPlatformSelectModal
        isOpen={isPlatformModalOpen}
        onClose={() => setIsPlatformModalOpen(false)}
        platform={platform}
        onSelectPlatform={setPlatform}
        allPlatforms={allPlatforms}
        zIndex={10060}
      />
    </div>
  );

  return createPortal(modalContent, document.body);
};

export const MobileQuickWatchEpisodeModal: React.FC<MobileQuickWatchEpisodeModalProps> = ({
  target,
  onClose,
  onSave,
}) => {
  if (!target) return null;
  return (
    <MobileQuickWatchEpisodeModalInner
      key={target.episodeId}
      target={target}
      onClose={onClose}
      onSave={onSave}
    />
  );
};

export default MobileQuickWatchEpisodeModal;
