// src/context/AuthContext.tsx
import React, { createContext, useContext, useEffect, useRef, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import axios from 'axios';
import { apiUrl, apiClient } from '@/api/client';
import type { TokenResponse, UserResponse } from '@/types/auth';
import { logger } from '@/utils/logger';
import { formatAuthErrorMessage } from '@/utils/authErrorUtils';
import { unregisterStoredPushTokenFromServer } from '@/services/pushNotificationsService';
import { clearAllPersistedOfflineCache } from '@/offline/indexedDbPersister';
import { useOutboxStore } from '@/offline/outboxStore';
import { useNetworkStore } from '@/offline/networkManager';
import { processOutboxQueue } from '@/offline/syncEngine';
import { useBookSyncConflictStore } from '@/offline/bookSyncConflictStore';
import { resetBookProgressQueues } from '@/hooks/mutations/bookProgressQueue';
import { useOptionalConfirm } from '@/context/ConfirmContext';

export const LAST_USER_ID_STORAGE_KEY = 'vita_last_user_id';

export function countPendingOutboxItems(): number {
  return useOutboxStore
    .getState()
    .items.filter(
      (item) =>
        !item.supersededByBulkId &&
        (item.status === 'pending' || item.status === 'failed' || item.status === 'syncing')
    ).length;
}

export function buildVoluntaryLogoutConfirm(
  pendingCount: number,
  onConfirmLogout: () => void
) {
  const label =
    pendingCount === 1
      ? 'Hai 1 modifica non ancora inviata al server.'
      : `Hai ${pendingCount} modifiche non ancora inviate al server.`;
  return {
    title: 'Modifiche non ancora inviate',
    message: `${label} Se esci adesso verranno eliminate da questo dispositivo.`,
    cancelText: 'Resta',
    confirmText: 'Esci e perdi le modifiche',
    isDestructive: true,
    onConfirm: onConfirmLogout,
  };
}

interface AuthContextValue {
  token: string | null;
  user: UserResponse | null;
  loading: boolean;
  error: string | null;
  isAuthenticated: boolean;
  /** true se il token corrente ha scope "password_change" */
  mustChangePassword: boolean;
  login: (username: string, password: string) => Promise<void>;
  register: (username: string, email: string, password: string) => Promise<void>;
  logout: () => void;
  clearError: () => void;
  /**
   * Chiama POST /auth/change-password-required con il token password_change.
   * In caso di successo aggiorna i token con quelli "normali" restituiti dal server.
   */
  changePassword: (currentPassword: string, newPassword: string) => Promise<void>;
  updateUser: (user: UserResponse) => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const confirmCtx = useOptionalConfirm();
  // Usiamo un ref per rendere navigate disponibile dentro useCallback
  // senza doverlo inserire nelle dipendenze (è stabile per design).
  const navigateRef = useRef(navigate);
  navigateRef.current = navigate;

  const [token, setToken] = useState<string | null>(() => localStorage.getItem('token'));

  const [user, setUser] = useState<UserResponse | null>(() => {
    try {
      const savedUser = localStorage.getItem('user');
      return savedUser ? JSON.parse(savedUser) : null;
    } catch {
      localStorage.removeItem('user');
      return null;
    }
  });

  const [mustChangePassword, setMustChangePassword] = useState<boolean>(
    () => localStorage.getItem('mustChangePassword') === 'true'
  );

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const lastSyncedTokenRef = useRef<string | null>(null);

  // L'utente è "autenticato" solo se ha un token con scope normale (non password_change)
  const isAuthenticated = !!token && !mustChangePassword;
  const hasActiveSessionRef = useRef(false);
  hasActiveSessionRef.current = Boolean(token || user || mustChangePassword);

  const persistTokens = (accessToken: string | null, refToken: string | null) => {
    setToken(accessToken);
    if (accessToken && refToken) {
      localStorage.setItem('token', accessToken);
      localStorage.setItem('refreshToken', refToken);
    } else {
      localStorage.removeItem('token');
      localStorage.removeItem('refreshToken');
    }
  };

  const persistUser = (userData: UserResponse | null) => {
    setUser(userData);
    if (userData) {
      localStorage.setItem('user', JSON.stringify(userData));
    } else {
      localStorage.removeItem('user');
    }
  };

  const persistMustChangePassword = (value: boolean) => {
    setMustChangePassword(value);
    if (value) {
      localStorage.setItem('mustChangePassword', 'true');
    } else {
      localStorage.removeItem('mustChangePassword');
    }
  };

  const clearError = () => setError(null);

  const clearLocalUserDeviceData = useCallback(
    (options: { clearOutbox: boolean }) => {
      resetBookProgressQueues();
      useBookSyncConflictStore.getState().clear();
      void clearAllPersistedOfflineCache();
      if (options.clearOutbox) {
        void useOutboxStore.getState().clear();
        useNetworkStore.getState().setPendingCount(0);
        localStorage.removeItem(LAST_USER_ID_STORAGE_KEY);
      }
      void queryClient.cancelQueries();
      queryClient.clear();
    },
    [queryClient]
  );

  const performLogout = useCallback(
    (preserveOutboxForSameUser: boolean) => {
      const hadSession = Boolean(
        hasActiveSessionRef.current ||
          localStorage.getItem('token') ||
          localStorage.getItem('refreshToken') ||
          localStorage.getItem('user')
      );

      if (hadSession) {
        void unregisterStoredPushTokenFromServer();
      }
      lastSyncedTokenRef.current = null;
      persistTokens(null, null);
      persistUser(null);
      persistMustChangePassword(false);
      clearError();

      if (hadSession) {
        clearLocalUserDeviceData({ clearOutbox: !preserveOutboxForSameUser });
      }

      if (window.location.pathname !== '/login') {
        navigateRef.current('/login');
      }
    },
    [clearLocalUserDeviceData]
  );

  const logout = useCallback(() => {
    const pendingCount = countPendingOutboxItems();

    if (pendingCount > 0 && confirmCtx) {
      confirmCtx.confirm(
        buildVoluntaryLogoutConfirm(pendingCount, () => {
          performLogout(false);
        })
      );
      return;
    }

    performLogout(false);
  }, [confirmCtx, performLogout]);

  useEffect(() => {
    if (user?.id) {
      localStorage.setItem(LAST_USER_ID_STORAGE_KEY, String(user.id));
    }
  }, [user?.id]);

  useEffect(() => {
    const handleForceLogout = () => {
      logger.warn('Sessione completamente scaduta, logout forzato.');
      // Pulisce subito tutta la cache locale (privacy), conservando l'outbox solo
      // se l'utente che riaccede è lo stesso (al cambio account viene cancellata).
      performLogout(true);
    };
    window.addEventListener('force-logout', handleForceLogout);
    return () => window.removeEventListener('force-logout', handleForceLogout);
  }, [performLogout]);

  // Allineamento silenzioso dei dati profilo utente (es. streaming_providers aggiornati su altri dispositivi)
  useEffect(() => {
    if (!isAuthenticated || !token) return;
    if (lastSyncedTokenRef.current === token) return;
    lastSyncedTokenRef.current = token;

    apiClient
      .get<UserResponse>('/users/me')
      .then((res) => {
        if (res.data) {
          persistUser(res.data);
        }
      })
      .catch(() => {
        // Ignora errori silenziosi di rete in avvio (usa copia locale)
        lastSyncedTokenRef.current = null;
      });
  }, [isAuthenticated, token]);

  const login = async (username: string, password: string) => {
    setLoading(true);
    clearError();
    try {
      // Puliamo preventivamente vecchi token per evitare intercettazioni errate
      localStorage.removeItem('token');
      localStorage.removeItem('refreshToken');
      localStorage.removeItem('user');
      localStorage.removeItem('mustChangePassword');
      lastSyncedTokenRef.current = null;

      const normalizedUsername = username.trim().toLowerCase();
      const body = new URLSearchParams();
      body.append('username', normalizedUsername);
      body.append('password', password);

      const res = await axios.post<TokenResponse>(apiUrl('/auth/login'), body, {
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        timeout: 15000,
      });

      const tokenData = res.data;

      const needsPasswordChange =
        tokenData.must_change_password === true ||
        tokenData.access_scope === 'password_change';

      let userData: UserResponse | null = null;
      if (!needsPasswordChange) {
        const userRes = await axios.get<UserResponse>(apiUrl('/users/me'), {
          headers: { Authorization: `Bearer ${tokenData.access_token}` },
          timeout: 15000,
        });
        userData = userRes.data;
        lastSyncedTokenRef.current = tokenData.access_token;
      }

      // Se accede un account diverso dal precedente, cancella subito tutta la cache e l'outbox
      const prevUserIdRaw = localStorage.getItem(LAST_USER_ID_STORAGE_KEY);
      const isAccountSwitch = Boolean(userData && prevUserIdRaw && Number(prevUserIdRaw) !== userData.id);
      if (isAccountSwitch) {
        clearLocalUserDeviceData({ clearOutbox: true });
      }
      if (userData) {
        localStorage.setItem(LAST_USER_ID_STORAGE_KEY, String(userData.id));
      }

      // Impostiamo sia i token che lo user in modo sincrono prima dell'aggiornamento dello stato
      persistTokens(tokenData.access_token, tokenData.refresh_token ?? null);
      persistMustChangePassword(needsPasswordChange);
      persistUser(userData);

      // Se rientra lo stesso utente dopo sessione scaduta con azioni in coda, sincronizza subito
      if (!needsPasswordChange && !isAccountSwitch && userData) {
        const hasPendingOutbox = useOutboxStore
          .getState()
          .items.some(
            (item) => !item.supersededByBulkId && (item.status === 'pending' || item.status === 'failed')
          );
        if (hasPendingOutbox) {
          void processOutboxQueue(queryClient);
        }
      }

    } catch (e: unknown) {
      const msg = formatAuthErrorMessage(e, 'Errore durante l\'accesso al server');

      setError(msg);
      persistTokens(null, null);
      persistUser(null);
      persistMustChangePassword(false);
      throw e;
    } finally {
      setLoading(false);
    }
  };

  const register = async (username: string, email: string, password: string) => {
    setLoading(true);
    clearError();
    try {
      const normalizedUsername = username.trim().toLowerCase();
      const normalizedEmail = email.trim().toLowerCase();

      await axios.post(apiUrl('/auth/register'), {
        username: normalizedUsername,
        email: normalizedEmail,
        password,
      });

      await login(normalizedUsername, password);
    } catch (e: unknown) {
      const msg = formatAuthErrorMessage(e, 'Errore durante la registrazione');

      setError(msg);
      throw e;
    } finally {
      setLoading(false);
    }
  };

  const changePassword = async (currentPassword: string, newPassword: string) => {
    setLoading(true);
    clearError();
    try {
      const res = await apiClient.post<TokenResponse>('/auth/change-password-required', {
        current_password: currentPassword,
        new_password: newPassword,
      });

      const tokenData = res.data;
      lastSyncedTokenRef.current = tokenData.access_token;

      persistTokens(tokenData.access_token, tokenData.refresh_token ?? null);
      persistMustChangePassword(false);

      const userRes = await apiClient.get<UserResponse>('/users/me');
      persistUser(userRes.data);

    } catch (e: unknown) {
      const msg = formatAuthErrorMessage(e, 'Errore nel cambio password');

      setError(msg);
      throw e;
    } finally {
      setLoading(false);
    }
  };

  const value: AuthContextValue = {
    token,
    user,
    loading,
    error,
    isAuthenticated,
    mustChangePassword,
    login,
    register,
    logout,
    clearError,
    changePassword,
    updateUser: persistUser,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export const useAuth = (): AuthContextValue => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
};