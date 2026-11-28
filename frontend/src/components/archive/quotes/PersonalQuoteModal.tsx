// frontend/src/components/archive/quotes/PersonalQuoteModal.tsx
import React, { useState } from 'react';
import BaseModal from '@/components/shared/dialog/BaseModal';
import type { PersonalQuote } from '@/types/quotes';

interface PersonalQuoteModalProps {
  isOpen: boolean;
  onClose: () => void;
  quoteToEdit?: PersonalQuote | null;
  onSave: (payload: {
    id?: number;
    text: string;
    author: string | null;
  }) => Promise<void> | void;
}

interface PersonalQuoteFormBodyProps {
  quoteToEdit?: PersonalQuote | null;
  onClose: () => void;
  onSave: PersonalQuoteModalProps['onSave'];
}

const PersonalQuoteFormBody: React.FC<PersonalQuoteFormBodyProps> = ({
  quoteToEdit,
  onClose,
  onSave,
}) => {
  const [text, setText] = useState(quoteToEdit?.text || '');
  const [author, setAuthor] = useState(quoteToEdit?.author || '');
  const [isSaving, setIsSaving] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanedText = text.trim();
    if (!cleanedText) return;

    const cleanedAuthor = author.trim();
    setIsSaving(true);
    try {
      await onSave({
        id: quoteToEdit?.id,
        text: cleanedText,
        author: cleanedAuthor || null,
      });
      onClose();
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <BaseModal
      isOpen={true}
      onClose={onClose}
      title={quoteToEdit ? 'Modifica Citazione Personale' : 'Nuova Citazione Personale'}
      maxWidthClass="max-w-md"
      formId="personal-quote-form"
      confirmText={quoteToEdit ? 'Salva Modifiche' : 'Aggiungi Citazione'}
      isConfirmDisabled={!text.trim()}
      isLoading={isSaving}
    >
      <form id="personal-quote-form" onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label
            htmlFor="personal-quote-text"
            className="block text-xs font-bold text-slate-600 uppercase mb-1"
          >
            Testo della Citazione
          </label>
          <textarea
            id="personal-quote-text"
            rows={4}
            maxLength={2000}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Scrivi qui una frase, un pensiero o una citazione che vuoi vedere solo tu..."
            className="w-full px-3.5 py-2.5 text-sm text-slate-800 border border-slate-200 rounded-xl bg-white outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 transition resize-y"
            autoFocus
          />
        </div>

        <div>
          <label
            htmlFor="personal-quote-author"
            className="block text-xs font-bold text-slate-600 uppercase mb-1"
          >
            Autore <span className="font-normal text-slate-400 normal-case"></span>
          </label>
          <input
            id="personal-quote-author"
            type="text"
            maxLength={200}
            value={author}
            onChange={(e) => setAuthor(e.target.value)}
            placeholder="Se lasciato vuoto verrà mostrato 'Personale'"
            className="w-full px-3.5 py-2.5 text-sm text-slate-800 border border-slate-200 rounded-xl bg-white outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 transition"
          />
        </div>
      </form>
    </BaseModal>
  );
};

export const PersonalQuoteModal: React.FC<PersonalQuoteModalProps> = ({
  isOpen,
  onClose,
  quoteToEdit,
  onSave,
}) => {
  if (!isOpen) return null;

  return (
    <PersonalQuoteFormBody
      key={quoteToEdit?.id ?? 'new'}
      quoteToEdit={quoteToEdit}
      onClose={onClose}
      onSave={onSave}
    />
  );
};

export default PersonalQuoteModal;
