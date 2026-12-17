import type { Filters } from '../lib/filters';
import { toQueryString } from '../lib/filters';

/** Builds a download URL; view parameters override filters, but the explicit format always wins. */
export function exportHref(kind: string, format: 'csv' | 'xlsx', filters: Filters, extra: Record<string, string | undefined> = {}) {
  return `/api/reports/${kind}/export?${toQueryString({ ...filters, ...extra, format })}`;
}

/** Offers CSV and Excel downloads for the same filtered report. */
export function ExportLinks({ kind, filters, extra }: { kind: string; filters: Filters; extra?: Record<string, string | undefined> }) {
  return (
    <div className="flex gap-2">
      <a className="btn btn-primary no-underline" href={exportHref(kind, 'csv', filters, extra)} download>↓ Export CSV</a>
      <a className="btn btn-primary no-underline" href={exportHref(kind, 'xlsx', filters, extra)} download>↓ Export Excel</a>
    </div>
  );
}
