// src/context/ConfirmContext.tsx
import React, { createContext, useContext, useState, useCallback, useEffect, useRef, type ReactNode } from 'react';
import ConfirmDialog from '@/components/shared/dialog/ConfirmDialog';

interface ConfirmOptions {
  title: string;
  message: ReactNode;
  confirmText?: string;
  cancelText?: string;
  isDestructive?: boolean;
  hideCancel?: boolean;
  hideConfirm?: boolean;
  autoCloseMs?: number;
  onConfirm: () => void | Promise<void>;
}

interface ConfirmContextType {
  confirm: (options: ConfirmOptions) => void;
}

const ConfirmContext = createContext<ConfirmContextType | undefined>(undefined);

export const ConfirmProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const [isOpen, setIsOpen] = useState(false);
  const [options, setOptions] = useState<ConfirmOptions | null>(null);
  const autoCloseTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const isConfirmingRef = useRef(false);

  const clearAutoCloseTimer = useCallback(() => {
    if (autoCloseTimerRef.current !== null) {
      clearTimeout(autoCloseTimerRef.current);
      autoCloseTimerRef.current = null;
    }
  }, []);

  useEffect(() => clearAutoCloseTimer, [clearAutoCloseTimer]);

  // La funzione che useremo nei vari componenti per "chiamare" il dialog
  const confirm = useCallback((newOptions: ConfirmOptions) => {
    clearAutoCloseTimer();
    isConfirmingRef.current = false;
    setOptions(newOptions);
    setIsOpen(true);

    if (newOptions.autoCloseMs) {
      autoCloseTimerRef.current = setTimeout(() => {
        setIsOpen(false);
        autoCloseTimerRef.current = null;
      }, newOptions.autoCloseMs);
    }
  }, [clearAutoCloseTimer]);

  const handleConfirm = useCallback(async () => {
    if (isConfirmingRef.current) return;
    isConfirmingRef.current = true;
    clearAutoCloseTimer();
    try {
      if (options?.onConfirm) {
        await options.onConfirm();
      }
    } finally {
      isConfirmingRef.current = false;
      setIsOpen(false);
    }
  }, [options, clearAutoCloseTimer]);

  const handleCancel = useCallback(() => {
    clearAutoCloseTimer();
    isConfirmingRef.current = false;
    setIsOpen(false);
  }, [clearAutoCloseTimer]);

  return (
    <ConfirmContext.Provider value={{ confirm }}>
      {children}
      
      {/* Il Dialog è montato QUI, una volta sola per tutta l'app! */}
      {options && (
        <ConfirmDialog
          isOpen={isOpen}
          title={options.title}
          message={options.message}
          confirmText={options.confirmText}
          cancelText={options.cancelText}
          isDestructive={options.isDestructive}
          hideCancel={options.hideCancel}
          hideConfirm={options.hideConfirm}
          onConfirm={handleConfirm}
          onCancel={handleCancel}
        />
      )}
    </ConfirmContext.Provider>
  );
};

// L'hook per usarlo agilmente
export const useConfirm = () => {
  const context = useContext(ConfirmContext);
  if (!context) throw new Error("useConfirm deve essere usato dentro ConfirmProvider");
  return context;
};

// Variante opzionale usata da provider di alto livello (es. AuthProvider in test isolati)
export const useOptionalConfirm = (): ConfirmContextType | null => {
  return useContext(ConfirmContext) ?? null;
};