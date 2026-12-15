<script setup lang="ts">
// Step-by-step tour over the chat: dims the page, cuts a spotlight around the
// element a step is about (found by its data-tour attribute — the chat has several
// layouts, so the first *visible* match wins) and points at it with a bouncing
// arrow. A step without a visible target shows its card in the middle.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Cpu, X } from 'lucide-vue-next'

export interface TourStep {
  target?: string
  title: string
  body: string
  // Opens whatever the step points at (the settings panel, a tab) before it is measured.
  before?: () => void
  badge?: string
}

const props = defineProps<{ steps: TourStep[] }>()
const emit = defineEmits<{ close: [] }>()
const { t } = useI18n()

const index = ref(0)
const rect = ref<DOMRect | null>(null)
const vw = ref(window.innerWidth)
const vh = ref(window.innerHeight)
const cardEl = ref<HTMLElement | null>(null)
const cardH = ref(220)

const step = computed(() => props.steps[index.value])
const isLast = computed(() => index.value === props.steps.length - 1)

const PAD = 6
const CARD_W = 340
const ARROW = 44

function findTarget(name?: string): HTMLElement | null {
  if (!name) return null
  for (const el of document.querySelectorAll<HTMLElement>(`[data-tour="${name}"]`)) {
    const r = el.getBoundingClientRect()
    if (r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden') return el
  }
  return null
}

function measure() {
  vw.value = window.innerWidth
  vh.value = window.innerHeight
  if (cardEl.value) cardH.value = cardEl.value.offsetHeight
  const el = findTarget(step.value?.target)
  rect.value = el ? el.getBoundingClientRect() : null
}

async function enter() {
  step.value?.before?.()
  await nextTick()
  // Panels slide in; measure again once they have settled.
  measure()
  setTimeout(measure, 350)
  findTarget(step.value?.target)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
}

watch(index, enter)

let timer: ReturnType<typeof setInterval> | undefined
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') emit('close')
  else if (e.key === 'ArrowRight' || e.key === 'Enter') next()
  else if (e.key === 'ArrowLeft') back()
}
onMounted(() => {
  enter()
  window.addEventListener('resize', measure)
  window.addEventListener('keydown', onKey)
  timer = setInterval(measure, 500)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', measure)
  window.removeEventListener('keydown', onKey)
  clearInterval(timer)
})

function next() {
  if (isLast.value) emit('close')
  else index.value++
}
function back() {
  if (index.value > 0) index.value--
}

const hole = computed(() => {
  const r = rect.value
  if (!r) return null
  return { left: r.left - PAD, top: r.top - PAD, width: r.width + PAD * 2, height: r.height + PAD * 2 }
})

// Where the card goes: below / above the target when it fits, else beside it,
// else inside its lower part (a tall panel that fills the screen height).
type Placement = 'below' | 'above' | 'left' | 'right' | 'inside' | 'center'
const cardWidth = computed(() => Math.min(CARD_W, vw.value - 24))
const placement = computed<Placement>(() => {
  const h = hole.value
  if (!h) return 'center'
  const need = cardH.value + ARROW + 16
  if (h.top + h.height + need < vh.value) return 'below'
  if (h.top - need > 0) return 'above'
  if (h.left - cardWidth.value - ARROW - 16 > 0) return 'left'
  if (h.left + h.width + cardWidth.value + ARROW + 16 < vw.value) return 'right'
  return 'inside'
})

const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(v, hi))

const cardStyle = computed(() => {
  const h = hole.value
  if (!h) return {}
  const w = cardWidth.value
  const cx = clamp(h.left + h.width / 2 - w / 2, 12, vw.value - w - 12)
  const cy = clamp(h.top + h.height / 2 - cardH.value / 2, 12, vh.value - cardH.value - 12)
  switch (placement.value) {
    case 'below':
      return { left: `${cx}px`, top: `${h.top + h.height + ARROW + 4}px`, width: `${w}px` }
    case 'above':
      return { left: `${cx}px`, top: `${h.top - ARROW - 4 - cardH.value}px`, width: `${w}px` }
    case 'left':
      return { left: `${h.left - ARROW - 4 - w}px`, top: `${cy}px`, width: `${w}px` }
    case 'right':
      return { left: `${h.left + h.width + ARROW + 4}px`, top: `${cy}px`, width: `${w}px` }
    default:
      return {
        left: `${cx}px`,
        top: `${clamp(h.top + h.height - cardH.value - 24, 12, vh.value - cardH.value - 12)}px`,
        width: `${w}px`,
      }
  }
})

const arrowStyle = computed(() => {
  const h = hole.value
  if (!h) return {}
  const x = clamp(h.left + h.width / 2 - 14, 8, vw.value - 36)
  const y = clamp(h.top + h.height / 2 - 14, 8, vh.value - 36)
  switch (placement.value) {
    case 'below':
      return { left: `${x}px`, top: `${h.top + h.height + 4}px` }
    case 'above':
      return { left: `${x}px`, top: `${h.top - ARROW - 4}px` }
    case 'left':
      return { left: `${h.left - ARROW - 4}px`, top: `${y}px` }
    case 'right':
      return { left: `${h.left + h.width + 4}px`, top: `${y}px` }
    default:
      return { display: 'none' }
  }
})
</script>

