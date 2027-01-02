<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useQuery } from '@tanstack/vue-query'
import { Monitor, Smartphone, Users } from 'lucide-vue-next'
import { siteVisitsApi, type SiteVisits, type SiteVisitsDay } from '@/api'
import { useAuthStore } from '@/stores/auth'

const { t, locale } = useI18n()
const authStore = useAuthStore()

const period = ref(30)
const showTable = ref(false)
const hovered = ref<SiteVisitsDay | null>(null)

const { data } = useQuery({
  queryKey: ['site-visits', period],
  queryFn: () => siteVisitsApi.get(period.value),
  enabled: computed(() => authStore.isAdmin),
  refetchInterval: 60_000,
  placeholderData: (prev) => prev,
})
const stats = computed(() => (data.value?.enabled ? (data.value as SiteVisits) : null))

const days = computed(() => stats.value?.days ?? [])
const today = computed(() => days.value[days.value.length - 1])
const yesterday = computed(() => days.value[days.value.length - 2])
const sum = (list: SiteVisitsDay[], key: 'people' | 'silent' | 'bots' | 'own') =>
  list.reduce((n, d) => n + d[key], 0)
const max = computed(() => Math.max(4, ...days.value.map((d) => d.people)))
const hasEstimated = computed(() => days.value.some((d) => d.estimated))

