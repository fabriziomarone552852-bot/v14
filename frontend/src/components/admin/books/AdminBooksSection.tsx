// src/components/admin/books/AdminBooksSection.tsx
// Sezione "Libri" del Pannello Admin SuperUser, nello stesso stile di AdminMediaSection:
// - 4 sub-tab: Catalogo, Possibili doppioni (con badge pendenti), Saghe, Fonti esterne.
// - Zero nomi/testi privati di altri utenti (solo metadati catalogo e conteggi).
import React, { useCallback, useEffect, useState } from 'react';
import { CloseIcon, SearchIcon } from '@/components/shared/utils/Icons';
import { adminBooksApi, type AdminBooksOverviewCounts } from '@/api/adminBooksApi';
import { AdminBookEditModal } from './AdminBookEditModal';
import { AdminBooksCatalogTab } from './AdminBooksCatalogTab';
import { AdminBooksDuplicatesTab } from './AdminBooksDuplicatesTab';
import { AdminBooksSagasTab } from './AdminBooksSagasTab';
import { AdminBooksSourcesTab } from './AdminBooksSourcesTab';

type BooksAdminSubTab = 'catalog' | 'duplicates' | 'sagas' | 'sources';

export interface AdminBooksSectionProps {
  onPendingCountChange?: (count: number) => void;
}

export const AdminBooksSection: React.FC<AdminBooksSectionProps> = ({
  onPendingCountChange,
}) => {
  const [subTab, setSubTab] = useState<BooksAdminSubTab>('catalog');
  const [searchQuery, setSearchQuery] = useState('');
  const [refreshToken, setRefreshToken] = useState(0);
  const [counts, setCounts] = useState<AdminBooksOverviewCounts>({
    pending_proposals_count: 0,
    works_count: 0,
    sagas_count: 0,
  });
  const [editWorkId, setEditWorkId] = useState<number | null>(null);
  const [manualMergePair, setManualMergePair] = useState<{
    sourceWorkId: number;
    targetWorkId: number;
  } | null>(null);

  const loadCounts = useCallback(async (signal?: AbortSignal) => {
    try {
      const c = await adminBooksApi.getOverviewCounts(signal);
      setCounts(c);
      onPendingCountChange?.(c.pending_proposals_count);
    } catch {
      // Mantiene gli ultimi conteggi noti
    }
  }, [onPendingCountChange]);

  useEffect(() => {
    const controller = new AbortController();
    void loadCounts(controller.signal);
    return () => controller.abort();
  }, [loadCounts, refreshToken]);

  const handleDataChanged = useCallback(() => {
    setRefreshToken((v) => v + 1);
  }, []);

  const subTabs: { id: BooksAdminSubTab; label: string; icon: string; count?: number }[] = [
    { id: 'catalog', label: 'Catalogo', icon: '📚', count: counts.works_count },
    { id: 'duplicates', label: 'Possibili doppioni', icon: '🔀', count: counts.pending_proposals_count },
    { id: 'sagas', label: 'Saghe', icon: '🗂️', count: counts.sagas_count },
    { id: 'sources', label: 'Fonti esterne', icon: '🌐' },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="text-xl">📚</span>
            <h3 className="text-base font-extrabold text-slate-900">
              Gestione Catalogo, Doppioni &amp; Saghe Libri
            </h3>
          </div>
          <p className="text-xs text-slate-500 mt-0.5">
            Correzione metadati, unioni reversibili, gestione saghe e fonti esterne. I dati personali degli utenti non sono mai mostrati.
          </p>
        </div>
      </div>

      {/* Barra strumenti (identica ad AdminMediaSection) */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 bg-white p-3 rounded-2xl border border-slate-200 shadow-2xs">
        <div className="flex items-center gap-1.5 p-1 bg-slate-100 rounded-xl overflow-x-auto">
          {subTabs.map((tab) => {
            const isActive = subTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setSubTab(tab.id)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer whitespace-nowrap ${
                  isActive
                    ? 'bg-white text-indigo-900 shadow-xs border border-indigo-100'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-slate-200/50'
                }`}
              >
                <span>{tab.icon}</span>
                <span>{tab.label}</span>
                {tab.count !== undefined && (
                  <span
                    className={`text-[10px] px-1.5 py-0.2 rounded-full ${
                      tab.id === 'duplicates' && tab.count > 0
                        ? 'bg-amber-100 text-amber-800 font-extrabold'
                        : isActive
                        ? 'bg-indigo-100 text-indigo-700 font-extrabold'
                        : 'bg-slate-200 text-slate-600'
                    }`}
                  >
                    {tab.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-2">
          {(subTab === 'catalog' || subTab === 'sagas') && (
            <div className="relative min-w-[210px] flex-1">
              <SearchIcon className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder={subTab === 'catalog' ? 'Cerca titolo, autore o ISBN...' : 'Cerca saga...'}
                className="w-full pl-8 pr-7 py-1.5 text-xs border border-slate-200 rounded-xl bg-slate-50 outline-none focus:border-indigo-500 transition"
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => setSearchQuery('')}
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                >
                  <CloseIcon className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          )}

          <button
            type="button"
            onClick={handleDataChanged}
            title="Ricarica dati"
            className="px-2.5 py-1.5 text-xs font-bold rounded-xl border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 transition shadow-xs cursor-pointer"
          >
            🔄
          </button>
        </div>
      </div>

      {subTab === 'catalog' && (
        <AdminBooksCatalogTab
          searchQuery={searchQuery}
          refreshToken={refreshToken}
          onEditWork={(wid) => setEditWorkId(wid)}
          onDataChanged={handleDataChanged}
        />
      )}
      {subTab === 'duplicates' && (
        <AdminBooksDuplicatesTab
          refreshToken={refreshToken}
          initialManualMerge={manualMergePair}
          onClearInitialManualMerge={() => setManualMergePair(null)}
          onDataChanged={handleDataChanged}
        />
      )}
      {subTab === 'sagas' && (
        <AdminBooksSagasTab
          searchQuery={searchQuery}
          refreshToken={refreshToken}
          onDataChanged={handleDataChanged}
        />
      )}
      {subTab === 'sources' && <AdminBooksSourcesTab />}

      <AdminBookEditModal
        isOpen={editWorkId !== null}
        workId={editWorkId}
        onClose={() => setEditWorkId(null)}
        onSaved={handleDataChanged}
        onRequestMerge={(sourceWorkId, targetWorkId) => {
          setManualMergePair({ sourceWorkId, targetWorkId });
          setSubTab('duplicates');
        }}
      />
    </div>
  );
};

export default AdminBooksSection;
