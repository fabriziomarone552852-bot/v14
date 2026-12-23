// src/hooks/useLetterboxdSync.ts
import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { resetAndInvalidateMoviesBulk } from '@/hooks/mutations/movieCacheUpdates';
import { apiClient } from '@/api/client';
import type { SyncMessage } from './useBingersSync';
import {
  extractSyncReportError,
  extractSyncRequestError,
  isValidSyncReport,
} from '@/utils/syncImportErrorUtils';

export interface LetterboxdImportReport {
  success: boolean;
  movies_imported: number;
  watchlist_imported: number;
  watches_logged: number;
  ratings_imported: number;
  reviews_imported: number;
  likes_imported: number;
  lists_created: number;
  unmatched_titles: string[];
  warnings: string[];
  errors: string[];
}

const IMPORT_TIMEOUT_MS = 300000;

export const useLetterboxdSync = () => {
  const queryClient = useQueryClient();
  const [importing, setImporting] = useState<boolean>(false);
  const [exporting, setExporting] = useState<boolean>(false);
  const [message, setMessage] = useState<SyncMessage | null>(null);
  const [report, setReport] = useState<LetterboxdImportReport | null>(null);

  const handleImport = async (files: FileList | File[] | null) => {
    if (!files || files.length === 0) {
      setMessage({
        type: 'error',
        text: 'Seleziona lo ZIP esportato da Letterboxd o i singoli file CSV.',
      });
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

      const response = await apiClient.post<LetterboxdImportReport>(
        '/trackers/sync/letterboxd/import',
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

      const typedReport = data as LetterboxdImportReport;
      setReport(typedReport);

      if (typedReport.success) {
        setMessage({
          type: 'success',
          text: `Import Letterboxd completato! ${typedReport.movies_imported} film sincronizzati, ${typedReport.watches_logged} visioni e ${typedReport.ratings_imported} voti importati.`,
        });
        void resetAndInvalidateMoviesBulk(queryClient);
        void queryClient.invalidateQueries({ queryKey: ['trackers', 'lists'] });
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

      const res = await apiClient.get('/trackers/sync/letterboxd/export', {
        responseType: 'blob',
      });

      const blob = new Blob([res.data], { type: 'application/zip' });
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      const today = new Date().toISOString().slice(0, 10).replace(/-/g, '');
      link.setAttribute('download', `vita_letterboxd_export_${today}.zip`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);

      setMessage({
        type: 'success',
        text: 'Archivio ZIP compatibile con Letterboxd scaricato correttamente!',
      });
    } catch (err: unknown) {
      setMessage({
        type: 'error',
        text: extractSyncRequestError(err, "Errore durante l'esportazione per Letterboxd."),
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
