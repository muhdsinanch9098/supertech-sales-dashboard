import { useState } from 'react';
import type { AnalyticsDim } from '../api/types';
import { FilterBar } from '../components/FilterBar';
import { InvoiceMixChart } from '../components/InvoiceMixChart';
import { KpiCards } from '../components/KpiCards';
import { RankList } from '../components/RankList';
import { SalesMixChart } from '../components/SalesMixChart';
import { TopHighlights } from '../components/TopHighlights';
import { ErrorState, NoDataYet, Panel, Skeleton, SkeletonRows } from '../components/States';
import { TrendChart } from '../components/TrendChart';
import { useAnalytics, useFilterOptions, useSummary, useTrend } from '../hooks/queries';
import { useDrill } from '../hooks/useDrill';
import { useFilters } from '../hooks/useFilters';
import { drillFilter } from '../lib/filters';
import { fmtDate, fmtMoney } from '../lib/format';

/** Shows the first six ranked results and carries the selected key into transaction filters. */
function TopPanel({ dim, title, names }: { dim: AnalyticsDim; title: string; names: Record<string, string> }) {
  const { filters } = useFilters();
  const drill = useDrill();
  const q = useAnalytics(dim, filters, { limit: 6 });
  const performer = dim === 'salespeople' ? q.data?.items.find((item) => !item.is_store) : undefined;
  return (
    <Panel title={title} sub="select to view invoice lines">
      {performer && !q.isError && <p className="mb-3"><strong>Top individual performer:</strong> {performer.label} · {fmtMoney(performer.net_sales)} net sales</p>}
      {q.isLoading ? <SkeletonRows rows={4} /> : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> :
        q.data && q.data.items.length > 0
          ? <RankList dim={dim} items={q.data.items} names={names} onSelect={(it) => drill(drillFilter(dim, it.key) as Record<string, string>)} />
          : <p className="sub">No matching data for the current filters.</p>}
    </Panel>
  );
}

/** Applies the same URL filters to KPIs, sales periods and rankings, with transaction drill-downs. */
export function DashboardPage() {
  const { filters } = useFilters();
  const drill = useDrill();
  const [gran, setGran] = useState<'day' | 'week' | 'month'>('day');
  const opt = useFilterOptions();
  const summary = useSummary(filters);
  const trend = useTrend(filters, gran);
  const companies = useAnalytics('companies', filters, { limit: 20 });
  const names: Record<string, string> = Object.fromEntries((opt.data?.companies ?? []).map((c) => [c.code, c.name]));
  const last = summary.data?.last_import ?? opt.data?.last_import ?? null;
  const empty = opt.data && !opt.data.date_min;

  return (
    <div>
      <FilterBar />
      <div className="alert" role="status">
        Last successful import: {last ? `${last.filename} · ${fmtDate(last.confirmed_at)}` : 'Not available'}
        {summary.data?.data_range && <> · Data covers {fmtDate(summary.data.data_range.min)} – {fmtDate(summary.data.data_range.max)}</>}
      </div>
      {summary.data?.warnings.map((w) => (
        <div key={w.code + w.message} className={`alert ${w.severity === 'error' ? 'alert-error' : w.severity === 'info' ? 'alert-info' : ''}`} role={w.severity === 'error' ? 'alert' : 'note'}>
          {w.severity === 'warning' ? '⚠ ' : ''}{w.message}
        </div>
      ))}
      {empty ? <NoDataYet /> : (
        <>
          {summary.isLoading ? (
            <div className="mb-4 grid grid-cols-4 gap-3.5 max-md:grid-cols-2">{Array.from({ length: 7 }, (_, i) => <div key={i} className="card"><Skeleton className="h-3 w-1/2" /><Skeleton className="mt-4 h-7 w-3/4" /></div>)}</div>
          ) : summary.isError ? <ErrorState error={summary.error} onRetry={() => summary.refetch()} /> : summary.data && <KpiCards summary={summary.data} />}

          <TopHighlights />

          <div className="mb-4 grid grid-cols-[1.4fr_1fr] gap-4 max-md:grid-cols-1">
            <Panel title="Sales trend" sub="click a bar to drill down" actions={
              <div className="flex gap-1" role="group" aria-label="Trend granularity">
                {(['day', 'week', 'month'] as const).map((g) => (
                  <button key={g} className={`btn !px-2.5 !py-1.5 ${gran === g ? 'btn-primary' : ''}`} aria-pressed={gran === g} onClick={() => setGran(g)}>{g[0].toUpperCase() + g.slice(1)}</button>
                ))}
              </div>}>
              {trend.isLoading ? <Skeleton className="h-[260px] w-full" /> : trend.isError ? <ErrorState error={trend.error} onRetry={() => trend.refetch()} /> :
                trend.data && trend.data.series.length > 0
                  ? <TrendChart data={trend.data} names={names} onSelect={(p) => drill({ date_from: p.date_from, date_to: p.date_to })} />
                  : <p className="sub">No sales in the selected period.</p>}
            </Panel>

            <Panel title="Company performance">
              {companies.isLoading ? <SkeletonRows rows={3} /> : companies.isError ? <ErrorState error={companies.error} onRetry={() => companies.refetch()} /> : (
                <>
                  {companies.data && companies.data.items.length > 0 && (
                    <RankList items={companies.data.items} onSelect={(it) => drill({ company: it.key })} />
                  )}
                  {opt.data?.companies.filter((c) => c.detail_status === 'incomplete').map((c) => (
                    <div key={c.code} className="row">{c.name} <span className="badge">Incomplete – no detail source</span></div>
                  ))}
                  {companies.data?.items.length === 0 && <p className="sub">No matching data for the current filters.</p>}
                </>
              )}
              {summary.data && summary.data.companies.some((c) => c.intercompany_sales !== 0) && (
                <p className="sub mt-3">Possible intercompany sales are included: {summary.data.companies.filter((c) => c.intercompany_sales !== 0).map((c) => `${c.name} ${fmtMoney(c.intercompany_sales)}`).join(' · ')}</p>
              )}
            </Panel>
          </div>

          <div className="mb-4"><SalesMixChart /></div>

          <div className="grid grid-cols-2 gap-4 max-md:grid-cols-1">
            <Panel title="Sales invoice mix by company" sub="share of sales invoice count, not revenue">
              {summary.isLoading ? <Skeleton className="h-[180px] w-full" /> : summary.isError ? <ErrorState error={summary.error} onRetry={() => summary.refetch()} /> :
                summary.data && <InvoiceMixChart companies={summary.data.companies} />}
            </Panel>
            <TopPanel dim="salespeople" title="Top sales contributors" names={names} />
            <TopPanel dim="products" title="Top products" names={names} />
            <TopPanel dim="brands" title="Top brands" names={names} />
            <TopPanel dim="customers" title="Top customers" names={names} />
          </div>
        </>
      )}
    </div>
  );
}
