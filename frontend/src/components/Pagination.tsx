/** Controlled, one-based pager; page-size selection appears only when its callback is supplied. */
export function Pagination({ page, pageSize, total, onPage, onPageSize, sizes = [25, 50, 100, 200] }: {
  page: number; pageSize: number; total: number; onPage: (p: number) => void; onPageSize?: (s: number) => void; sizes?: number[];
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <nav className="mt-3 flex flex-wrap items-center justify-between gap-2" aria-label="Pagination">
      <span className="sub" aria-live="polite">Page {page} of {pages} · {total.toLocaleString('en-US')} rows</span>
      <div className="flex items-center gap-2">
        {onPageSize && (
          <label className="sub flex items-center gap-1">Rows
            <select className="field !py-1.5" value={pageSize} onChange={(e) => onPageSize(Number(e.target.value))}>
              {sizes.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </label>
        )}
        <button className="btn" disabled={page <= 1} onClick={() => onPage(page - 1)}>‹ Prev</button>
        <button className="btn" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next ›</button>
      </div>
    </nav>
  );
}
