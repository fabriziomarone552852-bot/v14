// src/components/trackers/shared/detail/BookAuthorModalContent.tsx
// Contenuto Scheda Autore Libri reso dentro PersonDetailModal (stesso layout, colori e testata di attori/registi).
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ExternalLink, Info, Loader2, Search, X } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { booksApi } from '@/api/booksApi';
import { useFadeScrollbar } from '@/hooks/ui/useFadeScrollbar';
import { QueryLoadIssueBanner } from '@/components/shared/feedback/QueryLoadIssueBanner';
import type { BookAuthorWorkItem } from '@/types/books';
import { normalizeBookSearchText } from '@/utils/bookDisplayUtils';
import { PersonDetailHeader } from './PersonDetailHeader';
import { PersonBioCurtainOverlay } from './PersonBioCurtainOverlay';
import { BookAuthorWorksGrid } from './BookAuthorWorksGrid';

export type BookAuthorFilterTab = 'all' | 'library' | 'vita' | 'other';

export interface BookAuthorModalTarget {
  name: string;
  workId?: number | null;
}

export interface BookAuthorModalContentProps {
  author: BookAuthorModalTarget;
  onClose: () => void;
  onSelectBookWork: (item: BookAuthorWorkItem) => void;
  zIndexClass: string;
}

function formatBirthDeathLabel(birthDate?: string | null, deathDate?: string | null): string | null {
  if (birthDate && deathDate) return `${birthDate} – ${deathDate}`;
  if (birthDate) return birthDate;
  if (deathDate) return `† ${deathDate}`;
  return null;
}

