import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import type { CompanyKpis } from '../api/types';
import { fmtInt } from '../lib/format';

const colors = ['#2862cc', '#17a58e', '#e0912f', '#7a5bd0'];

/** Show shares of invoice volume, not consolidated revenue (which may include intercompany sales). */
export function InvoiceMixChart({ companies }: { companies: CompanyKpis[] }) {
  const slices = companies.filter((company) => company.invoice_count > 0);
  const total = slices.reduce((sum, company) => sum + company.invoice_count, 0);
  if (!total) return <p className="sub">No sales invoices match the current filters.</p>;

  return (
    <figure className="m-0">
      <div className="h-[180px]" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={slices} nameKey="name" dataKey="invoice_count" outerRadius="88%" isAnimationActive={false}>
              {slices.map((company, i) => <Cell key={company.code} fill={colors[i % colors.length]} />)}
            </Pie>
            <Tooltip formatter={(count: number) => `${fmtInt(count)} sales invoices`} />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <figcaption>
        {slices.map((company, i) => (
          <div className="row" key={company.code}>
            <span className="h-3 w-3 rounded-full" aria-hidden="true" style={{ backgroundColor: colors[i % colors.length] }} />
            <span className="flex-1">{company.name}</span>
            <b>{fmtInt(company.invoice_count)} ({(100 * company.invoice_count / total).toFixed(1)}%)</b>
          </div>
        ))}
      </figcaption>
    </figure>
  );
}
