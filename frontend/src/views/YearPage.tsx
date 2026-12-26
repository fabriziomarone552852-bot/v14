import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useDay } from '@/context/DayContext';
import { useYearPageLogic } from '@/hooks/uiYear/useYearPageLogic';
import { SharedAgendaHeader } from '@/components/shared/SharedAgendaHeader';
import { GoalsAndPrioritiesPanel } from '@/components/shared/GoalsAndPrioritiesPanel';
import YearCalendar from '@/components/year/YearCalendar';
import YearResolutionsColumn from '@/components/year/YearResolutionsColumn';
import YearSyncLoadOverlay from '@/components/year/YearSyncLoadOverlay';
import MiniBingoCard from '@/components/year/MiniBingoCard';
import BingoModal from '@/components/year/BingoModal';
import { YearReviewModal } from '@/components/year/review/YearReviewModal';

const YearPage: React.FC = () => {
  const navigate = useNavigate();
  const { changeDate } = useDay();
  const { state, handlers, nav, apiData, highlights, bingo, review } = useYearPageLogic();
  const [isBingoModalOpen, setIsBingoModalOpen] = useState(false);
  const isBusyOrBlocked = state.isLoading || state.hasLoadIssue;

  const handleMonthClick = (yr: number, monthIndex: number) => {
    const d = new Date(yr, monthIndex, 1);
    changeDate(d);
    const monthStr = String(monthIndex + 1).padStart(2, '0');
    navigate(`/mese?date=${yr}-${monthStr}-01`);
  };

  const handleDayClick = (dateStr: string) => {
    const [y, m, d] = dateStr.split('-').map(Number);
    changeDate(new Date(y, m - 1, d));
    navigate('/giorno', { state: { selectedDate: dateStr } });
  };

  return (
    <div className="flex flex-col gap-4 max-w-[1600px] mx-auto min-h-full xl:h-full xl:overflow-hidden relative">
      
      {/* HEADER + OBIETTIVO */}
      <div className="flex flex-col xl:flex-row gap-6 shrink-0 items-stretch justify-between w-full relative z-50">
        <SharedAgendaHeader
          title={String(state.selectedYear)}
          subtitle=""
          currentDate={new Date(state.selectedYear, 0, 1)}
          isToday={nav.isCurrentYear} 
          onPrev={handlers.handlePrevYear}
          onNext={handlers.handleNextYear}
          onResetToday={handlers.handleResetCurrentYear}
          onChangeDate={(newDate) => handlers.handleSelectYear(newDate.getFullYear())} 
          viewMode="year"
          reviewStatus={review.reviewStatus}
          onOpenReview={review.openReview}
        />
        
        <div
          className={`flex-1 max-w-[1200px] transition-opacity duration-150 ${
            isBusyOrBlocked ? 'opacity-55 pointer-events-none' : ''
          }`}
        >
          <GoalsAndPrioritiesPanel
            goalTitle="Obiettivo dell'Anno"
            placeholder="Qual è il tuo obiettivo per quest'anno?"
            prioritiesTitle="Top 3 Priorità Annuali"
            dateKey={String(state.selectedYear)}
            goalEntry={apiData.entries.obiettivo ? {
              id: apiData.entries.obiettivo.id,
              testo: apiData.entries.obiettivo.yearly_field ?? null,
            } : null}
            prioritiesEntries={apiData.entries.priorita.map(p => p ? {
              id: p.id,
              testo: p.yearly_field ?? null,
            } : null)}
            onSaveGoal={apiData.entries.handleSaveObiettivo}
            onSavePriority={(id, text) => {
              const idx = apiData.entries.priorita.findIndex(p => p?.id === id);
              if (idx >= 0) apiData.entries.handleSavePriority(idx, id, text);
            }}
          />
        </div>
      </div>

      {/* DUE COLONNE PRINCIPALI CON CARICAMENTO / "RIPROVA" IN SOVRAIMPRESSIONE (0px layout shift) */}
      <div className="relative flex-1 min-h-0 flex flex-col">
        <div
          className={`grid grid-cols-1 lg:grid-cols-12 gap-6 flex-1 min-h-0 transition-opacity duration-150 ${
            isBusyOrBlocked ? 'opacity-55 pointer-events-none' : ''
          }`}
        >
          {/* SPAZIO DI SINISTRA */}
          <div className="lg:col-span-4 xl:col-span-3 flex flex-col gap-4 h-full min-h-0">
            {/* Mini preview del Bingo CENTRATO */}
            <div className="flex justify-center w-full shrink-0">
              <MiniBingoCard
                cells={bingo.cells}
                onOpenModal={() => setIsBingoModalOpen(true)}
              />
            </div>

            {/* Sotto il bingo: Solo i Buoni Propositi */}
            <div className="flex-1 min-h-0 overflow-hidden">
              <YearResolutionsColumn
                propositi={apiData.entries.propositi}
                onAdd={apiData.entries.handleAddProposito}
                onUpdate={apiData.entries.handleUpdateProposito}
                onDelete={apiData.entries.handleDeleteProposito}
              />
            </div>
          </div>

          {/* SPAZIO DI DESTRA: Calendario dell'anno espanso */}
          <div className="lg:col-span-8 xl:col-span-9 flex flex-col h-full min-h-0">
            <YearCalendar
              year={state.selectedYear}
              events={highlights.events}
              tasks={highlights.tasks}
              taskDays={highlights.taskDays}
              eventDays={highlights.eventDays}
              highlightedDays={highlights.highlightedDays}
              onDayClick={handleDayClick}
              onMonthClick={handleMonthClick}
            />
          </div>
        </div>

        <YearSyncLoadOverlay
          isLoading={state.isLoading}
          hasLoadIssue={state.hasLoadIssue}
          loadIssueMessage={state.loadIssueMessage}
          onRetry={() => {
            void handlers.handleRetryYear();
          }}
          testIdPrefix="desktop-year"
        />
      </div>

      {/* MODAL BINGO CARD INTERATTIVA */}
      <BingoModal
        isOpen={isBingoModalOpen}
        onClose={() => setIsBingoModalOpen(false)}
        cells={bingo.cells}
        onCreateCell={bingo.handleCreateCell}
        onUpdateText={bingo.handleUpdateText}
        onToggleDone={bingo.handleToggleDone}
        onDeleteCell={bingo.handleDeleteCell}
      />

      {/* MODAL REVIEW ANNO */}
      <YearReviewModal
        isOpen={review.isOpen}
        onClose={review.closeReview}
        year={state.selectedYear}
        reviewData={review.reviewData}
        activeTab={review.activeTab}
        onSetTab={review.setActiveTab}
        moodsUI={apiData.entries.moodsUI}
        spheresUI={apiData.entries.spheresUI}
        onUpdateMood={apiData.entries.handleUpdateMood}
        onUpdateSphere={apiData.entries.handleUpdateSphere}
        onSaveAnswer={apiData.entries.handleSaveAnswer}
        tasksCompleted={apiData.tasksCompleted}
        tasksTotal={apiData.tasksTotal}
        tasksByMonth={apiData.tasksByMonth}
        tasksByWeekday={apiData.tasksByWeekday}
        habits={apiData.habits}
        dailyEntries={apiData.dailyEntries}
      />
    </div>
  );
};

export default YearPage;
