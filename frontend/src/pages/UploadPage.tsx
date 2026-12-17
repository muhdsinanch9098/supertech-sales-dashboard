import { useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ApiError, api } from '../api/client';
import type { ImportBatch } from '../api/types';
import { ImportReview } from '../components/ImportReview';
import { Panel } from '../components/States';

/** Uploads an XLSX for preview and switches to its review URL without confirming the import. */
export function UploadPage() {
  const [sp] = useSearchParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const batchId = sp.get('batch') ? Number(sp.get('batch')) : null;
  const inputRef = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const [name, setName] = useState('No file selected');
  const [error, setError] = useState<string | null>(null);

  const upload = useMutation({
    mutationFn: (file: File) => { const fd = new FormData(); fd.append('file', file); return api.upload<ImportBatch>('/imports/upload', fd); },
    onSuccess: (b) => { void qc.invalidateQueries({ queryKey: ['import-history'] }); nav(`/upload?batch=${b.id}`); },
    onError: (e) => setError(e instanceof ApiError ? e.message : 'Upload failed. Please try again.'),
  });

  const pick = (file: File | undefined) => {
    setError(null);
    if (!file) return;
    setName(file.name);
    if (!/\.xlsx$/i.test(file.name)) { setError('Please select an Excel workbook in .xlsx format. Other formats (including .xls) are not supported.'); return; }
    upload.mutate(file);
  };

  if (batchId) {
    return (
      <div>
        <div className="mb-4"><button className="btn" onClick={() => nav('/upload')}>← Upload another file</button></div>
        <ImportReview id={batchId} />
      </div>
    );
  }
  return (
    <Panel title="Import Excel sales workbook">
      <p className="sub mb-3">Choose a .xlsx workbook. It is uploaded to the server, validated and previewed first – nothing is saved until you confirm.</p>
      <div
        className={`my-4 rounded-card border-2 border-dashed border-[#aac4ea] px-5 py-11 text-center ${drag ? 'bg-[#eaf2ff]' : 'bg-[#f7faff]'}`}
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files[0]); }}
      >
        <strong className="mb-4 block text-lg">⇧ Drag your Excel report here</strong>
        <button className="btn btn-primary" onClick={() => inputRef.current?.click()} disabled={upload.isPending}>{upload.isPending ? 'Uploading…' : 'Choose file'}</button>
        <input ref={inputRef} type="file" accept=".xlsx" className="hidden" aria-label="Choose Excel file" onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ''; }} />
        <p className="sub mt-3" aria-live="polite">{upload.isPending ? `Uploading ${name}…` : name}</p>
      </div>
      {error && <div className="alert alert-error" role="alert">{error}</div>}
      <h2>Import workflow</h2>
      {['Preview sheets, columns, date range and record counts', 'Review validation: missing costs, returns, duplicates, overlaps, possible intercompany', 'Explicitly confirm how overlapping uploads are handled', 'Import is saved with history and an audit trail'].map((t, i) => (
        <div key={t} className="row">{i + 1}. {t}</div>
      ))}
    </Panel>
  );
}
