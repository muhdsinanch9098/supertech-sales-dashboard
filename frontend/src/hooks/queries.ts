import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import type {
  AnalyticsDim, AnalyticsResponse, DashboardSummary, FilterOptions, ImportHistory, ImportPreview, InvoiceDetail,
  ReportKind, SalesTrend, TransactionsResponse, ValidationResponse, ImportBatch,
} from '../api/types';
import type { Filters } from '../lib/filters';

type P = Record<string, string | number | undefined>;
const withF = (f: Filters, extra: P = {}): P => ({ ...f, ...extra });

/** Shares the available date range and filter choices across views for one minute. */
export const useFilterOptions = () =>
  useQuery({ queryKey: ['filter-options'], queryFn: () => api.get<FilterOptions>('/filters/options'), staleTime: 60_000 });

/** Keeps the previous KPI summary visible while new filters load. */
export const useSummary = (f: Filters) =>
  useQuery({ queryKey: ['summary', f], queryFn: () => api.get<DashboardSummary>('/dashboard/summary', withF(f)), placeholderData: keepPreviousData });

/** Loads company sales buckets keyed by both the filters and the selected time interval. */
export const useTrend = (f: Filters, granularity: string) =>
  useQuery({ queryKey: ['trend', f, granularity], queryFn: () => api.get<SalesTrend>('/dashboard/sales-trend', withF(f, { granularity })), placeholderData: keepPreviousData });

/** Retrieves a ranking for one dimension, with view-specific search, ordering and limits. */
export const useAnalytics = (dim: AnalyticsDim, f: Filters, extra: P = {}) =>
  useQuery({ queryKey: ['analytics', dim, f, extra], queryFn: () => api.get<AnalyticsResponse>(`/analytics/${dim}`, withF(f, extra)), placeholderData: keepPreviousData });

/** Fetches a filtered page of invoice lines and totals, retaining prior data during navigation. */
export const useTransactions = (f: Filters, extra: P) =>
  useQuery({ queryKey: ['transactions', f, extra], queryFn: () => api.get<TransactionsResponse>('/transactions', withF(f, extra)), placeholderData: keepPreviousData });

/** Waits for both identifiers because invoice numbers are scoped to a company. */
export const useInvoice = (company: string | null, number: string | null) =>
  useQuery({
    queryKey: ['invoice', company, number], enabled: !!company && !!number,
    queryFn: () => api.get<InvoiceDetail>('/transactions/invoice', { company: company!, number: number! }),
  });

/** Caches report definitions independently of the filters applied to downloads. */
export const useReportCatalog = () =>
  useQuery({ queryKey: ['report-catalog'], queryFn: () => api.get<ReportKind[]>('/reports/catalog'), staleTime: 300_000 });

/** Reads batch metadata; a null ID leaves the query disabled. */
export const useImport = (id: number | null) =>
  useQuery({ queryKey: ['import', id], enabled: id != null, queryFn: () => api.get<ImportBatch>(`/imports/${id}`) });
/** Loads the selected batch and its sheet samples once an ID is available. */
export const useImportPreview = (id: number | null) =>
  useQuery({ queryKey: ['import-preview', id], enabled: id != null, queryFn: () => api.get<ImportPreview>(`/imports/${id}/preview`) });
/** Keys validation results by batch and issue filters so summaries and row pages cache separately. */
export const useImportValidation = (id: number | null, params: P) =>
  useQuery({
    queryKey: ['import-validation', id, params], enabled: id != null, placeholderData: keepPreviousData,
    queryFn: () => api.get<ValidationResponse>(`/imports/${id}/validation`, params),
  });
/** Fetches a one-based page of batches without clearing the previous page while loading. */
export const useImportHistory = (page: number, pageSize: number) =>
  useQuery({
    queryKey: ['import-history', page, pageSize], placeholderData: keepPreviousData,
    queryFn: () => api.get<ImportHistory>('/imports/history', { page, page_size: pageSize }),
  });
