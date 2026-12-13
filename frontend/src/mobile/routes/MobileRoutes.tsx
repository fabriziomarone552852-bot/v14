// src/mobile/routes/MobileRoutes.tsx
import React from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import MobileAppShell from '../layouts/MobileAppShell';
import { ENABLE_BOOKS_TRACKER } from '@/config/featureFlags';
import MobileSettingsView from '../views/MobileSettingsView';
import MobileHomeView from '../views/MobileHomeView';
import MobileDayView from '../views/MobileDayView';
import MobileWeekView from '../views/MobileWeekView';
import MobileMonthView from '../views/MobileMonthView';
import MobileYearView from '../views/MobileYearView';

import MobileShoppingView from '../views/MobileShoppingView';
import MobileTVSeriesView from '../views/MobileTVSeriesView';
import MobileMovieView from '../views/MobileMovieView';
import MobileBookView from '../views/MobileBookView';
import MobileAdminPlaceholderView from '../views/MobileAdminPlaceholderView';

const NotFoundPage = React.lazy(() => import('@/views/NotFoundPage'));

// Pagine archivio caricate on-demand
const TasksPage = React.lazy(() => import('@/views/Archive/TasksPage'));
const EventsPage = React.lazy(() => import('@/views/Archive/EventsPage'));
const CategoriesPage = React.lazy(() => import('@/views/Archive/CategoriesPage'));
const CategoryEditPage = React.lazy(() => import('@/views/Archive/CategoryEditPage'));
const CountdownsPage = React.lazy(() => import('@/views/Archive/CountdownsPage'));
const HabitsPage = React.lazy(() => import('@/views/Archive/HabitsPage'));
const NotesPage = React.lazy(() => import('@/views/Archive/NotesPage'));
const QuotesPage = React.lazy(() => import('@/views/Archive/QuotesPage'));
const ReviewsPage = React.lazy(() => import('@/views/Archive/ReviewsPage'));
const TagsPage = React.lazy(() => import('@/views/Archive/TagsPage'));
const MediaTagsPage = React.lazy(() => import('@/views/Archive/MediaTagsPage'));
const SuppliersPage = React.lazy(() => import('@/views/Archive/SuppliersPage'));
const ShoppingArchivePage = React.lazy(() => import('@/views/Archive/ShoppingArchivePage'));
const NotificationsPage = React.lazy(() => import('@/views/Archive/NotificationsPage'));
const MobileTimeCapsuleView = React.lazy(() => import('../views/MobileTimeCapsuleView'));

export const MobileRoutes: React.FC = () => {
  return (
    <Routes>
      <Route path="/login" element={<Navigate to="/" replace />} />
      <Route path="/change-password" element={<Navigate to="/" replace />} />

      <Route
        element={
          <MobileAppShell />
        }
      >
        {/* Sezione 1: Agenda Mobile (Home Zero-Scroll / Giorno / Settimana / Mese / Anno) */}
        <Route path="/" element={<MobileHomeView />} />
        <Route path="/giorno" element={<MobileDayView />} />
        <Route path="/settimana" element={<MobileWeekView />} />
        <Route path="/mese" element={<MobileMonthView />} />
        <Route path="/anno" element={<MobileYearView />} />

        {/* Sezione 2: Shopping / Spesa */}
        <Route path="/shopping" element={<MobileShoppingView />} />
        <Route path="/shopping-archive" element={<ShoppingArchivePage />} />

        {/* Sezione 3: Trackers (Serie TV, Film, Libri) */}
        <Route path="/trackers" element={<Navigate to="/trackers/serie-tv" replace />} />
        <Route path="/trackers/serie-tv" element={<MobileTVSeriesView />} />
        <Route path="/trackers/film" element={<MobileMovieView />} />
        <Route
          path="/trackers/libri"
          element={
            ENABLE_BOOKS_TRACKER ? (
              <MobileBookView />
            ) : (
              <Navigate to="/trackers/serie-tv" replace />
            )
          }
        />

        {/* Sezione 4: Impostazioni & Hub Altro */}
        <Route path="/settings" element={<MobileSettingsView />} />
        <Route path="/settings/user" element={<MobileSettingsView subview="user" />} />
        <Route path="/settings/profile" element={<MobileSettingsView subview="user" />} />
        <Route path="/settings/app" element={<MobileSettingsView subview="app" />} />
        <Route path="/settings/sync" element={<MobileSettingsView subview="sync" />} />
        <Route path="/settings/archive" element={<MobileSettingsView subview="archive" />} />
        <Route path="/settings/changelog" element={<MobileSettingsView subview="changelog" />} />
        <Route path="/settings/info" element={<MobileSettingsView subview="changelog" />} />
        <Route path="/settings/social" element={<MobileSettingsView subview="social" />} />

        {/* Sezioni di approfondimento accessibili dall'Hub Impostazioni */}
        <Route path="/admin" element={<MobileAdminPlaceholderView />} />
        <Route path="/archivio" element={<MobileSettingsView subview="archive" />} />
        <Route path="/tasks" element={<TasksPage />} />
        <Route path="/events" element={<EventsPage />} />
        <Route path="/categories" element={<CategoriesPage />} />
        <Route path="/categories/:id/edit" element={<CategoryEditPage />} />
        <Route path="/countdowns" element={<CountdownsPage />} />
        <Route path="/habits" element={<HabitsPage />} />
        <Route path="/notes" element={<NotesPage />} />
        <Route path="/quotes" element={<QuotesPage />} />
        <Route path="/reviews" element={<ReviewsPage />} />
        <Route path="/tags" element={<TagsPage />} />
        <Route path="/media-tags" element={<MediaTagsPage />} />
        <Route path="/fornitori" element={<SuppliersPage />} />
        <Route path="/notifications" element={<NotificationsPage />} />
        <Route path="/time-capsule" element={<MobileTimeCapsuleView />} />

        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
};

export default MobileRoutes;
