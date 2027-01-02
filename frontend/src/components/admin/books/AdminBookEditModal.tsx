// src/components/admin/books/AdminBookEditModal.tsx
// Modale "Correggi dati" Opera/Edizione (solo SuperUser): usata sia dal Pannello Admin sia dal menu ⋮ della scheda Libro.
import React, { useEffect, useState } from 'react';
import { AxiosError } from 'axios';
import { CloseIcon } from '@/components/shared/utils/Icons';
import ConfirmDialog from '@/components/shared/dialog/ConfirmDialog';
import AdminBookEditionFormFields from './AdminBookEditionFormFields';
import {
  adminBooksApi,
  type AdminBookEditionItem,
  type AdminBookIsbnConflictDetail,
  type AdminBookWorkDetailItem,
} from '@/api/adminBooksApi';
import { extractErrorMessage } from '@/utils/errorUtils';

export interface AdminBookEditModalProps {
  isOpen: boolean;
  workId: number | null;
  onClose: () => void;
  onSaved?: (updated: AdminBookWorkDetailItem) => void;
  onRequestMerge?: (sourceWorkId: number, targetWorkId: number) => void;
}

const cleanIntInput = (raw: string): string => raw.replace(/[^0-9]/g, '');

export const AdminBookEditModal: React.FC<AdminBookEditModalProps> = ({
  isOpen,
  workId,
  onClose,
  onSaved,
  onRequestMerge,
}) => {
  const [tab, setTab] = useState<'work' | 'edition'>('work');
  const [work, setWork] = useState<AdminBookWorkDetailItem | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedInline, setSavedInline] = useState<string | null>(null);
  const [isbnConflict, setIsbnConflict] = useState<AdminBookIsbnConflictDetail | null>(null);
  const [confirmImpactOpen, setConfirmImpactOpen] = useState(false);

  // Campi Opera
  const [canonicalTitle, setCanonicalTitle] = useState('');
  const [originalTitle, setOriginalTitle] = useState('');
  const [authorsText, setAuthorsText] = useState('');
  const [genres, setGenres] = useState('');
  const [firstYear, setFirstYear] = useState('');
  const [italyDate, setItalyDate] = useState('');
  const [defaultCoverUrl, setDefaultCoverUrl] = useState('');
  const [overview, setOverview] = useState('');

  // Campi Edizione
  const [selectedEdId, setSelectedEdId] = useState<number | null>(null);
  const [edTitle, setEdTitle] = useState('');
  const [edPublisher, setEdPublisher] = useState('');
  const [edLanguage, setEdLanguage] = useState('');
  const [edFormat, setEdFormat] = useState<'paper' | 'ebook' | 'audiobook'>('paper');
  const [edBinding, setEdBinding] = useState('');
  const [edIsbn13, setEdIsbn13] = useState('');
  const [edPages, setEdPages] = useState('');
  const [edDuration, setEdDuration] = useState('');
  const [edYear, setEdYear] = useState('');
  const [edCoverUrl, setEdCoverUrl] = useState('');

  const populateEditionForm = (ed: AdminBookEditionItem | null) => {
    setSelectedEdId(ed?.id ?? null);
    setEdTitle(ed?.title ?? '');
    setEdPublisher(ed?.publisher ?? '');
    setEdLanguage(ed?.language ?? '');
    setEdFormat(ed?.format ?? 'paper');
    setEdBinding(ed?.binding_detail ?? '');
    setEdIsbn13(ed?.isbn_13 ?? '');
    setEdPages(ed?.page_count != null ? String(ed.page_count) : '');
    setEdDuration(ed?.audio_duration_minutes != null ? String(ed.audio_duration_minutes) : '');
    setEdYear(ed?.published_year != null ? String(ed.published_year) : '');
    setEdCoverUrl(ed?.cover_url ?? '');
    setIsbnConflict(null);
  };

  const populateWorkForm = (w: AdminBookWorkDetailItem) => {
    setWork(w);
    setCanonicalTitle(w.canonical_title);
    setOriginalTitle(w.original_title ?? '');
    setAuthorsText((w.authors || []).join(', '));
    setGenres(w.genres ?? '');
    setFirstYear(w.first_published_year != null ? String(w.first_published_year) : '');
    setItalyDate(w.italy_release_date ?? '');
    setDefaultCoverUrl(w.default_cover_url ?? '');
    setOverview(w.overview ?? '');
    const currentEd = w.editions.find((e) => e.id === selectedEdId) ?? w.editions[0] ?? null;
    populateEditionForm(currentEd);
  };

  useEffect(() => {
    if (!isOpen || !workId) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    setSavedInline(null);
    setIsbnConflict(null);
    adminBooksApi
      .getWorkDetail(workId, controller.signal)
      .then((data) => populateWorkForm(data))
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setError(extractErrorMessage(err, 'Impossibile caricare i dati del libro.'));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [isOpen, workId]);

  if (!isOpen || !workId) return null;

  const activeEdition = work?.editions.find((e) => e.id === selectedEdId) ?? null;

  const handleSaveWork = async () => {
    if (!work) return;
    setSaving(true);
    setError(null);
    setSavedInline(null);
    try {
      const updated = await adminBooksApi.updateWork(work.id, {
        canonical_title: canonicalTitle.trim(),
        original_title: originalTitle.trim() || null,
        authors: authorsText.split(',').map((a) => a.trim()).filter(Boolean),
        genres: genres.trim() || null,
        first_published_year: firstYear.trim() ? Number(firstYear.trim()) : null,
        italy_release_date: italyDate.trim() || null,
        default_cover_url: defaultCoverUrl.trim() || null,
        overview: overview.trim() || null,
      });
      populateWorkForm(updated);
      setSavedInline('✓ Opera salvata');
      onSaved?.(updated);
    } catch (err: unknown) {
      setError(extractErrorMessage(err, 'Errore durante il salvataggio Opera.'));
    } finally {
      setSaving(false);
    }
  };

  const executeSaveEdition = async () => {
    if (!activeEdition) return;
    setSaving(true);
    setError(null);
    setSavedInline(null);
    setIsbnConflict(null);
    try {
      const updated = await adminBooksApi.updateEdition(activeEdition.id, {
        title: edTitle.trim(),
        publisher: edPublisher.trim() || null,
        language: edLanguage.trim() || null,
        format: edFormat,
        binding_detail: edBinding.trim() || null,
        isbn_13: edIsbn13.trim() || null,
        page_count: edPages.trim() ? Number(edPages.trim()) : null,
        audio_duration_minutes: edDuration.trim() ? Number(edDuration.trim()) : null,
        published_year: edYear.trim() ? Number(edYear.trim()) : null,
        cover_url: edCoverUrl.trim() || null,
      });
      populateWorkForm(updated);
      setSavedInline('✓ Edizione salvata');
      onSaved?.(updated);
    } catch (err: unknown) {
      const axErr = err as AxiosError<{ detail?: unknown }>;
      const detail = axErr?.response?.data?.detail;
      if (axErr?.response?.status === 409 && detail && typeof detail === 'object' && 'code' in detail) {
        const conf = detail as AdminBookIsbnConflictDetail;
        if (conf.code === 'ISBN_CONFLICT') {
          setIsbnConflict(conf);
          setSaving(false);
          return;
        }
      }
      setError(extractErrorMessage(err, 'Errore durante il salvataggio Edizione.'));
    } finally {
      setSaving(false);
    }
  };

  const handleSaveEditionClick = () => {
    if (!activeEdition) return;
    const pagesChanged = (activeEdition.page_count ?? null) !== (edPages.trim() ? Number(edPages.trim()) : null);
    const formatChanged = activeEdition.format !== edFormat;
    if ((pagesChanged || formatChanged) && (activeEdition.users_count > 0 || activeEdition.logs_count > 0)) {
      setConfirmImpactOpen(true);
      return;
    }
    void executeSaveEdition();
  };

  return (
    <div className="fixed inset-0 z-[10060] flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/50 backdrop-blur-xs" onClick={onClose} />
      <div className="relative z-10 w-full max-w-2xl rounded-2xl bg-white border border-slate-200 shadow-2xl flex flex-col max-h-[90vh] overflow-hidden text-left">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100">
          <div>
            <h3 className="text-base font-extrabold text-slate-900">Correggi dati libro (Admin)</h3>
            {work && (
              <p className="text-xs text-slate-500 mt-0.5">
                #{work.id} · {work.users_count} {work.users_count === 1 ? 'utente' : 'utenti'} · {work.logs_count}{' '}
                {work.logs_count === 1 ? 'lettura' : 'letture'} (scelte personali e storico non cambiano)
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Chiudi finestra correzione dati"
            className="p-1.5 rounded-full hover:bg-slate-100 text-slate-500 cursor-pointer"
          >
            <CloseIcon className="w-4 h-4" />
          </button>
        </div>

        {/* Switch Opera / Edizione */}
        <div className="px-5 pt-3 flex items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div className="flex items-center gap-1.5 p-1 bg-slate-100 rounded-xl">
            <button
              type="button"
              onClick={() => setTab('work')}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold cursor-pointer ${
                tab === 'work' ? 'bg-white text-indigo-900 shadow-xs' : 'text-slate-600'
              }`}
            >
              Opera
            </button>
            <button
              type="button"
              onClick={() => setTab('edition')}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold cursor-pointer ${
                tab === 'edition' ? 'bg-white text-indigo-900 shadow-xs' : 'text-slate-600'
              }`}
            >
              Edizioni ({work?.editions.length ?? 0})
            </button>
          </div>
          {savedInline && <span className="text-xs font-bold text-emerald-600">{savedInline}</span>}
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4 custom-scrollbar">
          {error && (
            <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs font-semibold text-rose-700">
              {error}
            </div>
          )}

          {isbnConflict && (
            <div role="alert" className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 space-y-2">
              <p className="font-bold">{isbnConflict.message}</p>
              {!isbnConflict.same_work && onRequestMerge && work && (
                <button
                  type="button"
                  onClick={() => {
                    onClose();
                    onRequestMerge(work.id, isbnConflict.conflicting_work_id);
                  }}
                  className="px-3 py-1.5 rounded-lg bg-amber-600 text-white font-bold text-xs hover:bg-amber-700 cursor-pointer"
                >
                  Proponi unione con &laquo;{isbnConflict.conflicting_work_title}&raquo;
                </button>
              )}
            </div>
          )}

          {loading ? (
            <p className="text-xs text-slate-400 font-semibold py-8 text-center">Caricamento dati...</p>
          ) : tab === 'work' ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <label className="sm:col-span-2 flex flex-col gap-1 font-bold text-slate-700">
                Titolo Opera *
                <input value={canonicalTitle} onChange={(e) => setCanonicalTitle(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
              </label>
              <label className="flex flex-col gap-1 font-bold text-slate-700">
                Titolo originale
                <input value={originalTitle} onChange={(e) => setOriginalTitle(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
              </label>
              <label className="flex flex-col gap-1 font-bold text-slate-700">
                Autori (separati da virgola)
                <input value={authorsText} onChange={(e) => setAuthorsText(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
              </label>
              <label className="flex flex-col gap-1 font-bold text-slate-700">
                Generi (separati da virgola)
                <input value={genres} onChange={(e) => setGenres(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
              </label>
              <label className="flex flex-col gap-1 font-bold text-slate-700">
                Anno prima pubblicazione
                <input type="text" inputMode="numeric" value={firstYear} onChange={(e) => setFirstYear(cleanIntInput(e.target.value))} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
              </label>
              <label className="flex flex-col gap-1 font-bold text-slate-700">
                Uscita italiana (AAAA-MM-GG)
                <input type="date" value={italyDate} onChange={(e) => setItalyDate(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
              </label>
              <label className="flex flex-col gap-1 font-bold text-slate-700">
                URL copertina predefinita
                <input value={defaultCoverUrl} onChange={(e) => setDefaultCoverUrl(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 font-medium" />
              </label>
              <label className="sm:col-span-2 flex flex-col gap-1 font-bold text-slate-700">
                Trama
                <textarea rows={4} value={overview} onChange={(e) => setOverview(e.target.value)} className="border border-slate-200 rounded-xl px-3 py-2 font-medium resize-y" />
              </label>
            </div>
          ) : (
            <AdminBookEditionFormFields
              editions={work?.editions || []}
              selectedEdId={selectedEdId}
              activeEdition={activeEdition}
              onSelectEdition={populateEditionForm}
              edTitle={edTitle}
              setEdTitle={setEdTitle}
              edPublisher={edPublisher}
              setEdPublisher={setEdPublisher}
              edLanguage={edLanguage}
              setEdLanguage={setEdLanguage}
              edFormat={edFormat}
              setEdFormat={setEdFormat}
              edBinding={edBinding}
              setEdBinding={setEdBinding}
              edIsbn13={edIsbn13}
              setEdIsbn13={setEdIsbn13}
              edYear={edYear}
              setEdYear={setEdYear}
              edPages={edPages}
              setEdPages={setEdPages}
              edDuration={edDuration}
              setEdDuration={setEdDuration}
              edCoverUrl={edCoverUrl}
              setEdCoverUrl={setEdCoverUrl}
            />
          )}
        </div>

        {/* Footer */}
        <div className="px-5 py-3.5 border-t border-slate-100 flex items-center justify-end gap-2 bg-slate-50/70">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-700 hover:bg-slate-50 cursor-pointer">
            Chiudi
          </button>
          <button
            type="button"
            disabled={saving || loading}
            onClick={tab === 'work' ? () => void handleSaveWork() : handleSaveEditionClick}
            className="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-bold hover:bg-blue-700 disabled:opacity-50 cursor-pointer"
          >
            {saving ? 'Salvataggio...' : tab === 'work' ? 'Salva Opera' : 'Salva Edizione'}
          </button>
        </div>
      </div>

      <ConfirmDialog
        isOpen={confirmImpactOpen}
        onCancel={() => setConfirmImpactOpen(false)}
        onConfirm={() => {
          setConfirmImpactOpen(false);
          void executeSaveEdition();
        }}
        title="Conferma modifica edizione"
        message={`Questa edizione riguarda ${activeEdition?.users_count ?? 0} utenti e ${activeEdition?.logs_count ?? 0} letture. Cambiare pagine o formato non riscriverà le letture e le sessioni passate né le scelte personali degli utenti.`}
        confirmText="Salva modifica"
        cancelText="Annulla"
      />
    </div>
  );
};

export default AdminBookEditModal;
