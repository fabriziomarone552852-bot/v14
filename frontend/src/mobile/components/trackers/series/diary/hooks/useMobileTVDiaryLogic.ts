// src/mobile/components/trackers/diary/hooks/useMobileTVDiaryLogic.ts
import { useMemo, useState, useCallback } from 'react';
import type { TVSeries, TMDBEpisode } from '@/types/trackers';
import { useTrackersMutations } from '@/hooks/mutations/useTrackersMutations';
import type { EpisodeLogMutationPayload } from '@/hooks/mutations/useEpisodeLogMutations';
import {
  buildSeriesQuickWatchTarget,
  type SeriesQuickWatchTarget,
} from '../../MobileQuickWatchEpisodeModal';
import {
  sortDiaryWatchedHistory,
  sortDiaryOnHoldItems,
  isEpisodeAvailableToWatch,
  type DiaryEpisodeItem,
  type WatchedHistoryItem,
} from '../diarySortUtils';

export type { DiaryEpisodeItem, WatchedHistoryItem } from '../diarySortUtils';
export type DiaryQuickWatchTarget = SeriesQuickWatchTarget;

const buildDiaryQuickWatchTarget = (
  targetSeries: TVSeries,
  targetEpisode: TMDBEpisode,
  enableRewatchSeriesOnSave = false
): DiaryQuickWatchTarget =>
  buildSeriesQuickWatchTarget(
    targetSeries.title,
    targetSeries.tmdb_id,
    targetSeries.backdrop_path,
    targetEpisode,
    enableRewatchSeriesOnSave
  );

const IT_DAY_MONTH_FMT = new Intl.DateTimeFormat('it-IT', {
  day: 'numeric',
  month: 'short',
});

const IT_DAY_MONTH_YEAR_FMT = new Intl.DateTimeFormat('it-IT', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
});

export function formatDiaryWatchedDate(dateStr: string): string {
  try {
    const d = new Date(dateStr);
    if (isNaN(d.getTime())) return dateStr;
    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const watchDay = new Date(d.getFullYear(), d.getMonth(), d.getDate());
    const diffDays = Math.round((today.getTime() - watchDay.getTime()) / (1000 * 60 * 60 * 24));

    if (diffDays === 0) return 'oggi';
    if (diffDays === 1) return 'ieri';
    if (diffDays === 2) return "l'altro ieri";

    return d.getFullYear() !== now.getFullYear()
      ? IT_DAY_MONTH_YEAR_FMT.format(d)
      : IT_DAY_MONTH_FMT.format(d);
  } catch {
    return dateStr;
  }
}