function dateLabel(iso: string) {
  return new Date(`${iso}T12:00:00`).toLocaleDateString(locale.value, { day: 'numeric', month: 'short' })
}
function timeLabel(iso: string) {
  return new Date(iso).toLocaleString(locale.value, {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}
function duration(s: number | null) {
  if (s === null) return '—'
  return s < 60 ? t('siteVisits.sec', { n: s }) : t('siteVisits.min', { n: Math.round(s / 60) })
}
const tip = computed(() => {
  const d = hovered.value
  if (!d) return t('siteVisits.hoverHint')
  if (!d.has_data) return `${dateLabel(d.date)}: ${t('siteVisits.noData')}`
  const text = `${dateLabel(d.date)}: ${t('siteVisits.people')} — ${d.people}, ${t('siteVisits.views')} — ${d.views}`
  return d.estimated ? `${text} (${t('siteVisits.estimate')})` : text
})
</script>

<template>
  <section v-if="stats && today" class="bg-card rounded-xl border border-border p-4 md:p-6 space-y-5">
    <div class="flex items-start justify-between gap-3 flex-wrap">
      <div>
        <h2 class="text-lg font-semibold flex items-center gap-2">
          <Users class="w-5 h-5 text-primary" />
          {{ t('siteVisits.title') }}
        </h2>
        <p class="text-sm text-muted-foreground mt-1 max-w-2xl">{{ t('siteVisits.hint') }}</p>
      </div>
      <div class="flex gap-1" role="group" :aria-label="t('siteVisits.period')">
        <button
          v-for="n in [7, 30, 90]"
          :key="n"
          :aria-pressed="period === n"
          :class="[
            'px-3 py-1.5 text-sm rounded-lg transition-colors',
            period === n ? 'bg-primary text-primary-foreground' : 'bg-secondary hover:bg-secondary/80',
          ]"
          @click="period = n"
        >
          {{ t('siteVisits.days', { n }) }}
        </button>
      </div>
    </div>

    <div class="grid grid-cols-3 gap-4 max-w-xl">
      <div>
        <p class="text-3xl font-bold">{{ today.people }}</p>
        <p class="text-sm text-muted-foreground">{{ t('siteVisits.today') }}</p>
      </div>
      <div>
        <p class="text-3xl font-bold">{{ yesterday?.people ?? 0 }}</p>
        <p class="text-sm text-muted-foreground">{{ t('siteVisits.yesterday') }}</p>
      </div>
      <div>
        <p class="text-3xl font-bold">{{ sum(days, 'people') }}</p>
        <p class="text-sm text-muted-foreground">{{ t('siteVisits.inDays', { n: period }) }}</p>
      </div>
    </div>

    <div>
      <div class="flex gap-2">
        <div class="flex flex-col justify-between text-xs text-muted-foreground h-32 text-right w-5">
          <span>{{ max }}</span>
          <span>0</span>
        </div>
        <div class="flex-1 min-w-0">
          <div class="flex h-32 border-b border-border gap-0.5" @mouseleave="hovered = null">
            <div
              v-for="d in days"
              :key="d.date"
              class="flex-1 min-w-0 h-full flex items-end justify-center rounded-t hover:bg-secondary/50 focus:bg-secondary/50 outline-none"
              tabindex="0"
              role="img"
              :aria-label="`${dateLabel(d.date)}: ${d.has_data ? d.people : t('siteVisits.noData')}`"
              @mouseenter="hovered = d"
              @focus="hovered = d"
              @click="hovered = d"
            >
              <div
                v-if="d.people"
                :class="['w-full max-w-6 rounded-t', d.estimated ? 'bar-estimated' : 'bg-primary']"
                :style="{ height: `${(d.people / max) * 100}%` }"
              />
            </div>
          </div>
          <div class="flex justify-between text-xs text-muted-foreground mt-1">
            <span>{{ dateLabel(days[0].date) }}</span>
            <span>{{ dateLabel(today.date) }}</span>
          </div>
        </div>
      </div>
      <p class="text-sm mt-2" aria-live="polite">{{ tip }}</p>
      <div v-if="hasEstimated" class="flex flex-wrap gap-4 text-xs text-muted-foreground mt-2">
        <span class="flex items-center gap-1.5"><i class="w-3 h-3 rounded-sm bg-primary" />{{ t('siteVisits.exact') }}</span>
        <span class="flex items-center gap-1.5"><i class="w-3 h-3 rounded-sm bar-estimated" />{{ t('siteVisits.estimateLong') }}</span>
      </div>
      <button class="text-sm text-primary hover:underline mt-2" @click="showTable = !showTable">
        {{ showTable ? t('siteVisits.hideTable') : t('siteVisits.showTable') }}
      </button>
      <div v-if="showTable" class="overflow-auto max-h-72 mt-2">
        <table class="w-full text-sm tabular-nums">
          <thead class="text-muted-foreground text-left">
            <tr>
              <th class="py-1 pr-4 font-normal">{{ t('siteVisits.date') }}</th>
              <th class="py-1 pr-4 font-normal">{{ t('siteVisits.people') }}</th>
              <th class="py-1 pr-4 font-normal">{{ t('siteVisits.views') }}</th>
              <th class="py-1 pr-4 font-normal">{{ t('siteVisits.silent') }}</th>
              <th class="py-1 pr-4 font-normal">{{ t('siteVisits.bots') }}</th>
              <th class="py-1 font-normal">{{ t('siteVisits.own') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="d in days.filter((x) => x.has_data).reverse()" :key="d.date" class="border-t border-border">
              <td class="py-1 pr-4">{{ dateLabel(d.date) }}{{ d.estimated ? ' *' : '' }}</td>
              <td class="py-1 pr-4 font-medium">{{ d.people }}</td>
              <td class="py-1 pr-4">{{ d.views }}</td>
              <td class="py-1 pr-4">{{ d.silent }}</td>
              <td class="py-1 pr-4">{{ d.bots }}</td>
              <td class="py-1">{{ d.own }}</td>
            </tr>
          </tbody>
        </table>
        <p v-if="hasEstimated" class="text-xs text-muted-foreground mt-1">* {{ t('siteVisits.estimateLong') }}</p>
      </div>
    </div>

    <div class="grid md:grid-cols-2 gap-6">
      <div>
        <h3 class="text-sm font-medium mb-2">{{ t('siteVisits.sources') }}</h3>
        <p v-if="!stats.sources.length" class="text-sm text-muted-foreground">{{ t('siteVisits.empty') }}</p>
        <div v-for="s in stats.sources" :key="s.name" class="flex justify-between gap-3 text-sm py-0.5">
          <span class="truncate">{{ s.name || t('siteVisits.direct') }}</span>
          <span class="tabular-nums">{{ s.people }}</span>
        </div>
      </div>
      <div>
        <h3 class="text-sm font-medium mb-2">{{ t('siteVisits.pages') }}</h3>
        <p v-if="!stats.pages.length" class="text-sm text-muted-foreground">{{ t('siteVisits.empty') }}</p>
        <div v-for="p in stats.pages" :key="p.path" class="flex justify-between gap-3 text-sm py-0.5">
          <span class="truncate">{{ p.path === '/' ? t('siteVisits.home') : p.path }}</span>
          <span class="tabular-nums">{{ p.people }}</span>
        </div>
      </div>
    </div>

    <div v-if="stats.recent.length">
      <h3 class="text-sm font-medium mb-2">{{ t('siteVisits.recent') }}</h3>
      <div class="max-h-64 overflow-auto divide-y divide-border">
        <div v-for="(r, i) in stats.recent" :key="i" class="flex items-center gap-3 py-1.5 text-sm">
          <component
            :is="r.device === 'mobile' ? Smartphone : Monitor"
            class="w-4 h-4 shrink-0 text-muted-foreground"
            :aria-label="t(r.device === 'mobile' ? 'siteVisits.mobile' : 'siteVisits.desktop')"
          />
          <span class="shrink-0 text-muted-foreground">{{ timeLabel(r.time) }}</span>
          <span class="flex-1 min-w-0 truncate" :title="r.pages.join(' → ')">{{ r.pages.join(' → ') }}</span>
          <span class="hidden sm:block truncate max-w-40 text-muted-foreground">{{ r.source || t('siteVisits.direct') }}</span>
          <span class="shrink-0 tabular-nums">{{ duration(r.seconds) }}</span>
        </div>
      </div>
    </div>

    <p class="text-xs text-muted-foreground">
      {{ t('siteVisits.left', { silent: sum(days, 'silent'), bots: sum(days, 'bots'), own: sum(days, 'own') }) }}
    </p>
  </section>
  <p v-else-if="data && !data.enabled" class="text-sm text-muted-foreground">{{ t('siteVisits.off') }}</p>
</template>

<style scoped>
.bar-estimated {
  border: 1px solid hsl(var(--primary));
  background: repeating-linear-gradient(
    45deg,
    hsl(var(--primary) / 0.45) 0 3px,
    hsl(var(--primary) / 0.15) 3px 6px
  );
}
</style>
