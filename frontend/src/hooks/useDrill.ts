import { useNavigate } from 'react-router-dom';
import { useFilters } from './useFilters';
import { toQueryString } from '../lib/filters';

/** Navigate to the transaction explorer with the current filters plus a drill-down patch. */
export function useDrill() {
  const nav = useNavigate();
  const { filters } = useFilters();
  return (patch: Record<string, string>) => nav(`/transactions?${toQueryString({ ...filters, ...patch })}`);
}