export const useMobileTVDiaryLogic = (series: TVSeries[] | undefined) => {
  const { addEpisodeLog, updateSeries } = useTrackersMutations();

  // Stato modale per richiesta conferma rewatch (singolo vs intera serie)
  const [rewatchConfirmTarget, setRewatchConfirmTarget] = useState<{
    series: TVSeries;
    episode: TMDBEpisode;
  } | null>(null);

  // Stato finestra rapida per segnare l'episodio come visto + voto/recensione correlata
  const [quickWatchTarget, setQuickWatchTarget] = useState<DiaryQuickWatchTarget | null>(null);

  // Elaborazione in memoria (RAM) di tutte le sezioni del Diario
  const { nextToWatch, onHold, unstarted, watchedHistory } = useMemo(() => {
    if (!series || series.length === 0) {
      return {
        nextToWatch: [] as DiaryEpisodeItem[],
        onHold: [] as DiaryEpisodeItem[],
        unstarted: [] as DiaryEpisodeItem[],
        watchedHistory: [] as WatchedHistoryItem[],
      };
    }

    const now = new Date();
    const thirtyDaysAgo = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000);
    const todayStr = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;

    const nextToWatchList: DiaryEpisodeItem[] = [];
    const onHoldList: DiaryEpisodeItem[] = [];
    const unstartedList: DiaryEpisodeItem[] = [];
    const historyList: WatchedHistoryItem[] = [];

    // Estrazione dello storico di tutte le visioni registrate (la data leggibile viene formattata solo sullo slice visibile)
    series.forEach((s) => {
      const eps = s.episodes || [];
      eps.forEach((ep) => {
        const logs = ep.logs || [];
        logs.forEach((log) => {
          if (!log.watched_at) return;
          historyList.push({
            logId: log.id,
            series: s,
            episode: ep,
            watchedAt: log.watched_at,
            watchedDateStr: '',
          });
        });
      });
    });

    // Ordina lo storico dal più remoto (in alto) al più recente (in basso):
    // A parità di giorno, episodi della stessa serie sono sempre ordinati per stagione ed episodio crescenti.
    const sortedHistoryList = sortDiaryWatchedHistory(historyList);

    // Analisi di ciascuna serie per determinare i prossimi episodi da guardare
    series.forEach((s) => {
      if (s.status === 'dropped') return;

      // Escludi gli episodi speciali (Stagione 0 / S00) dal calcolo dei prossimi da guardare
      const eps = [...(s.episodes || [])]
        .filter((e) => (e.season_number || 0) > 0)
        .sort((a, b) => {
          if (a.season_number !== b.season_number) return a.season_number - b.season_number;
          return a.episode_number - b.episode_number;
        });

      if (eps.length === 0) return;

      // Nel Diario ("I prossimi da guardare", "Da riprendere", "Nuove serie") devono comparire
      // solo episodi già usciti e guardabili oggi (quelli futuri restano nella slide Prossime Uscite).
      const availableEps = eps.filter((e) => isEpisodeAvailableToWatch(e, s, todayStr));
      if (availableEps.length === 0) return;

      // 1. Serie non ancora iniziate (0 episodi visti e nessun rewatch)
      const totalWatchedEps = eps.filter((e) => (e.watch_count || 0) > 0).length;
      if (totalWatchedEps === 0 && !s.is_rewatching) {
        const firstEp = availableEps[0];
        unstartedList.push({
          series: s,
          episode: firstEp,
          remainingAfter: availableEps.length - 1,
          lastActivityDate: new Date(s.added_at || s.created_at || now),
        });
        return;
      }

      // 2. Calcolo data dell'ultimo episodio guardato della serie
      let latestWatchedDate: Date | null = null;
      for (const ep of eps) {
        for (const log of ep.logs || []) {
          if (!log.watched_at) continue;
          const logDate = new Date(log.watched_at);
          if (!latestWatchedDate || logDate.getTime() > latestWatchedDate.getTime()) {
            latestWatchedDate = logDate;
          }
        }
      }

      // 3. Gestione ciclo normale vs Rewatch attivo
      if (s.is_rewatching) {
        // In modalità rewatch: determina il ciclo corrente sui soli episodi già usciti
        const maxWatchCount = Math.max(0, ...availableEps.map((e) => e.watch_count || 0));
        const minWatchCount = Math.min(...availableEps.map((e) => e.watch_count || 0));
        const targetCycle = maxWatchCount === minWatchCount ? maxWatchCount + 1 : maxWatchCount;

        // Trova il primo episodio già uscito non ancora visto nel ciclo di rewatch
        const nextRewatchEp = availableEps.find((e) => (e.watch_count || 0) < targetCycle);
        if (nextRewatchEp) {
          const remainingInCycle = availableEps.filter((e) => (e.watch_count || 0) < targetCycle).length;
          const activityDate: Date =
            latestWatchedDate || new Date(s.updated_at || s.added_at || s.created_at || now);
          const isRecent = activityDate.getTime() >= thirtyDaysAgo.getTime();

          const item: DiaryEpisodeItem = {
            series: s,
            episode: nextRewatchEp,
            remainingAfter: remainingInCycle - 1,
            lastActivityDate: activityDate,
          };

          if (isRecent) {
            nextToWatchList.push(item);
          } else {
            onHoldList.push(item);
          }
        }
      } else {
        // Ciclo di prima visione: considera solo episodi già usciti
        const nextUnwatchedEp = availableEps.find((e) => (e.watch_count || 0) === 0);
        if (nextUnwatchedEp) {
          const remainingUnwatched = availableEps.filter((e) => (e.watch_count || 0) === 0).length;
          const isAired = Boolean(nextUnwatchedEp.air_date && nextUnwatchedEp.air_date <= todayStr);
          const watchedDate: Date | null = latestWatchedDate;

          // Se l'utente era in pari e sono usciti nuovi episodi
          if (watchedDate && isAired) {
            const epAirDate = new Date(`${nextUnwatchedEp.air_date}T00:00:00`);
            const isWatchedRecently = watchedDate.getTime() >= thirtyDaysAgo.getTime();
            const isNewReleaseRecent = epAirDate.getTime() >= thirtyDaysAgo.getTime();

            // Compare in "I prossimi da guardare" se visto nell'ultimo mese O se nuovo episodio uscito nell'ultimo mese
            const shouldBeInNextToWatch = isWatchedRecently || isNewReleaseRecent;

            const item: DiaryEpisodeItem = {
              series: s,
              episode: nextUnwatchedEp,
              remainingAfter: remainingUnwatched - 1,
              lastActivityDate: isWatchedRecently ? watchedDate : epAirDate,
              isNewRelease: !isWatchedRecently && isNewReleaseRecent,
            };

            if (shouldBeInNextToWatch) {
              nextToWatchList.push(item);
            } else {
              onHoldList.push(item);
            }
          } else if (watchedDate) {
            // Serie in corso normale
            const isRecent = watchedDate.getTime() >= thirtyDaysAgo.getTime();
            const item: DiaryEpisodeItem = {
              series: s,
              episode: nextUnwatchedEp,
              remainingAfter: remainingUnwatched - 1,
              lastActivityDate: watchedDate,
            };

            if (isRecent) {
              nextToWatchList.push(item);
            } else {
              onHoldList.push(item);
            }
          } else {
            // Serie iniziata esclusivamente in Modalità Storico (watched_at assente su tutti i log):
            // non entra in "Nuove serie" né in "I prossimi da guardare", ma resta in coda a "Da riprendere".
            onHoldList.push({
              series: s,
              episode: nextUnwatchedEp,
              remainingAfter: remainingUnwatched - 1,
              lastActivityDate: new Date(0),
            });
          }
        }
      }
    });

    // Ordinamento cronologico decrescente per "I prossimi da guardare" e "Nuove serie";
    // "Da riprendere" ordinato per data di uscita del prossimo episodio (decrescente)
    nextToWatchList.sort((a, b) => b.lastActivityDate.getTime() - a.lastActivityDate.getTime());
    const sortedOnHoldList = sortDiaryOnHoldItems(onHoldList);
    unstartedList.sort((a, b) => b.lastActivityDate.getTime() - a.lastActivityDate.getTime());

    return {
      nextToWatch: nextToWatchList,
      onHold: sortedOnHoldList,
      unstarted: unstartedList,
      watchedHistory: sortedHistoryList,
    };
  }, [series]);

  // Gestione click sul pallino spunta episodio
  const handleToggleWatch = useCallback(
    (targetSeries: TVSeries, targetEpisode: TMDBEpisode) => {
      const isAlreadyWatched = (targetEpisode.watch_count || 0) > 0;

      if (isAlreadyWatched && !targetSeries.is_rewatching) {
        // Episodio già visto fuori da un rewatch attivo: chiedi conferma singolo vs rewatch serie
        setRewatchConfirmTarget({
          series: targetSeries,
          episode: targetEpisode,
        });
        return;
      }

      // Prima visione o episodio del ciclo rewatch attivo: apri finestra rapida voto/commento
      setQuickWatchTarget(buildDiaryQuickWatchTarget(targetSeries, targetEpisode));
    },
    []
  );

  // Azione Dialog Rewatch: Solo questo episodio -> apre la finestra rapida per registrarlo
  const handleConfirmSingleWatch = useCallback(() => {
    if (!rewatchConfirmTarget) return;
    setQuickWatchTarget(
      buildDiaryQuickWatchTarget(rewatchConfirmTarget.series, rewatchConfirmTarget.episode, false)
    );
    setRewatchConfirmTarget(null);
  }, [rewatchConfirmTarget]);

  // Azione Dialog Rewatch: Continua il rewatch della serie -> apre la finestra rapida e attiva rewatch al salvataggio
  const handleConfirmRewatchSeries = useCallback(() => {
    if (!rewatchConfirmTarget) return;
    setQuickWatchTarget(
      buildDiaryQuickWatchTarget(rewatchConfirmTarget.series, rewatchConfirmTarget.episode, true)
    );
    setRewatchConfirmTarget(null);
  }, [rewatchConfirmTarget]);

  const handleCloseQuickWatch = useCallback(() => {
    setQuickWatchTarget(null);
  }, []);

  const handleConfirmQuickWatch = useCallback(
    (payload: EpisodeLogMutationPayload) => {
      if (!quickWatchTarget) return;
      addEpisodeLog({ episode_id: quickWatchTarget.episodeId, payload });
      if (quickWatchTarget.enableRewatchSeriesOnSave) {
        updateSeries({
          id: quickWatchTarget.seriesTmdbId,
          updates: { is_rewatching: true },
        });
      }
      setQuickWatchTarget(null);
    },
    [quickWatchTarget, addEpisodeLog, updateSeries]
  );

  return {
    nextToWatch,
    onHold,
    unstarted,
    watchedHistory,
    handleToggleWatch,
    rewatchConfirmTarget,
    setRewatchConfirmTarget,
    handleConfirmSingleWatch,
    handleConfirmRewatchSeries,
    quickWatchTarget,
    handleCloseQuickWatch,
    handleConfirmQuickWatch,
  };
};

export default useMobileTVDiaryLogic;
