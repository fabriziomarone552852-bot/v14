// src/components/shared/dialog/ConfirmDialog.tsx
import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { TrashIcon, WarningIcon } from '@/components/shared/utils/Icons';
import { useBackHandler } from '@/utils/backButtonManager';

interface ConfirmDialogProps {
  isOpen: boolean;
  title: string;
  message: React.ReactNode;
  confirmText?: string;
  cancelText?: string;
  onConfirm: () => void;
  onCancel: () => void;
  isDestructive?: boolean;
  hideCancel?: boolean;
  hideConfirm?: boolean;
}

const ConfirmDialog: React.FC<ConfirmDialogProps> = ({
  isOpen, title, message, confirmText = 'Conferma', cancelText = 'Annulla', onConfirm, onCancel, isDestructive = true, hideCancel = false, hideConfirm = false
}) => {
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  useBackHandler(isOpen && mounted, onCancel, 100);

  useEffect(() => {
    if (!isOpen || !mounted) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        onCancel();
      }
    };
    window.addEventListener('keydown', handleKeyDown, true);
    return () => window.removeEventListener('keydown', handleKeyDown, true);
  }, [isOpen, mounted, onCancel]);

  if (!isOpen || !mounted) return null;

  return createPortal(
    <div 
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 bg-gray-900/60 backdrop-blur-md flex items-center justify-center z-[10090] safe-dialog-viewport pointer-events-auto"
      onClick={(e) => { e.stopPropagation(); onCancel(); }}
    >
      <div 
        className="bg-white rounded-2xl shadow-2xl w-full max-w-sm p-6 text-center animate-fadeIn transform transition-all scale-100" 
        onClick={(e) => e.stopPropagation()}
      >
        <div className={`mx-auto flex items-center justify-center h-12 w-12 rounded-full mb-4 ${isDestructive ? 'bg-red-100 text-red-600' : 'bg-orange-100 text-orange-600'}`}>
          {isDestructive ? (
            <TrashIcon className="w-6 h-6" />
          ) : (
            <WarningIcon className="w-6 h-6" />
          )}
        </div>
        <h3 className="text-lg font-extrabold text-gray-900 mb-2">{title}</h3>
        <div className="text-sm text-gray-600 mb-6">{message}</div>
        {(!hideCancel || !hideConfirm) && (
          <div className="flex gap-3">
            {!hideCancel && (
              <button type="button" onClick={onCancel} className="flex-1 py-2 bg-white border border-gray-200 hover:bg-gray-50 text-gray-600 rounded-xl font-bold text-sm transition-colors">
                {cancelText}
              </button>
            )}
            {!hideConfirm && (
              <button type="button" onClick={onConfirm} className={`flex-1 py-2 text-white rounded-xl font-bold text-sm transition-colors ${isDestructive ? 'bg-red-500 hover:bg-red-600' : 'bg-blue-500 hover:bg-blue-600'}`}>
                {confirmText}
              </button>
            )}
          </div>
        )}
      </div>
    </div>,
    document.body
  );
};

export default ConfirmDialog;