import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import axios, { AxiosError, type AxiosAdapter, type InternalAxiosRequestConfig } from 'axios';
import type { ReviewComment, UnifiedReviewData } from '@/types/trackers';
import type { NotificationResponse } from '@/types/notifications';

const mockUseAuth = vi.fn();
const mockConfirm = vi.fn();

vi.mock('idb-keyval', () => {
  const mem = new Map<string, unknown>();
  return {
    get: vi.fn(async (k: string) => mem.get(k)),
    set: vi.fn(async (k: string, v: unknown) => {
      mem.set(k, v);
    }),
    del: vi.fn(async (k: string) => {
      mem.delete(k);
    }),
    entries: vi.fn(async () => Array.from(mem.entries())),
  };
});

vi.mock('@/context/AuthContext', () => ({
  useAuth: () => mockUseAuth(),
}));

vi.mock('@/context/ConfirmContext', () => ({
  useConfirm: () => ({ confirm: mockConfirm }),
}));

import { canDeleteReviewComment } from './useReviewCommentDelete';
import { ReviewDetailCard } from './ReviewDetailCard';
import { MobileReviewDetailView } from '@/mobile/components/trackers/shared/detail/MobileReviewDetailView';
import { MessagesTab } from '@/components/shared/notifications/MessagesTab';
import { useOutboxStore } from '@/offline/outboxStore';
import { useNetworkStore } from '@/offline/networkManager';
import { processOutboxQueue } from '@/offline/syncEngine';
import * as trackerToastModule from '@/components/trackers/shared/TrackerToast';

const sampleComments: ReviewComment[] = [
  {
    id: '501',
    author_id: '2',
    author_name: 'dana.darc',
    text: 'Bellissima recensione!',
    created_at: '2026-12-26T18:00:00Z',
  },
  {
    id: '502',
    author_id: '3',
    author_name: 'marcello',
    text: 'Concordo al 100%',
    created_at: '2026-12-26T18:05:00Z',
  },
  {
    id: 'temp-12345',
    author_id: '2',
    author_name: 'dana.darc',
    text: 'Invio in corso...',
    created_at: '2026-12-26T18:06:00Z',
  },
];

const buildReview = (overrides?: Partial<UnifiedReviewData>): UnifiedReviewData => ({
  id: 90,
  author_id: 1,
  author_name: 'fap_distro',
  rating: 4.5,
  notes: 'Un film splendido.',
  updated_at: '2026-12-26T17:00:00Z',
  review_visibility: 'friends_only',
  comments: sampleComments,
  is_mine: false,
  ...overrides,
});

function renderWithQuery(node: React.ReactElement): string {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return renderToStaticMarkup(<QueryClientProvider client={qc}>{node}</QueryClientProvider>);
}

describe('v15.9.18 Commit C — cestino commenti recensioni (Desktop & Mobile)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('consente eliminazione solo ad autore commento e proprietario recensione (mai temp o terzi)', () => {
    const reviewOwnedBy1 = buildReview({ author_id: 1, is_mine: false });
    // Proprietario recensione (user 1) può eliminare entrambi i commenti salvati, ma non il temp
    expect(canDeleteReviewComment(sampleComments[0], reviewOwnedBy1, 1)).toBe(true);
    expect(canDeleteReviewComment(sampleComments[1], reviewOwnedBy1, 1)).toBe(true);
    expect(canDeleteReviewComment(sampleComments[2], reviewOwnedBy1, 1)).toBe(false);

    // Autore commento 501 (user 2) può eliminare solo 501, non 502 di marcello
    expect(canDeleteReviewComment(sampleComments[0], reviewOwnedBy1, 2)).toBe(true);
    expect(canDeleteReviewComment(sampleComments[1], reviewOwnedBy1, 2)).toBe(false);

    // Terzo amico (user 99) non può eliminare nulla
    expect(canDeleteReviewComment(sampleComments[0], reviewOwnedBy1, 99)).toBe(false);
    expect(canDeleteReviewComment(sampleComments[1], reviewOwnedBy1, 99)).toBe(false);
  });

  it('ReviewDetailCard (Desktop) mostra il cestino solo sui commenti consentiti', () => {
    // Loggato come dana.darc (id=2) su recensione di fap_distro (id=1)
    mockUseAuth.mockReturnValue({ user: { id: 2, username: 'dana.darc' } });
    const htmlAuthor = renderWithQuery(
      <ReviewDetailCard review={buildReview({ is_mine: false })} onBack={() => {}} onReply={() => {}} />
    );
    expect(htmlAuthor).toContain('data-testid="delete-comment-btn-501"');
    expect(htmlAuthor).not.toContain('data-testid="delete-comment-btn-502"');
    expect(htmlAuthor).not.toContain('data-testid="delete-comment-btn-temp-12345"');

    // Loggato come proprietario recensione (id=1) -> vede il cestino su entrambi i commenti salvati
    mockUseAuth.mockReturnValue({ user: { id: 1, username: 'fap_distro' } });
    const htmlOwner = renderWithQuery(
      <ReviewDetailCard review={buildReview({ is_mine: true })} onBack={() => {}} onReply={() => {}} />
    );
    expect(htmlOwner).toContain('data-testid="delete-comment-btn-501"');
    expect(htmlOwner).toContain('data-testid="delete-comment-btn-502"');

    // Loggato come terzo amico (id=99) -> nessun cestino
    mockUseAuth.mockReturnValue({ user: { id: 99, username: 'terzo' } });
    const htmlThird = renderWithQuery(
      <ReviewDetailCard review={buildReview({ is_mine: false })} onBack={() => {}} onReply={() => {}} />
    );
    expect(htmlThird).not.toContain('data-testid="delete-comment-btn-');
  });

  it('MobileReviewDetailView (Mobile) usa area tocco comoda (36x36) e rispetta i permessi', () => {
    mockUseAuth.mockReturnValue({ user: { id: 2, username: 'dana.darc' } });
    const html = renderWithQuery(
      <MobileReviewDetailView
        review={buildReview({ is_mine: false })}
        onBack={() => {}}
        onReply={() => {}}
        commentText=""
        commentTextRef={{ current: null }}
        mentionQuery={{ active: false, query: '', startPos: -1 }}
        mentionSuggestions={[]}
        onChangeComment={() => {}}
        onSelectMention={() => {}}
        onSubmitComment={() => {}}
      />
    );
    expect(html).toContain('data-testid="delete-comment-btn-501"');
    expect(html).toContain('min-w-[36px] min-h-[36px]');
    expect(html).not.toContain('data-testid="delete-comment-btn-502"');
  });
});

