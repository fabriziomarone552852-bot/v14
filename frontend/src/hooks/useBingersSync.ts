// src/hooks/useBingersSync.ts
import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { resetAndInvalidateSeriesBulk } from '@/hooks/mutations/seriesCacheUpdates';
import { resetAndInvalidateMoviesBulk } from '@/hooks/mutations/movieCacheUpdates';
import { apiClient } from '@/api/client';
import {
  extractSyncReportError,
  extractSyncRequestError,
  isValidSyncReport,
} from '@/utils/syncImportErrorUtils';

export interface SkippedBingersEpisode {
  tmdb_id: number;
  title: string;
  season_number: number;
  episode_number: number;
  source: string;
}

export interface SkippedBingersMovie {
  tmdb_id: number;
  title: string;
  year?: string | null;
  source: string;
}

export interface BingersImportReport {
  success: boolean;
  series_imported: number;
  movies_imported: number;
  episodes_logged: number;
  movie_watches_logged: number;
  ratings_imported: number;
  lists_created: number;
  movies_skipped: number;
  skipped_unmatched_movies_count?: number;
  skipped_unmatched_movies?: SkippedBingersMovie[];
  skipped_unmatched_episodes_count?: number;
  skipped_unmatched_episodes?: SkippedBingersEpisode[];
  warnings: string[];
  errors: string[];
}

export interface SyncMessage {
  type: 'success' | 'error';
  text: string;
}

const IMPORT_TIMEOUT_MS = 300000;

export const useBingersSync = () => {
  const queryClient = useQueryClient();
  const [importing, setImporting] = useState<boolean>(false);
  const [exporting, setExporting] = useState<boolean>(false);
  const [message, setMessage] = useState<SyncMessage | null>(null);
  const [report, setReport] = useState<BingersImportReport | null>(null);

  const handleImport = async (files: FileList | File[] | null) => {
    if (!files || files.length === 0) {
      setMessage({ type: 'error', text: 'Seleziona almeno un file ZIP o file CSV da importare.' });
      return;
    }

    try {
      setImporting(true);
      setMessage(null);
      setReport(null);

      const formData = new FormData();
      Array.from(files).forEach((file) => {
        formData.append('files', file);
      });

      const response = await apiClient.post<BingersImportReport>(
        '/trackers/sync/bingers/import',
        formData,
        {
          headers: {
            'Content-Type': 'multipart/form-data',
          },
          timeout: IMPORT_TIMEOUT_MS,
        }
      );

      const data: unknown = response.data;
      if (!isValidSyncReport(data)) {
        setMessage({
          type: 'error',
          text: "Risposta non valida dal server durante l'importazione. Verifica la connessione e riprova.",
        });
        return;
      }

      const typedReport = data as BingersImportReport;
      setReport(typedReport);

      if (typedReport.success) {
        const totalWatches = (typedReport.episodes_logged || 0) + (typedReport.movie_watches_logged || 0);
        const skippedEpCnt = typedReport.skipped_unmatched_episodes_count || 0;
        const skippedMovieCnt = typedReport.movies_skipped || typedReport.skipped_unmatched_movies_count || 0;
        const skippedParts: string[] = [];
        if (skippedEpCnt > 0) skippedParts.push(`${skippedEpCnt} episodi fuori numerazione TMDB ignorati`);
        if (skippedMovieCnt > 0) skippedParts.push(`${skippedMovieCnt} film non presenti su TMDB ignorati`);
        const skippedSuffix = skippedParts.length > 0 ? ` (${skippedParts.join(', ')})` : '';
        setMessage({
          type: 'success',
          text: `Sincronizzazione completata! ${typedReport.series_imported} serie, ${typedReport.movies_imported || 0} film, ${totalWatches} visioni e ${typedReport.lists_created} liste importate${skippedSuffix}.`,
        });
        // Resetta lo storico infinito alla prima pagina e invalida Serie TV, Film e Liste
        void resetAndInvalidateSeriesBulk(queryClient);
        void resetAndInvalidateMoviesBulk(queryClient);
        void queryClient.invalidateQueries({ queryKey: ['trackers', 'lists'] });
        void queryClient.invalidateQueries({ queryKey: ['trackers', 'quotes'] });
      } else {
        setMessage({
          type: 'error',
          text: extractSyncReportError(
            typedReport,
            "Si è verificato un errore durante l'importazione."
          ),
        });
      }
    } catch (err: unknown) {
      setMessage({
        type: 'error',
        text: extractSyncRequestError(err, 'Errore imprevisto durante il caricamento dei file.'),
      });
    } finally {
      setImporting(false);
    }
  };

  const handleExport = async () => {
    try {
      setExporting(true);
      setMessage(null);

      const res = await apiClient.get('/trackers/sync/bingers/export', {
        responseType: 'blob',
      });

      const blob = new Blob([res.data], { type: 'application/zip' });
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      const today = new Date().toISOString().slice(0, 10).replace(/-/g, '');
      link.setAttribute('download', `vita_trackers_export_${today}.zip`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);

      setMessage({
        type: 'success',
        text: 'Archivio ZIP completo (Serie TV e Film) esportato e scaricato correttamente!',
      });
    } catch (err: unknown) {
      setMessage({
        type: 'error',
        text: extractSyncRequestError(err, "Errore durante l'esportazione dei dati."),
      });
    } finally {
      setExporting(false);
    }
  };

  const clearMessage = () => setMessage(null);
  const clearReport = () => setReport(null);

  return {
    importing,
    exporting,
    message,
    report,
    handleImport,
    handleExport,
    clearMessage,
    clearReport,
  };
};
