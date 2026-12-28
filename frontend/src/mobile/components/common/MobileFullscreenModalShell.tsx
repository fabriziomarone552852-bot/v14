// src/mobile/components/common/MobileFullscreenModalShell.tsx
import React, { type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import {
  parseZIndexPriority,
  useStatusBarStyle,
  type StatusBarIconTone,
} from '@/utils/statusBarManager';

export type SafeAreaOwner = 'shell' | 'child';

/**
 * Sfumatura scura leggera posizionata dietro la barra di stato nelle schermate con foto o testata scura.
 * Garantisce leggibilità delle icone bianche sia su foto chiare sia su foto scure senza mai bloccare i tocchi.
 */
export const StatusBarPhotoScrim: React.FC = () => (
  <div
    data-testid="status-bar-photo-scrim"
    aria-hidden="true"
    className="pointer-events-none absolute inset-x-0 top-0 z-10 h-[calc(var(--vita-safe-top)+28px)] bg-gradient-to-b from-black/55 via-black/25 to-transparent"
  />
);

export interface MobileFullscreenModalShellProps {
  children: ReactNode;
  /** Classe Tailwind per z-index (es. 'z-[9999]'). */
  zIndexClass?: string;
  /** Classe Tailwind di sfondo del modale (es. 'bg-white', 'bg-gray-50', 'bg-slate-50', 'bg-black'). */
  backgroundClassName?: string;
  /**
   * Proprietario del margine superiore sotto status bar / fotocamera:
   * - 'shell': applica pt-safe-top direttamente alla shell.
   * - 'child' (default): l'header o il banner fotografico interno estende il proprio sfondo fino al bordo
   *   superiore (edge-to-edge) e sposta i controlli interni con --vita-safe-top, evitando doppi margini.
   */
  topSafeArea?: SafeAreaOwner;
  /**
   * Proprietario del margine inferiore sopra la barra di navigazione:
   * - 'shell' (default): applica pb-safe-bottom direttamente alla shell.
   * - 'child': il footer o la barra inferiore fissa interna estende lo sfondo fino al bordo inferiore
   *   e sposta i pulsanti con --vita-safe-bottom, evitando doppi margini.
   */
  bottomSafeArea?: SafeAreaOwner;
  /**
   * Proprietario dei margini orizzontali in landscape (foro fotocamera / barra 3 pulsanti laterale):
   * - 'shell' (default): applica px-safe-x direttamente alla shell.
   * - 'child': i figli gestiscono --vita-safe-left/right così gli sfondi fotografici arrivano ai bordi.
   */
  horizontalSafeArea?: SafeAreaOwner;
  /**
   * Colore delle icone nella barra di stato mentre questo modale è in cima allo stack:
   * - 'dark' (default): icone scure (schermate chiare o foto mancante).
   * - 'light': icone bianche (schermate con foto in alto o testata scura).
   */
  statusBarIcons?: StatusBarIconTone;
  /** Classi aggiuntive opzionali sul contenitore radice. */
  className?: string;
  /** Monta in document.body tramite createPortal (default: true). */
  usePortal?: boolean;
  role?: React.AriaRole;
  ariaModal?: boolean;
  dataTestId?: string;
}

/**
 * Contenitore radice condiviso per TUTTI i modali mobile a tutto schermo.
 * Garantisce layout edge-to-edge con rispetto coerente delle aree di sicurezza Android/iOS
 * (barra di stato, foro fotocamera, barra di navigazione e rotazione orizzontale), zero doppio margine
 * e sincronizzazione centralizzata del colore delle icone della barra di stato.
 */
export const MobileFullscreenModalShell: React.FC<MobileFullscreenModalShellProps> = ({
  children,
  zIndexClass = 'z-[9999]',
  backgroundClassName = 'bg-white',
  topSafeArea = 'child',
  bottomSafeArea = 'shell',
  horizontalSafeArea = 'shell',
  statusBarIcons = 'dark',
  className = '',
  usePortal = true,
  role,
  ariaModal,
  dataTestId,
}) => {
  const statusBarPriority = parseZIndexPriority(zIndexClass, 9999);
  useStatusBarStyle(statusBarIcons, true, statusBarPriority);

  const safeAreaClasses = [
    topSafeArea === 'shell' ? 'pt-safe-top' : '',
    bottomSafeArea === 'shell' ? 'pb-safe-bottom' : '',
    horizontalSafeArea === 'shell' ? 'px-safe-x' : '',
  ]
    .filter(Boolean)
    .join(' ');

  const shellNode = (
    <div
      data-mobile-fullscreen-shell="true"
      data-safe-top-owner={topSafeArea}
      data-safe-bottom-owner={bottomSafeArea}
      data-safe-x-owner={horizontalSafeArea}
      data-status-bar-icons={statusBarIcons}
      data-testid={dataTestId}
      role={role}
      aria-modal={ariaModal}
      className={`fixed inset-0 ${zIndexClass} ${backgroundClassName} flex flex-col h-[100dvh] w-full overflow-hidden pointer-events-auto animate-fadeIn ${safeAreaClasses} ${className}`.trim()}
    >
      {children}
    </div>
  );

  if (usePortal && typeof document !== 'undefined') {
    return createPortal(shellNode, document.body);
  }

  return shellNode;
};

export default MobileFullscreenModalShell;