describe('v15.9.18 Commit C — MessagesTab (soli amici accettati + già ricevuti in sola lettura)', () => {
  it('mostra i messaggi già ricevuti da ex-amici in sola lettura senza casella risposta', () => {
    const oldMsg: NotificationResponse = {
      id: 777,
      interaction_type: 'EPHEMERAL_MSG',
      author_id: 55,
      recipient_id: 1,
      reference_id: null,
      content: 'Messaggio ricevuto prima del blocco',
      created_at: '2026-12-26T15:00:00Z',
      read_at: '2026-12-26T15:05:00Z',
      author_name: 'ex_amico',
    };
    const html = renderToStaticMarkup(
      <MessagesTab
        validFriends={[]}
        formerFriendMessages={[oldMsg]}
        friends={[]}
        isSearching={false}
        setIsSearching={() => {}}
        searchQuery=""
        setSearchQuery={() => {}}
        selectedFriendId={null}
        setSelectedFriendId={() => {}}
        messageText=""
        setMessageText={() => {}}
        handleSendMessage={() => {}}
      />
    );
    expect(html).toContain('Messaggi già ricevuti');
    expect(html).toContain('ex_amico');
    expect(html).toContain('Messaggio ricevuto prima del blocco');
    expect(html).toContain('Sola lettura');
    expect(html).not.toContain('Invia Messaggio');
  });
});

describe('v15.9.18 Commit C — Coda offline su POST /interactions 403 (amicizia rimossa offline)', () => {
  let originalAdapter: AxiosAdapter | typeof axios.defaults.adapter;

  beforeEach(() => {
    originalAdapter = axios.defaults.adapter;
    vi.restoreAllMocks();
    useOutboxStore.setState({ items: [], isInitialized: true });
    useNetworkStore.setState({
      isOnline: true,
      isServerReachable: true,
      syncState: 'idle',
      pendingCount: 0,
      lastSyncError: null,
    });
    vi.spyOn(useNetworkStore.getState(), 'checkReachability').mockResolvedValue(true);
  });

  afterEach(() => {
    axios.defaults.adapter = originalAdapter;
  });

  it('scarta POST /interactions rifiutato con 403 mostrando il messaggio del server e prosegue la coda', async () => {
    const qc = new QueryClient();
    const invalidateSpy = vi.spyOn(qc, 'invalidateQueries').mockResolvedValue(undefined);
    const toastSpy = vi.spyOn(trackerToastModule, 'showTrackerToast').mockImplementation(() => {});

    await useOutboxStore.getState().enqueue({
      method: 'POST',
      url: '/interactions',
      data: {
        interaction_type: 'EPHEMERAL_MSG',
        recipient_id: 42,
        content: 'Scritto offline dopo unfriend',
      },
    });
    await useOutboxStore.getState().enqueue({
      method: 'POST',
      url: '/shopping/lists/1/items',
      data: { product_name: 'Latte' },
    });

    const adapterSpy = vi.fn(async (cfg: InternalAxiosRequestConfig) => {
      if (String(cfg.url).includes('/interactions')) {
        throw new AxiosError('Forbidden', '403', cfg, undefined, {
          status: 403,
          statusText: 'Forbidden',
          headers: {},
          config: cfg,
          data: { detail: 'Puoi inviare messaggi solo ai tuoi amici.' },
        });
      }
      return {
        status: 201,
        statusText: 'Created',
        headers: {},
        config: cfg,
        data: { id: 999 },
      };
    });
    axios.defaults.adapter = adapterSpy;

    const result = await processOutboxQueue(qc);
    expect(adapterSpy).toHaveBeenCalledTimes(2);
    expect(result).toEqual({ processed: 2, succeeded: 1, failed: 1 });
    expect(useOutboxStore.getState().items).toHaveLength(0);
    expect(toastSpy).toHaveBeenCalledWith(
      'Operazione non consentita: Puoi inviare messaggi solo ai tuoi amici.',
      'warning',
      4500
    );
    expect(invalidateSpy).toHaveBeenCalled();
  });
});
