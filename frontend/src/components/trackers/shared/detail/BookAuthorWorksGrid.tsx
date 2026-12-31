// src/components/trackers/shared/detail/BookAuthorWorksGrid.tsx
// Griglia opere Autore allineata 1:1 a PersonCreditCardGrid (stesse card, bordi, dimensioni e spunte verdi).
import React, { useEffect, useState } from 'react';
import { BookOpen, CheckCircle2 } from 'lucide-react';
import type { BookAuthorWorkItem } from '@/types/books';
import {
  isKnownPlaceholderBookCoverUrl,
  isPlaceholderBookImage,
} from '@/utils/bookCoverGuard';

export interface BookAuthorWorksGridProps {
  sectionTitle: string;
  emptyText: string;
  works: ReadonlyArray<BookAuthorWorkItem>;
  accentClass?: string;
  onSelectWork: (item: BookAuthorWorkItem) => void;
}

function getBookStatusBadge(status: string | null): { label: string; isCompleted: boolean } {
  switch (status) {
    case 'read':
      return { label: 'Letto', isCompleted: true };
    case 'reading':
      return { label: 'In lettura', isCompleted: false };
    case 'on_hold':
      return { label: 'In pausa', isCompleted: false };
    case 'dropped':
      return { label: 'Abbandonato', isCompleted: false };
    default:
      return { label: 'Da leggere', isCompleted: false };
  }
}

const AuthorWorkCover: React.FC<{ url: string | null; title: string }> = ({ url, title }) => {
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    setFailed(false);
  }, [url]);
  if (!url || failed || isKnownPlaceholderBookCoverUrl(url)) {
    return (
      <img
        src="/no-poster.png"
        alt={title}
        className="w-full h-full object-cover opacity-50"
      />
    );
  }
  return (
    <img
      src={url}
      alt={title}
      onError={() => setFailed(true)}
      onLoad={(e) => {
        if (isPlaceholderBookImage(e.currentTarget, url)) {
          setFailed(true);
        }
      }}
      className="w-full h-full object-cover"
      loading="lazy"
      decoding="async"
    />
  );
};

export const BookAuthorWorksGrid: React.FC<BookAuthorWorksGridProps> = ({
  sectionTitle,
  emptyText,
  works,
  accentClass = 'text-blue-600',
  onSelectWork,
}) => (
  <section className="space-y-2.5">
    <div className="flex items-center gap-1.5 text-xs font-black uppercase tracking-wider text-gray-700">
      <BookOpen className={`w-3.5 h-3.5 ${accentClass}`} />
      <span>{sectionTitle}</span>
    </div>

    {works.length === 0 ? (
      <p className="text-xs text-gray-400 italic py-2">{emptyText}</p>
    ) : (
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        {works.map((item) => {
          const badge = item.in_user_library ? getBookStatusBadge(item.user_status) : null;
          return (
            <button
              key={item.item_key}
              type="button"
              onClick={() => onSelectWork(item)}
              className="text-left p-2.5 rounded-xl bg-white border border-gray-200/90 hover:border-blue-400 hover:shadow-sm transition-all flex items-center gap-3 cursor-pointer group active:scale-[0.99]"
            >
              <div className="w-11 h-16 rounded-lg overflow-hidden bg-gray-100 border border-gray-200 shrink-0 flex items-center justify-center">
                <AuthorWorkCover url={item.cover_url} title={item.title} />
              </div>

              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5">
                  <span className="text-xs font-extrabold text-gray-900 group-hover:text-blue-600 truncate">
                    {item.title}
                  </span>
                  {item.published_year && (
                    <span className="text-[11px] font-semibold text-gray-400 shrink-0">
                      ({item.published_year})
                    </span>
                  )}
                </div>

                <div className="mt-1 flex items-center gap-1.5 flex-wrap">
                  {badge && (
                    <span
                      className={`inline-flex items-center gap-1 text-[10px] font-extrabold px-1.5 py-0.5 rounded-md ${
                        badge.isCompleted
                          ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                          : 'bg-blue-50 text-blue-700 border border-blue-200'
                      }`}
                    >
                      <CheckCircle2 className="w-2.5 h-2.5" />
                      <span>{badge.label}</span>
                    </span>
                  )}
                </div>
              </div>
            </button>
          );
        })}
      </div>
    )}
  </section>
);
