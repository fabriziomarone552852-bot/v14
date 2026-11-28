// src/context/DayContext.tsx
import React, { createContext, useCallback, useContext, useState } from 'react';
import { useLocation } from 'react-router-dom';

interface DayContextType {
  dataRiferimento: Date;
  changeDate: (newDate: Date) => void;
}

export const DayContext = createContext<DayContextType | undefined>(undefined);

const parseDateQueryParam = (search: string): Date | null => {
  const params = new URLSearchParams(search);
  const dateStr = params.get('date');
  if (!dateStr || !/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) return null;
  const [y, m, d] = dateStr.split('-').map(Number);
  const parsed = new Date(y, m - 1, d, 12, 0, 0);
  return isNaN(parsed.getTime()) ? null : parsed;
};

export const DayProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const location = useLocation();
  const [selectedState, setSelectedState] = useState<{ date: Date; lastSearch: string }>(() => ({
    date: parseDateQueryParam(window.location.search) ?? new Date(),
    lastSearch: window.location.search,
  }));

  const urlDate = parseDateQueryParam(location.search);
  const dataRiferimento =
    urlDate && selectedState.lastSearch !== location.search ? urlDate : selectedState.date;

  const changeDate = useCallback(
    (newDate: Date) => {
      setSelectedState({ date: newDate, lastSearch: location.search });
    },
    [location.search]
  );

  return (
    <DayContext.Provider value={{ dataRiferimento, changeDate }}>
      {children}
    </DayContext.Provider>
  );
};

export const useDayOptional = () => useContext(DayContext);
export const useDay = () => {
  const context = useContext(DayContext);
  if (!context) throw new Error("useDay deve essere usato all'interno di un DayProvider");
  return context;

};