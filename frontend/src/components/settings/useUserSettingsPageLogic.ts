// src/components/settings/useUserSettingsPageLogic.ts
import { useEffect, useMemo, useState } from 'react';
import { api } from '@/api/apiService';
import { useAuth } from '@/context/AuthContext';
import type {
  SettingsTabId,
  UserServerSettings,
  UserSettingsFormState,
  UserSettingsUpdatePayload,
  UserModulePreferences,
} from '@/types/settings';
import type { UserResponse } from '@/types/auth';

const getBooleanModulePreferences = (prefs?: UserModulePreferences | null): Record<string, boolean> => {
  const result: Record<string, boolean> = {};
  if (!prefs) return result;
  for (const [key, value] of Object.entries(prefs)) {
    if (typeof value === 'boolean') {
      result[key] = value;
    }
  }
  return result;
};

export const useUserSettingsPageLogic = () => {
  const { logout, updateUser } = useAuth();

  const [settings, setSettings] = useState<UserServerSettings | null>(null);
  const [activeTab, setActiveTab] = useState<SettingsTabId>('profile');
  const [loading, setLoading] = useState<boolean>(true);
  const [saving, setSaving] = useState<boolean>(false);
  const [deactivating, setDeactivating] = useState<boolean>(false);
  const [isClearingCache, setIsClearingCache] = useState<boolean>(false);

  const [error, setError] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState(false);
  const [passwordSavedNotice, setPasswordSavedNotice] = useState(false);
  const [cacheClearedNotice, setCacheClearedNotice] = useState(false);

  const [form, setForm] = useState<UserSettingsFormState>({
    email: '',
    maxDepth: 3,
    defaultStartupPage: '',
    modulePreferences: {},
  });

  // Reset automatico dei segnali inline discreti sul punto dell'azione
  useEffect(() => {
    if (!savedNotice) return;
    const timer = window.setTimeout(() => setSavedNotice(false), 2200);
    return () => window.clearTimeout(timer);
  }, [savedNotice]);

  useEffect(() => {
    if (!passwordSavedNotice) return;
    const timer = window.setTimeout(() => setPasswordSavedNotice(false), 2500);
    return () => window.clearTimeout(timer);
  }, [passwordSavedNotice]);

  useEffect(() => {
    if (!cacheClearedNotice) return;
    const timer = window.setTimeout(() => setCacheClearedNotice(false), 2500);
    return () => window.clearTimeout(timer);
  }, [cacheClearedNotice]);

  // Caricamento dati iniziali
  useEffect(() => {
    let isMounted = true;

    const fetchSettings = async () => {
      setLoading(true);
      setError(null);

      try {
        const data = await api.get<UserServerSettings>('/users/me/settings');
        if (isMounted && data) {
          setSettings(data);
          setForm({
            email: data.email ?? '',
            maxDepth: data.max_subtask_depth_user !== null ? data.max_subtask_depth_user : 3,
            defaultStartupPage: data.default_startup_page ?? '',
            modulePreferences: getBooleanModulePreferences(data.module_preferences),
          });
        }
      } catch (err: unknown) {
        if (isMounted) {
          const message = err instanceof Error ? err.message : 'Errore nel caricamento delle impostazioni.';
          setError(message);
        }
      } finally {
        if (isMounted) {
          setLoading(false);
        }
      }
    };

    fetchSettings();

    return () => {
      isMounted = false;
    };
  }, []);

  const hasChanges = useMemo(() => {
    if (!settings) return false;
    const emailChanged = form.email.trim() !== (settings.email ?? '').trim();
    const depthChanged =
      form.maxDepth !== '' && form.maxDepth !== (settings.max_subtask_depth_user ?? 3);
    const startupPageChanged = form.defaultStartupPage !== (settings.default_startup_page ?? '');
    const currentBoolPrefs = getBooleanModulePreferences(settings.module_preferences);
    const modulePrefChanged = JSON.stringify(form.modulePreferences) !== JSON.stringify(currentBoolPrefs);

    return emailChanged || depthChanged || startupPageChanged || modulePrefChanged;
  }, [settings, form]);

  const handleResetForm = () => {
    if (!settings) return;
    setForm({
      email: settings.email ?? '',
      maxDepth: settings.max_subtask_depth_user !== null ? settings.max_subtask_depth_user : 3,
      defaultStartupPage: settings.default_startup_page ?? '',
      modulePreferences: getBooleanModulePreferences(settings.module_preferences),
    });
    setError(null);
  };

  const handleSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setError(null);
    setSavedNotice(false);

    if (!settings) {
      setError('Impostazioni non disponibili.');
      return;
    }

    const payload: UserSettingsUpdatePayload = {};

    const trimmedEmail = form.email.trim();
    if (trimmedEmail && trimmedEmail !== settings.email) {
      payload.email = trimmedEmail;
    }

    if (form.maxDepth !== '' && form.maxDepth !== settings.max_subtask_depth_user) {
      payload.max_subtask_depth_user = form.maxDepth;
    }

    if (form.defaultStartupPage !== (settings.default_startup_page ?? '')) {
      payload.default_startup_page = form.defaultStartupPage;
    }

    const currentServerPrefs = settings.module_preferences ?? {};
    const newPrefs: UserModulePreferences = { ...currentServerPrefs, ...form.modulePreferences };
    const currentBoolPrefs = getBooleanModulePreferences(settings.module_preferences);
    if (JSON.stringify(form.modulePreferences) !== JSON.stringify(currentBoolPrefs)) {
      payload.module_preferences = newPrefs;
    }

    if (Object.keys(payload).length === 0) {
      return;
    }

    setSaving(true);

    try {
      const updated = await api.patch<UserServerSettings>('/users/me/settings', payload);
      if (updated) {
        setSettings(updated);
        setForm({
          email: updated.email ?? '',
          maxDepth: updated.max_subtask_depth_user !== null ? updated.max_subtask_depth_user : 3,
          defaultStartupPage: updated.default_startup_page ?? '',
          modulePreferences: getBooleanModulePreferences(updated.module_preferences),
        });
        // Refetch user data and update global AuthContext
        const meRes = await api.get<UserResponse>('/users/me');
        if (meRes) updateUser(meRes);
        setSavedNotice(true);
      }
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Errore nel salvataggio delle impostazioni.';
      setError(message);
    } finally {
      setSaving(false);
    }
  };

  const handleChangePasswordSubmit = async (
    currentPw: string,
    newPw: string,
    confirmPw: string
  ) => {
    setError(null);
    const payload: UserSettingsUpdatePayload = {
      current_password: currentPw,
      new_password: newPw,
      confirm_new_password: confirmPw,
    };

    try {
      const updated = await api.patch<UserServerSettings>('/users/me/settings', payload);
      if (updated) {
        setSettings(updated);
        setPasswordSavedNotice(true);
      }
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Errore durante l\'aggiornamento della password.';
      setError(message);
    }
  };

  const handleDeactivateAccount = async () => {
    setDeactivating(true);
    setError(null);
    try {
      await api.delete('/users/me');
      logout();
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Errore durante la disattivazione dell\'account.';
      setError(message);
      setDeactivating(false);
    }
  };

  const handleClearClientCache = () => {
    setIsClearingCache(true);
    try {
      const token = localStorage.getItem('token');
      const refreshToken = localStorage.getItem('refreshToken');
      const user = localStorage.getItem('user');

      localStorage.clear();

      if (token) localStorage.setItem('token', token);
      if (refreshToken) localStorage.setItem('refreshToken', refreshToken);
      if (user) localStorage.setItem('user', user);

      setCacheClearedNotice(true);
    } catch {
      setError('Impossibile svuotare la memoria locale.');
    } finally {
      setIsClearingCache(false);
    }
  };

  return {
    settings,
    form,
    setForm,
    activeTab,
    setActiveTab,
    loading,
    saving,
    deactivating,
    isClearingCache,
    error,
    setError,
    savedNotice,
    passwordSavedNotice,
    cacheClearedNotice,
    hasChanges,
    handleResetForm,
    handleSubmit,
    handleChangePasswordSubmit,
    handleDeactivateAccount,
    handleClearClientCache,
  };
};
