import fs from 'node:fs';
import path from 'node:path';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ConfirmProvider } from '@/context/ConfirmContext';
import {
  ExternalServiceUnavailableState,
  StaleDataNotice,
} from '@/components/shared/feedback/StaleDataNotice';
import {
  formatItalianCacheTimestamp,
  formatItalianIsoDate,
} from '@/utils/externalCacheUtils';
import { MovieCinemaShowtimesTab } from '@/components/trackers/movies/detail/MovieCinemaShowtimesTab';
import { MobileCinemaShowtimesView } from '@/mobile/components/trackers/movies/cinema/MobileCinemaShowtimesView';
import { MobileSyncSettingsSection } from '@/mobile/components/settings/MobileSyncSettingsSection';
import * as cinemaQueries from '@/hooks/queries/useCinemaQueries';
import * as cinemaProvinceSelection from '@/hooks/trackers/useCinemaProvinceSelection';
import type { useGoogleCalendarIntegration } from '@/hooks/useGoogleCalendarIntegration';

vi.mock('@/mobile/components/settings/MobileBingersSyncCard', () => ({
  MobileBingersSyncCard: () => null,
}));
vi.mock('@/mobile/components/settings/MobileLetterboxdSyncCard', () => ({
  MobileLetterboxdSyncCard: () => null,
}));
vi.mock('@/mobile/components/settings/MobileWeatherSettingsCard', () => ({
  MobileWeatherSettingsCard: () => null,
}));

const renderHtml = (ui: React.ReactElement): string => {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <ConfirmProvider>{ui}</ConfirmProvider>
    </QueryClientProvider>
  );
};

