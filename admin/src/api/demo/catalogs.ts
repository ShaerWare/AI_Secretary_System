import type { DemoRoute } from "./types";
import { minutesAgo } from "./store";
import type {
  CatalogInspection,
  CatalogOffer,
  CatalogOptions,
  CatalogReport,
  ProductCatalog,
} from "../catalogs";

const offers: CatalogOffer[] = [
  {
    article: "ST-120",
    name: "Стол письменный 120 см",
    price: 12500,
    currency: "RUB",
    in_stock: true,
    stock_qty: 4,
  },
  {
    article: "KR-3",
    name: "Кресло офисное «Комфорт»",
    price: 9900,
    currency: "RUB",
    in_stock: null,
    stock_qty: null,
  },
  {
    article: "DV-1",
    name: "Диван угловой серый",
    price: null,
    currency: "RUB",
    in_stock: true,
    stock_qty: 2,
  },
];

const report: CatalogReport = {
  imported: 3,
  without_price: 1,
  without_stock: 1,
  headings: 0,
  no_name: 0,
  duplicates: 0,
  examples: {
    without_price: [{ row: 4, text: "Диван угловой серый: «по запросу»" }],
    no_name: [],
    duplicates: [],
  },
};

const mapping = { header_row: 0, columns: { article: 0, name: 1, price: 2, stock: 3 } };

let catalogs: ProductCatalog[] = [
  {
    id: 1,
    name: "Мебель, розница",
    collection_id: 901,
    filename: "price-mebel.xlsx",
    currency: "RUB",
    vat_add_percent: 0,
    mapping,
    report,
    can_edit: true,
    created: minutesAgo(60 * 24),
    updated: minutesAgo(90),
  },
];

const inspection: CatalogInspection = {
  sheets: ["Прайс"],
  sheet: "Прайс",
  total_rows: 4,
  width: 4,
  preview: [
    { index: 0, cells: ["Артикул", "Наименование", "Цена", "Остаток"] },
    { index: 1, cells: ["ST-120", "Стол письменный 120 см", "12 500", "4"] },
    { index: 2, cells: ["KR-3", "Кресло офисное «Комфорт»", "9 900", ""] },
    { index: 3, cells: ["DV-1", "Диван угловой серый", "по запросу", "2"] },
  ],
  mapping,
  warnings: [],
  report,
  sample: offers,
};

const optionsOf = (body: unknown): CatalogOptions =>
  JSON.parse(String((body as FormData).get("options") || "{}"));
const fileOf = (body: unknown) => ((body as FormData).get("file") as File | null)?.name || "";

export const catalogsRoutes: DemoRoute[] = [
  {
    method: "POST",
    pattern: /^\/admin\/procurement\/catalogs\/inspect$/,
    handler: () => inspection,
  },
  {
    method: "GET",
    pattern: /^\/admin\/procurement\/catalogs$/,
    handler: () => ({ catalogs, currencies: ["RUB", "KZT", "USD", "EUR", "BYN"] }),
  },
  {
    method: "POST",
    pattern: /^\/admin\/procurement\/catalogs$/,
    handler: ({ body }) => {
      const options = optionsOf(body);
      const created: ProductCatalog = {
        id: Date.now(),
        name: options.name || "",
        collection_id: Date.now(),
        filename: fileOf(body),
        currency: options.currency || "RUB",
        vat_add_percent: options.vat_add_percent || 0,
        mapping,
        report,
        can_edit: true,
        created: new Date().toISOString(),
        updated: new Date().toISOString(),
      };
      catalogs = [created, ...catalogs];
      return created;
    },
  },
  {
    method: "POST",
    pattern: /^\/admin\/procurement\/catalogs\/(\d+)\/file$/,
    handler: ({ matches, body }) => {
      const found = catalogs.find((c) => c.id === Number(matches[1]));
      if (found)
        Object.assign(found, { filename: fileOf(body), updated: new Date().toISOString() });
      return found;
    },
  },
  {
    method: "DELETE",
    pattern: /^\/admin\/procurement\/catalogs\/(\d+)$/,
    handler: ({ matches }) => {
      catalogs = catalogs.filter((c) => c.id !== Number(matches[1]));
      return { status: "ok" };
    },
  },
  {
    method: "GET",
    pattern: /^\/admin\/procurement\/catalogs\/(\d+)\/search$/,
    handler: ({ searchParams }) => {
      const words = (searchParams.get("q") || "").toLowerCase().split(/\s+/).filter(Boolean);
      return {
        results: offers.filter((o) =>
          words.some((w) => `${o.article} ${o.name}`.toLowerCase().includes(w))
        ),
      };
    },
  },
  {
    method: "POST",
    pattern: /^\/admin\/procurement\/catalogs\/(\d+)\/try-kp$/,
    handler: () => ({
      items: [
        {
          sku: "ST-120",
          name: "Стол письменный 120 см",
          price: 12500,
          count: 2,
          delivery: "В наличии",
        },
      ],
      flags: ["«Диван угловой серый»: в каталоге нет цены — уточнить"],
      total: 25000,
    }),
  },
];
