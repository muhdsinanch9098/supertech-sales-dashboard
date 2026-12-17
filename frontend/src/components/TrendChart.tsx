import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { SalesTrend, TrendPoint } from '../api/types';
import { fmtDate, fmtMoney } from '../lib/format';

const COLORS = ['#2862cc', '#17a58e', '#e0912f', '#7a5bd0'];

/** Stacks sales by company; both bar clicks and keyboard controls select the underlying period. */
export function TrendChart({ data, names, onSelect }: {
  data: SalesTrend; names: Record<string, string>; onSelect: (p: TrendPoint) => void;
}) {
  const rows = data.series.map((p) => ({ ...p, ...p.by_company }));
  return (
    <div>
      <div className="h-[260px]" role="img" aria-label="Stacked bar chart of net sales per period, split by company">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid stroke="#e2e9f2" vertical={false} />
            <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#8291a6' }} tickLine={false} interval="preserveStartEnd" />
            <YAxis tick={{ fontSize: 11, fill: '#8291a6' }} tickLine={false} axisLine={false} width={52}
              tickFormatter={(v: number) => (Math.abs(v) >= 1_000_000 ? `${(v / 1_000_000).toFixed(1).replace(/\.0$/, '')}M` : Math.abs(v) >= 1000 ? `${(v / 1000).toFixed(0)}k` : String(v))} />
            <Tooltip
              formatter={(v: number, k: string) => [fmtMoney(v), names[k] ?? k]}
              labelFormatter={(_, p) => { const d = p?.[0]?.payload as TrendPoint | undefined; return d ? `${fmtDate(d.date_from)} – ${fmtDate(d.date_to)}` : ''; }}
            />
            {data.companies.length > 1 && <Legend formatter={(k: string) => names[k] ?? k} />}
            {data.companies.map((c, i) => (
              <Bar key={c} dataKey={c} stackId="s" fill={COLORS[i % COLORS.length]} cursor="pointer"
                radius={i === data.companies.length - 1 ? [5, 5, 0, 0] : 0}
                onClick={(d: unknown) => onSelect(d as TrendPoint)} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      {/* keyboard / screen-reader access to the same drill-down */}
      <ul className="sr-only">
        {data.series.map((p) => (
          <li key={p.period}><button onClick={() => onSelect(p)}>{`Show invoices for ${p.label}`}</button></li>
        ))}
      </ul>
    </div>
  );
}
