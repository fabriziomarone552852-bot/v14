// src/mobile/components/trackers/books/detail/MobileBookDetailDrawers.tsx
import React from 'react';
import { History, Image as ImageIcon, Layers, Package, PackageCheck } from 'lucide-react';
import { CheckCircleIcon } from '@/components/shared/utils/Icons';
import { SelectModalDialog } from '@/components/shared/form/SelectModalDialog';
import { TrackerImageModal } from '@/components/trackers/shared/detail/TrackerImageModal';
import { MobileTrackerListsDrawer } from '@/mobile/components/trackers/shared/detail/MobileTrackerListsDrawer';
import { MobileTrackerFriendsDrawer } from '@/mobile/components/trackers/shared/detail/MobileTrackerFriendsDrawer';
import { MobileTrackerListManagerModal } from '@/mobile/components/trackers/shared/detail/MobileTrackerListManagerModal';
import { getMediaBorderClass } from '@/utils/mediaStatusTheme';
import {
  BOOK_FORMAT_OPTIONS,
  getBookFormatLabel,
  type Book,
  type BookReadingFormat,
  type BookStatus,
  type BookUpdatePayload,
} from '@/types/books';
import type { MediaList, SeriesFriendDisplayItem } from '@/types/trackers';

const STATUS_OPTIONS: { value: BookStatus; label: string }[] = [
  { value: 'to_read', label: 'Da leggere' },
  { value: 'reading', label: 'In lettura' },
  { value: 'read', label: 'Letto' },
  { value: 'on_hold', label: 'In pausa' },
  { value: 'dropped', label: 'Abbandonato' },
];

export interface MobileBookDetailDrawersProps {
  book: Book;
  listsWithBook: MediaList[];
  friendsDisplay: SeriesFriendDisplayItem[];
  isStatusModalOpen: boolean;
  onCloseStatusModal: () => void;
  isFormatModalOpen: boolean;
  onOpenFormatModal: () => void;
  onCloseFormatModal: () => void;
  isOptionsModalOpen: boolean;
  onCloseOptionsModal: () => void;
  isListsDrawerOpen: boolean;
  onCloseListsDrawer: () => void;
  isFriendsDrawerOpen: boolean;
  onCloseFriendsDrawer: () => void;
  isListManagerOpen: boolean;
  onOpenListManager: () => void;
  onCloseListManager: () => void;
  isImageModalOpen: boolean;
  onOpenImageModal: () => void;
  onCloseImageModal: () => void;
  onUpdateBook: (bookId: number, payload: BookUpdatePayload) => void;
  onMarkBookRead: (bookId: number, isHistoric?: boolean) => void;
}