describe('v15.9.19 Blocco 2 — Resilienza Servizi Esterni UI (Meteo, Cinema, Google Calendar)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('formatItalianCacheTimestamp formatta date UTC in Europe/Rome correttamente', () => {
    expect(formatItalianCacheTimestamp('2026-12-28T09:15:00+00:00', false)).toBe('28/12 10:15');
    expect(formatItalianCacheTimestamp('2026-12-28T09:15:00+00:00', true)).toBe('28/12/2026 10:15');
    expect(formatItalianCacheTimestamp('invalid')).toBe('');
    expect(formatItalianIsoDate('2026-12-28')).toBe('28/12/2026');
  });

  it('StaleDataNotice e ExternalServiceUnavailableState renderizzano data italiana e pulsante Riprova', () => {
    const staleHtml = renderHtml(
      <StaleDataNotice
        message="Servizio meteo temporaneamente non raggiungibile"
        cachedAt="2026-12-28T09:15:00+00:00"
        onRetry={vi.fn()}
        compact
      />
    );
    expect(staleHtml).toContain('Servizio meteo temporaneamente non raggiungibile');
    expect(staleHtml).toContain('Ultimo dato valido: 28/12 10:15');
    expect(staleHtml).toContain('Riprova');

    const unavailableHtml = renderHtml(
      <ExternalServiceUnavailableState
        title="Previsioni non disponibili"
        subtitle="Il servizio meteo non risponde o i dati salvati hanno superato le 24 ore."
        onRetry={vi.fn()}
      />
    );
    expect(unavailableHtml).toContain('Previsioni non disponibili');
    expect(unavailableHtml).toContain('Riprova');
  });

  it('Cinema Desktop & Mobile mostrano "Orari di oggi non disponibili" + Riprova su errore e data stale nello stesso giorno', () => {
    vi.spyOn(cinemaProvinceSelection, 'useCinemaProvinceSelection').mockReturnValue({
      provinces: [{ name: 'Milano', slug: 'milano', region: 'Lombardia' }],
      selectedProvinceSlug: 'milano',
      provinceData: {
        province_name: 'Milano',
        province_slug: 'milano',
        movies: [{ idf: '22579', title: 'Dune Parte Due', tmdb_id: 693134 }],
        cinemas: [],
      },
      isLoadingCinema: false,
      isProvinceError: false,
      refetchProvinceCinema: vi.fn(),
      currentProvince: { name: 'Milano', slug: 'milano' },
      isProvinceModalOpen: false,
      setIsProvinceModalOpen: vi.fn(),
      handleSelectProvince: vi.fn(),
    });

    // 1) Errore 503 -> "Orari di oggi non disponibili" + "Riprova" (mai finto vuoto)
    vi.spyOn(cinemaQueries, 'useMovieShowtimes').mockReturnValue({
      data: undefined,
      showtimesMeta: undefined,
      isLoading: false,
      isFetching: false,
      isError: true,
      fetchStatus: 'idle',
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof cinemaQueries.useMovieShowtimes>);

    const desktopErrHtml = renderHtml(
      <MovieCinemaShowtimesTab tmdbId={693134} movieTitle="Dune Parte Due" />
    );
    expect(desktopErrHtml).toContain('Orari di oggi non disponibili');
    expect(desktopErrHtml).toContain('Riprova');
    expect(desktopErrHtml).not.toContain('Nessuno spettacolo programmato per oggi');

    // 2) Cache valida di oggi (stale=true) -> mostra cinema + badge con data italiana
    vi.spyOn(cinemaQueries, 'useProvinceCinemaData').mockReturnValue({
      data: {
        province_name: 'Milano',
        province_slug: 'milano',
        movies: [{ idf: '22579', title: 'Dune Parte Due', tmdb_id: 693134 }],
        cinemas: [],
        stale: false,
      },
      isLoading: false,
      isError: false,
      fetchStatus: 'idle',
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof cinemaQueries.useProvinceCinemaData>);

    vi.spyOn(cinemaQueries, 'useMovieShowtimes').mockReturnValue({
      data: [
        {
          cinema_id: '826',
          cinema_slug: 'anteo-palazzo',
          cinema_name: 'Anteo Palazzo',
          address: 'Piazza XXV Aprile 8',
          rooms: [{ sala: 'Sala 1', orari_raw: '20:45', showtimes: ['20:45'] }],
        },
      ],
      showtimesMeta: {
        items: [
          {
            cinema_id: '826',
            cinema_slug: 'anteo-palazzo',
            cinema_name: 'Anteo Palazzo',
            address: 'Piazza XXV Aprile 8',
            rooms: [{ sala: 'Sala 1', orari_raw: '20:45', showtimes: ['20:45'] }],
          },
        ],
        fromCache: true,
        stale: true,
        cachedAt: '2026-12-28T09:30:00+00:00',
        validForDate: '2026-12-28',
      },
      isLoading: false,
      isFetching: false,
      isError: false,
      fetchStatus: 'idle',
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof cinemaQueries.useMovieShowtimes>);

    const mobileStaleHtml = renderHtml(
      <MobileCinemaShowtimesView
        provinceSlug="milano"
        provinceName="Milano"
        idf="22579"
        tmdbId={693134}
        movieTitle="Dune Parte Due"
        onChangeProvinceClick={vi.fn()}
      />
    );
    expect(mobileStaleHtml).toContain('Anteo Palazzo');
    expect(mobileStaleHtml).toContain('Ultimo dato valido: 28/12 10:30');
    expect(mobileStaleHtml).toContain('Riprova');
  });

  it('Google Calendar mostra ultima sincronizzazione valida + avviso fallback e non usa più window.confirm', () => {
    const hookSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/hooks/useGoogleCalendarIntegration.ts'),
      'utf8'
    );
    expect(hookSrc).not.toContain('window.confirm');
    expect(hookSrc).toContain('useConfirm');

    const weatherModalSrc = fs.readFileSync(
      path.resolve(process.cwd(), 'src/components/weather/WeatherDetailModal.tsx'),
      'utf8'
    );
    expect(weatherModalSrc).toContain('Previsioni non disponibili');
    expect(weatherModalSrc).toContain('StaleDataNotice');

    const mockGoogleSync: ReturnType<typeof useGoogleCalendarIntegration> = {
      status: {
        is_connected: true,
        google_email: 'mario@gmail.com',
        sync_enabled: true,
        last_synced_at: '2026-12-28T08:45:00+00:00',
        cached_events_count: 14,
        stale: true,
        last_sync_warning:
          "Google Calendar non risponde. Mostrati i dati dell'ultima sincronizzazione valida (28/12/2026 09:45).",
      },
      loading: false,
      connecting: false,
      toggling: false,
      syncingAll: false,
      disconnecting: false,
      message: {
        type: 'warning',
        text: "Google Calendar non risponde. Mostrati i dati dell'ultima sincronizzazione valida (28/12/2026 09:45).",
      },
      handleConnect: vi.fn(),
      handleToggleSync: vi.fn(),
      handleSyncAll: vi.fn(),
      handleDisconnect: vi.fn(),
    };

    const mobileGcalHtml = renderHtml(<MobileSyncSettingsSection googleSync={mockGoogleSync} />);
    expect(mobileGcalHtml).toContain('Ultima sincronizzazione valida:');
    expect(mobileGcalHtml).toContain('28/12/2026 09:45');
    expect(mobileGcalHtml).toContain('Google Calendar non risponde');
    expect(mobileGcalHtml).toContain('Riprova');
  });
});
