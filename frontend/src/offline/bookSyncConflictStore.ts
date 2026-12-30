// src/offline/bookSyncConflictStore.ts
// Store dei conflitti di avanzamento lettura multi-dispositivo (`409 STALE_PROGRESS_CONFLICT`).
// Evita che un aggiornamento offline obsoleto riporti indietro il libro sul server,
// permettendo all'utente di scegliere: "Mantieni posizione sul server" o "Applica comunque".
import { create } from 'zustand';
import type {
  BookProgressUpdateRequest,
  BookStaleProgressConflictDetail,
} from '@/types/bookMutations';

export interface PendingBookProgressConflict {
  id: string;
  workId: number;
  conflict: BookStaleProgressConflictDetail;
  originalPayload: BookProgressUpdateRequest;
  detectedAt: number;
}

interface BookSyncConflictState {
  conflicts: PendingBookProgressConflict[];
  addConflict: (entry: Omit<PendingBookProgressConflict, 'detectedAt'>) => void;
  dismissConflict: (id: string) => void;
  dismissByWorkId: (workId: number) => void;
  clear: () => void;
}

export const useBookSyncConflictStore = create<BookSyncConflictState>((setStore) => ({
  conflicts: [],

  addConflict: (entry) => {
    setStore((state) => {
      const filtered = state.conflicts.filter(
        (c) => c.id !== entry.id && c.workId !== entry.workId
      );
      return {
        conflicts: [...filtered, { ...entry, detectedAt: Date.now() }],
      };
    });
  },

  dismissConflict: (id) => {
    setStore((state) => ({
      conflicts: state.conflicts.filter((c) => c.id !== id),
    }));
  },

  dismissByWorkId: (workId) => {
    setStore((state) => ({
      conflicts: state.conflicts.filter((c) => c.workId !== workId),
    }));
  },

  clear: () => {
    setStore({ conflicts: [] });
  },
}));
