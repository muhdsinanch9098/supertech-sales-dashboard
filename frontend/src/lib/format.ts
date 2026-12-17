const money = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const int = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });
const qty = new Intl.NumberFormat('en-US', { maximumFractionDigits: 3 });
const compact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 2 });

export const DASH = '—';
/** Formats AED to two decimals; missing amounts are shown as a dash rather than zero. */
export const fmtMoney = (v: number | null | undefined) => (v == null ? DASH : `AED ${money.format(v)}`);
/** Uses compact AED notation only for magnitudes of at least 100,000. */
export const fmtMoneyCompact = (v: number | null | undefined) =>
  v != null && Math.abs(v) >= 100000 ? `AED ${compact.format(v)}` : fmtMoney(v);
/** Rounds counts to whole numbers and uses a dash for missing values. */
export const fmtInt = (v: number | null | undefined) => (v == null ? DASH : int.format(v));
/** Shows up to three fractional units, or a dash for an unknown quantity. */
export const fmtQty = (v: number | null | undefined) => (v == null ? DASH : qty.format(v));
/** Expects a value already expressed as a percentage, not a fraction. */
export const fmtPct = (v: number | null | undefined) => (v == null ? DASH : `${v.toFixed(2)}%`);

/** Interprets YYYY-MM-DD at local midnight; returns null for missing or unparseable input. */
export function parseDate(s: string | null | undefined): Date | null {
  if (!s) return null;
  const d = new Date(s.length === 10 ? `${s}T00:00:00` : s);
  return Number.isNaN(d.getTime()) ? null : d;
}
/** Displays the local calendar date with an abbreviated English month, or a dash if unavailable. */
export function fmtDate(s: string | null | undefined): string {
  const d = parseDate(s);
  return d ? d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : DASH;
}
/** Includes local hours and minutes for import timestamps; invalid dates display as a dash. */
export function fmtDateTime(s: string | null | undefined): string {
  const d = parseDate(s);
  return d ? `${fmtDate(s)} ${d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}` : DASH;
}
/** Serializes local calendar fields to YYYY-MM-DD without converting to UTC. */
export function isoDate(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}
/** Offsets a valid ISO date by signed calendar days, not fixed 24-hour intervals. */
export function addDays(iso: string, n: number): string {
  const d = parseDate(iso)!; d.setDate(d.getDate() + n); return isoDate(d);
}
/** Displays workbook sizes using 1024-byte units labelled B, KB and MB. */
export function fmtBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1048576) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1048576).toFixed(1)} MB`;
}
