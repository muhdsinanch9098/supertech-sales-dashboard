import type { AnalyticsDim, AnalyticsItem } from '../api/types';
import { fmtMoney } from '../lib/format';

/** Distinguishes store accounts from individual salespeople in the selectable label. */
export function itemLabel(it: AnalyticsItem): string {
  return it.is_store ? `${it.label} (Store – not an individual)` : it.label;
}

/** Preserves server ranking and returns the selected item, not its displayed rank, to the caller. */
export function RankList({ items, onSelect, names }: {
  dim?: AnalyticsDim; items: AnalyticsItem[]; onSelect: (it: AnalyticsItem) => void; names?: Record<string, string>;
}) {
  const max = Math.max(1, ...items.map((i) => Math.abs(i.net_sales)));
  return (
    <ol className="m-0 list-none p-0">
      {items.map((it, i) => (
        <li key={it.key} className="row">
          <div className="min-w-0 flex-1">
            <button className="link max-w-full truncate" onClick={() => onSelect(it)} title="Show invoice lines">
              {i + 1}. {itemLabel(it)}
            </button>
            {it.is_store && <span className="badge ml-2">Store</span>}
            <div className="meter" aria-hidden="true"><span style={{ width: `${Math.max(2, (Math.abs(it.net_sales) / max) * 100)}%` }} /></div>
            {names && Object.keys(it.by_company).length > 1 && (
              <div className="sub mt-1">{Object.entries(it.by_company).map(([c, v]) => `${names[c] ?? c} ${fmtMoney(v)}`).join(' · ')}</div>
            )}
          </div>
          <b className="whitespace-nowrap">{fmtMoney(it.net_sales)}</b>
        </li>
      ))}
    </ol>
  );
}
