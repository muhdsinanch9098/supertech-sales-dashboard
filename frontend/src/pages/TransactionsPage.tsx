import { useState } from 'react';
import { useDebouncedText } from '../hooks/useDebouncedText';
import { ExportLinks } from '../components/ExportLinks';
import { FilterBar } from '../components/FilterBar';
import { InvoiceDrawer } from '../components/InvoiceDrawer';
import { Pagination } from '../components/Pagination';
import { ErrorState, NoDataYet, Panel, SkeletonRows } from '../components/States';
import { useFilterOptions, useTransactions } from '../hooks/queries';
import { useFilters } from '../hooks/useFilters';
import { fmtDate, fmtMoney, fmtQty } from '../lib/format';

const COLS: { key: string; label: string; sort?: string; num?: boolean }[] = [
  { key: 'date', label: 'Date', sort: 'date' },
  { key: 'company', label: 'Company', sort: 'company' },
  { key: 'invoice', label: 'Invoice', sort: 'invoice' },
  { key: 'customer', label: 'Customer', sort: 'customer' },
  { key: 'salesperson', label: 'Salesperson', sort: 'salesperson' },
  { key: 'product', label: 'Product', sort: 'product' },
  { key: 'brand', label: 'Brand', sort: 'brand' },
  { key: 'qty', label: 'Qty', sort: 'qty', num: true },
  { key: 'taxable', label: 'Taxable amount', sort: 'taxable', num: true },
  { key: 'cost', label: 'Cost' },
  { key: 'type', label: 'Type' },
];

