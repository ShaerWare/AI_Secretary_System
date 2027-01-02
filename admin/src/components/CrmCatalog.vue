<script setup lang="ts">
import { ref, computed, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useQuery, useQueryClient } from "@tanstack/vue-query";
import {
  AlertTriangle,
  FileSpreadsheet,
  Loader2,
  RefreshCw,
  Search,
  Trash2,
  Upload,
  FileText,
} from "lucide-vue-next";
import { catalogsApi } from "@/api/catalogs";
import type {
  CatalogField,
  CatalogInspection,
  CatalogOffer,
  CatalogOptions,
  CatalogReport,
  ProductCatalog,
  TryKpResult,
} from "@/api/catalogs";
import { useToastStore } from "@/stores/toast";
import { useConfirmStore } from "@/stores/confirm";
import { useAuthStore } from "@/stores";

const FIELDS: CatalogField[] = [
  "article",
  "name",
  "price",
  "stock",
  "unit",
  "brand",
  "category",
  "lead_time",
];

const { t } = useI18n();
const toast = useToastStore();
const confirmStore = useConfirmStore();
const authStore = useAuthStore();
const queryClient = useQueryClient();

const canEdit = computed(() => authStore.canEdit("sales"));

const { data, isLoading } = useQuery({
  queryKey: ["product-catalogs"],
  queryFn: () => catalogsApi.list(),
});
const catalogs = computed(() => data.value?.catalogs ?? []);
const currencies = computed(() => data.value?.currencies ?? ["RUB", "KZT"]);

function fail(e: unknown) {
  toast.error(e instanceof Error ? e.message : t("catalog.actionFailed"));
}

// ─── A file being imported ───
const fileInput = ref<HTMLInputElement | null>(null);
const target = ref<ProductCatalog | null>(null); // null — a new catalog
const file = ref<File | null>(null);
const view = ref<CatalogInspection | null>(null);
const inspecting = ref(false);
const importing = ref(false);
const name = ref("");
const currency = ref("RUB");
const vat = ref(0);

function pickFile(catalog: ProductCatalog | null) {
  target.value = catalog;
  if (!fileInput.value) return;
  fileInput.value.value = ""; // the same file may be chosen again
  fileInput.value.click();
}

async function onFile(event: Event) {
  const chosen = (event.target as HTMLInputElement).files?.[0];
  if (!chosen) return;
  file.value = chosen;
  view.value = null;
  const old = target.value;
  name.value = old?.name ?? chosen.name.replace(/\.[^.]+$/, "");
  currency.value = old?.currency ?? currencies.value[0] ?? "RUB";
  vat.value = old?.vat_add_percent ?? 0;
  await inspect(old?.mapping.headers ? { headers: old.mapping.headers } : {});
  if (!view.value) cancel();
}

let request = 0;
async function inspect(extra: CatalogOptions) {
  if (!file.value) return;
  const mine = ++request;
  inspecting.value = true;
  try {
    const result = await catalogsApi.inspect(file.value, {
      currency: currency.value,
      vat_add_percent: vat.value || 0,
      ...extra,
    });
    if (mine === request) view.value = result;
  } catch (e) {
    if (mine === request) fail(e);
  } finally {
    if (mine === request) inspecting.value = false;
  }
}

/** The person's own choice of columns, re-read by the server. */
function current(): CatalogOptions {
  return {
    sheet: view.value?.sheet,
    header_row: view.value?.mapping.header_row ?? -1,
    columns: view.value?.mapping.columns ?? {},
  };
}

function fieldOf(column: number): CatalogField | "" {
  const columns = view.value?.mapping.columns ?? {};
  return FIELDS.find((f) => columns[f] === column) ?? "";
}

function setColumn(column: number, event: Event) {
  const field = (event.target as HTMLSelectElement).value as CatalogField | "";
  const columns = { ...view.value?.mapping.columns };
  for (const f of FIELDS) if (columns[f] === column) delete columns[f];
  if (field) columns[field] = column;
  void inspect({ ...current(), columns });
}

function setHeaderRow(index: number) {
  // Clicking the chosen header again means «the file has no header row».
  const header_row = view.value?.mapping.header_row === index ? -1 : index;
  void inspect({ ...current(), header_row });
}

watch([currency, vat], () => {
  if (view.value) void inspect(current());
});

const canImport = computed(
  () =>
    !!view.value?.report?.imported && !!name.value.trim() && !inspecting.value && !importing.value
);

function cancel() {
  request++;
  inspecting.value = false;
  file.value = null;
  view.value = null;
  target.value = null;
}

