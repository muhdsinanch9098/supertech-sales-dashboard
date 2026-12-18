import type { ReactNode } from 'react';
import type { CompanyKpis, DashboardSummary } from '../api/types';
import { DASH, fmtInt, fmtMoneyCompact, fmtPct, fmtQty } from '../lib/format';

const INCOMPLETE = 'Cost data incomplete';

interface Entry { code: string; name: string; value: ReactNode; sub?: ReactNode }

/** Displays one headline value or a labelled company breakdown when multiple entries are supplied. */
function Card({ label, entries, note }: { label: string; entries: Entry[]; note?: ReactNode }) {
  const multi = entries.length > 1;
  return (
    <div className="card" role="group" aria-label={label}>
      <div className="text-xs text-[#72829b]">{label}</div>
      {entries.length === 0 && <div className="mb-1 mt-3 text-[25px] font-extrabold">{DASH}</div>}
      {multi ? (
        <ul className="mb-1 mt-3 space-y-1.5">
          {entries.map((e) => (
            <li key={e.code}>
              <div className="flex items-baseline justify-between gap-2 max-sm:flex-col max-sm:items-start max-sm:gap-0">
                <span className="sub">{e.name}</span>
                <span className="whitespace-nowrap text-right text-lg font-extrabold leading-tight max-sm:text-left max-sm:text-[15px]">{e.value}</span>
              </div>
              {e.sub && <div className="sub text-right max-sm:text-left">{e.sub}</div>}
            </li>
          ))}
        </ul>
      ) : (
        entries[0] && <div className="mb-1 mt-3 text-[25px] font-extrabold max-sm:text-xl">{entries[0].value}</div>
      )}
      {(!multi || note) && <div className="sub">{note ?? entries.find((e) => e.sub)?.sub ?? '\u00a0'}</div>}
    </div>
  );
}

function incomplete(): ReactNode { return <span className="text-[13px] font-bold text-[#9d6716]">{INCOMPLETE}</span>; }

/** Uses the server's combined KPIs when supplied; never sums companies or infers missing profit locally. */
export function KpiCards({ summary }: { summary: DashboardSummary }) {
  const rows: CompanyKpis[] = summary.combined ? [summary.combined] : summary.companies;
  const multi = rows.length > 1;
  const map = (fn: (c: CompanyKpis) => Omit<Entry, 'code' | 'name'>): Entry[] =>
    rows.map((c) => ({ code: c.code, name: c.name, ...fn(c) }));

  const cmp = summary.comparison;
  const delta = (code: string): ReactNode => {
    const c = cmp?.companies.find((x) => x.code === code);
    if (!c || c.net_sales_change_pct == null) return undefined;
    const up = c.net_sales_change_pct >= 0;
    return <span className={up ? 'text-ok-text' : 'text-err-text'}>{up ? '▲' : '▼'} {Math.abs(c.net_sales_change_pct).toFixed(1)}% vs previous period</span>;
  };
  const profitEntry = (c: CompanyKpis, kind: 'profit' | 'margin') => {
    if (c.cost_data_status === 'incomplete' || (kind === 'profit' ? c.gross_profit : c.gross_margin_pct) == null) {
      return { value: incomplete() as ReactNode, sub: 'Verification required' };
    }
    const cov = c.cost_coverage_pct;
    return {
      value: (kind === 'profit' ? fmtMoneyCompact(c.gross_profit) : fmtPct(c.gross_margin_pct)) as ReactNode,
      sub: cov != null && cov < 100 ? `Costs recorded for ${cov.toFixed(1)}% of net sales` : 'Verified costs',
    };
  };
  return (
    <div>
      <div className="mb-[17px] grid grid-cols-4 gap-3.5 max-md:grid-cols-2">
        <Card label="NET SALES" entries={map((c) => ({ value: fmtMoneyCompact(c.net_sales), sub: delta(c.code) }))}
          note={!multi ? delta(rows[0]?.code ?? '') ?? 'Proposed: sum of taxable amounts' : 'Sum of taxable amounts'} />
        <Card label="INVOICES" entries={map((c) => ({ value: fmtInt(c.invoice_count) }))} note="Sales invoices" />
        <Card label="GROSS PROFIT" entries={map((c) => profitEntry(c, 'profit'))} />
        <Card label="GROSS MARGIN" entries={map((c) => profitEntry(c, 'margin'))} />
        <Card label="RETURN VALUE" entries={map((c) => ({ value: fmtMoneyCompact(c.return_value) }))} note="Review credit notes" />
        <Card label="UNITS SOLD" entries={map((c) => ({ value: fmtQty(c.units_sold) }))} note="Sale lines" />
        <Card label="ACTIVE CUSTOMERS" entries={map((c) => ({ value: fmtInt(c.active_customers), sub: c.customer_data === 'missing' ? 'Customer names not provided' : undefined }))} note="With sales in period" />
      </div>
      {multi && (
        <div className="alert alert-info" role="note">Companies shown separately – intercompany treatment pending approval.</div>
      )}
    </div>
  );
}
