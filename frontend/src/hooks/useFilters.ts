import { useCallback, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { FILTER_KEYS, type FilterKey, type Filters, filtersFromSearch } from '../lib/filters';

/** Reads shareable filters from the URL. Updates preserve unrelated parameters and reset pagination by default. */
export function useFilters() {
  const [sp, setSp] = useSearchParams();
  const filters = useMemo(() => filtersFromSearch(sp), [sp]);

  const update = useCallback(
    (patch: Record<string, string | number | null | undefined>, opts: { resetPage?: boolean } = { resetPage: true }) => {
      setSp((prev) => {
        const next = new URLSearchParams(prev);
        for (const [k, v] of Object.entries(patch)) {
          if (v === null || v === undefined || v === '') next.delete(k); else next.set(k, String(v));
        }
        if (opts.resetPage !== false && !('page' in patch) && !('offset' in patch)) { next.delete('page'); next.delete('offset'); }
        return next;
      }, { replace: false });
    },
    [setSp],
  );
  const remove = useCallback((k: FilterKey) => update({ [k]: null }), [update]);
  const clear = useCallback(() => {
    setSp((prev) => {
      const next = new URLSearchParams(prev);
      FILTER_KEYS.forEach((k) => next.delete(k));
      next.delete('page'); next.delete('offset');
      return next;
    });
  }, [setSp]);
  const get = (k: string) => sp.get(k) ?? '';
  return { filters: filters as Filters, sp, update, remove, clear, get };
}