export const BookAuthorModalContent: React.FC<BookAuthorModalContentProps> = ({
  author,
  onClose,
  onSelectBookWork,
  zIndexClass,
}) => {
  const [activeTab, setActiveTab] = useState<BookAuthorFilterTab>('all');
  const [workSearch, setWorkSearch] = useState('');
  const [bioExpanded, setBioExpanded] = useState(false);
  const [isSourceInfoOpen, setIsSourceInfoOpen] = useState(false);
  const sourceInfoRef = useRef<HTMLDivElement>(null);
  const { handleScroll, scrollbarClass } = useFadeScrollbar(800);

  const authorQuery = useQuery({
    queryKey: ['trackers', 'books', 'author-detail', author.name, author.workId ?? null],
    queryFn: ({ signal }) =>
      booksApi.getAuthorDetail(author.name, { workId: author.workId, signal }),
    staleTime: 10 * 60 * 1000,
    retry: 0,
  });

  // Esc chiude prima il popover ⓘ, poi la tendina biografia, e solo dopo la scheda autore
  useEffect(() => {
    if (!isSourceInfoOpen && !bioExpanded) return;
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      if (isSourceInfoOpen) {
        e.preventDefault();
        e.stopPropagation();
        setIsSourceInfoOpen(false);
      } else if (bioExpanded) {
        e.preventDefault();
        e.stopPropagation();
        setBioExpanded(false);
      }
    };
    const handlePointerDown = (e: MouseEvent) => {
      if (isSourceInfoOpen && sourceInfoRef.current && !sourceInfoRef.current.contains(e.target as Node)) {
        setIsSourceInfoOpen(false);
      }
    };
    window.addEventListener('keydown', handleEsc, true);
    document.addEventListener('mousedown', handlePointerDown);
    return () => {
      window.removeEventListener('keydown', handleEsc, true);
      document.removeEventListener('mousedown', handlePointerDown);
    };
  }, [isSourceInfoOpen, bioExpanded]);

  const detail = authorQuery.data;
  const displayName = detail?.display_name || author.name;
  const birthDeathLabel = formatBirthDeathLabel(detail?.birth_date, detail?.death_date);
  const canExpandBio = Boolean(detail?.biography && detail.biography.length > 220);

  const filterList = useMemo(() => {
    const q = normalizeBookSearchText(workSearch);
    const apply = (list: ReadonlyArray<BookAuthorWorkItem>) =>
      q
        ? list.filter((w) =>
            normalizeBookSearchText(`${w.title} ${w.subtitle || ''}`).includes(q)
          )
        : list;
    return {
      library: apply(detail?.in_library_works ?? []),
      vita: apply(detail?.in_vita_works ?? []),
      other: apply(detail?.other_works ?? []),
    };
  }, [detail, workSearch]);

  const libCount = detail?.in_library_works.length ?? 0;
  const vitaCount = detail?.in_vita_works.length ?? 0;
  const otherCount = detail?.other_works.length ?? 0;
  const totalCount = libCount + vitaCount + otherCount;

  const sourcesInfoButton =
    detail && detail.sources_used.length > 0 ? (
      <div ref={sourceInfoRef} className="relative">
        <button
          type="button"
          onClick={() => setIsSourceInfoOpen((v) => !v)}
          aria-label="Informazioni fonti autore"
          aria-expanded={isSourceInfoOpen}
          title="Fonti dati autore"
          className="p-2 rounded-full bg-white/10 hover:bg-white/20 text-white transition-colors cursor-pointer"
        >
          <Info className="w-4 h-4" />
        </button>

        {isSourceInfoOpen && (
          <div
            role="dialog"
            aria-label="Fonti dati autore"
            className="absolute top-11 right-0 z-50 w-64 rounded-xl bg-white border border-gray-200 shadow-xl p-3 text-xs text-gray-800 space-y-2 animate-fadeIn text-left"
          >
            <p className="text-[10px] font-bold uppercase tracking-wider text-gray-400">
              Fonti dati
            </p>
            <div className="space-y-1.5">
              {detail.sources_used.map((src) => (
                <div key={`${src.source}:${src.url ?? ''}`} className="flex flex-col">
                  <span className="font-semibold text-gray-800">{src.label}</span>
                  {src.url && (
                    <a
                      href={src.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-blue-600 hover:underline"
                    >
                      <span className="truncate">Apri fonte</span>
                      <ExternalLink className="w-3 h-3 shrink-0" />
                    </a>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    ) : null;

  return (
    <div
      className={`fixed inset-0 ${zIndexClass} bg-black/60 backdrop-blur-xs flex items-center justify-center sm:p-4 animate-fadeIn select-none`}
      onClick={onClose}
    >
      <div
        className="w-full h-[100dvh] sm:h-auto sm:max-h-[88vh] sm:max-w-3xl bg-white sm:rounded-2xl shadow-2xl flex flex-col overflow-hidden relative"
        onClick={(e) => e.stopPropagation()}
      >
        {bioExpanded && detail?.biography && (
          <PersonBioCurtainOverlay
            displayName={displayName}
            photoUrl={detail.photo_url}
            birthDateLabel={birthDeathLabel}
            placeOfBirth={detail.place_of_birth}
            biography={detail.biography}
            onReduce={() => setBioExpanded(false)}
            onCloseModal={onClose}
          />
        )}

        <PersonDetailHeader
          displayName={displayName}
          photoUrl={detail?.photo_url}
          birthDateLabel={birthDeathLabel}
          placeOfBirth={detail?.place_of_birth}
          biography={detail?.biography}
          canExpandBio={canExpandBio}
          bioExpanded={bioExpanded}
          onExpandBio={() => setBioExpanded(true)}
          onClose={onClose}
          headerExtraActions={sourcesInfoButton}
        />

        <div className="relative flex-1 min-h-[240px] flex flex-col">
          {/* Barra Tabs + Ricerca interna opere (identica a PersonDetailModal) */}
          <div className="shrink-0 px-4 py-2.5 bg-gray-50 border-b border-gray-200 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 flex-wrap">
              {(
                [
                  { id: 'all', label: 'Tutti', count: totalCount },
                  { id: 'library', label: 'Nella tua libreria', count: libCount },
                  ...(vitaCount > 0 ? [{ id: 'vita' as const, label: 'In Vita', count: vitaCount }] : []),
                  { id: 'other', label: 'Altre opere', count: otherCount },
                ] as Array<{ id: BookAuthorFilterTab; label: string; count: number }>
              ).map((tab) => {
                const isActive = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setActiveTab(tab.id)}
                    className={`px-3 py-1.5 rounded-xl text-xs font-extrabold transition-all cursor-pointer flex items-center gap-1.5 ${
                      isActive
                        ? 'bg-blue-600 text-white shadow-xs'
                        : 'bg-white text-gray-600 border border-gray-200 hover:bg-gray-100'
                    }`}
                  >
                    <span>{tab.label}</span>
                    <span
                      className={`text-[10px] px-1.5 py-0.2 rounded-full ${
                        isActive ? 'bg-white/20 text-white' : 'bg-gray-100 text-gray-500'
                      }`}
                    >
                      {tab.count}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-white border border-gray-200 focus-within:border-blue-400 min-w-[170px] flex-1 sm:flex-initial">
              <Search className="w-3.5 h-3.5 text-gray-400 shrink-0" />
              <input
                type="text"
                value={workSearch}
                onChange={(e) => setWorkSearch(e.target.value)}
                placeholder="Filtra opere..."
                className="w-full text-xs text-gray-800 placeholder:text-gray-400 bg-transparent focus:outline-none select-text"
              />
              {workSearch && (
                <button
                  type="button"
                  onClick={() => setWorkSearch('')}
                  className="text-gray-400 hover:text-gray-700 cursor-pointer"
                  aria-label="Svuota filtro"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>
          </div>

          <div
            onScroll={handleScroll}
            className={`flex-1 min-h-0 overflow-y-auto p-4 space-y-5 bg-gray-50/40 ${scrollbarClass}`}
          >
            {authorQuery.isLoading ? (
              <div className="py-12 flex flex-col items-center justify-center gap-2 text-gray-500">
                <Loader2 className="w-7 h-7 animate-spin text-blue-600" />
                <span className="text-xs font-semibold">Caricamento opere...</span>
              </div>
            ) : authorQuery.isError ? (
              <div className="py-6">
                <QueryLoadIssueBanner
                  message="Impossibile caricare la scheda autore in questo momento."
                  onRetry={() => void authorQuery.refetch()}
                  isRetrying={authorQuery.isFetching}
                />
              </div>
            ) : (
              <>
                {(activeTab === 'all' || activeTab === 'library') &&
                  (activeTab === 'library' || filterList.library.length > 0) && (
                    <BookAuthorWorksGrid
                      sectionTitle="Nella tua libreria"
                      emptyText="Nessun libro di questo autore nella tua libreria."
                      works={filterList.library}
                      accentClass="text-emerald-600"
                      onSelectWork={onSelectBookWork}
                    />
                  )}

                {(activeTab === 'all' || activeTab === 'vita') &&
                  (activeTab === 'vita' || filterList.vita.length > 0) && (
                    <BookAuthorWorksGrid
                      sectionTitle="In Vita"
                      emptyText="Nessun altro libro nel catalogo comune."
                      works={filterList.vita}
                      accentClass="text-indigo-600"
                      onSelectWork={onSelectBookWork}
                    />
                  )}

                {(activeTab === 'all' || activeTab === 'other') && (
                  <BookAuthorWorksGrid
                    sectionTitle="Altre opere"
                    emptyText="Nessuna altra opera trovata."
                    works={filterList.other}
                    accentClass="text-blue-600"
                    onSelectWork={onSelectBookWork}
                  />
                )}
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
