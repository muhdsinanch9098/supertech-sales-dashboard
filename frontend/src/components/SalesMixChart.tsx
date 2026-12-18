/** Donut of net-sales share for the top five items in the chosen dimension; the remainder is "All others". */
import { useState } from 'react';
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import type { AnalyticsDim, AnalyticsItem } from '../api/types';
import { useAnalytics, useSummary } from '../hooks/queries';
import { useDrill } from '../hooks/useDrill';
import { useFilters } from '../hooks/useFilters';
import { drillFilter } from '../lib/filters';
import { fmtMoney } from '../lib/format';
import { ErrorState, Panel, Skeleton } from './States';
import { itemLabel } from './RankList';

const TABS: { dim: AnalyticsDim; label: string }[] = [
  { dim: 'salespeople', label: 'Salespeople' },
  { dim: 'brands', label: 'Brands' },
  { dim: 'customers', label: 'Customers' },
  { dim: 'products', label: 'Products' },
];
const COLORS = ['#2862cc', '#17a58e', '#e0912f', '#7a5bd0', '#d1495b', '#8291a6'];
const TOP = 5;

interface Slice { name: string; value: number; item?: AnalyticsItem }

export function SalesMixChart() {
  const { filters } = useFilters();
  const drill = useDrill();
  const [dim, setDim] = useState<AnalyticsDim>('salespeople');
  const q = useAnalytics(dim, filters, { limit: TOP });
  const summary = useSummary(filters);

  // Whole = sum of the companies' net sales under the current filters (same basis as the rankings).
  const whole = (summary.data?.companies ?? []).reduce((s, c) => s + c.net_sales, 0);
  const top = (q.data?.items ?? []).filter((i) => i.net_sales > 0);
  const topSum = top.reduce((s, i) => s + i.net_sales, 0);
  const slices: Slice[] = top.map((i) => ({ name: itemLabel(i), value: i.net_sales, item: i }));
  if (whole - topSum > 0.5) slices.push({ name: 'All others', value: whole - topSum });
  const total = slices.reduce((s, x) => s + x.value, 0);
  const noNames = dim === 'customers'
    ? (summary.data?.companies ?? []).filter((c) => c.has_data && c.customer_data === 'missing').map((c) => c.name)
    : [];

  return (
    <Panel title="Sales mix" sub="share of net sales" actions={
      <div className="flex flex-wrap gap-1" role="group" aria-label="Sales mix dimension">
        {TABS.map((t) => (
          <button key={t.dim} className={`btn !px-2.5 !py-1.5 ${dim === t.dim ? 'btn-primary' : ''}`} aria-pressed={dim === t.dim} onClick={() => setDim(t.dim)}>{t.label}</button>
        ))}
      </div>}>
      {q.isLoading || summary.isLoading ? <Skeleton className="h-[220px] w-full" /> : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> :
        slices.length === 0 ? <p className="sub">No matching data for the current filters.</p> : (
          <div className="grid grid-cols-[220px_1fr] items-center gap-4 max-md:grid-cols-1">
            <div className="h-[220px]" role="img" aria-label={`Donut chart of net sales share by ${dim}`}>
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={slices} dataKey="value" nameKey="name" innerRadius={58} outerRadius={95} paddingAngle={2} stroke="none" isAnimationActive={false}
                    onClick={(d: unknown) => { const it = (d as Slice).item; if (it) drill(drillFilter(dim, it.key) as Record<string, string>); }}>
                    {slices.map((s, i) => <Cell key={s.name} fill={s.item ? COLORS[i % (COLORS.length - 1)] : COLORS[COLORS.length - 1]} cursor={s.item ? 'pointer' : 'default'} />)}
                  </Pie>
                  <Tooltip formatter={(v: number, n: string) => [`${fmtMoney(v)} (${((v / total) * 100).toFixed(1)}%)`, n]} />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <ul className="m-0 list-none p-0">
              {slices.map((s, i) => (
                <li key={s.name} className="row">
                  <span className="flex min-w-0 items-center gap-2">
                    <span className="inline-block h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: s.item ? COLORS[i % (COLORS.length - 1)] : COLORS[COLORS.length - 1] }} />
                    {s.item
                      ? <button className="link truncate" onClick={() => drill(drillFilter(dim, s.item!.key) as Record<string, string>)}>{s.name}</button>
                      : <span className="truncate">{s.name}</span>}
                  </span>
                  <b className="whitespace-nowrap">{((s.value / total) * 100).toFixed(1)}%</b>
                </li>
              ))}
            </ul>
          </div>
        )}
      {noNames.length > 0 && <p className="sub mt-2">Customer names are not provided for {noNames.join(', ')}; its sales are included in "All others".</p>}
    </Panel>
  );
}
