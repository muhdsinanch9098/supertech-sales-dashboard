import { exportHref } from '../components/ExportLinks';
import { FilterBar } from '../components/FilterBar';
import { ErrorState, NoDataYet, Panel, SkeletonRows } from '../components/States';
import { useFilterOptions, useReportCatalog } from '../hooks/queries';
import { useFilters } from '../hooks/useFilters';
import { toQueryString } from '../lib/filters';

/** Builds individual and bundled report downloads from the active URL filters. */
export function ReportsPage() {
  const { filters } = useFilters();
  const cat = useReportCatalog();
  const opt = useFilterOptions();
  return (
    <div>
      <FilterBar />
      <div className="alert alert-info">Exports respect the filters above. Text cells starting with =, +, - or @ are neutralised to prevent spreadsheet formula injection.</div>
      <Panel title="Available reports" actions={
        <div className="flex flex-wrap gap-2">
          <a className="btn btn-primary no-underline" href={`/api/reports/consolidated.xlsx?${toQueryString(filters)}`} download>
            Download consolidated workbook
          </a>
          <a className="btn no-underline" href={`/api/reports/bundle.zip?${toQueryString(filters)}`} download>
            Separate files (ZIP)
          </a>
        </div>
      }>
        {opt.data && !opt.data.date_min ? <NoDataYet /> : cat.isLoading ? <SkeletonRows rows={6} /> : cat.isError ? <ErrorState error={cat.error} onRetry={() => cat.refetch()} /> : (
          <ul className="m-0 list-none p-0">
            {cat.data?.map((r) => (
              <li key={r.kind} className="row flex-wrap">
                <div className="min-w-[220px] flex-1"><b>{r.title}</b><div className="sub">{r.description}</div></div>
                <div className="flex gap-2">
                  <a className="btn btn-primary no-underline" href={exportHref(r.kind, 'csv', filters)} download aria-label={`Download ${r.title} as CSV`}>↓ CSV</a>
                  <a className="btn btn-primary no-underline" href={exportHref(r.kind, 'xlsx', filters)} download aria-label={`Download ${r.title} as Excel`}>↓ Excel</a>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}
