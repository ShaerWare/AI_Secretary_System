import { api } from "./client";

// ============== Types ==============

export type CatalogField =
  | "article"
  | "name"
  | "price"
  | "stock"
  | "unit"
  | "brand"
  | "category"
  | "lead_time";

export interface CatalogReport {
  imported: number;
  without_price: number;
  without_stock: number;
  headings: number;
  no_name: number;
  duplicates: number;
  examples: Record<"without_price" | "no_name" | "duplicates", { row: number; text: string }[]>;
}

export interface CatalogMapping {
  /** Zero-based; -1 — the file has no header row. */
  header_row: number;
  columns: Partial<Record<CatalogField, number>>;
  /** Titles of the chosen columns, to recognise them in the next file. */
  headers?: Partial<Record<CatalogField, string>>;
}

export interface ProductCatalog {
  id: number;
  name: string;
  collection_id: number;
  filename: string;
  currency: string;
  vat_add_percent: number;
  mapping: CatalogMapping;
  report: CatalogReport;
  can_edit?: boolean;
  created: string | null;
  updated: string | null;
}

export interface CatalogOffer {
  article: string | null;
  name: string;
  price: number | null;
  currency: string;
  /** null — the file says nothing about the stock. */
  in_stock: boolean | null;
  stock_qty: number | null;
}

export interface CatalogInspection {
  sheets: string[];
  sheet: string;
  total_rows: number;
  width: number;
  preview: { index: number; cells: string[] }[];
  mapping: CatalogMapping;
  warnings: string[];
  report: CatalogReport | null;
  sample: CatalogOffer[];
}

export interface CatalogOptions {
  name?: string;
  currency?: string;
  vat_add_percent?: number;
  sheet?: string;
  header_row?: number;
  columns?: Partial<Record<CatalogField, number>>;
  headers?: Partial<Record<CatalogField, string>>;
}

export interface TryKpResult {
  items: { sku: string | null; name: string; price: number; count: number; delivery?: string }[];
  flags: string[];
  total: number;
}

// ============== API ==============

const BASE = "/admin/procurement/catalogs";
const withOptions = (options: CatalogOptions) => ({ options: JSON.stringify(options) });

export const catalogsApi = {
  list: () => api.get<{ catalogs: ProductCatalog[]; currencies: string[] }>(BASE),

  inspect: (file: File, options: CatalogOptions) =>
    api.upload<CatalogInspection>(`${BASE}/inspect`, file, withOptions(options)),

  create: (file: File, options: CatalogOptions) =>
    api.upload<ProductCatalog>(BASE, file, withOptions(options)),

  replace: (id: number, file: File, options: CatalogOptions) =>
    api.upload<ProductCatalog>(`${BASE}/${id}/file`, file, withOptions(options)),

  remove: (id: number) => api.delete<{ status: string }>(`${BASE}/${id}`),

  search: (id: number, q: string) =>
    api.get<{ results: CatalogOffer[] }>(`${BASE}/${id}/search?q=${encodeURIComponent(q)}`),

  tryKp: (id: number, text: string) => api.post<TryKpResult>(`${BASE}/${id}/try-kp`, { text }),
};
