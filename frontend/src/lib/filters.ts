// Shared filter query params (see API contract). URL query string is the source of truth.
export const FILTER_KEYS = [
  'date_from', 'date_to', 'company', 'salesperson', 'customer_id', 'customer', 'product_id', 'product',
  'brand', 'category', 'line_type', 'intercompany', 'cost_status',
] as const;
export type FilterKey = (typeof FILTER_KEYS)[number];
export type Filters = Partial<Record<FilterKey, string>>;

export const FILTER_LABELS: Record<FilterKey, string> = {
  date_from: 'From', date_to: 'To', company: 'Company', salesperson: 'Salesperson', customer_id: 'Customer ID',
  customer: 'Customer', product_id: 'Product ID', product: 'Product', brand: 'Brand', category: 'Category',
  line_type: 'Type', intercompany: 'Intercompany', cost_status: 'Cost',
};

/** Reads only recognized, nonempty filters, leaving sort, search and pagination to the view. */
export function filtersFromSearch(sp: URLSearchParams): Filters {
  const f: Filters = {};
  for (const k of FILTER_KEYS) { const v = sp.get(k); if (v) f[k] = v; }
  return f;
}
/** Encodes parameters without a leading `?`, omitting empty strings and nullish values but retaining zero and false. */
export function toQueryString(extra: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(extra)) if (v !== undefined && v !== null && v !== '') sp.set(k, String(v));
  return sp.toString();
}

/** Maps an analytics key to its transaction filter, or no filter for an unknown dimension. */
export function drillFilter(dim: string, key: string): Filters {
  switch (dim) {
    case 'salespeople': return { salesperson: key };
    case 'products': return { product_id: key };
    case 'brands': return { brand: key };
    case 'customers': return { customer_id: key };
    case 'companies': return { company: key };
    default: return {};
  }
}
