import { Fragment, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ApiError, api } from '../api/client';
import type { ImportBatch, OverlapInfo, Severity, SheetPreview } from '../api/types';
import { useFilterOptions, useImportPreview, useImportValidation } from '../hooks/queries';
import { fmtBytes, fmtDate, fmtDateTime, fmtInt } from '../lib/format';
import { Pagination } from './Pagination';
import { ErrorState, Panel, SkeletonRows } from './States';

/** Presents previewed batches as awaiting confirmation, distinct from completed imports. */
export function StatusPill({ status }: { status: ImportBatch['status'] }) {
  const cls = status === 'confirmed' ? '' : status === 'previewed' ? 'pill-info' : status === 'failed' ? 'pill-err' : 'pill-ret';
  const label = { confirmed: 'Confirmed', previewed: 'Awaiting confirmation', cancelled: 'Cancelled', failed: 'Failed' }[status];
  return <span className={`pill ${cls}`}>{label}</span>;
}

const SEV_CLS: Record<Severity, string> = { error: 'pill-err', warning: 'pill-ret', info: 'pill-info' };
export const SeverityPill = ({ s }: { s: Severity }) => <span className={`pill ${SEV_CLS[s]}`}>{s}</span>;

/** Shows workbook sheet metadata with at most one sample expanded at a time. */
function SheetsTable({ sheets }: { sheets: SheetPreview[] }) {
  const opt = useFilterOptions();
  const [open, setOpen] = useState<string | null>(null);
  const incomplete = opt.data?.companies.filter((c) => c.detail_status === 'incomplete') ?? [];
  return (
    <Panel title="Sheet preview" sub="what will be imported">
      <div className="overflow-auto">
        <table className="w-full border-collapse">
          <thead><tr><th className="th">Sheet</th><th className="th">Role</th><th className="th">Company</th><th className="th text-right">Records</th><th className="th">Date range</th><th className="th">Columns</th><th className="th" /></tr></thead>
          <tbody>
            {sheets.map((s) => (
              <Fragment key={s.name}>
                <tr>
                  <td className="td font-semibold">{s.name}</td>
                  <td className="td"><span className={`pill ${s.role === 'transactions' ? '' : 'pill-info'}`}>{s.role === 'transactions' ? 'Transactions – imported' : s.role === 'summary' ? 'Summary – not imported' : 'Ignored'}</span></td>
                  <td className="td">{s.company_code ?? '—'} {s.company_status === 'incomplete' && <span className="badge">Incomplete</span>}</td>
                  <td className="td text-right">{fmtInt(s.rows)}</td>
                  <td className="td">{s.date_min ? `${fmtDate(s.date_min)} – ${fmtDate(s.date_max)}` : '—'}</td>
                  <td className="td">{s.columns.length} found{s.missing_columns.length > 0 && <span className="pill pill-err ml-2">Missing: {s.missing_columns.join(', ')}</span>}</td>
                  <td className="td">{s.sample_rows.length > 0 && <button className="link" aria-expanded={open === s.name} onClick={() => setOpen(open === s.name ? null : s.name)}>{open === s.name ? 'Hide sample' : 'Show sample'}</button>}</td>
                </tr>
                {open === s.name && (
                  <tr><td colSpan={7} className="td !whitespace-normal bg-[#fafcff]">
                    <div className="overflow-auto">
                      <table className="w-full border-collapse text-xs">
                        <thead><tr><th className="th">Row</th>{s.columns.map((c) => <th key={c} className="th">{c}</th>)}</tr></thead>
                        <tbody>{s.sample_rows.map((r) => (
                          <tr key={r.row}><td className="td">{r.row}</td>{s.columns.map((c) => <td key={c} className="td max-w-[220px] truncate">{String(r.values[c] ?? '')}</td>)}</tr>
                        ))}</tbody>
                      </table>
                    </div>
                  </td></tr>
                )}
              </Fragment>
            ))}
            {incomplete.map((c) => (
              <tr key={c.code}><td className="td font-semibold">{c.name}</td><td className="td" colSpan={6}><span className="badge">Incomplete – no confirmed detailed source</span> <span className="sub">No transactions can be imported for this company yet.</span></td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

/** Pages through individual validation issues belonging to one batch and issue code. */
function IssueList({ id, code }: { id: number; code: string }) {
  const [page, setPage] = useState(1);
  const q = useImportValidation(id, { code, page, page_size: 10 });
  if (q.isLoading) return <SkeletonRows rows={3} />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  return (
    <div>
      <div className="overflow-auto">
        <table className="w-full border-collapse text-xs">
          <thead><tr><th className="th">Sheet</th><th className="th">Row</th><th className="th">Field</th><th className="th">Value</th><th className="th">Message</th></tr></thead>
          <tbody>{q.data?.items.map((i) => (
            <tr key={i.id}><td className="td">{i.sheet ?? '—'}</td><td className="td">{i.source_row ?? '—'}</td><td className="td">{i.field ?? '—'}</td><td className="td max-w-[200px] truncate">{i.value ?? '—'}</td><td className="td !whitespace-normal">{i.message}</td></tr>
          ))}</tbody>
        </table>
      </div>
      {q.data && <Pagination page={page} pageSize={10} total={q.data.total} onPage={setPage} />}
    </div>
  );
}

/** Filters issue counts by severity and loads row details only for the expanded group. */
function ValidationSummary({ id }: { id: number }) {
  const q = useImportValidation(id, { page: 1, page_size: 1 });
  const [sev, setSev] = useState<Severity | 'all'>('all');
  const [open, setOpen] = useState<string | null>(null);
  const counts = q.data?.counts;
  const groups = (counts?.by_code ?? []).filter((g) => sev === 'all' || g.severity === sev);
  return (
    <Panel title="Validation results" sub="data-quality checks">
      {q.isLoading ? <SkeletonRows rows={4} /> : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : (
        <>
          <div className="mb-3 flex flex-wrap gap-2" role="group" aria-label="Filter by severity">
            {(['all', 'error', 'warning', 'info'] as const).map((s) => (
              <button key={s} aria-pressed={sev === s} className={`btn !py-1.5 ${sev === s ? 'btn-primary' : ''}`} onClick={() => setSev(s)}>
                {s === 'all' ? 'All' : s[0].toUpperCase() + s.slice(1)}{s !== 'all' && ` (${counts?.by_severity[s] ?? 0})`}
              </button>
            ))}
          </div>
          {groups.length === 0 && <p className="sub">No validation issues of this kind. ✓</p>}
          {groups.map((g) => (
            <div key={g.code} className="row !block">
              <div className="flex items-center justify-between gap-3">
                <div className="min-w-0"><SeverityPill s={g.severity} /> <b className="ml-1">{g.code}</b> <span className="sub">× {g.count.toLocaleString('en-US')}</span>
                  <div className="sub mt-1">{g.example}</div></div>
                <button className="link" aria-expanded={open === g.code} onClick={() => setOpen(open === g.code ? null : g.code)}>{open === g.code ? 'Hide rows' : 'Show rows'}</button>
              </div>
              {open === g.code && <div className="mt-3"><IssueList id={id} code={g.code} /></div>}
            </div>
          ))}
        </>
      )}
    </Panel>
  );
}

/** Requires review acknowledgement and, for overlapping data, an explicit choice before confirming. */
function ConfirmPanel({ batch }: { batch: ImportBatch }) {
  const qc = useQueryClient();
  const [choice, setChoice] = useState<'' | 'skip_existing' | 'cancel'>('');
  const [ack, setAck] = useState(false);
  const [overlap, setOverlap] = useState<OverlapInfo | null>(batch.overlap);
  const [message, setMessage] = useState<{ kind: 'error' | 'info'; text: string[] } | null>(null);
  const refresh = () => { void qc.invalidateQueries({ queryKey: ['import-preview', batch.id] }); void qc.invalidateQueries({ queryKey: ['import-history'] }); void qc.invalidateQueries(); };

  const confirm = useMutation({
    mutationFn: () => api.post<ImportBatch>(`/imports/${batch.id}/confirm`, { overlap_mode: overlap ? 'skip_existing' : undefined, acknowledge_warnings: ack }),
    onSuccess: () => { setMessage(null); refresh(); },
    onError: (e) => {
      if (e instanceof ApiError) {
        const d = e.detail as { code?: string; overlap?: OverlapInfo; errors?: string[] } | undefined;
        if (d?.code === 'overlap_confirmation_required') { setOverlap(d.overlap ?? null); setMessage({ kind: 'error', text: ['This file overlaps data that is already imported. Choose how to proceed below.'] }); return; }
        if (d?.code === 'warnings_not_acknowledged') { setMessage({ kind: 'error', text: ['Please confirm that you have reviewed the validation warnings.'] }); return; }
        if (d?.code === 'blocking_errors') { setMessage({ kind: 'error', text: d.errors?.length ? d.errors : ['The file has blocking errors and cannot be imported.'] }); return; }
        setMessage({ kind: 'error', text: [e.message] });
      } else setMessage({ kind: 'error', text: ['Import failed. Please try again.'] });
    },
  });
  const cancel = useMutation({
    mutationFn: () => api.post<ImportBatch>(`/imports/${batch.id}/cancel`),
    onSuccess: () => { setMessage({ kind: 'info', text: ['Import cancelled. No data was changed.'] }); refresh(); },
    onError: () => setMessage({ kind: 'error', text: ['Could not cancel the import.'] }),
  });

  const needsChoice = !!overlap;
  const canConfirm = batch.can_confirm && ack && (!needsChoice || choice === 'skip_existing');
  const busy = confirm.isPending || cancel.isPending;
  return (
    <Panel title="Confirm import">
      {message && <div className={`alert ${message.kind === 'error' ? 'alert-error' : 'alert-info'}`} role="alert">{message.text.map((t, i) => <div key={i}>{t}</div>)}</div>}
      {batch.blocking_errors.length > 0 && (
        <div className="alert alert-error" role="alert"><b>This file cannot be imported:</b><ul className="m-0 mt-1 list-disc pl-5">{batch.blocking_errors.map((e) => <li key={e}>{e}</li>)}</ul></div>
      )}
      {needsChoice && overlap && (
        <fieldset className="mb-4 rounded-lg border border-warn-border bg-warn-bg p-3 text-[13px] text-warn-text">
          <legend className="px-1 font-bold">Overlapping data detected</legend>
          <ul className="m-0 mb-2 list-disc pl-5">
            {overlap.companies.map((c) => <li key={c.code}>{c.name}: {fmtInt(c.matching_existing_lines)} lines already exist, {fmtInt(c.existing_lines_in_range)} existing lines fall in this date range.</li>)}
          </ul>
          <label className="mb-1 flex items-start gap-2"><input type="radio" name="ov" checked={choice === 'skip_existing'} onChange={() => setChoice('skip_existing')} /> <span><b>Skip lines that already exist</b> (no data deleted)</span></label>
          <label className="flex items-start gap-2"><input type="radio" name="ov" checked={choice === 'cancel'} onChange={() => setChoice('cancel')} /> <span>Cancel this import</span></label>
        </fieldset>
      )}
      <label className="mb-4 flex items-start gap-2 text-[13px]">
        <input type="checkbox" className="mt-0.5" checked={ack} onChange={(e) => setAck(e.target.checked)} /> I have reviewed the validation warnings.
      </label>
      <div className="flex flex-wrap gap-2">
        {choice === 'cancel' && needsChoice ? (
          <button className="btn btn-primary" disabled={busy} onClick={() => cancel.mutate()}>Cancel import</button>
        ) : (
          <button className="btn btn-primary" disabled={!canConfirm || busy} onClick={() => confirm.mutate()}>{confirm.isPending ? 'Importing…' : 'Confirm import'}</button>
        )}
        {!(choice === 'cancel' && needsChoice) && <button className="btn" disabled={busy} onClick={() => cancel.mutate()}>Cancel</button>}
      </div>
      {needsChoice && choice === '' && <p className="sub mt-2">Select how to handle the overlap to continue.</p>}
    </Panel>
  );
}

/** Shows preview and validation for any batch, but offers confirmation only while previewed. */
export function ImportReview({ id }: { id: number }) {
  const prev = useImportPreview(id);
  if (prev.isLoading) return <Panel title="Loading import"><SkeletonRows rows={6} /></Panel>;
  if (prev.isError || !prev.data) return <ErrorState error={prev.error} onRetry={() => prev.refetch()} />;
  const { batch, sheets } = prev.data;
  return (
    <div className="space-y-4">
      <Panel title={batch.filename} actions={<StatusPill status={batch.status} />}>
        <dl className="m-0 grid grid-cols-4 gap-3 text-[13px] max-md:grid-cols-2">
          <div><dt className="sub">Uploaded</dt><dd className="m-0">{fmtDateTime(batch.created_at)}<div className="sub">{batch.uploaded_by}</div></dd></div>
          <div><dt className="sub">File</dt><dd className="m-0">{fmtBytes(batch.size_bytes)}<div className="sub" title={batch.sha256}>SHA-256 {batch.sha256.slice(0, 12)}…</div></dd></div>
          <div><dt className="sub">Date range</dt><dd className="m-0">{batch.date_min ? `${fmtDate(batch.date_min)} – ${fmtDate(batch.date_max)}` : '—'}</dd></div>
          <div><dt className="sub">Records</dt><dd className="m-0">{fmtInt(batch.rows_total)} read{batch.status === 'confirmed' && <> · {fmtInt(batch.rows_imported)} imported · {fmtInt(batch.rows_skipped_existing)} skipped · {fmtInt(batch.rows_rejected)} rejected</>}</dd></div>
        </dl>
        <div className="mt-3 flex flex-wrap gap-2 text-xs">
          <span className="pill pill-err">{batch.issue_counts.error} errors</span><span className="pill pill-ret">{batch.issue_counts.warning} warnings</span><span className="pill pill-info">{batch.issue_counts.info} notes</span>
        </div>
      </Panel>

      {batch.status === 'confirmed' && (
        <div className="alert alert-info" role="status" aria-live="polite">
          <b>Import complete.</b> {fmtInt(batch.rows_imported)} lines imported, {fmtInt(batch.rows_skipped_existing)} skipped (already existed), {fmtInt(batch.rows_rejected)} rejected.{' '}
          <Link to="/" className="link">View dashboard →</Link>
        </div>
      )}
      {batch.status === 'cancelled' && <div className="alert" role="status">This import was cancelled. No data was changed.</div>}
      {batch.status === 'failed' && <div className="alert alert-error" role="alert">This import failed and no data was saved.</div>}

      <SheetsTable sheets={sheets} />
      <ValidationSummary id={id} />
      {batch.status === 'previewed' && <ConfirmPanel batch={batch} />}
    </div>
  );
}
