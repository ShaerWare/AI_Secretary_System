<script setup lang="ts">
/**
 * Phone call card: recording, transcript (client / us), summary and the КП
 * drafted from the conversation. A КП is only ever a draft here — «Отправить
 * клиенту» is the same human approval as on the CRM «КП» tab.
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import {
  X,
  Loader2,
  RefreshCw,
  Play,
  FileText,
  Sparkles,
  MessageSquare,
  Send,
  Save,
  Ban,
  ExternalLink,
  Trash2,
  AlertTriangle,
  PhoneIncoming,
  PhoneOutgoing,
} from 'lucide-vue-next'
import { gsmApi, type CallKpItem, type CallDetails } from '@/api/gsm'
import { kpApi, type KpDelivery } from '@/api/kp'
import { outboundApi } from '@/api/outbound'
import { useToastStore } from '@/stores/toast'
import { useConfirmStore } from '@/stores/confirm'

const props = defineProps<{ callId: string; initialTab?: 'dialog' | 'summary' | 'kp' }>()
const emit = defineEmits<{ close: [] }>()

const toast = useToastStore()
const confirmStore = useConfirmStore()
const queryClient = useQueryClient()

type Tab = 'dialog' | 'summary' | 'kp'
const tab = ref<Tab>(props.initialTab ?? 'dialog')

const RUNNING = ['pending', 'transcribing', 'summarizing']

const { data, refetch, isLoading } = useQuery({
  queryKey: computed(() => ['gsm-call', props.callId]),
  queryFn: () => gsmApi.getCall(props.callId),
  refetchInterval: (query) => {
    const d = query.state.data as CallDetails | undefined
    return d?.analysis && RUNNING.includes(d.analysis.status) ? 3000 : false
  },
})

const call = computed(() => data.value?.call)
const analysis = computed(() => data.value?.analysis ?? null)
const quote = computed(() => data.value?.quote ?? null)
const running = computed(() => !!analysis.value && RUNNING.includes(analysis.value.status))

// Pick the most useful tab once the data arrives.
watch(
  () => data.value?.analysis?.status,
  (status, prev) => {
    if (prev !== undefined || props.initialTab) return
    if (data.value?.quote || data.value?.analysis?.kp_needed) tab.value = 'kp'
    else if (status === 'done' && data.value?.analysis?.summary) tab.value = 'summary'
  }
)

// List refresh once analysis finishes (badges in the history).
watch(running, (now, before) => {
  if (before && !now) queryClient.invalidateQueries({ queryKey: ['gsm-calls'] })
})

const statusLabel: Record<string, string> = {
  pending: 'В очереди на расшифровку',
  transcribing: 'Расшифровка разговора…',
  summarizing: 'Готовим саммари…',
  done: 'Готово',
  failed: 'Ошибка',
}

// ─── Recording ───
const audioUrl = ref<string | null>(null)
const audioLoading = ref(false)
async function loadAudio() {
  audioLoading.value = true
  try {
    const blob = await gsmApi.fetchRecording(props.callId)
    audioUrl.value = URL.createObjectURL(blob)
  } catch (e) {
    toast.error(`Запись не загрузилась: ${(e as Error).message}`)
  } finally {
    audioLoading.value = false
  }
}
onBeforeUnmount(() => {
  if (audioUrl.value) URL.revokeObjectURL(audioUrl.value)
})

// ─── Actions ───
const busy = ref<string | null>(null)
async function run(key: string, fn: () => Promise<void>) {
  busy.value = key
  try {
    await fn()
  } catch (e) {
    toast.error((e as Error).message)
  } finally {
    busy.value = null
  }
}

function retranscribe() {
  return run('transcribe', async () => {
    await gsmApi.transcribeCall(props.callId)
    toast.success('Запись поставлена в очередь на расшифровку')
    await refetch()
  })
}

function resummarize() {
  return run('summary', async () => {
    await gsmApi.summarizeCall(props.callId)
    toast.success('Саммари обновлено')
    await refetch()
    queryClient.invalidateQueries({ queryKey: ['gsm-calls'] })
  })
}

// ─── КП proposal (before the PIM draft exists) ───
const proposalItems = ref<CallKpItem[]>([])
watch(
  () => analysis.value?.kp_request,
  (req) => {
    proposalItems.value = (req?.items ?? []).map((i) => ({ ...i }))
  },
  { immediate: true }
)
const proposalTotal = computed(() =>
  proposalItems.value.reduce((sum, i) => sum + (Number(i.price) || 0) * (Number(i.count) || 0), 0)
)

function prepareKp() {
  return run('prepare', async () => {
    await gsmApi.prepareCallKp(props.callId)
    await refetch()
  })
}

function createKp() {
  return run('create', async () => {
    const items = proposalItems.value.filter((i) => i.count > 0)
    const resp = await gsmApi.createCallKp(props.callId, { items })
    toast.success(`Черновик ${resp.quote.number ?? ''} создан — проверьте и отправьте`)
    await refetch()
    queryClient.invalidateQueries({ queryKey: ['gsm-calls'] })
  })
}

// ─── Existing КП: edit & send ───
interface QuoteEdit {
  message: string
  delivery: KpDelivery
  channel_instance_id: string
  target: string
  email: string
}
const edit = ref<QuoteEdit | null>(null)
watch(
  quote,
  (q) => {
    edit.value = q
      ? {
          message: q.message ?? '',
          delivery: q.delivery,
          channel_instance_id: q.channel_instance_id ?? '',
          target: q.target ?? q.customer.phone ?? '',
          email: q.email ?? q.customer.email ?? '',
        }
      : null
  },
  { immediate: true }
)
const isDraft = computed(() => !!quote.value && ['pending', 'failed'].includes(quote.value.status))

const { data: monitorData } = useQuery({
  queryKey: ['outbound-monitor'],
  queryFn: () => outboundApi.monitor(),
  enabled: computed(() => isDraft.value),
  staleTime: 60_000,
})
const waInstances = computed(() => monitorData.value?.whatsapp ?? [])

function saveQuote() {
  const q = quote.value
  if (!q || !edit.value) return
  return run('save', async () => {
    await kpApi.update(q.id, { ...edit.value! })
    toast.success('КП сохранено')
    await refetch()
  })
}

async function sendQuote() {
  const q = quote.value
  if (!q || !edit.value) return
  const where =
    edit.value.delivery === 'whatsapp'
      ? `в WhatsApp на +${edit.value.target}`
      : edit.value.delivery === 'email'
        ? `на почту ${edit.value.email}`
        : 'ссылкой (опубликовать и скопировать ссылку)'
  const ok = await confirmStore.confirm({
    title: 'Отправить КП клиенту?',
    message: `КП ${q.number ?? ''} будет отправлено ${where}.`,
    confirmText: 'Отправить',
    cancelText: 'Отмена',
    type: 'info',
  })
  if (!ok) return
  await run('send', async () => {
    await kpApi.update(q.id, { ...edit.value! })
    const resp = await kpApi.approve(q.id)
    if (resp.quote.status === 'sent') {
      toast.success(`КП ${resp.quote.number ?? ''} отправлено`)
      if (resp.quote.delivery === 'link' && resp.quote.link) {
        await navigator.clipboard?.writeText(resp.quote.link).catch(() => undefined)
        toast.info('Ссылка на КП скопирована')
      }
    } else {
      toast.error(`Не отправилось: ${resp.quote.error ?? ''}`)
    }
    await refetch()
  })
}

async function rejectQuote() {
  const q = quote.value
  if (!q) return
  const ok = await confirmStore.confirm({
    title: 'Отклонить КП?',
    message: `Черновик ${q.number ?? ''} не уйдёт клиенту.`,
    confirmText: 'Отклонить',
    cancelText: 'Отмена',
    type: 'warning',
  })
  if (!ok) return
  await run('reject', async () => {
    await kpApi.reject(q.id, 'Отклонено из карточки звонка')
    await refetch()
  })
}

function openPdf() {
  const q = quote.value
  if (q) return run('pdf', () => kpApi.openPdf(q.id))
}

// ─── Formatting ───
function mmss(sec: number) {
  const s = Math.max(0, Math.floor(sec || 0))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}
function money(v: number | null | undefined, currency = '₸') {
  if (v === null || v === undefined) return '—'
  return `${Number(v).toLocaleString('ru-RU', { maximumFractionDigits: 2 })} ${currency}`
}
function when(iso?: string | null) {
  if (!iso) return ''
  return new Date(iso.endsWith('Z') ? iso : `${iso}Z`).toLocaleString('ru-RU')
}
const kpStatusLabel: Record<string, string> = {
  pending: 'Черновик — ждёт отправки',
  sending: 'Отправляется',
  sent: 'Отправлено',
  viewed: 'Просмотрено клиентом',
  clarification: 'Уточнение',
  accepted: 'Принято',
  expired: 'Истекло',
  lost: 'Проиграно',
  rejected: 'Отклонено',
  superseded: 'Заменено',
  failed: 'Ошибка отправки',
}
</script>

<template>
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" @click.self="emit('close')">
    <div class="bg-card border border-border rounded-lg shadow-xl w-full max-w-3xl max-h-[90vh] flex flex-col">
      <!-- Header -->
      <div class="p-4 border-b border-border flex items-start gap-3">
        <div
          :class="['p-2 rounded-full', call?.direction === 'incoming' ? 'bg-blue-500/20' : 'bg-green-500/20']"
        >
          <PhoneIncoming v-if="call?.direction === 'incoming'" class="w-5 h-5 text-blue-500" />
          <PhoneOutgoing v-else class="w-5 h-5 text-green-500" />
        </div>
        <div class="flex-1 min-w-0">
          <div class="font-semibold font-mono">{{ call?.caller_number ?? '…' }}</div>
          <div class="text-sm text-muted-foreground">
            {{ when(call?.started_at) }}
            <template v-if="call?.duration_seconds"> · {{ mmss(call.duration_seconds) }}</template>
          </div>
        </div>
        <button class="p-2 hover:bg-secondary rounded" title="Закрыть" @click="emit('close')">
          <X class="w-4 h-4" />
        </button>
      </div>

      <div v-if="isLoading" class="p-8 flex justify-center">
        <Loader2 class="w-6 h-6 animate-spin text-muted-foreground" />
      </div>

      <template v-else-if="data">
        <!-- Recording + analysis status -->
        <div class="px-4 py-3 border-b border-border space-y-2">
          <div class="flex items-center gap-3 flex-wrap">
            <template v-if="call?.has_recording">
              <audio v-if="audioUrl" :src="audioUrl" controls autoplay class="h-9 flex-1 min-w-[240px]" />
              <button
                v-else
                class="flex items-center gap-2 px-3 py-1.5 rounded bg-secondary hover:bg-secondary/80 text-sm"
                :disabled="audioLoading"
                @click="loadAudio"
              >
                <Loader2 v-if="audioLoading" class="w-4 h-4 animate-spin" />
                <Play v-else class="w-4 h-4" />
                Прослушать запись
              </button>
            </template>
            <span v-else class="text-sm text-muted-foreground">Записи этого звонка нет</span>

            <span
              v-if="analysis"
              :class="[
                'ml-auto flex items-center gap-1.5 text-xs px-2 py-1 rounded',
                analysis.status === 'failed'
                  ? 'bg-red-500/20 text-red-500'
                  : running
                    ? 'bg-yellow-500/20 text-yellow-600'
                    : 'bg-green-500/20 text-green-600',
              ]"
            >
              <Loader2 v-if="running" class="w-3 h-3 animate-spin" />
              {{ statusLabel[analysis.status] ?? analysis.status }}
            </span>
          </div>
          <div v-if="analysis?.error" class="text-sm text-red-500">{{ analysis.error }}</div>
        </div>

        <!-- Tabs -->
        <div class="flex gap-1 px-4 pt-3 border-b border-border">
          <button
            v-for="t in [
              { id: 'dialog', label: 'Текст диалога', icon: MessageSquare },
              { id: 'summary', label: 'Саммари', icon: Sparkles },
              { id: 'kp', label: 'КП', icon: FileText },
            ]"
            :key="t.id"
            :class="[
              'flex items-center gap-2 px-3 py-2 text-sm border-b-2 -mb-px',
              tab === t.id ? 'border-primary text-foreground' : 'border-transparent text-muted-foreground hover:text-foreground',
            ]"
            @click="tab = t.id as Tab"
          >
            <component :is="t.icon" class="w-4 h-4" />
            {{ t.label }}
            <span
              v-if="t.id === 'kp' && (analysis?.kp_needed || quote)"
              class="w-2 h-2 rounded-full bg-orange-500"
              title="Клиенту нужно КП"
            />
          </button>
        </div>

        <div class="p-4 overflow-y-auto flex-1">
          <!-- Dialog -->
          <template v-if="tab === 'dialog'">
            <div v-if="analysis?.transcript?.length" class="space-y-2">
              <div
                v-for="(seg, i) in analysis.transcript"
                :key="i"
                :class="['flex', seg.speaker === 'us' ? 'justify-end' : 'justify-start']"
              >
                <div
                  :class="[
                    'max-w-[80%] rounded-lg px-3 py-2 text-sm',
                    seg.speaker === 'us' ? 'bg-primary/15' : 'bg-secondary',
                  ]"
                >
                  <div class="text-xs text-muted-foreground mb-0.5">
                    {{ seg.speaker === 'us' ? 'Мы' : 'Клиент' }}
                    <template v-if="seg.end"> · {{ mmss(seg.start) }}</template>
                  </div>
                  <div class="whitespace-pre-wrap">{{ seg.text }}</div>
                </div>
              </div>
              <div class="text-xs text-muted-foreground pt-2">
                Автоматическая расшифровка ({{ analysis.stt_engine }}), возможны ошибки распознавания.
              </div>
            </div>
            <div v-else class="text-center text-muted-foreground py-8">
              <template v-if="running">Расшифровка начнётся/идёт — текст появится здесь.</template>
              <template v-else-if="call?.has_recording">Расшифровки пока нет.</template>
              <template v-else>Нет записи — расшифровывать нечего.</template>
            </div>
            <div v-if="call?.has_recording" class="pt-4 flex justify-end">
              <button
                class="flex items-center gap-2 px-3 py-1.5 rounded bg-secondary hover:bg-secondary/80 text-sm disabled:opacity-50"
                :disabled="busy !== null || running"
                @click="retranscribe"
              >
                <Loader2 v-if="busy === 'transcribe'" class="w-4 h-4 animate-spin" />
                <RefreshCw v-else class="w-4 h-4" />
                {{ analysis?.transcript?.length ? 'Расшифровать заново' : 'Расшифровать' }}
              </button>
            </div>
          </template>

          <!-- Summary -->
          <template v-if="tab === 'summary'">
            <div v-if="analysis?.summary" class="space-y-3">
              <div class="whitespace-pre-wrap text-sm leading-relaxed">{{ analysis.summary }}</div>
              <div
                v-if="analysis.kp_needed"
                class="flex items-start gap-2 p-3 rounded bg-orange-500/10 border border-orange-500/30 text-sm"
              >
                <FileText class="w-4 h-4 text-orange-500 mt-0.5 shrink-0" />
                <div>
                  <div class="font-medium">Клиенту нужно КП</div>
                  <div v-if="analysis.kp_reason" class="text-muted-foreground">{{ analysis.kp_reason }}</div>
                  <button class="text-primary hover:underline mt-1" @click="tab = 'kp'">Перейти к КП →</button>
                </div>
              </div>
            </div>
            <div v-else class="text-center text-muted-foreground py-8">
              {{ running ? 'Саммари появится после расшифровки.' : 'Саммари ещё нет.' }}
            </div>
            <div class="pt-4 flex justify-end">
              <button
                class="flex items-center gap-2 px-3 py-1.5 rounded bg-primary text-primary-foreground hover:bg-primary/90 text-sm disabled:opacity-50"
                :disabled="busy !== null || running || !analysis?.transcript?.length"
                @click="resummarize"
              >
                <Loader2 v-if="busy === 'summary'" class="w-4 h-4 animate-spin" />
                <Sparkles v-else class="w-4 h-4" />
                {{ analysis?.summary ? 'Сгенерировать заново' : 'Сгенерировать саммари' }}
              </button>
            </div>
          </template>

          <!-- КП -->
          <template v-if="tab === 'kp'">
            <!-- A draft / sent КП exists -->
            <div v-if="quote && edit" class="space-y-4">
              <div class="flex items-center gap-3 flex-wrap">
                <span class="font-semibold">{{ quote.number ?? `КП #${quote.id}` }}</span>
                <span class="text-xs px-2 py-1 rounded bg-secondary">{{ kpStatusLabel[quote.status] ?? quote.status }}</span>
                <span class="ml-auto font-medium">{{ money(quote.total, quote.currency ?? '₸') }}</span>
              </div>
              <div class="text-sm text-muted-foreground">
                {{ quote.customer.name }}<template v-if="quote.valid_until"> · действует до {{ quote.valid_until }}</template>
              </div>

              <table class="w-full text-sm">
                <thead class="text-muted-foreground text-xs">
                  <tr><th class="text-left py-1">Позиция</th><th class="text-right">Кол-во</th><th class="text-right">Цена</th></tr>
                </thead>
                <tbody class="divide-y divide-border">
                  <tr v-for="(it, i) in quote.items" :key="i">
                    <td class="py-1.5">{{ it.name }} <span class="text-muted-foreground">{{ it.sku }}</span></td>
                    <td class="text-right">{{ it.count }}</td>
                    <td class="text-right">{{ money(it.price, quote.currency ?? '₸') }}</td>
                  </tr>
                </tbody>
              </table>

              <div v-if="quote.flags?.length" class="p-3 rounded bg-yellow-500/10 border border-yellow-500/30 text-sm space-y-1">
                <div class="font-medium flex items-center gap-2"><AlertTriangle class="w-4 h-4 text-yellow-600" /> Не вошло в КП — подобрать вручную</div>
                <div v-for="(f, i) in quote.flags" :key="i" class="text-muted-foreground">{{ f }}</div>
              </div>

              <template v-if="isDraft">
                <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <label class="text-sm">
                    <span class="text-muted-foreground">Как отправить</span>
                    <select v-model="edit.delivery" class="mt-1 w-full px-2 py-1.5 rounded bg-secondary border border-border">
                      <option value="whatsapp">WhatsApp</option>
                      <option value="email">Почта (PDF)</option>
                      <option value="link">Ссылкой (отправлю сам)</option>
                    </select>
                  </label>
                  <template v-if="edit.delivery === 'whatsapp'">
                    <label class="text-sm">
                      <span class="text-muted-foreground">Номер клиента</span>
                      <input v-model="edit.target" class="mt-1 w-full px-2 py-1.5 rounded bg-secondary border border-border font-mono" />
                    </label>
                    <label class="text-sm">
                      <span class="text-muted-foreground">С какого WhatsApp</span>
                      <select v-model="edit.channel_instance_id" class="mt-1 w-full px-2 py-1.5 rounded bg-secondary border border-border">
                        <option v-for="inst in waInstances" :key="inst.instance_id" :value="inst.instance_id">
                          {{ inst.name || inst.instance_id }}
                        </option>
                      </select>
                    </label>
                  </template>
                  <label v-else-if="edit.delivery === 'email'" class="text-sm sm:col-span-2">
                    <span class="text-muted-foreground">Почта клиента</span>
                    <input v-model="edit.email" type="email" class="mt-1 w-full px-2 py-1.5 rounded bg-secondary border border-border" />
                  </label>
                </div>
                <label class="block text-sm">
                  <span class="text-muted-foreground">Текст клиенту ({link} — ссылка на КП)</span>
                  <textarea v-model="edit.message" rows="4" class="mt-1 w-full px-2 py-1.5 rounded bg-secondary border border-border" />
                </label>
              </template>
              <div v-else-if="quote.message" class="text-sm whitespace-pre-wrap p-3 rounded bg-secondary">{{ quote.message }}</div>
              <div v-if="quote.error" class="text-sm text-red-500">{{ quote.error }}</div>

              <div class="flex flex-wrap gap-2 justify-end">
                <button class="flex items-center gap-2 px-3 py-1.5 rounded bg-secondary hover:bg-secondary/80 text-sm" :disabled="busy !== null" @click="openPdf">
                  <FileText class="w-4 h-4" /> PDF
                </button>
                <a
                  v-if="quote.edit_url"
                  :href="quote.edit_url"
                  target="_blank"
                  rel="noopener"
                  class="flex items-center gap-2 px-3 py-1.5 rounded bg-secondary hover:bg-secondary/80 text-sm"
                >
                  <ExternalLink class="w-4 h-4" /> Править позиции в PIM
                </a>
                <router-link
                  :to="{ path: '/crm', query: { tab: 'kp' } }"
                  class="flex items-center gap-2 px-3 py-1.5 rounded bg-secondary hover:bg-secondary/80 text-sm"
                >
                  CRM → КП
                </router-link>
                <template v-if="isDraft">
                  <button class="flex items-center gap-2 px-3 py-1.5 rounded bg-secondary hover:bg-secondary/80 text-sm text-red-500" :disabled="busy !== null" @click="rejectQuote">
                    <Ban class="w-4 h-4" /> Отклонить
                  </button>
                  <button class="flex items-center gap-2 px-3 py-1.5 rounded bg-secondary hover:bg-secondary/80 text-sm" :disabled="busy !== null" @click="saveQuote">
                    <Loader2 v-if="busy === 'save'" class="w-4 h-4 animate-spin" />
                    <Save v-else class="w-4 h-4" /> Сохранить
                  </button>
                  <button class="flex items-center gap-2 px-3 py-1.5 rounded bg-primary text-primary-foreground hover:bg-primary/90 text-sm" :disabled="busy !== null" @click="sendQuote">
                    <Loader2 v-if="busy === 'send'" class="w-4 h-4 animate-spin" />
                    <Send v-else class="w-4 h-4" /> Отправить клиенту
                  </button>
                </template>
              </div>
            </div>

            <!-- Positions matched, no PIM draft yet -->
            <div v-else-if="analysis?.kp_request" class="space-y-4">
              <div v-if="analysis.kp_reason" class="text-sm text-muted-foreground">Почему КП: {{ analysis.kp_reason }}</div>
              <div v-if="analysis.kp_request.summary" class="text-sm">{{ analysis.kp_request.summary }}</div>

              <table v-if="proposalItems.length" class="w-full text-sm">
                <thead class="text-muted-foreground text-xs">
                  <tr><th class="text-left py-1">Позиция из каталога</th><th class="text-right w-24">Кол-во</th><th class="text-right">Цена</th><th class="w-8" /></tr>
                </thead>
                <tbody class="divide-y divide-border">
                  <tr v-for="(it, i) in proposalItems" :key="i">
                    <td class="py-1.5">
                      {{ it.name }} <span class="text-muted-foreground">{{ it.sku }}</span>
                      <div v-if="it.query" class="text-xs text-muted-foreground">клиент: «{{ it.query }}»</div>
                    </td>
                    <td class="text-right">
                      <input v-model.number="it.count" type="number" min="1" class="w-20 px-2 py-1 rounded bg-secondary border border-border text-right" />
                    </td>
                    <td class="text-right">{{ money(it.price) }}</td>
                    <td class="text-right">
                      <button class="p-1 hover:bg-secondary rounded text-muted-foreground" title="Убрать" @click="proposalItems.splice(i, 1)">
                        <Trash2 class="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                </tbody>
                <tfoot>
                  <tr><td colspan="2" class="text-right pt-2 text-muted-foreground">Итого:</td><td class="text-right pt-2 font-medium">{{ money(proposalTotal) }}</td><td /></tr>
                </tfoot>
              </table>
              <div v-else class="text-sm text-muted-foreground">Ни одна позиция не нашлась в каталоге с ценой.</div>

              <div v-if="analysis.kp_request.flags?.length" class="p-3 rounded bg-yellow-500/10 border border-yellow-500/30 text-sm space-y-1">
                <div class="font-medium flex items-center gap-2"><AlertTriangle class="w-4 h-4 text-yellow-600" /> Подобрать вручную</div>
                <div v-for="(f, i) in analysis.kp_request.flags" :key="i" class="text-muted-foreground">{{ f }}</div>
              </div>

              <div v-if="!data.pim_configured" class="text-sm p-3 rounded bg-secondary">
                PIM на этой машине не подключён (<code>ARGS_PIM_API_KEY</code>) — черновик КП создать нельзя,
                позиции выше можно перенести вручную.
              </div>

              <div class="flex flex-wrap gap-2 justify-end">
                <button class="flex items-center gap-2 px-3 py-1.5 rounded bg-secondary hover:bg-secondary/80 text-sm" :disabled="busy !== null" @click="prepareKp">
                  <Loader2 v-if="busy === 'prepare'" class="w-4 h-4 animate-spin" />
                  <RefreshCw v-else class="w-4 h-4" /> Подобрать заново
                </button>
                <button
                  class="flex items-center gap-2 px-3 py-1.5 rounded bg-primary text-primary-foreground hover:bg-primary/90 text-sm disabled:opacity-50"
                  :disabled="busy !== null || !data.pim_configured || !proposalItems.length"
                  @click="createKp"
                >
                  <Loader2 v-if="busy === 'create'" class="w-4 h-4 animate-spin" />
                  <FileText v-else class="w-4 h-4" /> Создать черновик КП
                </button>
              </div>
            </div>

            <!-- Nothing yet -->
            <div v-else class="text-center py-8 space-y-3">
              <div class="text-muted-foreground">
                <template v-if="analysis?.kp_needed">Клиенту нужно КП: {{ analysis.kp_reason }}</template>
                <template v-else-if="analysis?.status === 'done'">В разговоре не было запроса на КП.</template>
                <template v-else>КП подбирается после расшифровки и саммари.</template>
              </div>
              <button
                class="inline-flex items-center gap-2 px-3 py-1.5 rounded bg-primary text-primary-foreground hover:bg-primary/90 text-sm disabled:opacity-50"
                :disabled="busy !== null || running || !analysis?.transcript?.length"
                @click="prepareKp"
              >
                <Loader2 v-if="busy === 'prepare'" class="w-4 h-4 animate-spin" />
                <FileText v-else class="w-4 h-4" /> Подобрать позиции для КП из разговора
              </button>
            </div>
          </template>
        </div>
      </template>
    </div>
  </div>
</template>
