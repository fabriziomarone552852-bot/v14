// src/components/shared/utils/UserAvatar.tsx
import React, { useEffect, useState } from 'react';
import { resolveImageUrl } from '@/utils/imageUtils';

export interface UserAvatarProps {
  src?: string | null;
  username?: string | null;
  className?: string;
  imgClassName?: string;
  fallbackClassName?: string;
  initialsLength?: 1 | 2;
}

/**
 * Avatar utente riutilizzabile (Web & Mobile Capacitor):
 * - Risolve sempre percorsi relativi (`/uploads/...`) tramite `resolveImageUrl`.
 * - Applica `decoding="async"` per non bloccare il rendering della lista.
 * - Mostra automaticamente le iniziali se l'immagine manca o fallisce il caricamento.
 */
export const UserAvatar: React.FC<UserAvatarProps> = ({
  src,
  username,
  className = 'w-8 h-8 rounded-full overflow-hidden flex items-center justify-center shrink-0 bg-blue-100 text-blue-600',
  imgClassName = 'w-full h-full object-cover',
  fallbackClassName = 'font-bold text-xs uppercase',
  initialsLength = 2,
}) => {
  const [hasError, setHasError] = useState(false);

  useEffect(() => {
    setHasError(false);
  }, [src]);

  const resolvedUrl = src ? resolveImageUrl(src, '') : '';
  const safeName = (username || '?').trim();
  const initials = (safeName.substring(0, initialsLength) || '?').toUpperCase();

  return (
    <div className={className}>
      {resolvedUrl && !hasError ? (
        <img
          src={resolvedUrl}
          alt={safeName}
          decoding="async"
          onError={() => setHasError(true)}
          className={imgClassName}
        />
      ) : (
        <span className={fallbackClassName}>{initials}</span>
      )}
    </div>
  );
};
