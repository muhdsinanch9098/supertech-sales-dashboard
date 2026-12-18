import type { AnalyticsDim, AnalyticsItem } from '../api/types';
import { useAnalytics, useSummary } from '../hooks/queries';
import { useDrill } from '../hooks/useDrill';
import { useFilters } from '../hooks/useFilters';
import { drillFilter } from '../lib/filters';
import { fmtMoney } from '../lib/format';

interface Spec { dim: AnalyticsDim; label: string; pick: (items: AnalyticsItem[]) => AnalyticsItem | undefined }

const SPECS: Spec[] = [
  { dim: 'salespeople', label: 'Top performer', pick: (items) => items.find((i) => !i.is_store) },
  { dim: 'products', label: 'Top product', pick: (items) => items[0] },
  { dim: 'brands', label: 'Top brand', pick: (items) => items[0] },
  { dim: 'customers', label: 'Top customer (excl. possible intercompany)', pick: (items) => items.find((i) => i.intercompany_sales === 0) },
];

function Highlight({ spec }: { spec: Spec }) {
  const { filters } = useFilters();
  const drill = useDrill();
  const q = useAnalytics(spec.dim, filters, { limit: 6 });
  const summary = useSummary(filters);
  const item = q.data ? spec.pick(q.data.items) : undefined;
  // Some companies' workbooks carry no customer names; say so instead of letting the card look complete.
  const noNames = spec.dim === 'customers'
    ? (summary.data?.companies ?? []).filter((c) => c.has_data && c.customer_data === 'missing').map((c) => c.name)
    : [];
  return (
    <div className="card" role="group" aria-label={spec.label}>
      <div className="text-xs text-[#72829b]">{spec.label}</div>
      {item ? (
        <>
          <button className="link mt-2 block max-w-full truncate text-left text-[15px] font-bold" title={item.label}
            onClick={() => drill(drillFilter(spec.dim, item.key) as Record<string, string>)}>{item.label}</button>
          <div className="mt-1 text-lg font-extrabold">{fmtMoney(item.net_sales)}</div>
        </>
      ) : <div className="mt-3 text-[25px] font-extrabold">{q.isLoading ? '…' : '—'}</div>}
      {noNames.length > 0 && <div className="sub mt-1">Customer names not provided for {noNames.join(', ')}</div>}
    </div>
  );
}

/** Four headline cards so management sees the leaders before scrolling to the detailed lists. */
export function TopHighlights() {
  return (
    <div className="mb-4 grid grid-cols-4 gap-3.5 max-md:grid-cols-2" aria-label="Top performers">
      {SPECS.map((s) => <Highlight key={s.dim} spec={s} />)}
    </div>
  );
}
