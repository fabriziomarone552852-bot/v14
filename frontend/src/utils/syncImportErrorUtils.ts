// src/utils/syncImportErrorUtils.ts
import axios from 'axios';

export interface SyncImportBaseResponse {
  success?: unknown;
  errors?: unknown;
}

interface BackendErrorPayload {
  detail?: unknown;
  errors?: unknown;
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null;

/**
 * Verifica che il payload restituito dal server sia effettivamente un report
 * di importazione valido e non una risposta sintetica/HTML imprevista.
 */
export const isValidSyncReport = (data: unknown): data is SyncImportBaseResponse & { success: boolean } =>
  isRecord(data) && typeof data.success === 'boolean';

/**
 * Estrae in sicurezza gli eventuali messaggi di errore dal report di sync,
 * evitando crash del tipo `Cannot read properties of undefined (reading 'join')`.
 */
export const extractSyncReportError = (data: unknown, fallback: string): string => {
  if (isRecord(data) && Array.isArray(data.errors)) {
    const messages = data.errors
      .filter((item): item is string => typeof item === 'string' && item.trim().length > 0);
    if (messages.length > 0) {
      return messages.join(' | ');
    }
  }
  return fallback;
};

/**
 * Converte errori Axios/di rete durante l'importazione ZIP/CSV in messaggi
 * chiari e comprensibili per l'utente.
 */
export const extractSyncRequestError = (err: unknown, fallback: string): string => {
  if (axios.isAxiosError<BackendErrorPayload>(err)) {
    const status = err.response?.status;
    const responseData = err.response?.data;

    if (isRecord(responseData)) {
      if (typeof responseData.detail === 'string' && responseData.detail.trim()) {
        return responseData.detail;
      }
      if (Array.isArray(responseData.errors)) {
        const joined = responseData.errors
          .filter((item): item is string => typeof item === 'string' && item.trim().length > 0)
          .join(' | ');
        if (joined) return joined;
      }
    }

    if (err.code === 'ECONNABORTED' || status === 504) {
      return "L'importazione sta richiedendo troppo tempo (timeout). Riprova tra poco: i dati già elaborati verranno riconosciuti automaticamente.";
    }
    if (status === 413) {
      return 'Il file caricato è troppo grande per il server.';
    }
    if (!err.response || err.code === 'ERR_NETWORK') {
      return 'Connessione al server interrotta durante l\'importazione. Verifica la rete e riprova.';
    }
    if (typeof status === 'number' && status >= 500) {
      return `Errore interno del server (${status}) durante l'importazione. Riprova tra qualche istante.`;
    }
  }

  return err instanceof Error && err.message ? err.message : fallback;
};
