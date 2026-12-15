<script setup lang="ts">
/**
 * Context-window fill bar under the chat input (same look as the mobile app):
 * green while there is room, orange (the site accent) from 70%, red from 90%,
 * with tick marks at round sizes and «занято / свободно / всего» labels.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import type { TokenUsage } from "@/api";

const props = defineProps<{ usage: TokenUsage }>();
const { t } = useI18n();

function fmt(n: number): string {
  // Power-of-two windows read as 64K / 128K, not 65.5K / 131K
  if (n >= 4096 && n % 1024 === 0 && n < 1_048_576) return n / 1024 + "K";
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1).replace(/\.0$/, "") + "M";
  if (n >= 1_000) return (n / 1_000).toFixed(n >= 100_000 ? 0 : 1).replace(/\.0$/, "") + "K";
  return String(n);
}

const total = computed(() => props.usage.context_window);
const used = computed(() => props.usage.tokens);
const free = computed(() => Math.max(total.value - used.value, 0));
const percent = computed(() => Math.min(Math.max(props.usage.percent, 0), 100));
const level = computed(() =>
  percent.value >= 90 ? "danger" : percent.value >= 70 ? "warn" : "ok"
);

const fillClass = computed(
  () =>
    ({
      ok: "from-emerald-500 to-green-400",
      warn: "from-green-500 via-amber-400 to-orange-500",
      danger: "from-green-500 via-orange-500 to-red-500",
    })[level.value]
);
const usedClass = computed(
  () =>
    ({
      ok: "text-green-500",
      warn: "text-orange-400",
      danger: "text-red-500 font-medium",
    })[level.value]
);

// Round sizes between 10% and 90% of the window, at most 4, so the scale stays readable.
const ticks = computed(() => {
  const cw = total.value;
  if (cw <= 0) return [];
  const candidates = [4096, 8192, 16384, 32768, 65536, 131072, 200000, 500000, 1000000];
  const all = candidates
    .map((tokens) => ({ tokens, pct: (tokens / cw) * 100, label: fmt(tokens) }))
    .filter((tk) => tk.pct > 10 && tk.pct < 90);
  if (all.length <= 4) return all;
  const step = Math.ceil(all.length / 4);
  return all.filter((_, i) => i % step === 0).slice(0, 4);
});

const title = computed(() =>
  t("chatView.contextTitle", {
    used: used.value.toLocaleString(),
    total: total.value.toLocaleString(),
    free: free.value.toLocaleString(),
  })
);
</script>

<template>
  <div v-if="total > 0" class="max-w-3xl mx-auto mt-2 select-none" :title="title">
    <div class="relative h-1.5 rounded-full bg-secondary overflow-hidden">
      <div
        :class="['h-full rounded-full bg-gradient-to-r transition-all duration-500', fillClass]"
        :style="{ width: Math.max(percent, used > 0 ? 1 : 0) + '%' }"
      />
      <div
        v-for="tick in ticks"
        :key="tick.tokens"
        class="absolute top-0 h-full w-px bg-foreground/15"
        :style="{ left: tick.pct + '%' }"
      />
    </div>
    <div class="relative h-3.5 mt-1 text-[10px] leading-none text-muted-foreground">
      <span :class="['absolute left-0 tabular-nums', usedClass]">
        {{ t("chatView.contextUsed", { n: fmt(used) }) }} ·
        {{ percent.toFixed(percent < 10 ? 1 : 0) }}%
        <span v-if="usage.trimmed" class="text-orange-400"
          >· {{ t("chatView.contextTrimmed") }}</span
        >
        <span v-else-if="level === 'danger'">· {{ t("chatView.tokenWarning") }}</span>
      </span>
      <!-- Labels only for mid-scale ticks so they never run into the side labels. -->
      <span
        v-for="tick in ticks.filter((tk) => tk.pct >= 30 && tk.pct <= 75)"
        :key="'l' + tick.tokens"
        class="absolute -translate-x-1/2 text-[9px] text-muted-foreground/60 hidden sm:inline"
        :style="{ left: tick.pct + '%' }"
        >{{ tick.label }}</span
      >
      <span class="absolute right-0 tabular-nums">
        {{ t("chatView.contextFree", { free: fmt(free), total: fmt(total) }) }}
      </span>
    </div>
  </div>
</template>
