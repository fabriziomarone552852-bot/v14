import React, { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Search, X, Loader2 } from 'lucide-react';
import type { PeopleFilterMode, TMDBPersonSearchItem } from '@/types/people';
import { useDebounce } from '@/hooks/useDebounce';
import { useSearchTMDBPeople } from '@/hooks/queries/usePeopleQueries';
import { useDropdownPosition } from '@/hooks/useDropdownPosition';
import {
  buildPeopleFilterValue,
  parsePeopleTokens,
  resolvePeopleInputKeyAction,
  splitCommittedAndDraftPeople,
} from '@/utils/trackerPeopleUtils';
import { IncludeAllToggleButton } from './GenreIncludeAllButton';
import { PeopleSuggestionsDropdown } from './PeopleSuggestionsDropdown';

export interface PeopleAutocompleteInputProps {
  label?: string;
  value: string;
  mode?: PeopleFilterMode;
  onChange: (nextValue: string) => void;
  onModeChange: (nextMode: PeopleFilterMode) => void;
  onSubmitSearch?: () => void;
  usePortal?: boolean;
  placeholder?: string;
}

export const PeopleAutocompleteInput: React.FC<PeopleAutocompleteInputProps> = ({
  label = 'Attori / Registi',
  value,
  mode = 'OR',
  onChange,
  onModeChange,
  onSubmitSearch,
  usePortal = true,
  placeholder = 'Es. Tarantino, DiCaprio...',
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [isFocused, setIsFocused] = useState(false);
  const [highlightedIndex, setHighlightedIndex] = useState(-1);
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLDivElement>(null);
  const scrollStripRef = useRef<HTMLDivElement>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const { committedChips, draftText } = useMemo(
    () => splitCommittedAndDraftPeople(value),
    [value]
  );
  const activeToken = draftText.trim();
  const debouncedToken = useDebounce(activeToken, 250);
  const allTokens = useMemo(() => parsePeopleTokens(value), [value]);

  const shouldQuery = isFocused && isOpen && debouncedToken.length >= 2;
  const { data, isFetching } = useSearchTMDBPeople(debouncedToken, shouldQuery);
  const suggestions = useMemo(() => (data?.results || []).slice(0, 8), [data]);

  const isDropdownVisible =
    isOpen && isFocused && activeToken.length >= 2 && (isFetching || suggestions.length > 0);

  const { openUpwards, coords } = useDropdownPosition(triggerRef, {
    threshold: 260,
    isOpen: isDropdownVisible && usePortal,
  });

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      const target = event.target as Node;
      const inContainer = containerRef.current?.contains(target);
      const inDropdown = dropdownRef.current?.contains(target);
      if (!inContainer && !inDropdown) {
        setIsOpen(false);
        setIsFocused(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const scrollStripToEnd = () => {
    requestAnimationFrame(() => {
      if (scrollStripRef.current) {
        scrollStripRef.current.scrollLeft = scrollStripRef.current.scrollWidth;
      }
    });
  };

  const syncModeForNextValue = (nextRaw: string) => {
    if (mode === 'AND' && parsePeopleTokens(nextRaw).length < 2) {
      onModeChange('OR');
    }
  };

  const applyCommittedAndDraft = (nextChips: ReadonlyArray<string>, nextDraft: string) => {
    const nextValue = buildPeopleFilterValue(nextChips, nextDraft);
    onChange(nextValue);
    syncModeForNextValue(nextValue);
  };

  const resetHighlight = () => setHighlightedIndex(-1);

  const handleSelectPerson = (person: TMDBPersonSearchItem) => {
    const cleanName = person.name.trim();
    if (!cleanName) return;
    const nextChips = committedChips.some((c) => c.toLowerCase() === cleanName.toLowerCase())
      ? committedChips
      : [...committedChips, cleanName];
    applyCommittedAndDraft(nextChips, '');
    setIsOpen(false);
    resetHighlight();
    scrollStripToEnd();
    requestAnimationFrame(() => {
      inputRef.current?.focus();
    });
  };

  const handleInputKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    const action = resolvePeopleInputKeyAction({
      key: e.key,
      draftText,
      committedChips,
      suggestions,
      isDropdownVisible,
      highlightedIndex,
    });

    switch (action.type) {
      case 'remove_chip':
        e.preventDefault();
        handleRemoveChip(action.chip);
        return;
      case 'close_dropdown':
        if (action.stopPropagation) {
          e.stopPropagation();
        }
        setIsOpen(false);
        resetHighlight();
        return;
      case 'highlight':
        e.preventDefault();
        if (action.openDropdown) {
          setIsOpen(true);
        }
        setHighlightedIndex(action.nextIndex);
        return;
      case 'select_suggestion':
        e.preventDefault();
        handleSelectPerson(action.person);
        return;
      case 'commit_draft': {
        e.preventDefault();
        const nextChips = committedChips.some(
          (c) => c.toLowerCase() === action.token.toLowerCase()
        )
          ? committedChips
          : [...committedChips, action.token];
        applyCommittedAndDraft(nextChips, '');
        setIsOpen(false);
        resetHighlight();
        scrollStripToEnd();
        return;
      }
      case 'submit_search':
        e.preventDefault();
        onSubmitSearch?.();
        return;
      case 'noop':
        return;
    }
  };

  useEffect(() => {
    if (!isDropdownVisible || highlightedIndex < 0 || !dropdownRef.current) return;
    const itemEl = dropdownRef.current.querySelector(
      `[data-suggestion-index="${highlightedIndex}"]`
    ) as HTMLElement | null;
    itemEl?.scrollIntoView?.({ block: 'nearest' });
  }, [highlightedIndex, isDropdownVisible]);

  const handleDraftInputChange = (rawDraftInput: string) => {
    resetHighlight();
    if (rawDraftInput.includes(',')) {
      const segments = rawDraftInput.split(',');
      const trailingDraft = segments.pop() ?? '';
      const addedTokens = parsePeopleTokens(segments.join(', '));
      const mergedChips = [...committedChips];
      for (const tok of addedTokens) {
        if (!mergedChips.some((c) => c.toLowerCase() === tok.toLowerCase())) {
          mergedChips.push(tok);
        }
      }
      applyCommittedAndDraft(mergedChips, trailingDraft);
      setIsOpen(trailingDraft.trim().length >= 2);
      scrollStripToEnd();
      return;
    }

    applyCommittedAndDraft(committedChips, rawDraftInput);
    setIsOpen(rawDraftInput.trim().length >= 2);
  };

  const handleRemoveChip = (chipToRemove: string) => {
    const targetLower = chipToRemove.toLowerCase();
    const nextChips = committedChips.filter((c) => c.toLowerCase() !== targetLower);
    applyCommittedAndDraft(nextChips, draftText);
    requestAnimationFrame(() => {
      inputRef.current?.focus();
    });
  };

  const handleClearAll = () => {
    onChange('');
    syncModeForNextValue('');
    setIsOpen(false);
    resetHighlight();
    inputRef.current?.focus();
  };

  const handleStripWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    if (scrollStripRef.current && e.deltaY !== 0) {
      scrollStripRef.current.scrollLeft += e.deltaY;
    }
  };

  const dropdownElement = isDropdownVisible ? (
    <PeopleSuggestionsDropdown
      dropdownRef={dropdownRef}
      usePortal={usePortal}
      openUpwards={openUpwards}
      coords={coords}
      isFetching={isFetching}
      suggestions={suggestions}
      highlightedIndex={highlightedIndex}
      onSelectPerson={handleSelectPerson}
    />
  ) : null;

  const hasAnyContent = committedChips.length > 0 || draftText.length > 0;

  return (
    <div ref={containerRef} className="space-y-1.5">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <label className="text-xs font-bold text-gray-600 uppercase tracking-wider">
          {label}
        </label>

        <IncludeAllToggleButton
          canToggle={allTokens.length >= 2}
          isAllRequired={allTokens.length >= 2 && mode === 'AND'}
          onToggle={() => onModeChange(mode === 'AND' ? 'OR' : 'AND')}
          disabledTitle="Seleziona almeno 2 persone per richiedere che siano tutte presenti"
          activeTitle="Attivo (AND): deve includere tutte le persone indicate"
          inactiveTitle="Disattivo (OR): basta almeno una delle persone indicate"
        />
      </div>

      {/* Wrapper relativo esterno: il menu suggerimenti vive FUORI dalla striscia overflow-x-auto */}
      <div ref={triggerRef} className="relative">
        <div
          data-testid="people-autocomplete-field"
          onClick={() => inputRef.current?.focus()}
          className="flex items-center gap-2 px-3 h-[38px] min-h-[38px] max-h-[38px] rounded-xl border border-gray-200 bg-gray-50/70 focus-within:bg-white focus-within:border-blue-400 focus-within:ring-2 focus-within:ring-blue-100 transition-all cursor-text"
        >
          <Search className="w-4 h-4 text-gray-400 shrink-0" />

          {/* Striscia interna a riga singola con chip inline + input e scorrimento orizzontale */}
          <div
            ref={scrollStripRef}
            data-testid="people-autocomplete-scroll-strip"
            onWheel={handleStripWheel}
            className="flex-1 min-w-0 flex items-center gap-1.5 overflow-x-auto no-scrollbar whitespace-nowrap h-full"
          >
            {committedChips.map((chip) => (
              <span
                key={chip}
                data-testid="people-inline-chip"
                title={chip}
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold bg-blue-50 text-blue-700 border border-blue-200 shrink-0 max-w-[220px]"
              >
                <span className="truncate">{chip}</span>
                <button
                  type="button"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={(e) => {
                    e.stopPropagation();
                    handleRemoveChip(chip);
                  }}
                  className="p-0.5 rounded-full hover:bg-blue-200/60 text-blue-600 cursor-pointer shrink-0"
                  aria-label={`Rimuovi ${chip}`}
                >
                  <X className="w-3 h-3" />
                </button>
              </span>
            ))}

            <input
              ref={inputRef}
              type="text"
              value={draftText}
              onChange={(e) => handleDraftInputChange(e.target.value)}
              onFocus={() => {
                setIsFocused(true);
                if (activeToken.length >= 2) {
                  setIsOpen(true);
                }
              }}
              onKeyDown={handleInputKeyDown}
              placeholder={committedChips.length === 0 ? placeholder : 'Aggiungi...'}
              className="min-w-[96px] flex-1 bg-transparent text-sm text-gray-800 placeholder:text-gray-400 focus:outline-none select-text"
              autoComplete="off"
            />
          </div>

          {isFetching && activeToken.length >= 2 && (
            <Loader2 className="w-3.5 h-3.5 animate-spin text-blue-500 shrink-0" />
          )}
          {hasAnyContent && (
            <button
              type="button"
              onMouseDown={(e) => e.preventDefault()}
              onClick={(e) => {
                e.stopPropagation();
                handleClearAll();
              }}
              className="p-0.5 rounded-full text-gray-400 hover:text-gray-700 hover:bg-gray-200/70 transition-colors cursor-pointer shrink-0"
              aria-label="Svuota filtro attori e registi"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        {!usePortal && dropdownElement}
      </div>

      {usePortal && dropdownElement && createPortal(dropdownElement, document.body)}
    </div>
  );
};

export default PeopleAutocompleteInput;