async function runImport() {
  if (!file.value || !canImport.value) return;
  importing.value = true;
  const options: CatalogOptions = {
    ...current(),
    name: name.value.trim(),
    currency: currency.value,
    vat_add_percent: vat.value || 0,
  };
  try {
    const saved = target.value
      ? await catalogsApi.replace(target.value.id, file.value, options)
      : await catalogsApi.create(file.value, options);
    toast.success(t("catalog.imported", { n: saved.report.imported }));
    cancel();
    await queryClient.invalidateQueries({ queryKey: ["product-catalogs"] });
    checkId.value = saved.id;
    resetCheck();
  } catch (e) {
    fail(e);
  } finally {
    importing.value = false;
  }
}

async function remove(c: ProductCatalog) {
  const ok = await confirmStore.confirm({
    title: t("catalog.confirmDeleteTitle", { name: c.name }),
    message: t("catalog.confirmDeleteMessage"),
    confirmText: t("catalog.delete"),
    cancelText: t("catalog.cancel"),
    type: "danger",
  });
  if (!ok) return;
  try {
    await catalogsApi.remove(c.id);
    toast.success(t("catalog.deleted"));
    await queryClient.invalidateQueries({ queryKey: ["product-catalogs"] });
  } catch (e) {
    fail(e);
  }
}

// ─── Trying a catalog out ───
const checkId = ref<number | null>(null);
const query = ref("");
const results = ref<CatalogOffer[] | null>(null);
const kpText = ref("");
const kp = ref<TryKpResult | null>(null);
const checking = ref(false);

function resetCheck() {
  query.value = "";
  results.value = null;
  kpText.value = "";
  kp.value = null;
}

function toggleCheck(id: number) {
  checkId.value = checkId.value === id ? null : id;
  resetCheck();
}

async function runCheck(fn: () => Promise<void>) {
  checking.value = true;
  try {
    await fn();
  } catch (e) {
    fail(e);
  } finally {
    checking.value = false;
  }
}

function runSearch(id: number) {
  if (!query.value.trim()) return;
  void runCheck(async () => {
    results.value = (await catalogsApi.search(id, query.value.trim())).results;
  });
}

function runKp(id: number) {
  if (kpText.value.trim().length < 2) return;
  void runCheck(async () => {
    kp.value = await catalogsApi.tryKp(id, kpText.value.trim());
  });
}

// ─── Formatting ───
function price(o: CatalogOffer): string {
  return o.price ? `${o.price.toLocaleString()} ${o.currency}` : t("catalog.noPrice");
}

function stock(o: CatalogOffer): string {
  if (o.in_stock === null) return t("catalog.stockUnknown");
  if (!o.in_stock) return t("catalog.stockNo");
  return o.stock_qty ? t("catalog.stockQty", { n: o.stock_qty }) : t("catalog.stockYes");
}

function skipped(r: CatalogReport): { key: string; n: number; examples: string[] }[] {
  return (["without_price", "without_stock", "no_name", "duplicates", "headings"] as const)
    .filter((key) => r[key] > 0)
    .map((key) => ({
      key,
      n: r[key],
      examples: (key in r.examples ? r.examples[key as "no_name"] : []).map(
        (e) => `${t("catalog.row", { n: e.row })}: ${e.text}`
      ),
    }));
}
</script>

