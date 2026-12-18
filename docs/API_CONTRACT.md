# Supertech Sales Intelligence – API contract (frontend <-> backend)

Base path `/api`. JSON. Dev: Vite proxies `/api` to `http://localhost:8000` (same origin, so cookies just work).
All money values are AED numbers rounded to 2 dp (JSON numbers). Percentages are 0-100 numbers. Dates `YYYY-MM-DD`.
Any value that can be unknown is `null` – the UI must show a dash or an explanatory message, never 0 or a guess.

## Auth
- Browser navigates (full page) to `GET /api/auth/google/login` to start Google sign-in.
- Callback redirects the browser to `/` on success or to `/login?error=<code>` where code is
  `unauthorized` (e-mail not on server allowlist), `email_unverified`, or `auth_failed`.
- `GET /api/auth/me` -> `{email, name, picture, csrf_token}`; **401** when not signed in.
- `POST /api/auth/logout` with header `X-CSRF-Token: <csrf_token>` -> 204. Then go to `/login`.
- Every non-GET request must send `X-CSRF-Token`. Any 401 on another endpoint -> go to `/login`.

## Shared filter query params (dashboard, analytics, transactions, reports)
`date_from`, `date_to`, `company` (comma list of codes: `SPT_MAIN,SPT_NT`), `salesperson` (normalized name key, e.g. `JAMAL`),
`product_id`, `product` (text contains), `brand` (exact name), `category` (exact),
`line_type` (`sale|return|expense`), `cost_status` (`present|missing`).
The UI keeps the filters in the URL query string so every view is shareable and drill-down is just navigation.

## GET /api/filters/options
```
{ companies:[{code,name,detail_status:"complete"|"incomplete"}],
  salespeople:[{key,display,is_store}], brands:[string], categories:[string],
  date_min:string|null, date_max:string|null,
  last_import:{id,filename,confirmed_at,rows_imported,date_min,date_max}|null }
```

## GET /api/dashboard/summary  (shared filters)
```
{ data_range:{min,max}|null, last_import: (as above)|null,
  companies:[{ code,name,detail_status,has_data, net_sales, invoice_count, return_value, units_sold,
               gross_profit:number|null, gross_margin_pct:number|null, cost_coverage_pct:number|null,
               cost_data_status:"ok"|"incomplete", expense_lines }],
  combined: null | same-fields-object,       // null unless server setting ALLOW_CONSOLIDATED_TOTALS=true
  comparison: null | { previous_from, previous_to, companies:[{code, net_sales_previous, net_sales_change_pct|null}] },
  warnings:[{code, severity:"error"|"warning"|"info", message}] }
```
`companies` contains one entry per selected company that has detail data. When `combined` is null and several companies are
selected, KPI cards must show the per-company values side by side (no consolidated total). `comparison` is null when no
comparable previous-period data exists -> show nothing. `cost_data_status:"incomplete"` -> show text "Cost data incomplete"
instead of profit/margin. SPT Global is listed in `/filters/options` with `detail_status:"incomplete"` (no transactions).

## GET /api/dashboard/sales-trend?granularity=day|week|month (+filters)
`{ granularity, companies:["SPT_MAIN","SPT_NT"], series:[{period:"2026-08-01", label:"01 Aug", date_from, date_to, by_company:{SPT_MAIN:number,SPT_NT:number}}] }`
Chart = stacked/grouped bars per company (never summed). Clicking a bar drills to `/transactions?date_from=..&date_to=..`.

## GET /api/analytics/{dim}  dim = salespeople | products | brands | companies  (+filters)
Extra params: `limit` (default 20, max 200), `offset`, `sort` (`net_sales` default | `units` | `profit`), `q` (text search in label).
```
{ total:number, items:[{ key:string, label:string, net_sales, units_sold, invoice_count, return_value,
    gross_profit:number|null, gross_margin_pct:number|null, cost_data_status:"ok"|"incomplete", cost_coverage_pct:number|null,
    is_store:boolean|null, by_company:{SPT_MAIN:number,SPT_NT:number} }] }
```
Drill-down param per dim: salespeople -> `salesperson=<key>`; products -> `product_id=<key>`; brands -> `brand=<key>`;
companies -> `company=<key>`. "Store" (`is_store`) must be shown separately from people
(label "Store (not an individual)").

