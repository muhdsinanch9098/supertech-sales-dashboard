import { useDebouncedText } from '../hooks/useDebouncedText';
import { useFilterOptions } from '../hooks/queries';
import { useFilters } from '../hooks/useFilters';
import { FILTER_LABELS, type FilterKey } from '../lib/filters';
import { addDays, fmtDate } from '../lib/format';

/** Edits a substring filter without adding a browser history entry for every keystroke. */
function TextFilter({ label, param, placeholder }: { label: string; param: 'customer' | 'product'; placeholder: string }) {
  const { filters, update } = useFilters();
  const current = filters[param] ?? '';
  const [v, setV] = useDebouncedText(current, (x) => update({ [param]: x }));
  return (
    <input className="field min-w-[150px]" aria-label={label} placeholder={placeholder} value={v} onChange={(e) => setV(e.target.value)} />
  );
}

/** Limits visible controls via `show`; hidden filters still apply and can be removed. */
export function FilterBar({ show = ['date', 'company', 'salesperson', 'brand', 'customer', 'product'] }: { show?: string[] }) {
  const { filters, update, clear } = useFilters();
  const { data: opt } = useFilterOptions();
  const max = opt?.date_max ?? null;
  const min = opt?.date_min ?? null;
  const preset = (() => {
    if (!filters.date_from && !filters.date_to) return 'all';
    if (max && filters.date_to === max) {
      if (filters.date_from === addDays(max, -6)) return '7';
      if (filters.date_from === addDays(max, -13)) return '14';
    }
    return 'custom';
  })();
  const setPreset = (p: string) => {
    if (p === 'all') update({ date_from: null, date_to: null });
    else if (p === '7' && max) update({ date_from: addDays(max, -6), date_to: max });
    else if (p === '14' && max) update({ date_from: addDays(max, -13), date_to: max });
    else if (p === 'custom') update({ date_from: filters.date_from ?? min ?? '', date_to: filters.date_to ?? max ?? '' });
  };
  const has = Object.keys(filters).length > 0;
  return (
    <div className="mb-4">
      <div className="mb-3 flex flex-wrap items-center gap-3" role="search" aria-label="Filters">
        {show.includes('date') && (
          <>
            <select className="field" aria-label="Period" value={preset} onChange={(e) => setPreset(e.target.value)} disabled={!max}>
              <option value="all">All imported data</option>
              <option value="7">Latest 7 days of data</option>
              <option value="14">Latest 14 days of data</option>
              <option value="custom">Custom range</option>
            </select>
            {preset === 'custom' && (
              <>
                <input type="date" className="field" aria-label="From date" value={filters.date_from ?? ''} min={min ?? undefined} max={max ?? undefined} onChange={(e) => update({ date_from: e.target.value })} />
                <input type="date" className="field" aria-label="To date" value={filters.date_to ?? ''} min={min ?? undefined} max={max ?? undefined} onChange={(e) => update({ date_to: e.target.value })} />
              </>
            )}
          </>
        )}
        {show.includes('company') && (
          <select className="field" aria-label="Company" value={filters.company ?? ''} onChange={(e) => update({ company: e.target.value })}>
            <option value="">All available companies</option>
            {opt?.companies.filter((c) => c.detail_status === 'complete').map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
          </select>
        )}
        {show.includes('salesperson') && (
          <select className="field" aria-label="Salesperson" value={filters.salesperson ?? ''} onChange={(e) => update({ salesperson: e.target.value })}>
            <option value="">All salespeople</option>
            {opt?.salespeople.map((s) => <option key={s.key} value={s.key}>{s.is_store ? `${s.display} (not an individual)` : s.display}</option>)}
          </select>
        )}
        {show.includes('brand') && (
          <select className="field" aria-label="Brand" value={filters.brand ?? ''} onChange={(e) => update({ brand: e.target.value })}>
            <option value="">All brands</option>
            {opt?.brands.map((b) => <option key={b} value={b}>{b}</option>)}
          </select>
        )}
        {show.includes('customer') && <TextFilter label="Customer contains" param="customer" placeholder="Customer…" />}
        {show.includes('product') && <TextFilter label="Product contains" param="product" placeholder="Product…" />}
        {has && <button className="btn" onClick={clear}>Clear filters</button>}
      </div>
      <ActiveFilters />
    </div>
  );
}

/** Shows removable URL filters, falling back to raw values when labels are unavailable. */
export function ActiveFilters() {
  const { filters, remove, clear } = useFilters();
  const { data: opt } = useFilterOptions();
  const entries = Object.entries(filters) as [FilterKey, string][];
  const show = (k: FilterKey, v: string): string => {
    if (k === 'date_from' || k === 'date_to') return fmtDate(v);
    if (k === 'company') return v.split(',').map((c) => opt?.companies.find((x) => x.code === c)?.name ?? c).join(', ');
    if (k === 'salesperson') return opt?.salespeople.find((s) => s.key === v)?.display ?? v;
    return v;
  };
  return (
    <div className="flex flex-wrap items-center gap-2" aria-live="polite" aria-label="Active filters">
      <span className="sub">Active filters:</span>
      {entries.length === 0 && <span className="sub">None – showing all imported data</span>}
      {entries.map(([k, v]) => (
        <span key={k} className="inline-flex items-center gap-1 rounded-full border border-line-input bg-white py-1 pl-3 pr-1 text-xs text-ink-soft">
          <span className="text-ink-muted">{FILTER_LABELS[k]}:</span> <b className="font-semibold">{show(k, v)}</b>
          <button className="flex h-5 w-5 items-center justify-center rounded-full border-0 bg-transparent text-ink-muted hover:bg-thead" aria-label={`Remove filter ${FILTER_LABELS[k]}`} onClick={() => remove(k)}>×</button>
        </span>
      ))}
      {entries.length > 1 && <button className="link text-xs" onClick={clear}>Clear all</button>}
    </div>
  );
}