<template>
  <div class="space-y-6">
    <input
      ref="fileInput"
      type="file"
      accept=".xlsx,.xls,.csv"
      class="hidden"
      data-testid="catalog-file"
      @change="onFile"
    />

    <div class="card p-5">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div class="max-w-2xl">
          <div class="flex items-center gap-2 mb-1">
            <FileSpreadsheet class="w-5 h-5 text-primary" />
            <h2 class="text-lg font-semibold">{{ t("catalog.title") }}</h2>
          </div>
          <p class="text-sm text-muted-foreground">{{ t("catalog.hint") }}</p>
          <p class="text-sm text-amber-600 dark:text-amber-400 mt-2">
            {{ t("catalog.retailOnly") }}
          </p>
        </div>
        <button
          v-if="canEdit"
          class="btn btn-primary"
          :disabled="inspecting || importing"
          @click="pickFile(null)"
        >
          <Upload class="w-4 h-4" />
          {{ t("catalog.upload") }}
        </button>
      </div>
    </div>

    <!-- Import -->
    <div v-if="file" class="card p-5 space-y-4">
      <div class="flex items-center gap-2">
        <h3 class="font-semibold">
          {{ target ? t("catalog.replaceTitle", { name: target.name }) : t("catalog.newTitle") }}
        </h3>
        <span class="text-sm text-muted-foreground truncate">{{ file.name }}</span>
        <Loader2 v-if="inspecting" class="w-4 h-4 animate-spin" />
      </div>

      <template v-if="view">
        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <label class="block">
            <span class="block text-sm font-medium mb-1.5">{{ t("catalog.name") }}</span>
            <input v-model="name" class="input w-full" maxlength="150" :disabled="!!target" />
          </label>
          <label v-if="view.sheets.length > 1" class="block">
            <span class="block text-sm font-medium mb-1.5">{{ t("catalog.sheet") }}</span>
            <select
              class="input w-full"
              :value="view.sheet"
              @change="inspect({ sheet: ($event.target as HTMLSelectElement).value })"
            >
              <option v-for="s in view.sheets" :key="s" :value="s">{{ s }}</option>
            </select>
          </label>
          <label class="block">
            <span class="block text-sm font-medium mb-1.5">{{ t("catalog.currency") }}</span>
            <select v-model="currency" class="input w-full">
              <option v-for="c in currencies" :key="c" :value="c">{{ c }}</option>
            </select>
          </label>
          <label class="block">
            <span class="block text-sm font-medium mb-1.5">{{ t("catalog.vat") }}</span>
            <input v-model.lazy.number="vat" type="number" min="0" max="100" class="input w-full" />
            <span class="text-xs text-muted-foreground">{{ t("catalog.vatHint") }}</span>
          </label>
        </div>

        <div
          v-for="w in view.warnings"
          :key="w"
          class="flex items-start gap-2 text-sm text-amber-600 dark:text-amber-400"
        >
          <AlertTriangle class="w-4 h-4 mt-0.5 shrink-0" />
          {{ w }}
        </div>

        <div>
          <p class="text-sm text-muted-foreground mb-2">{{ t("catalog.columnsHint") }}</p>
          <div class="overflow-x-auto border border-border rounded-lg">
            <table class="text-sm min-w-full">
              <thead>
                <tr class="bg-secondary/50">
                  <th class="px-2 py-2 text-left font-normal text-muted-foreground">№</th>
                  <th v-for="col in view.width" :key="col" class="px-2 py-2 min-w-[140px]">
                    <select
                      :class="['input w-full', fieldOf(col - 1) && 'border-primary']"
                      :value="fieldOf(col - 1)"
                      :aria-label="t('catalog.column', { n: col })"
                      @change="setColumn(col - 1, $event)"
                    >
                      <option value="">{{ t("catalog.fields.skip") }}</option>
                      <option v-for="f in FIELDS" :key="f" :value="f">
                        {{ t(`catalog.fields.${f}`) }}
                      </option>
                    </select>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="row in view.preview"
                  :key="row.index"
                  :class="[
                    'border-t border-border',
                    row.index === view.mapping.header_row && 'bg-primary/10 font-medium',
                    row.index < view.mapping.header_row && 'opacity-50',
                  ]"
                >
                  <td class="px-2 py-1.5">
                    <button
                      class="text-muted-foreground hover:text-primary underline decoration-dotted"
                      :title="t('catalog.headerHint')"
                      @click="setHeaderRow(row.index)"
                    >
                      {{ row.index + 1 }}
                    </button>
                  </td>
                  <td v-for="col in view.width" :key="col" class="px-2 py-1.5 whitespace-nowrap">
                    {{ row.cells[col - 1] }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div v-if="view.report" class="text-sm space-y-1">
          <p class="font-medium">{{ t("catalog.willImport", { n: view.report.imported }) }}</p>
          <p v-for="s in skipped(view.report)" :key="s.key" class="text-muted-foreground">
            {{ t(`catalog.report.${s.key}`, { n: s.n }) }}
            <span v-if="s.examples.length" class="block pl-4 text-xs">
              {{ s.examples.join("; ") }}
            </span>
          </p>
        </div>
      </template>

      <div class="flex gap-2">
        <button class="btn btn-primary" :disabled="!canImport" @click="runImport">
          <Loader2 v-if="importing" class="w-4 h-4 animate-spin" />
          <Upload v-else class="w-4 h-4" />
          {{ target ? t("catalog.replace") : t("catalog.import") }}
        </button>
        <button class="btn btn-ghost" :disabled="importing" @click="cancel">
          {{ t("catalog.cancel") }}
        </button>
      </div>
    </div>

    <!-- Catalogs -->
    <div
      v-if="!isLoading && !catalogs.length && !file"
      class="card p-10 text-center text-sm text-muted-foreground"
    >
      {{ t("catalog.empty") }}
    </div>

    <div v-for="c in catalogs" :key="c.id" class="card p-5 space-y-3">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 class="font-semibold">{{ c.name }}</h3>
          <p class="text-sm text-muted-foreground">
            {{ t("catalog.positions", { n: c.report.imported }) }} · {{ c.currency }} ·
            {{ c.filename }} ·
            {{
              c.updated
                ? new Date(c.updated + (c.updated.endsWith("Z") ? "" : "Z")).toLocaleString()
                : "—"
            }}
          </p>
        </div>
        <div class="flex flex-wrap gap-2">
          <button class="btn btn-ghost" @click="toggleCheck(c.id)">
            <Search class="w-4 h-4" />
            {{ t("catalog.check") }}
          </button>
          <template v-if="canEdit && c.can_edit !== false">
            <button class="btn btn-ghost" :disabled="inspecting || importing" @click="pickFile(c)">
              <RefreshCw class="w-4 h-4" />
              {{ t("catalog.newFile") }}
            </button>
            <button
              class="btn btn-ghost text-red-500"
              :title="t('catalog.delete')"
              @click="remove(c)"
            >
              <Trash2 class="w-4 h-4" />
            </button>
          </template>
        </div>
      </div>

      <details v-if="skipped(c.report).length" class="text-sm">
        <summary class="cursor-pointer text-muted-foreground">
          {{ t("catalog.reportTitle") }}
        </summary>
        <p v-for="s in skipped(c.report)" :key="s.key" class="mt-1">
          {{ t(`catalog.report.${s.key}`, { n: s.n }) }}
          <span v-if="s.examples.length" class="block pl-4 text-xs text-muted-foreground">
            {{ s.examples.join("; ") }}
          </span>
        </p>
      </details>

      <p class="text-sm bg-secondary/50 rounded-lg p-3">
        {{ t("catalog.attachHint", { name: c.name }) }}
      </p>

      <div v-if="checkId === c.id" class="grid lg:grid-cols-2 gap-4 border-t border-border pt-4">
        <form class="space-y-2" @submit.prevent="runSearch(c.id)">
          <label class="block text-sm font-medium">{{ t("catalog.searchLabel") }}</label>
          <div class="flex gap-2">
            <input
              v-model="query"
              class="input flex-1"
              :placeholder="t('catalog.searchPlaceholder')"
            />
            <button class="btn btn-primary" :disabled="checking" :aria-label="t('catalog.check')">
              <Search class="w-4 h-4" />
            </button>
          </div>
          <p v-if="results && !results.length" class="text-sm text-muted-foreground">
            {{ t("catalog.nothing") }}
          </p>
          <div
            v-for="(o, i) in results ?? []"
            :key="i"
            class="text-sm border-t border-border pt-1.5"
          >
            {{ o.name }}
            <span class="block text-xs text-muted-foreground">
              {{ [o.article, price(o), stock(o)].filter(Boolean).join(" · ") }}
            </span>
          </div>
        </form>

        <form v-if="canEdit" class="space-y-2" @submit.prevent="runKp(c.id)">
          <label class="block text-sm font-medium">{{ t("catalog.kpLabel") }}</label>
          <textarea
            v-model="kpText"
            rows="2"
            maxlength="4000"
            class="input w-full"
            :placeholder="t('catalog.kpPlaceholder')"
          />
          <button class="btn btn-primary" :disabled="checking">
            <Loader2 v-if="checking" class="w-4 h-4 animate-spin" />
            <FileText v-else class="w-4 h-4" />
            {{ t("catalog.kpRun") }}
          </button>
          <p class="text-xs text-muted-foreground">{{ t("catalog.kpHint") }}</p>
          <template v-if="kp">
            <div v-for="(it, i) in kp.items" :key="i" class="text-sm border-t border-border pt-1.5">
              {{ it.name }} — {{ it.count }} × {{ it.price.toLocaleString() }}
              <span class="block text-xs text-muted-foreground">{{ it.delivery }}</span>
            </div>
            <p v-if="kp.items.length" class="text-sm font-medium">
              {{ t("catalog.total") }}: {{ kp.total.toLocaleString() }} {{ c.currency }}
            </p>
            <p v-for="f in kp.flags" :key="f" class="text-sm text-amber-600 dark:text-amber-400">
              {{ f }}
            </p>
            <p v-if="!kp.items.length && !kp.flags.length" class="text-sm text-muted-foreground">
              {{ t("catalog.nothing") }}
            </p>
          </template>
        </form>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* card / btn / input are not defined globally in the admin panel. */
.card {
  @apply rounded-xl border border-border bg-card;
}
.btn {
  @apply inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors disabled:opacity-50;
}
.btn-primary {
  @apply bg-primary text-primary-foreground hover:bg-primary/90;
}
.btn-ghost {
  @apply hover:bg-secondary;
}
.input {
  @apply rounded-lg border border-border bg-background px-3 py-2 text-sm;
}
</style>