/** Browses invoice lines using URL-backed search, sort and pagination; invoice detail opens in place. */
export function TransactionsPage() {
  const { filters, sp, update } = useFilters();
  const opt = useFilterOptions();
  const q = sp.get('q') ?? '';
  const sort = sp.get('sort') ?? 'date';
  const dir = sp.get('dir') ?? 'desc';
  const page = Number(sp.get('page') ?? 1) || 1;
  const pageSize = Number(sp.get('page_size') ?? 50) || 50;
  const [search, setSearch] = useDebouncedText(q, (value) => update({ q: value }));
  const [open, setOpen] = useState<{ company: string; number: string } | null>(null);

  const tx = useTransactions(filters, { q: q || undefined, sort, dir, page, page_size: pageSize });
  const toggleSort = (s: string) => update({ sort: s, dir: sort === s && dir === 'asc' ? 'desc' : sort === s ? 'asc' : s === 'date' ? 'desc' : 'asc' });
  const empty = opt.data && !opt.data.date_min;

  return (
    <div>
      <Panel title="Invoice transaction explorer" actions={<ExportLinks kind="transactions" filters={filters} extra={{ q: q || undefined }} />}>
        <FilterBar />
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <input className="field min-w-[260px] flex-1" type="search" aria-label="Search transactions" placeholder="Search invoice, customer, salesperson, product…" value={search} onChange={(e) => setSearch(e.target.value)} />
          <select className="field" aria-label="Transaction type" value={filters.line_type ?? ''} onChange={(e) => update({ line_type: e.target.value })}>
            <option value="">All transactions</option><option value="sale">Sale</option><option value="return">Return</option><option value="expense">Expense</option>
          </select>
          <select className="field" aria-label="Intercompany" value={filters.intercompany ?? ''} onChange={(e) => update({ intercompany: e.target.value })}>
            <option value="">Intercompany: all</option><option value="exclude">Exclude possible intercompany</option><option value="only">Only possible intercompany</option>
          </select>
          <select className="field" aria-label="Cost status" value={filters.cost_status ?? ''} onChange={(e) => update({ cost_status: e.target.value })}>
            <option value="">Cost: all</option><option value="present">Cost recorded</option><option value="missing">Cost missing</option>
          </select>
        </div>

        {empty ? <NoDataYet /> : tx.isError ? <ErrorState error={tx.error} onRetry={() => tx.refetch()} /> : (
          <>
            {tx.data && (
              <div className="mb-3 flex flex-wrap gap-x-5 gap-y-1 text-[13px]" aria-live="polite">
                {tx.data.totals_by_company.map((t) => (
                  <span key={t.code}><span className="sub">{opt.data?.companies.find((c) => c.code === t.code)?.name ?? t.code}:</span> <b>{fmtMoney(t.net_sales)}</b> <span className="sub">({t.lines.toLocaleString('en-US')} lines)</span></span>
                ))}
              </div>
            )}
            <div className="overflow-auto">
              <table className="w-full border-collapse">
                <thead>
                  <tr>
                    {COLS.map((c) => (
                      <th key={c.key} className={`th ${c.num ? 'text-right' : ''}`} aria-sort={c.sort && sort === c.sort ? (dir === 'asc' ? 'ascending' : 'descending') : undefined}>
                        {c.sort ? (
                          <button className="border-0 bg-transparent p-0 font-semibold text-inherit" onClick={() => toggleSort(c.sort!)}>
                            {c.label}{sort === c.sort ? (dir === 'asc' ? ' ▲' : ' ▼') : ''}
                          </button>
                        ) : c.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {tx.isLoading && <tr><td colSpan={COLS.length} className="td"><SkeletonRows rows={6} /></td></tr>}
                  {tx.data?.items.map((r) => {
                    const canOpen = !!r.invoice_number;
                    const openIt = () => canOpen && setOpen({ company: r.company_code, number: r.invoice_number! });
                    return (
                      <tr key={r.id} className={canOpen ? 'cursor-pointer hover:bg-thead' : ''} tabIndex={canOpen ? 0 : undefined}
                        onClick={openIt} onKeyDown={(e) => { if (e.key === 'Enter') openIt(); }} aria-label={canOpen ? `Open invoice ${r.invoice_number}` : undefined}>
                        <td className="td">{fmtDate(r.date)}</td>
                        <td className="td">{r.company_name}</td>
                        <td className="td">{r.invoice_number ? <span className="link">{r.invoice_number}</span> : <span className="sub">—</span>}</td>
                        <td className="td">{r.customer} {r.intercompany && <span className="badge ml-1" title="Customer name matches a Supertech group entity">Possible intercompany</span>}</td>
                        <td className="td">{r.salesperson}</td>
                        <td className="td max-w-[320px] truncate" title={r.product}>{r.product}</td>
                        <td className="td">{r.brand ?? '—'}</td>
                        <td className="td text-right">{fmtQty(r.qty)}</td>
                        <td className="td text-right">{fmtMoney(r.taxable_amount)}</td>
                        <td className="td">{r.cost_status === 'missing' ? <span className="badge">Cost missing</span> : fmtMoney(r.cost)}</td>
                        <td className="td">
                          <span className={`pill ${r.line_type === 'return' ? 'pill-ret' : r.line_type === 'expense' ? 'pill-info' : ''}`}>{r.line_type === 'return' ? 'Return' : r.line_type === 'expense' ? 'Expense' : 'Sale'}</span>
                          {r.flag_count > 0 && <span className="badge ml-1" title="Validation flags">⚑ {r.flag_count}</span>}
                        </td>
                      </tr>
                    );
                  })}
                  {tx.data && tx.data.items.length === 0 && <tr><td colSpan={COLS.length} className="td text-center text-ink-muted">No matching transactions</td></tr>}
                </tbody>
              </table>
            </div>
            {tx.data && <Pagination page={page} pageSize={pageSize} total={tx.data.total} onPage={(p) => update({ page: p }, { resetPage: false })} onPageSize={(s) => update({ page_size: s })} />}
          </>
        )}
      </Panel>
      {open && <InvoiceDrawer company={open.company} number={open.number} onClose={() => setOpen(null)} />}
    </div>
  );
}
