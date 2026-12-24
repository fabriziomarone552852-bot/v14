import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('@/api/client', () => ({
  getApiBaseUrl: () => 'http://127.0.0.1:8181',
}));

vi.mock('@/data/changelogData', () => ({
  APP_VERSION: '15.9.13.2',
}));

import { checkAppUpdate, isVersionNewer } from './versionChecker';

describe('versionChecker — rilasci solo-server con apkVersion invariata (v15.9.14)', () => {
  const store = new Map<string, string>();

  beforeEach(() => {
    store.clear();
    vi.stubGlobal('sessionStorage', {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => {
        store.set(key, value);
      },
      removeItem: (key: string) => {
        store.delete(key);
      },
      clear: () => {
        store.clear();
      },
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('non mostra alcun popup APK quando serverVersion avanza (15.9.14) ma apkVersion resta 15.9.13.2', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          version: '15.9.13.2',
          apkVersion: '15.9.13.2',
          serverVersion: '15.9.14',
          driveUrl: 'https://drive.google.com/drive/folders/example',
          notes: 'bug fix',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    );

    const res = await checkAppUpdate();
    expect(res).not.toBeNull();
    expect(res?.hasUpdate).toBe(false);
    expect(res?.remoteVersion).toBe('15.9.13.2');
  });

  it('mostra il popup di aggiornamento solo quando apkVersion supera la versione APK installata', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          version: '15.9.15',
          apkVersion: '15.9.15',
          serverVersion: '15.9.15',
          driveUrl: 'https://drive.google.com/drive/folders/example',
          notes: 'Nuove funzioni',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      )
    );

    const res = await checkAppUpdate();
    expect(res).not.toBeNull();
    expect(res?.hasUpdate).toBe(true);
    expect(res?.remoteVersion).toBe('15.9.15');
    expect(isVersionNewer('15.9.14', '15.9.13.2')).toBe(true);
  });
});
