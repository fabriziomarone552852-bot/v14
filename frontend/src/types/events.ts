import type { Category } from './categories';
import type { ReminderRule } from './reminders';

export interface DbEvent {
  id: number;
  titolo: string;
  descrizione?: string | null;
  data_inizio: string;
  data_fine?: string | null;
  tutto_il_giorno: boolean;
  luogo?: string | null;
  user_id: number;
  user_category_id?: number | null;
  category?: Category | null;
  category_name?: string | null;
  rrule?: string | null;
  esclusioni?: string | null;
  reminders?: ReminderRule[] | null;
}

export interface CalendarEvent {
  id: number | string;   
  originalId?: number;
  time?: string;
  endTime?: string;
  dateStr?: string;
  endDateStr?: string;
  title: string;
  category: string;
  categoryColor?: string; 
  description?: string;
  location?: string;
  tutto_il_giorno?: boolean;
  rrule?: string;
  esclusioni?: string | null;
  reminders?: ReminderRule[] | null;
}
