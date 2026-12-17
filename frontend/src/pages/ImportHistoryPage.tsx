import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ImportReview, StatusPill } from '../components/ImportReview';
import { Pagination } from '../components/Pagination';
import { EmptyState, ErrorState, Panel, SkeletonRows } from '../components/States';
import { useImportHistory } from '../hooks/queries';
import { fmtDate, fmtDateTime, fmtInt } from '../lib/format';

/** Lists workbook batches in pages; selecting a batch opens its persistent review URL. */
export function ImportHistoryPage() {
  const nav = useNavigate();
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(25);
  const q = useImportHistory(page, size);
  return (
    <Panel title="Import history" actions={<Link to="/upload" className="btn btn-primary no-underline">⇧ Upload report</Link>}>
      {q.isLoading ? <SkeletonRows rows={5} /> : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> :
        q.data && q.data.items.length === 0 ? <EmptyState title="No imports yet" action={<Link to="/upload" className="btn btn-primary">Go to Upload Reports</Link>}>Uploaded workbooks and their results will be listed here.</EmptyState> : (
          <>
            <div className="overflow-auto">
              <table className="w-full border-collapse">
                <thead><tr><th className="th">File</th><th className="th">Status</th><th className="th">Uploaded</th><th className="th">By</th><th className="th">Data range</th><th className="th text-right">Read</th><th className="th text-right">Imported</th><th className="th text-right">Skipped</th><th className="th text-right">Rejected</th><th className="th">Issues</th></tr></thead>
                <tbody>
                  {q.data?.items.map((b) => (
                    <tr key={b.id} className="cursor-pointer hover:bg-thead" tabIndex={0} onClick={() => nav(`/imports/${b.id}`)} onKeyDown={(e) => { if (e.key === 'Enter') nav(`/imports/${b.id}`); }} aria-label={`Open import ${b.filename}`}>
                      <td className="td"><span className="link">{b.filename}</span></td>
                      <td className="td"><StatusPill status={b.status} /></td>
                      <td className="td">{fmtDateTime(b.created_at)}</td>
                      <td className="td">{b.confirmed_by ?? b.uploaded_by}</td>
                      <td className="td">{b.date_min ? `${fmtDate(b.date_min)} – ${fmtDate(b.date_max)}` : '—'}</td>
                      <td className="td text-right">{fmtInt(b.rows_total)}</td>
                      <td className="td text-right">{fmtInt(b.rows_imported)}</td>
                      <td className="td text-right">{fmtInt(b.rows_skipped_existing)}</td>
                      <td className="td text-right">{fmtInt(b.rows_rejected)}</td>
                      <td className="td"><span className="pill pill-err">{b.issue_counts.error}</span> <span className="pill pill-ret">{b.issue_counts.warning}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {q.data && <Pagination page={page} pageSize={size} total={q.data.total} onPage={setPage} onPageSize={(s) => { setSize(s); setPage(1); }} sizes={[10, 25, 50]} />}
          </>
        )}
    </Panel>
  );
}

/** Reopens the batch review from the history route's ID. */
export function ImportDetailPage() {
  const { id } = useParams();
  const nav = useNavigate();
  return (
    <div>
      <div className="mb-4"><button className="btn" onClick={() => nav('/imports')}>← Import history</button></div>
      <ImportReview id={Number(id)} />
    </div>
  );
}
