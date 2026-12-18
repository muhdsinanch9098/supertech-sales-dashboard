// Types mirror docs/API_CONTRACT.md
export type CompanyCode = string;
export type CostDataStatus = 'ok' | 'incomplete';
export type Severity = 'error' | 'warning' | 'info';

export interface Me { email: string; name: string | null; picture: string | null; csrf_token: string }

export interface CompanyOption { code: CompanyCode; name: string; detail_status: 'complete' | 'incomplete' }
export interface SalespersonOption { key: string; display: string; is_store: boolean }
export interface LastImport {
  id: number; filename: string; confirmed_at: string | null; rows_imported: number;
  date_min: string | null; date_max: string | null;
}
export interface FilterOptions {
  companies: CompanyOption[]; salespeople: SalespersonOption[]; brands: string[]; categories: string[];
  date_min: string | null; date_max: string | null; last_import: LastImport | null;
}

export interface CompanyKpis {
  code: CompanyCode; name: string; detail_status: 'complete' | 'incomplete'; has_data: boolean;
  net_sales: number; invoice_count: number; return_value: number; units_sold: number; active_customers: number | null;
  customer_data: 'available' | 'partial' | 'missing';
  gross_profit: number | null; gross_margin_pct: number | null; cost_coverage_pct: number | null;
  cost_data_status: CostDataStatus; intercompany_sales: number; expense_lines: number;
}
export interface Warning { code: string; severity: Severity; message: string }
export interface Comparison {
  previous_from: string; previous_to: string;
  companies: { code: CompanyCode; net_sales_previous: number; net_sales_change_pct: number | null }[];
}
export interface DashboardSummary {
  data_range: { min: string; max: string } | null; last_import: LastImport | null;
  companies: CompanyKpis[]; combined: CompanyKpis | null; comparison: Comparison | null; warnings: Warning[];
}

export interface TrendPoint {
  period: string; label: string; date_from: string; date_to: string; by_company: Record<CompanyCode, number>;
}
export interface SalesTrend { granularity: string; companies: CompanyCode[]; series: TrendPoint[] }

export type AnalyticsDim = 'salespeople' | 'products' | 'brands' | 'customers' | 'companies';
export interface AnalyticsItem {
  key: string; label: string; net_sales: number; units_sold: number; invoice_count: number; return_value: number;
  gross_profit: number | null; gross_margin_pct: number | null; cost_data_status: CostDataStatus;
  cost_coverage_pct: number | null; intercompany_sales: number; is_store: boolean | null;
  by_company: Record<CompanyCode, number>;
}
export interface AnalyticsResponse { total: number; items: AnalyticsItem[] }

export interface TransactionItem {
  id: number; date: string; company_code: CompanyCode; company_name: string; invoice_number: string | null;
  customer: string; customer_id: number; salesperson: string; salesperson_key: string; product: string;
  product_id: number; brand: string | null; category: string | null; department: string | null; qty: number;
  taxable_amount: number; cost: number; cost_status: 'present' | 'missing';
  line_type: 'sale' | 'return' | 'expense'; is_return: boolean; intercompany: boolean;
  source_sheet: string; source_row: number; flag_count: number;
}
export interface TransactionsResponse {
  total: number; page: number; page_size: number;
  totals_by_company: { code: CompanyCode; net_sales: number; lines: number }[];
  items: TransactionItem[];
}
export interface Flag { severity: Severity; code: string; message: string }
export interface InvoiceLine {
  id: number; product: string; brand: string | null; category: string | null; department: string | null;
  qty: number; taxable_amount: number; cost: number; cost_status: 'present' | 'missing';
  line_type: 'sale' | 'return' | 'expense'; so_reference: string | null; move: string | null;
  company_profit_source: number; company_profit_pct_source: number | null; source_sheet: string;
  source_row: number; import_batch_id: number; flags: Flag[];
}
export interface InvoiceDetail {
  company_code: CompanyCode; company_name: string; number: string; note: string | null; date: string;
  customer: string; intercompany: boolean; is_return: boolean;
  totals: { net_sales: number; qty: number; cost: number; cost_data_status: CostDataStatus };
  lines: InvoiceLine[];
}

export interface OverlapInfo {
  companies: { code: CompanyCode; name: string; matching_existing_lines: number; existing_lines_in_range: number }[];
}
export interface ImportBatch {
  id: number; filename: string; sha256: string; size_bytes: number;
  status: 'previewed' | 'confirmed' | 'cancelled' | 'failed'; uploaded_by: string; created_at: string;
  confirmed_at: string | null; confirmed_by: string | null; date_min: string | null; date_max: string | null;
  rows_total: number; rows_imported: number; rows_skipped_existing: number; rows_rejected: number;
  overlap_mode: string | null; issue_counts: Record<Severity, number>; can_confirm: boolean;
  blocking_errors: string[]; overlap: OverlapInfo | null;
}
export interface SheetPreview {
  name: string; role: 'transactions' | 'summary' | 'ignored'; company_code: CompanyCode | null;
  company_status: string | null; columns: string[]; missing_columns: string[]; rows: number;
  date_min: string | null; date_max: string | null; taxable_total: number | null;
  sample_rows: { row: number; values: Record<string, string | number | null> }[];
}
export interface ImportPreview { batch: ImportBatch; sheets: SheetPreview[] }
export interface ValidationIssue {
  id: number; severity: Severity; code: string; message: string; sheet: string | null;
  source_row: number | null; field: string | null; value: string | null;
}
export interface ValidationResponse {
  items: ValidationIssue[]; total: number;
  counts: { by_severity: Record<Severity, number>; by_code: { code: string; severity: Severity; count: number; example: string }[] };
}
export interface ImportHistory { items: ImportBatch[]; total: number }
export interface ReportKind { kind: string; title: string; description: string }
