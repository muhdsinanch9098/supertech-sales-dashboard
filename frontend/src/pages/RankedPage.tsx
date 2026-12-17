import { useDebouncedText } from '../hooks/useDebouncedText';
import type { AnalyticsDim } from '../api/types';
import { FilterBar } from '../components/FilterBar';
import { Pagination } from '../components/Pagination';
import { ErrorState, NoDataYet, Panel, SkeletonRows } from '../components/States';
import { useAnalytics, useFilterOptions } from '../hooks/queries';
import { useDrill } from '../hooks/useDrill';
import { useFilters } from '../hooks/useFilters';
import { drillFilter } from '../lib/filters';
import { fmtInt, fmtMoney, fmtPct, fmtQty } from '../lib/format';

const LIMIT = 20;

/** Ranks one analytics dimension; selecting a result opens its matching invoice lines. */
export function RankedPage({ dim, title, noun, show }: { dim: AnalyticsDim; title: string; noun: string; show?: string[] }) {
  const { filters, sp, update } = useFilters();
  const drill = useDrill();
  const opt = useFilterOptions();
  const q = sp.get('q') ?? '';
  const sort = sp.get('sort') ?? 'net_sales';
  const offset = Number(sp.get('offset') ?? 0) || 0;
  const [search, setSearch] = useDebouncedText(q, (value) => update({ q: value }));

  const res = useAnalytics(dim, filters, { limit: LIMIT, offset, sort, q: q || undefined });
  const names: Record<string, string> = Object.fromEntries((opt.data?.companies ?? []).map((c) => [c.code, c.name]));
  const items = res.data?.items ?? [];
  const max = Math.max(1, ...items.map((i) => Math.abs(i.net_sales)));
  const codes = Array.from(new Set(items.flatMap((i) => Object.keys(i.by_company))));
  const empty = opt.data && !opt.data.date_min;

  return (
    <Panel title={title} sub={`ranked by ${sort === 'units' ? 'units' : sort === 'profit' ? 'gross profit' : 'net sales'}`}>
      <FilterBar show={show ?? ['date', 'company', 'salesperson', 'brand', 'customer', 'product']} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <input className="field min-w-[240px]" type="search" aria-label={`Search ${noun}`} placeholder={`Search ${noun}…`} value={search} onChange={(e) => setSearch(e.target.value)} />
        <select className="field" aria-label="Sort by" value={sort} onChange={(e) => update({ sort: e.target.value })}>
          <option value="net_sales">Sort: Net sales</option><option value="units">Sort: Units</option><option value="profit">Sort: Gross profit</option>
        </select>
      </div>
      {empty ? <NoDataYet /> : res.isError ? <ErrorState error={res.error} onRetry={() => res.refetch()} /> : (
        <>
          <div className="overflow-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <th className="th">#</th><th className="th">{noun[0].toUpperCase() + noun.slice(1)}</th><th className="th text-right">Net sales</th>
                  {codes.length > 1 && codes.map((c) => <th key={c} className="th text-right">{names[c] ?? c}</th>)}
                  <th className="th text-right">Units</th><th className="th text-right">Invoices</th><th className="th text-right">Returns</th>
                  <th className="th text-right">Gross profit</th><th className="th text-right">Margin</th>
                </tr>
              </thead>
              <tbody>
                {res.isLoading && <tr><td colSpan={9} className="td"><SkeletonRows rows={6} /></td></tr>}
                {items.map((it, i) => (
                  <tr key={it.key} className="hover:bg-thead">
                    <td className="td text-ink-muted">{offset + i + 1}</td>
                    <td className="td min-w-[220px]">
                      <button className="link max-w-[320px] truncate" onClick={() => drill(drillFilter(dim, it.key) as Record<string, string>)}>
                        {it.label}
                      </button>
                      {it.is_store && <span className="badge ml-2">Store (not an individual)</span>}
                      {it.intercompany_sales !== 0 && <span className="badge ml-2" title={`Includes ${fmtMoney(it.intercompany_sales)} possible intercompany`}>Intercompany</span>}
                      <div className="meter" aria-hidden="true"><span style={{ width: `${Math.max(2, (Math.abs(it.net_sales) / max) * 100)}%` }} /></div>
                    </td>
                    <td className="td text-right font-bold">{fmtMoney(it.net_sales)}</td>
                    {codes.length > 1 && codes.map((c) => <td key={c} className="td text-right">{it.by_company[c] != null ? fmtMoney(it.by_company[c]) : '—'}</td>)}
                    <td className="td text-right">{fmtQty(it.units_sold)}</td>
                    <td className="td text-right">{fmtInt(it.invoice_count)}</td>
                    <td className="td text-right">{fmtMoney(it.return_value)}</td>
                    {it.cost_data_status === 'incomplete' ? (
                      <td className="td text-right text-[#9d6716]" colSpan={2}>Cost data incomplete</td>
                    ) : (
                      <>
                        <td className="td text-right">{fmtMoney(it.gross_profit)}{it.cost_coverage_pct != null && it.cost_coverage_pct < 100 && <div className="sub">{it.cost_coverage_pct.toFixed(0)}% costed</div>}</td>
                        <td className="td text-right">{fmtPct(it.gross_margin_pct)}</td>
                      </>
                    )}
                  </tr>
                ))}
                {res.data && items.length === 0 && <tr><td colSpan={9} className="td text-center text-ink-muted">No matching {noun} for the current filters</td></tr>}
              </tbody>
            </table>
          </div>
          {res.data && <Pagination page={Math.floor(offset / LIMIT) + 1} pageSize={LIMIT} total={res.data.total} onPage={(p) => update({ offset: (p - 1) * LIMIT }, { resetPage: false })} />}
          {dim === 'salespeople' && <div className="alert mt-4">Ranking is by net sales. Profit ranking is only meaningful where cost data is complete. “Store” is not an individual employee.</div>}
        </>
      )}
    </Panel>
  );
}