export const MobileBookDetailDrawers: React.FC<MobileBookDetailDrawersProps> = ({
  book,
  listsWithBook,
  friendsDisplay,
  isStatusModalOpen,
  onCloseStatusModal,
  isFormatModalOpen,
  onOpenFormatModal,
  onCloseFormatModal,
  isOptionsModalOpen,
  onCloseOptionsModal,
  isListsDrawerOpen,
  onCloseListsDrawer,
  isFriendsDrawerOpen,
  onCloseFriendsDrawer,
  isListManagerOpen,
  onOpenListManager,
  onCloseListManager,
  isImageModalOpen,
  onOpenImageModal,
  onCloseImageModal,
  onUpdateBook,
  onMarkBookRead,
}) => {
  const isObtained = Boolean(book.is_obtained || book.obtained_at);

  return (
    <>
      <SelectModalDialog
        isOpen={isStatusModalOpen}
        onClose={onCloseStatusModal}
        title="Stato di lettura"
        zIndex={10050}
      >
        <div className="divide-y divide-gray-100">
          {STATUS_OPTIONS.map((opt) => {
            const active = book.status === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => {
                  onUpdateBook(book.book_id, { status: opt.value });
                  onCloseStatusModal();
                }}
                className={`w-full flex items-center justify-between px-4 py-3 text-sm font-bold cursor-pointer ${
                  active ? 'text-blue-600 bg-blue-50/60' : 'text-gray-700'
                }`}
              >
                <span>{opt.label}</span>
                {active && <CheckCircleIcon className="w-5 h-5 text-blue-600" />}
              </button>
            );
          })}
        </div>
      </SelectModalDialog>

      <SelectModalDialog
        isOpen={isFormatModalOpen}
        onClose={onCloseFormatModal}
        title="Formato di lettura"
        zIndex={10050}
      >
        <div className="divide-y divide-gray-100">
          {BOOK_FORMAT_OPTIONS.map((opt) => {
            const active = book.preferred_format === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => {
                  onUpdateBook(book.book_id, {
                    preferred_format: active ? null : (opt.value as BookReadingFormat),
                  });
                  onCloseFormatModal();
                }}
                className={`w-full flex items-center justify-between px-4 py-3 text-sm font-bold cursor-pointer ${
                  active ? 'text-blue-600 bg-blue-50/60' : 'text-gray-700'
                }`}
              >
                <span>{opt.label}</span>
                {active && <CheckCircleIcon className="w-5 h-5 text-blue-600" />}
              </button>
            );
          })}
        </div>
      </SelectModalDialog>

      <SelectModalDialog
        isOpen={isOptionsModalOpen}
        onClose={onCloseOptionsModal}
        title="Opzioni libro"
        zIndex={10050}
      >
        <div className="divide-y divide-gray-100">
          <button
            type="button"
            onClick={() => {
              onUpdateBook(book.book_id, { is_obtained: !isObtained });
              onCloseOptionsModal();
            }}
            className="w-full flex items-center gap-3 px-4 py-3.5 text-sm font-bold text-gray-800 cursor-pointer"
          >
            {isObtained ? (
              <PackageCheck className="w-5 h-5 text-amber-500" />
            ) : (
              <Package className="w-5 h-5 text-gray-500" />
            )}
            <span>{isObtained ? 'Rimuovi da posseduti' : 'Segna come posseduto'}</span>
          </button>
          <button
            type="button"
            onClick={() => {
              onMarkBookRead(book.book_id, true);
              onCloseOptionsModal();
            }}
            className="w-full flex items-center gap-3 px-4 py-3.5 text-sm font-bold text-gray-800 cursor-pointer"
          >
            <History className="w-5 h-5 text-amber-500" />
            <span>Inserimento Storico (senza data)</span>
          </button>
          <button
            type="button"
            onClick={() => {
              onCloseOptionsModal();
              onOpenImageModal();
            }}
            className="w-full flex items-center gap-3 px-4 py-3.5 text-sm font-bold text-gray-800 cursor-pointer"
          >
            <ImageIcon className="w-5 h-5 text-blue-500" />
            <span>Cambia copertina</span>
          </button>
          <button
            type="button"
            onClick={() => {
              onCloseOptionsModal();
              onOpenFormatModal();
            }}
            className="w-full flex items-center gap-3 px-4 py-3.5 text-sm font-bold text-gray-800 cursor-pointer"
          >
            <Layers className="w-5 h-5 text-indigo-500" />
            <span>Cambia formato ({getBookFormatLabel(book.preferred_format) || 'Nessuno'})</span>
          </button>
        </div>
      </SelectModalDialog>

      <MobileTrackerListsDrawer
        isOpen={isListsDrawerOpen}
        onClose={onCloseListsDrawer}
        lists={listsWithBook}
        onSelectList={onCloseListsDrawer}
        onOpenManager={() => {
          onCloseListsDrawer();
          onOpenListManager();
        }}
        emptyMessage="Questo libro non è ancora presente in nessuna lista."
      />

      <MobileTrackerFriendsDrawer
        isOpen={isFriendsDrawerOpen}
        onClose={onCloseFriendsDrawer}
        friends={friendsDisplay}
        getStatusBorderColor={(st) => getMediaBorderClass(st)}
        mediaType="books"
        emptyMessage="Nessun amico ha ancora recensito questo libro."
      />

      <MobileTrackerListManagerModal
        isOpen={isListManagerOpen}
        onClose={onCloseListManager}
        bookId={book.book_id}
      />

      <TrackerImageModal
        isOpen={isImageModalOpen}
        onClose={onCloseImageModal}
        currentUrl={book.custom_poster_path || book.cover_url || ''}
        onSave={(url) => {
          onUpdateBook(book.book_id, { custom_poster_path: url || null });
          onCloseImageModal();
        }}
        zIndexClass="z-[10060]"
      />
    </>
  );
};