<template>
  <Teleport to="body">
    <div class="fixed inset-0 z-[200]" role="dialog" aria-modal="true">
      <!-- Dim layer: a full backdrop when there is nothing to point at,
           otherwise the spotlight's huge shadow does the dimming. -->
      <div v-if="!hole" class="absolute inset-0 bg-black/65 tour-fade" />
      <div
        v-else
        class="absolute rounded-xl ring-2 ring-orange-400 tour-hole pointer-events-none"
        :style="{ left: hole.left + 'px', top: hole.top + 'px', width: hole.width + 'px', height: hole.height + 'px' }"
      />
      <!-- Click-catcher: the page underneath is not clickable during the tour. -->
      <div class="absolute inset-0" />

      <!-- Bouncing arrow -->
      <div v-if="hole" :key="'a' + index" class="absolute text-orange-400 pointer-events-none" :style="arrowStyle">
        <ArrowUp v-if="placement === 'below'" class="w-7 h-11 tour-bounce-up drop-shadow-[0_0_8px_rgba(251,146,60,0.8)]" :stroke-width="2.5" />
        <ArrowDown v-else-if="placement === 'above'" class="w-7 h-11 tour-bounce-down drop-shadow-[0_0_8px_rgba(251,146,60,0.8)]" :stroke-width="2.5" />
        <ArrowRight v-else-if="placement === 'left'" class="w-11 h-7 tour-bounce-right drop-shadow-[0_0_8px_rgba(251,146,60,0.8)]" :stroke-width="2.5" />
        <ArrowLeft v-else-if="placement === 'right'" class="w-11 h-7 tour-bounce-left drop-shadow-[0_0_8px_rgba(251,146,60,0.8)]" :stroke-width="2.5" />
      </div>

      <!-- Card (centred by a flex wrapper: tour-pop animates transform) -->
      <div :class="placement === 'center' ? 'absolute inset-0 flex items-center justify-center p-3 pointer-events-none' : 'contents'">
      <div
        ref="cardEl"
        :key="'c' + index"
        :class="[
          'rounded-2xl bg-card text-card-foreground border border-orange-500/40 shadow-2xl p-5 tour-pop pointer-events-auto',
          placement === 'center' ? 'relative' : 'absolute',
        ]"
        :style="placement === 'center' ? { width: Math.min(420, vw - 24) + 'px' } : cardStyle"
      >
        <button
          class="absolute top-3 right-3 p-1 rounded-md text-muted-foreground hover:bg-secondary"
          :title="t('onboarding.skip')"
          @click="emit('close')"
        >
          <X class="w-4 h-4" />
        </button>

        <div v-if="step.badge" class="mb-3 inline-flex items-center gap-2 rounded-full bg-orange-500/15 px-3 py-1 text-xs font-medium text-orange-400 ring-1 ring-orange-500/30">
          <Cpu class="w-3.5 h-3.5 tour-pulse" />
          {{ step.badge }}
        </div>
        <h3 class="text-base font-semibold pr-6">{{ step.title }}</h3>
        <p class="mt-2 text-sm text-muted-foreground whitespace-pre-line leading-relaxed">{{ step.body }}</p>

        <div class="mt-4 flex items-center justify-between gap-3">
          <div class="flex gap-1">
            <span
              v-for="(_, i) in steps"
              :key="i"
              :class="['h-1.5 rounded-full transition-all', i === index ? 'w-5 bg-orange-400' : 'w-1.5 bg-muted-foreground/30']"
            />
          </div>
          <div class="flex gap-2">
            <button
              v-if="index > 0"
              class="px-3 py-1.5 text-sm rounded-lg bg-secondary hover:bg-secondary/80"
              @click="back"
            >
              {{ t('onboarding.back') }}
            </button>
            <button
              class="px-3 py-1.5 text-sm rounded-lg bg-orange-600 text-white hover:bg-orange-500"
              @click="next"
            >
              {{ isLast ? t('onboarding.finish') : t('onboarding.next') }}
            </button>
          </div>
        </div>
      </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.tour-hole {
  box-shadow: 0 0 0 9999px rgba(0, 0, 0, 0.65), 0 0 24px 4px rgba(251, 146, 60, 0.55);
  transition: left 0.35s ease, top 0.35s ease, width 0.35s ease, height 0.35s ease;
  animation: tour-glow 1.6s ease-in-out infinite;
}
.tour-fade {
  animation: tour-in 0.25s ease-out;
}
.tour-pop {
  animation: tour-pop 0.3s ease-out;
}
.tour-bounce-up {
  animation: tour-up 0.9s ease-in-out infinite;
}
.tour-bounce-down {
  animation: tour-down 0.9s ease-in-out infinite;
}
.tour-bounce-left {
  animation: tour-left 0.9s ease-in-out infinite;
}
.tour-bounce-right {
  animation: tour-right 0.9s ease-in-out infinite;
}
.tour-pulse {
  animation: tour-pulse-kf 1.2s ease-in-out infinite;
}
@keyframes tour-glow {
  0%, 100% { outline: 0 solid rgba(251, 146, 60, 0.6); outline-offset: 0; }
  50% { outline: 4px solid rgba(251, 146, 60, 0); outline-offset: 6px; }
}
@keyframes tour-up {
  0%, 100% { transform: translateY(6px); }
  50% { transform: translateY(-4px); }
}
@keyframes tour-down {
  0%, 100% { transform: translateY(-6px); }
  50% { transform: translateY(4px); }
}
@keyframes tour-left {
  0%, 100% { transform: translateX(6px); }
  50% { transform: translateX(-4px); }
}
@keyframes tour-right {
  0%, 100% { transform: translateX(-6px); }
  50% { transform: translateX(4px); }
}
@keyframes tour-in {
  from { opacity: 0; }
}
@keyframes tour-pop {
  from { opacity: 0; transform: translateY(8px) scale(0.97); }
}
@keyframes tour-pulse-kf {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}
@media (prefers-reduced-motion: reduce) {
  .tour-hole, .tour-bounce-up, .tour-bounce-down, .tour-bounce-left, .tour-bounce-right, .tour-pulse, .tour-pop, .tour-fade {
    animation: none;
  }
}
</style>
