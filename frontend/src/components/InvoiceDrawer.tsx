import { useEffect, useRef } from 'react';
import { useInvoice } from '../hooks/queries';
import { fmtDate, fmtMoney, fmtQty } from '../lib/format';
import { ErrorState, SkeletonRows } from './States';

/** Loads one company's invoice and requests dismissal on Escape, backdrop click or Close. */
export function InvoiceDrawer({ company, number, onClose }: { company: string; number: string; onClose: () => void }) {
  const q = useInvoice(company, number);
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    closeRef.current?.focus();
    const h = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [onClose]);
  const d = q.data;
  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-[#122744]/40" onClick={onClose}>
      <aside role="dialog" aria-modal="true" aria-label={`Invoice ${number}`} onClick={(e) => e.stopPropagation()}
        className="h-full w-full max-w-[720px] overflow-y-auto bg-page p-5 shadow-2xl">
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>
            <h2 className="!mb-1 text-lg">Invoice {number}</h2>
            <div className="sub">Invoice drill-down · {d?.company_name ?? company}</div>
          </div>
          <button ref={closeRef} className="btn" onClick={onClose} aria-label="Close invoice details">Close ✕</button>
        </div>
        {q.isLoading ? <SkeletonRows rows={6} /> : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : d && (
          <>
            <div className="panel mb-4 grid grid-cols-2 gap-3 text-[13px] max-sm:grid-cols-1">
              <div><div className="sub">Date</div>{fmtDate(d.date)}</div>
              <div><div className="sub">Customer</div>{d.customer} {d.intercompany && <span className="badge ml-1">Possible intercompany</span>}</div>
              <div><div className="sub">Type</div>{d.is_return ? <span className="pill pill-ret">Return</span> : <span className="pill">Sale</span>}</div>
              <div><div className="sub">Reference note</div>{d.note ?? '—'}</div>
              <div><div className="sub">Net sales</div><b>{fmtMoney(d.totals.net_sales)}</b></div>
              <div><div className="sub">Quantity</div>{fmtQty(d.totals.qty)}</div>
              <div><div className="sub">Cost</div>{d.totals.cost_data_status === 'incomplete' ? <span className="font-semibold text-[#9d6716]">Cost data incomplete</span> : fmtMoney(d.totals.cost)}</div>
            </div>
            <div className="panel !p-0">
              <div className="overflow-auto">
                <table className="w-full border-collapse">
                  <thead><tr><th className="th">Product</th><th className="th">Qty</th><th className="th">Taxable</th><th className="th">Cost</th><th className="th">Source</th></tr></thead>
                  <tbody>
                    {d.lines.map((l) => (
                      <tr key={l.id} className="align-top">
                        <td className="td !whitespace-normal">
                          <div className="max-w-[260px]">{l.product}</div>
                          <div className="sub">{[l.brand, l.category, l.department].filter(Boolean).join(' · ')}</div>
                          {l.so_reference && <div className="sub">SO: {l.so_reference}</div>}
                          {l.flags.map((f, i) => (
                            <div key={i} className={`mt-1 inline-block rounded px-1.5 py-0.5 text-[11px] ${f.severity === 'error' ? 'bg-err-bg text-err-text' : f.severity === 'warning' ? 'bg-badge-bg text-badge-text' : 'bg-info-bg text-info-text'}`} title={f.message}>⚑ {f.code}: {f.message}</div>
                          ))}
                        </td>
                        <td className="td">{fmtQty(l.qty)}</td>
                        <td className="td">{fmtMoney(l.taxable_amount)}</td>
                        <td className="td">{l.cost_status === 'missing' ? <span className="badge">Cost missing</span> : fmtMoney(l.cost)}</td>
                        <td className="td sub">{l.source_sheet} · row {l.source_row}<br />batch #{l.import_batch_id}
                          {l.company_profit_pct_source != null && <><br />Source profit % {l.company_profit_pct_source}</>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}
      </aside>
    </div>
  );
}
