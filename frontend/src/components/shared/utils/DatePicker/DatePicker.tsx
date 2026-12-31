// src/components/shared/utils/DatePicker/DatePicker.tsx
import React, { useState, useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { nomiMesiLungo, getDaysInMonth, getFirstDayIndex, formatToItalianShortDate, generateWeeksGrid } from '@/utils/dateUtils';
import { useOutsideClick } from '@/hooks/useOutsideClick';
import { useDropdownPosition } from '@/hooks/useDropdownPosition';
import { CalendarIcon, BackIcon, ForwardIcon } from '../Icons';
import { useBackHandler } from '@/utils/backButtonManager';
import { DatePickerMonthGrid } from './DatePickerMonthGrid';
import { DatePickerDayGrid } from './DatePickerDayGrid';
import { DatePickerYearGrid } from './DatePickerYearGrid';

interface DatePickerProps {
  value: string; // Formato YYYY-MM-DD
  onChange: (newDate: string) => void;
  isOpen: boolean;
  onClose: () => void;
  onToggle: () => void;
  placeholder?: string;
  align?: 'left' | 'right' | 'center';
  customTrigger?: React.ReactNode; 
  selectionMode?: 'day' | 'week' | 'month' | 'year';
  usePortal?: boolean;
  overlay?: boolean; // Apre il datepicker come modale centrato in overlay a tutto schermo
}

const get9YearRangeStart = (y: number): number => {
  const safeYear = Number.isFinite(y) ? y : new Date().getFullYear();
  return 2000 + Math.floor((safeYear - 2000) / 9) * 9;
};

/**
 * Converte in sicurezza una stringa data (es. "YYYY-MM-DD" o ISO con "T...") in Date locale.
 * Se il valore è assente o malformato restituisce la data odierna evitando Invalid Date / NaN.
 */
const parsePickerDate = (value?: string): Date => {
  if (!value || typeof value !== 'string') return new Date();
  const datePart = value.trim().split(/[T ]/)[0];
  const match = /^(\d{4})-(\d{1,2})(?:-(\d{1,2}))?$/.exec(datePart);
  if (match) {
    const yNum = Number(match[1]);
    const mNum = Number(match[2]);
    const dNum = Number(match[3] || 1);
    if (
      Number.isInteger(yNum) &&
      Number.isInteger(mNum) &&
      Number.isInteger(dNum) &&
      mNum >= 1 &&
      mNum <= 12 &&
      dNum >= 1 &&
      dNum <= 31
    ) {
      const parsed = new Date(yNum, mNum - 1, dNum);
      if (!Number.isNaN(parsed.getTime())) {
        return parsed;
      }
    }
  }
  const fallback = new Date(value);
  return Number.isNaN(fallback.getTime()) ? new Date() : fallback;
};

const DatePicker: React.FC<DatePickerProps> = ({ 
  value, 
  onChange, 
  isOpen, 
  onClose, 
  onToggle, 
  placeholder = 'Seleziona data', 
  align = 'left',
  customTrigger,
  selectionMode = 'day',
  usePortal = false,
  overlay = false,
}) => {
  const [pickerMonthDate, setPickerMonthDate] = useState<Date>(new Date());
  const [yearRangeStart, setYearRangeStart] = useState<number>(() => get9YearRangeStart(new Date().getFullYear()));

  useBackHandler(isOpen && (overlay || usePortal), onClose, 10);

  // Esc chiude sempre prima il calendario DatePicker aperto, prima della finestra sottostante
  useEffect(() => {
    if (!isOpen) return;
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        onClose();
      }
    };
    window.addEventListener('keydown', handleEsc, true);
    return () => window.removeEventListener('keydown', handleEsc, true);
  }, [isOpen, onClose]);

  const popupRef = useRef<HTMLDivElement>(null);

  const wrapperRef = useOutsideClick<HTMLDivElement>((e: MouseEvent | TouchEvent) => {
    if (overlay) return; // Se è overlay, il click sullo sfondo è gestito dal backdrop
    if (usePortal && popupRef.current && popupRef.current.contains(e.target as Node)) {
      return;
    }
    if (isOpen) onClose();
  });

  const { openUpwards, coords: rawCoords } = useDropdownPosition(wrapperRef, { 
    isOpen: isOpen && !overlay, 
    threshold: 320 
  });

  const coords = React.useMemo(() => {
    if (overlay) return { top: 0, bottom: 0, left: 0 };
    let leftPos = rawCoords.left;
    if (align === 'center') {
      leftPos = rawCoords.left + rawCoords.width / 2 - 128;
    } else if (align === 'right') {
      leftPos = rawCoords.right - 256;
    }
    leftPos = Math.max(10, Math.min(leftPos, window.innerWidth - 266));

    return {
      top: rawCoords.top + 6,
      bottom: rawCoords.bottom + 6,
      left: leftPos,
    };
  }, [align, rawCoords, overlay]);

  useEffect(() => {
    if (isOpen) {
      const targetDate = parsePickerDate(value);
      setPickerMonthDate(targetDate);
      setYearRangeStart(get9YearRangeStart(targetDate.getFullYear()));
    }
  }, [isOpen, value]);

  // Data di "oggi" per calcolare l'indicatore ambra "pieno"
  const today = new Date();
  const currentYear = today.getFullYear();
  const currentMonth = today.getMonth();
  const currentDay = today.getDate();

  const isPickerDateValid = !Number.isNaN(pickerMonthDate.getTime());
  const year = isPickerDateValid ? pickerMonthDate.getFullYear() : currentYear;
  const month = isPickerDateValid ? pickerMonthDate.getMonth() : currentMonth;

  // --- LOGICA DI RAGGRUPPAMENTO PER SETTIMANE ---
  const weeks =
    isOpen && selectionMode !== 'year' && selectionMode !== 'month'
      ? generateWeeksGrid(getFirstDayIndex(year, month), getDaysInMonth(year, month))
      : [];

  // Helper per la navigazione condizionale (Anno vs Mese vs Giorno)
  const handleBack = () => {
    if (selectionMode === 'year') {
      setYearRangeStart((prev) => prev - 9);
    } else if (selectionMode === 'month') {
      setPickerMonthDate(new Date(year - 1, month, 1));
    } else {
      setPickerMonthDate(new Date(year, month - 1, 1));
    }
  };

  const handleForward = () => {
    if (selectionMode === 'year') {
      setYearRangeStart((prev) => prev + 9);
    } else if (selectionMode === 'month') {
      setPickerMonthDate(new Date(year + 1, month, 1));
    } else {
      setPickerMonthDate(new Date(year, month + 1, 1));
    }
  };

  const datePickerCard = (
    <div 
      ref={popupRef}
      className={
        overlay
          ? 'bg-white rounded-2xl shadow-2xl border border-gray-100 p-4 w-72 max-w-[90vw] animate-fadeIn pointer-events-auto'
          : `${usePortal ? '' : 'absolute'} z-[100] bg-white rounded-xl shadow-xl border border-gray-100 p-4 w-64 animate-fadeIn`
      }
      style={
        overlay
          ? undefined
          : usePortal
          ? {
              position: 'fixed',
              top: openUpwards ? 'auto' : `${coords.top}px`,
              bottom: openUpwards ? `${coords.bottom}px` : 'auto',
              left: `${coords.left}px`,
              zIndex: 99999,
            }
          : {
              [openUpwards ? 'bottom' : 'top']: '100%',
              left: align === 'center' ? '50%' : align === 'right' ? undefined : 0,
              right: align === 'right' ? 0 : undefined,
              marginLeft: align === 'center' ? '-8rem' : undefined,
              marginTop: openUpwards ? undefined : '0.5rem',
              marginBottom: openUpwards ? '0.5rem' : undefined,
            }
      }
      onClick={(e: React.MouseEvent<HTMLDivElement>) => e.stopPropagation()}
    >
      <div className="flex justify-between items-center mb-4 px-2">
        <button type="button" onClick={handleBack} className="text-gray-400 hover:text-gray-800 transition-colors focus:outline-none cursor-pointer">
          <BackIcon className="w-4 h-4" />
        </button>
        <span className="font-bold text-gray-800 text-sm">
          {selectionMode === 'year'
            ? `${yearRangeStart} - ${yearRangeStart + 8}`
            : selectionMode === 'month'
            ? year
            : `${nomiMesiLungo[month]} ${year}`}
        </span>
        <button type="button" onClick={handleForward} className="text-gray-400 hover:text-gray-800 transition-colors focus:outline-none cursor-pointer">
          <ForwardIcon className="w-4 h-4" />
        </button>
      </div>
      
      {selectionMode === 'year' ? (
        <DatePickerYearGrid
          startYear={yearRangeStart}
          selectedYear={year}
          currentYear={currentYear}
          onChange={onChange}
          onClose={onClose}
        />
      ) : selectionMode === 'month' ? (
        // GRIGLIA MENSILE
        <DatePickerMonthGrid 
          year={year} 
          currentYear={currentYear} 
          currentMonth={currentMonth} 
          value={value} 
          onChange={onChange} 
          onClose={onClose} 
        />
      ) : (
        // GRIGLIA GIORNI / SETTIMANE
        <DatePickerDayGrid 
          weeks={weeks}
          year={year}
          month={month}
          currentYear={currentYear}
          currentMonth={currentMonth}
          currentDay={currentDay}
          value={value}
          selectionMode={selectionMode}
          onChange={onChange}
          onClose={onClose}
        />
      )}
    </div>
  );

  const popupContent = overlay ? (
    <div
      className="fixed inset-0 z-[10050] bg-black/50 backdrop-blur-2xs flex items-center justify-center safe-dialog-viewport animate-fadeIn pointer-events-auto select-none"
      onClick={(e: React.MouseEvent<HTMLDivElement>) => {
        e.stopPropagation();
        onClose();
      }}
      aria-hidden="true"
    >
      {datePickerCard}
    </div>
  ) : (
    datePickerCard
  );

  return (
    <div className={`relative flex ${align === 'left' ? 'justify-start text-left' : align === 'right' ? 'justify-end text-right' : 'justify-center text-center'} w-full`} ref={wrapperRef}>
      
      {customTrigger ? (
        <div 
          onClick={(e: React.MouseEvent<HTMLDivElement>) => { e.stopPropagation(); onToggle(); }} 
          className={`cursor-pointer inline-flex items-center ${align === 'left' ? 'justify-start text-left' : align === 'right' ? 'justify-end text-right' : 'justify-center text-center'} w-full`}
        >
          {customTrigger}
        </div>
      ) : (
        <div 
          onClick={(e: React.MouseEvent<HTMLDivElement>) => { e.stopPropagation(); onToggle(); }} 
          className="w-full px-3 py-2 border border-gray-200 rounded-xl text-sm bg-white cursor-pointer flex justify-between items-center hover:border-blue-500 transition-colors shadow-xs"
        >
          <span className={value ? 'text-gray-700 font-medium truncate' : 'text-gray-400 font-medium truncate'}>
            {value ? formatToItalianShortDate(value) : placeholder}
          </span>
          <CalendarIcon className="w-4 h-4 text-gray-400 shrink-0 ml-1.5" />
        </div>
      )}
      
      {isOpen && (overlay || usePortal ? createPortal(popupContent, document.body) : popupContent)}
    </div>
  );
};

export { DatePicker };
export default DatePicker;