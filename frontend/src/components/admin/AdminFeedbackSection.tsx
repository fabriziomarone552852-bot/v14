// src/components/admin/AdminFeedbackSection.tsx
import React from 'react';
import { Loader2 } from 'lucide-react';
import { useAdminFeedbackLogic } from './feedback/useAdminFeedbackLogic';
import AdminFeedbackStats from './feedback/AdminFeedbackStats';
import AdminFeedbackFilters from './feedback/AdminFeedbackFilters';
import AdminFeedbackTable from './feedback/AdminFeedbackTable';
import AdminFeedbackDetailModal from './feedback/AdminFeedbackDetailModal';
import { AdminGridPaginationFooter } from './common/AdminGridPaginationFooter';
import { QueryLoadIssueBanner } from '@/components/shared/feedback/QueryLoadIssueBanner';

export const AdminFeedbackSection: React.FC = () => {
  const {
    filteredReports,
    loading,
    isRefetching,
    isFetchingNextPage,
    hasMore,
    nextPageError,
    loadGuard,
    error,
    hasLoadedStats,
    stats,
    filteredCount,
    totalCount,
    statusFilter,
    setStatusFilter,
    severityFilter,
    setSeverityFilter,
    typeFilter,
    setTypeFilter,
    searchQuery,
    setSearchQuery,
    selectedReport,
    isUpdating,
    isDeleting,
    updateSuccessMsg,
    loadReports,
    loadMoreReports,
    handleOpenDetail,
    handleCloseDetail,
    handleSaveReportChanges,
    handleDeleteReport,
  } = useAdminFeedbackLogic();

  return (
    <div className="space-y-6">
      <AdminFeedbackStats
        total={stats.total}
        newCount={stats.newCount}
        inProgressCount={stats.inProgressCount}
        resolvedCount={stats.resolvedCount}
        hasLoaded={hasLoadedStats}
      />

      <AdminFeedbackFilters
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        statusFilter={statusFilter}
        onStatusFilterChange={setStatusFilter}
        severityFilter={severityFilter}
        onSeverityFilterChange={setSeverityFilter}
        typeFilter={typeFilter}
        onTypeFilterChange={setTypeFilter}
        loading={loading || isRefetching}
        onRefresh={() => void loadReports()}
      />

      {error && (
        <div className="p-3.5 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-700 font-semibold">
          ⚠️ {error}
        </div>
      )}

      {loadGuard.hasLoadIssue && loadGuard.loadIssueMessage ? (
        <QueryLoadIssueBanner
          message={loadGuard.loadIssueMessage}
          onRetry={() => void loadGuard.retry()}
          isRetrying={loading}
        />
      ) : loading && filteredReports.length === 0 ? (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-2xs p-12 flex flex-col items-center gap-2 text-slate-500">
          <Loader2 className="w-6 h-6 animate-spin text-blue-600" />
          <div className="text-xs font-bold">Caricamento segnalazioni...</div>
        </div>
      ) : (
        <div className="relative rounded-2xl border border-slate-200 bg-white shadow-2xs overflow-hidden">
          {isRefetching && (
            <div
              className="absolute inset-0 z-20 bg-white/60 backdrop-blur-[1px] flex items-center justify-center pointer-events-none"
              aria-label="Aggiornamento segnalazioni"
            >
              <Loader2 className="w-6 h-6 animate-spin text-blue-600" />
            </div>
          )}
          <AdminFeedbackTable reports={filteredReports} onSelectReport={handleOpenDetail} embedded />
          {filteredReports.length > 0 && (
            <AdminGridPaginationFooter
              loadedCount={filteredReports.length}
              filteredCount={filteredCount}
              totalCount={totalCount}
              hasMore={hasMore}
              isFetchingNextPage={isFetchingNextPage}
              nextPageError={nextPageError}
              onLoadMore={loadMoreReports}
              itemLabel="segnalazioni"
            />
          )}
        </div>
      )}

      <AdminFeedbackDetailModal
        report={selectedReport}
        onClose={handleCloseDetail}
        onSave={handleSaveReportChanges}
        onDelete={handleDeleteReport}
        isUpdating={isUpdating}
        isDeleting={isDeleting}
        updateSuccessMsg={updateSuccessMsg}
      />
    </div>
  );
};

export default AdminFeedbackSection;