## GET /api/transactions (shared filters + `q` free-text search, `sort`, `dir`, `page`, `page_size`)
`sort` in `date|company|invoice|salesperson|product|brand|qty|taxable`; `dir` `asc|desc`; page is 1-based, page_size <= 200.
```
{ total, page, page_size, totals_by_company:[{code, net_sales, lines}],
  items:[{ id, date, company_code, company_name, invoice_number|null, salesperson, salesperson_key,
           product, product_id, brand|null, category|null, department|null, qty, taxable_amount, cost, cost_status:"present"|"missing",
           line_type:"sale"|"return"|"expense", is_return, source_sheet, source_row, flag_count }] }
```
## GET /api/transactions/invoice?company=SPT_MAIN&number=HO-INV-08-2026-8931
```
{ company_code, company_name, number, note|null, date, is_return,
  totals:{net_sales, qty, cost, cost_data_status},
  lines:[{ id, product, brand, category, department, qty, taxable_amount, cost, cost_status, line_type, so_reference|null, move|null,
           company_profit_source, company_profit_pct_source|null, source_sheet, source_row, import_batch_id,
           flags:[{severity,code,message}] }] }
```
## Imports
- `POST /api/imports/upload` (multipart field `file`, `.xlsx` only) -> 201 **ImportBatch**
- `GET /api/imports/{id}` -> ImportBatch
- `GET /api/imports/{id}/preview` -> `{ batch, sheets:[{name, role:"transactions"|"summary"|"ignored", company_code|null, company_status|null,
   columns:[string], missing_columns:[string], rows, date_min|null, date_max|null, taxable_total|null,
   sample_rows:[{row:number, values:{[column]:string|number|null}}] }] }`
- `GET /api/imports/{id}/validation?severity=&code=&page=&page_size=` -> `{ items:[{id,severity,code,message,sheet|null,source_row|null,field|null,value|null}], total,
   counts:{ by_severity:{error,warning,info}, by_code:[{code,severity,count,example}] } }`
- `POST /api/imports/{id}/confirm` body `{ overlap_mode?: "skip_existing", acknowledge_warnings: boolean }` -> 200 ImportBatch.
  409 `{detail:{code:"overlap_confirmation_required", overlap:{...}}}` (user must explicitly choose `skip_existing`, or cancel),
  409 `{detail:{code:"warnings_not_acknowledged"}}`, 422 `{detail:{code:"blocking_errors", errors:[...]}}`.
- `POST /api/imports/{id}/cancel` -> ImportBatch
- `GET /api/imports/history?page=&page_size=` -> `{ items:[ImportBatch], total }`
```
ImportBatch = { id, filename, sha256, size_bytes, status:"previewed"|"confirmed"|"cancelled"|"failed", uploaded_by, created_at, confirmed_at|null,
  confirmed_by|null, date_min|null, date_max|null, rows_total, rows_imported, rows_skipped_existing, rows_rejected, overlap_mode|null,
  issue_counts:{error,warning,info}, can_confirm:boolean, blocking_errors:[string],
  overlap:null|{ companies:[{code, name, matching_existing_lines, existing_lines_in_range}] } }
```
## Customer information
Customer details are never returned, shown or exported: there is no customers analytics dimension (`/api/analytics/customers` is 404), no customer filter, sort, field, KPI, warning or report, and import previews and validation responses leave customer data out. An uploaded `Customer` column is accepted but only kept internally for backward compatibility with existing records.

## Reports
- `GET /api/reports/catalog` -> `[{kind,title,description}]` kinds: `transactions, sales, salesperson, product, company, returns, data_quality`
- `GET /api/reports/{kind}/export?format=csv|xlsx` (+shared filters) -> file download. Use a plain link/anchor (`<a href>`), cookies authenticate.
- `GET /api/reports/bundle.zip` (+shared filters) -> ZIP containing one `.xlsx` file per catalog report, including empty reports. Each workbook follows the same filter rules as its individual export; data quality covers the most recent confirmed import.
- `GET /api/reports/consolidated.xlsx` (+shared filters) -> one Excel workbook with a named worksheet per catalog report, in catalog order. Each worksheet has the same columns and rows as the corresponding individual export.
