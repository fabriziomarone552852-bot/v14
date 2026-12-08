export type StatsPeriodPreset =
  | 'all'
  | 'last_30_days'
  | 'last_365_days'
  | 'this_month'
  | 'this_year'
  | 'custom';

export interface StatsPeriodRange {
  preset: StatsPeriodPreset;
  startDate: string | null;
  endDate: string | null;
}

export interface StatsPeriodQueryParams {
  startDate?: string | null;
  endDate?: string | null;
}
