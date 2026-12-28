import React, { useState, useEffect, useCallback, useRef, Suspense } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import { App as CapApp } from '@capacitor/app';
import MobileHeader from '../components/MobileHeader';
import MobileDrawer from '../components/MobileDrawer';
import { initCapacitorBackButton } from '@/utils/backButtonManager';
import { isArchivePath } from '@/data/archiveModules';

import { MobileSelectionProvider } from '../context/MobileSelectionContext';
import { TrackerHeaderProvider } from '@/context/TrackerHeaderContext';
import { TrackerToast } from '@/components/trackers/shared/TrackerToast';
import { MobileNotificationsSheet } from '../components/notifications/MobileNotificationsSheet';
import { useNotificationsInbox } from '@/hooks/useNotificationsInbox';
import { useAndroidPushNotifications } from '@/hooks/useAndroidPushNotifications';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';

export const MobileAppShell: React.FC = () => {
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [isNotificationsOpen, setIsNotificationsOpen] = useState(false);
  const [notificationsInitialTab, setNotificationsInitialTab] = useState<'notifiche' | 'messaggi'>('notifiche');
  const { hasUnread } = useNotificationsInbox();
  const { handleScroll: handleMainScroll, scrollbarClass: mainScrollbarClass } = useFadeScrollbar();
  const location = useLocation();
  const navigate = useNavigate();
  const isTrackerPage = location.pathname.startsWith('/trackers');

  const handleOpenNotificationsSheet = useCallback((tab: 'notifiche' | 'messaggi' = 'notifiche') => {
    setNotificationsInitialTab(tab);
    setIsNotificationsOpen(true);
  }, []);

  // Inizializza notifiche push Android native (FCM + canali + deep-link al tap)
  useAndroidPushNotifications({
    onOpenNotificationsSheet: handleOpenNotificationsSheet,
  });

  const fallbackNavRef = useRef<() => void>(() => {});
  fallbackNavRef.current = () => {
    const path = location.pathname;
    const isSettingsSubpage =
      path.startsWith('/settings/') || path === '/archivio' || path === '/admin';

    if (path.startsWith('/categories/') && path !== '/categories') {
      navigate('/categories');
    } else if (isArchivePath(path) && path !== '/archivio') {
      navigate('/settings/archive');
    } else if (isSettingsSubpage) {
      navigate('/settings');
    } else if (path !== '/') {
      navigate('/');
    } else {
      void CapApp.exitApp();
    }
  };

  // Inizializza una sola volta la gestione globale tasto Indietro per la piattaforma nativa (Android)
  useEffect(() => {
    return initCapacitorBackButton(() => {
      fallbackNavRef.current();
    });
  }, []);

  return (
    <MobileSelectionProvider>
      <TrackerHeaderProvider>
        <div className="h-[100dvh] flex flex-col overflow-hidden bg-gray-50 text-gray-900 selection:bg-blue-600 selection:text-white font-sans relative">
          
          {/* 1. HEADER MOBILE (Stile Google Calendar con Hamburger, Selettore 4 viste & Impostazioni) */}
          <MobileHeader
            onOpenDrawer={() => setIsDrawerOpen(true)}
            hasUnread={hasUnread}
          />

          {/* 2. MENU LATERALE A SCOMPARSA (Drawer) */}
          <MobileDrawer
            isOpen={isDrawerOpen}
            onClose={() => setIsDrawerOpen(false)}
            hasUnread={hasUnread}
            onOpenNotifications={() => handleOpenNotificationsSheet('notifiche')}
          />

          {/* 3. MAIN CONTENT AREA (Sui Trackers la barra bianca dei puntini estende lo sfondo fino al bordo inferiore e laterale) */}
          <main
            onScroll={handleMainScroll}
            className={`flex-1 min-h-0 w-full pt-1.5 ${
              isTrackerPage
                ? 'pb-0 px-0'
                : 'max-w-lg mx-auto pb-[calc(var(--vita-safe-bottom)+6px)] pl-[calc(var(--vita-safe-left)+8px)] pr-[calc(var(--vita-safe-right)+8px)]'
            } overflow-y-auto flex flex-col ${mainScrollbarClass}`}
          >
            <Suspense
              fallback={
                <div className="flex flex-1 items-center justify-center">
                  <div className="w-7 h-7 border-4 border-blue-500 border-t-transparent rounded-full animate-spin" />
                </div>
              }
            >
              <Outlet />
            </Suspense>
          </main>

          {/* 4. CASSETTO NOTIFICHE E MESSAGGI TOUCH-FRIENDLY (Apertura dal basso) */}
          <MobileNotificationsSheet
            isOpen={isNotificationsOpen}
            onClose={() => setIsNotificationsOpen(false)}
            initialTab={notificationsInitialTab}
          />

          {/* Notifiche / Avvisi Tracker in-app non bloccanti */}
          <TrackerToast />
        </div>
      </TrackerHeaderProvider>
    </MobileSelectionProvider>
  );
};

export default MobileAppShell;
