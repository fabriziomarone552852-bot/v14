// src/mobile/hooks/useMobileSettingsLogic.ts
import { useState, useEffect, useCallback } from 'react';
import { useAuth } from '@/context/AuthContext';
import { api } from '@/api/apiService';
import type { UserServerSettings, UserSettingsUpdatePayload } from '@/types/settings';
import { useGoogleCalendarIntegration } from '@/hooks/useGoogleCalendarIntegration';
import { useBackHandler } from '@/utils/backButtonManager';
import { logger } from '@/utils/logger';
import { extractErrorMessage } from '@/utils/errorUtils';

export interface SettingsNotification {
  type: 'error';
  message: string;
}

export const useMobileSettingsLogic = () => {
  const { user, logout } = useAuth();

  // Stato Dati Impostazioni Utente & App
  const [settings, setSettings] = useState<UserServerSettings | null>(null);
  const [email, setEmail] = useState<string>('');
  const [maxDepth, setMaxDepth] = useState<number | ''>(3);
  const [loading, setLoading] = useState<boolean>(true);
  const [savingUser, setSavingUser] = useState<boolean>(false);
  const [savingApp, setSavingApp] = useState<boolean>(false);
  const [isClearingCache, setIsClearingCache] = useState<boolean>(false);

  // Modali & Feedback
  const [showLogoutConfirm, setShowLogoutConfirm] = useState<boolean>(false);
  const [isPasswordModalOpen, setIsPasswordModalOpen] = useState<boolean>(false);
  const [passwordLoading, setPasswordLoading] = useState<boolean>(false);
  const [notification, setNotification] = useState<SettingsNotification | null>(null);
  const [emailSavedNotice, setEmailSavedNotice] = useState(false);
  const [passwordSavedNotice, setPasswordSavedNotice] = useState(false);
  const [cacheClearedNotice, setCacheClearedNotice] = useState(false);

  // Chiudi dialogo conferma logout con tasto Back hardware (LIFO)
  useBackHandler(
    showLogoutConfirm,
    () => {
      setShowLogoutConfirm(false);
      return true;
    },
    10
  );

  // Integrazione Google Calendar
  const googleSync = useGoogleCalendarIntegration();

  const displayUsername = user?.username ? user.username.toUpperCase() : 'OSPITE';
  const roleName = user?.is_superuser ? 'Superuser (Admin)' : 'Utente Standard';

  // Caricamento impostazioni server
  useEffect(() => {
    let isMounted = true;
    const fetchSettings = async () => {
      setLoading(true);
      try {
        const data = await api.get<UserServerSettings>('/users/me/settings');
        if (isMounted && data) {
          setSettings(data);
          setEmail(data.email ?? '');
          setMaxDepth(data.max_subtask_depth_user !== null ? data.max_subtask_depth_user : 3);
        }
      } catch (err: unknown) {
        logger.error('Errore caricamento impostazioni:', err);
        if (isMounted) {
          const msg = extractErrorMessage(err, 'Errore nel caricamento delle impostazioni.');
          setNotification({ type: 'error', message: msg });
        }
      } finally {
        if (isMounted) setLoading(false);
      }
    };

    fetchSettings();
    return () => {
      isMounted = false;
    };
  }, []);

  // Auto-dismiss notifica
  useEffect(() => {
    if (!notification) return;
    const timer = setTimeout(() => setNotification(null), 3500);
    return () => clearTimeout(timer);
  }, [notification]);

  useEffect(() => {
    if (!emailSavedNotice) return;
    const timer = setTimeout(() => setEmailSavedNotice(false), 2200);
    return () => clearTimeout(timer);
  }, [emailSavedNotice]);

  useEffect(() => {
    if (!passwordSavedNotice) return;
    const timer = setTimeout(() => setPasswordSavedNotice(false), 2500);
    return () => clearTimeout(timer);
  }, [passwordSavedNotice]);

  useEffect(() => {
    if (!cacheClearedNotice) return;
    const timer = setTimeout(() => setCacheClearedNotice(false), 2500);
    return () => clearTimeout(timer);
  }, [cacheClearedNotice]);

  // Salvataggio Impostazioni Utente (Email)
  const handleSaveEmail = useCallback(async () => {
    if (!settings) return;
    const trimmed = email.trim();
    if (trimmed === (settings.email ?? '').trim()) {
      return;
    }
    setSavingUser(true);
    setNotification(null);
    setEmailSavedNotice(false);
    try {
      const updated = await api.patch<UserServerSettings>('/users/me/settings', { email: trimmed });
      if (updated) {
        setSettings(updated);
        setEmail(updated.email ?? '');
        setEmailSavedNotice(true);
      }
    } catch (err: unknown) {
      logger.error("Errore salvataggio email:", err);
      const msg = extractErrorMessage(err, "Errore durante l'aggiornamento dell'email.");
      setNotification({ type: 'error', message: msg });
    } finally {
      setSavingUser(false);
    }
  }, [email, settings]);

  // Cambio Password
  const handleChangePasswordSubmit = useCallback(
    async (currentPw: string, newPw: string, confirmPw: string) => {
      setPasswordLoading(true);
      setNotification(null);
      setPasswordSavedNotice(false);
      try {
        const payload: UserSettingsUpdatePayload = {
          current_password: currentPw,
          new_password: newPw,
          confirm_new_password: confirmPw,
        };
        const updated = await api.patch<UserServerSettings>('/users/me/settings', payload);
        if (updated) {
          setSettings(updated);
          setIsPasswordModalOpen(false);
          setPasswordSavedNotice(true);
        }
      } catch (err: unknown) {
        logger.error("Errore cambio password:", err);
        const msg = extractErrorMessage(err, "Errore durante l'aggiornamento della password.");
        setNotification({ type: 'error', message: msg });
      } finally {
        setPasswordLoading(false);
      }
    },
    []
  );

  // Salvataggio Impostazioni App (Profondità albero task)
  const handleSaveMaxDepth = useCallback(async (newDepth: number) => {
    setMaxDepth(newDepth);
    setSavingApp(true);
    setNotification(null);
    try {
      const updated = await api.patch<UserServerSettings>('/users/me/settings', {
        max_subtask_depth_user: newDepth,
      });
      if (updated) {
        setSettings(updated);
      }
    } catch (err: unknown) {
      logger.error('Errore salvataggio maxDepth:', err);
      const msg = extractErrorMessage(err, 'Errore nel salvataggio della preferenza.');
      setNotification({ type: 'error', message: msg });
    } finally {
      setSavingApp(false);
    }
  }, []);

  // Pulizia Cache Locale
  const handleClearCache = useCallback(() => {
    setIsClearingCache(true);
    setNotification(null);
    try {
      const token = localStorage.getItem('token');
      const refreshToken = localStorage.getItem('refreshToken');
      const storedUser = localStorage.getItem('user');

      localStorage.clear();

      if (token) localStorage.setItem('token', token);
      if (refreshToken) localStorage.setItem('refreshToken', refreshToken);
      if (storedUser) localStorage.setItem('user', storedUser);

      setCacheClearedNotice(true);
    } catch {
      setNotification({ type: 'error', message: 'Impossibile svuotare la cache.' });
    } finally {
      setIsClearingCache(false);
    }
  }, []);

  return {
    user,
    logout,
    settings,
    email,
    setEmail,
    maxDepth,
    loading,
    savingUser,
    savingApp,
    isClearingCache,
    showLogoutConfirm,
    setShowLogoutConfirm,
    isPasswordModalOpen,
    setIsPasswordModalOpen,
    passwordLoading,
    notification,
    emailSavedNotice,
    passwordSavedNotice,
    cacheClearedNotice,
    googleSync,
    displayUsername,
    roleName,
    handleSaveEmail,
    handleChangePasswordSubmit,
    handleSaveMaxDepth,
    handleClearCache,
  };
};
