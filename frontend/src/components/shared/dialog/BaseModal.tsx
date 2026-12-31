import React, { useCallback, useEffect, useRef, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { CloseIcon, LoadingIcon } from '@/components/shared/utils/Icons';
import { useOptionalConfirm } from '@/context/ConfirmContext';
import { isTopBackHandler, useBackHandlerRef } from '@/utils/backButtonManager';

interface BaseModalProps {
  isOpen: boolean;
  onClose: () => void;
  title?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  maxWidthClass?: string;
  sidePanel?: ReactNode;
  headerActions?: ReactNode;
  hideDefaultClose?: boolean;
  hideHeader?: boolean;
  overflowVisible?: boolean;

  // --- FOOTER AUTOMATICO ---
  onConfirm?: (e?: React.MouseEvent) => void;
  onCancel?: () => void;
  confirmText?: string;
  cancelText?: string;
  isConfirmDisabled?: boolean;
  formId?: string;

  isLoading?: boolean;
  loadingText?: string;
  zIndexClass?: string;

  /**
   * Se passato esplicitamente (`true`/`false`), governa la conferma anti-perdita alla pressione di `Esc`.
   * Se omesso, BaseModal rileva automaticamente i campi di testo modificati dall'utente dentro la finestra.
   */
  hasUnsavedChanges?: boolean;
}

function isEditableTextControl(el: Element): el is HTMLInputElement | HTMLTextAreaElement {
  if (el.getAttribute('data-ignore-unsaved') === 'true') return false;
  if (el.getAttribute('role') === 'searchbox') return false;
  if (el instanceof HTMLTextAreaElement) {
    return !el.readOnly && !el.disabled;
  }
  if (el instanceof HTMLInputElement) {
    if (el.readOnly || el.disabled) return false;
    const t = (el.type || 'text').toLowerCase();
    if (
      t === 'hidden' ||
      t === 'checkbox' ||
      t === 'radio' ||
      t === 'button' ||
      t === 'submit' ||
      t === 'reset' ||
      t === 'search' ||
      t === 'file'
    ) {
      return false;
    }
    return true;
  }
  return false;
}

const BaseModal: React.FC<BaseModalProps> = ({
  isOpen,
  onClose,
  title,
  children,
  footer,
  maxWidthClass = 'max-w-md',
  sidePanel,
  headerActions,
  hideDefaultClose = false,
  hideHeader = false,
  onConfirm,
  onCancel,
  confirmText = 'Salva',
  cancelText = 'Annulla',
  isConfirmDisabled = false,
  formId,
  isLoading = false,
  loadingText = 'Salvataggio...',
  overflowVisible = false,
  zIndexClass = 'z-[9999]',
  hasUnsavedChanges,
}) => {
  const optionalConfirm = useOptionalConfirm();
  const cardRef = useRef<HTMLDivElement>(null);
  const initialValuesRef = useRef<WeakMap<Element, string>>(new WeakMap());
  const userTypedControlsRef = useRef<Set<HTMLInputElement | HTMLTextAreaElement>>(new Set());

  // Ad ogni apertura azzera il tracciamento locale e memorizza i valori iniziali dei campi testo
  useEffect(() => {
    if (!isOpen) {
      userTypedControlsRef.current.clear();
      return;
    }
    userTypedControlsRef.current.clear();
    const snapshot = new WeakMap<Element, string>();
    const capture = () => {
      const root = cardRef.current;
      if (!root) return;
      root.querySelectorAll('input, textarea').forEach((el) => {
        if (isEditableTextControl(el)) {
          snapshot.set(el, el.value);
        }
      });
    };
    capture();
    const raf = typeof requestAnimationFrame === 'function' ? requestAnimationFrame(capture) : 0;
    initialValuesRef.current = snapshot;
    return () => {
      if (raf && typeof cancelAnimationFrame === 'function') cancelAnimationFrame(raf);
    };
  }, [isOpen]);

  const handleFieldInput = useCallback((e: React.FormEvent<HTMLDivElement>) => {
    const target = e.target as Element | null;
    if (!target || !isEditableTextControl(target)) return;
    if (!initialValuesRef.current.has(target)) {
      initialValuesRef.current.set(target, '');
    }
    userTypedControlsRef.current.add(target);
  }, []);

  const detectUnsavedDomChanges = useCallback((): boolean => {
    if (typeof hasUnsavedChanges === 'boolean') return hasUnsavedChanges;
    const root = cardRef.current;
    if (!root) return false;
    for (const ctrl of userTypedControlsRef.current) {
      if (!root.contains(ctrl)) continue;
      const initialVal = initialValuesRef.current.get(ctrl) ?? '';
      if (ctrl.value !== initialVal && ctrl.value.trim().length > 0) {
        return true;
      }
    }
    return false;
  }, [hasUnsavedChanges]);

  const requestCloseWithGuard = useCallback(() => {
    if (isLoading) return;
    if (detectUnsavedDomChanges() && optionalConfirm) {
      optionalConfirm.confirm({
        title: 'Modifiche non salvate',
        message: 'Hai delle modifiche non salvate. Vuoi chiudere comunque senza salvare?',
        confirmText: 'Chiudi senza salvare',
        cancelText: 'Resta',
        isDestructive: true,
        onConfirm: () => {
          userTypedControlsRef.current.clear();
          onClose();
        },
      });
      return;
    }
    onClose();
  }, [isLoading, detectUnsavedDomChanges, optionalConfirm, onClose]);

  // Registra la chiusura automatica con il tasto Back hardware/sistema (LIFO) e tasto Esc sul modale in cima
  const handlerIdRef = useBackHandlerRef(isOpen && !isLoading, requestCloseWithGuard, 10);

  useEffect(() => {
    if (!isOpen || isLoading) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented) return;
      if (!isTopBackHandler(handlerIdRef.current)) return;
      e.preventDefault();
      requestCloseWithGuard();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, isLoading, requestCloseWithGuard, handlerIdRef]);

  if (!isOpen) return null;

  const renderFooter = () => {
    if (footer) return footer;

    if (onConfirm || formId) {
      return (
        <div className="flex justify-end gap-3 w-full">
          <button
            type="button"
            onClick={onCancel || onClose}
            disabled={isLoading}
            className="flex-1 py-2.5 bg-white border border-gray-200 text-gray-600 rounded-xl font-bold text-sm hover:bg-gray-50 transition-colors shadow-sm"
          >
            {cancelText}
          </button>
          <button
            type={formId ? 'submit' : 'button'}
            form={formId}
            onClick={!formId ? onConfirm : undefined}
            disabled={isConfirmDisabled || isLoading}
            className="flex-1 py-2.5 rounded-xl font-bold text-sm text-white bg-blue-600 hover:bg-blue-700 transition-colors shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {confirmText}
          </button>
        </div>
      );
    }
    return null;
  };

  const activeFooter = renderFooter();

  const modalContent = (
    <div
      className={`fixed inset-0 bg-gray-900/40 backdrop-blur-sm flex items-center justify-center ${zIndexClass} safe-dialog-viewport pointer-events-auto animate-fadeIn`}
      onClick={!isLoading ? onClose : undefined}
    >
      <div className="flex gap-4 items-start w-full max-w-5xl justify-center pointer-events-none">
        {sidePanel && (
          <div
            className="pointer-events-auto flex-shrink-0 w-full max-w-md flex flex-col"
            onClick={(e) => e.stopPropagation()}
          >
            {sidePanel}
          </div>
        )}

        <div
          ref={cardRef}
          onInput={handleFieldInput}
          className={`bg-white rounded-2xl shadow-2xl w-full ${maxWidthClass} transform transition-all animate-fadeIn relative flex flex-col safe-dialog-card-max-h pointer-events-auto shrink-0`}
          onClick={(e) => e.stopPropagation()}
        >
          {!hideHeader && (
            <div className="px-6 py-4 border-b border-gray-100 flex justify-between items-center bg-gray-50 rounded-t-2xl shrink-0">
              <h3 className="text-lg font-extrabold text-gray-800 uppercase tracking-wider">
                {title}
              </h3>

              <div className="flex items-center gap-1">
                {headerActions}
                {headerActions && <div className="w-px h-5 bg-gray-300 mx-1"></div>}
                {!hideDefaultClose && (
                  <button
                    type="button"
                    disabled={isLoading}
                    onClick={onClose}
                    className={`p-1.5 rounded-lg transition-colors ${
                      isLoading
                        ? 'text-gray-300 cursor-not-allowed'
                        : 'text-gray-400 hover:bg-gray-200 hover:text-red-500'
                    }`}
                  >
                    <CloseIcon className="h-5 w-5" />
                  </button>
                )}
              </div>
            </div>
          )}

          <div
            className={`p-6 custom-scrollbar ${
              overflowVisible ? 'overflow-visible' : 'overflow-y-auto'
            }`}
          >
            {children}
          </div>

          {activeFooter && (
            <div className="px-6 py-4 border-t border-gray-100 bg-gray-50 rounded-b-2xl shrink-0">
              {activeFooter}
            </div>
          )}

          {isLoading && (
            <div className="absolute inset-0 z-50 flex flex-col items-center justify-center bg-white/60 backdrop-blur-[2px] rounded-2xl animate-fadeIn">
              <div className="bg-white p-4 rounded-full shadow-lg mb-3">
                <LoadingIcon className="w-8 h-8 text-blue-600 animate-spin" />
              </div>
              <span className="text-sm font-extrabold text-blue-900 tracking-widest uppercase drop-shadow-sm">
                {loadingText}
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );

  return createPortal(modalContent, document.body);
};

export default BaseModal;
