import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ApiError } from '../api/client';

/** Decorative placeholder; the containing loading region supplies accessible status text. */
export function Skeleton({ className = 'h-4 w-full' }: { className?: string }) {
  return <div className={`skeleton ${className}`} aria-hidden="true" />;
}

/** Announces a single loading status for the entire set of placeholder rows. */
export function SkeletonRows({ rows = 5 }: { rows?: number }) {
  return (
    <div role="status" aria-live="polite" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="row"><Skeleton className="h-4 w-1/2" /><Skeleton className="h-4 w-1/5" /></div>
      ))}
    </div>
  );
}

/** Pairs an empty-result heading with optional explanation and recovery action. */
export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="rounded-xl border-2 border-dashed border-[#aac4ea] bg-[#f7faff] px-5 py-10 text-center">
      <p className="mb-1 text-base font-bold">{title}</p>
      {children && <p className="sub mb-3">{children}</p>}
      {action}
    </div>
  );
}

/** Directs users to their first import, rather than suggesting they change filters. */
export function NoDataYet() {
  return (
    <EmptyState
      title="No data imported yet"
      action={<Link to="/upload" className="btn btn-primary">Go to Upload Reports</Link>}
    >
      Import a sales workbook to see figures here.
    </EmptyState>
  );
}

/** Shows an API error's message or a generic fallback, with retry only when supported. */
export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof ApiError ? error.message : 'Something went wrong while loading this data.';
  return (
    <div className="alert alert-error flex items-center justify-between gap-3" role="alert">
      <span>{msg}</span>
      {onRetry && <button className="btn" onClick={onRetry}>Retry</button>}
    </div>
  );
}

/** Groups content under a section heading, keeping optional actions in the header. */
export function Panel({ title, sub, actions, children, className = '' }: {
  title: string; sub?: string; actions?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section className={`panel min-w-0 ${className}`}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="!mb-0">{title}{sub && <span className="sub ml-1 font-normal">· {sub}</span>}</h2>
        {actions}
      </div>
      {children}
    </section>
  );
}
