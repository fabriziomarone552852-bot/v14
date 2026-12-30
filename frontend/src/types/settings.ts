// src/types/settings.ts

import type { UserStreamingProvider } from './auth';
import type { WeatherLocationPreference } from '@/types/weather';
import type { HoroscopePreference } from '@/types/horoscope';
import type { BookGoalMode } from '@/types/bookStats';

export type SettingsTabId = 'profile' | 'preferences' | 'tasks' | 'integrations' | 'memory' | 'danger';

export interface UserModulePreferences {
  agenda?: boolean;
  shopping?: boolean;
  trackers?: boolean;
  weather?: WeatherLocationPreference;
  horoscope?: HoroscopePreference;
  books_goal_mode?: BookGoalMode;
  [key: string]: unknown;
}

export interface GoogleCalendarStatus {
  is_connected: boolean;
  google_email: string | null;
  sync_enabled: boolean;
  created_at?: string;
  updated_at?: string;
  last_synced_at?: string | null;
  cached_events_count?: number | null;
  stale?: boolean;
  last_sync_warning?: string | null;
}

export interface UserServerSettings {
  id: number;
  username: string;
  email: string;
  max_subtask_depth_user: number | null;
  system_max_subtask_depth?: number;
  is_superuser: boolean;
  must_change_password: boolean;
  profile_picture_url: string | null;
  default_startup_page: string | null;
  module_preferences: UserModulePreferences | null;
  streaming_providers?: UserStreamingProvider[] | null;
}

export interface UserSettingsFormState {
  email: string;
  maxDepth: number | '';
  defaultStartupPage: string;
  modulePreferences: Record<string, boolean>;
}

export interface UserSettingsUpdatePayload {
  email?: string;
  max_subtask_depth_user?: number | null;
  current_password?: string;
  new_password?: string;
  confirm_new_password?: string;
  profile_picture_url?: string | null;
  default_startup_page?: string | null;
  module_preferences?: UserModulePreferences | null;
  streaming_providers?: UserStreamingProvider[] | null;
}

export interface MemoryDiagnostics {
  localStorageUsedKb: number;
  localStorageKeysCount: number;
  cachedHotDataCount: number;
  lastInspectionTime: string;
}
