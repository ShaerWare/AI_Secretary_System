<script setup lang="ts">
// Body of the assistant switcher dropdown (rendered in both chat layouts):
// the assigned assistants, the user's own ones (delete), and «+ Новый ассистент».
import { nextTick, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Loader2, Plus, Trash2 } from 'lucide-vue-next'

export interface SwitcherAssistant {
  id: string
  title: string
  sessionId: string | null
  custom?: boolean
}

const props = defineProps<{
  assistants: SwitcherAssistant[]
  currentSessionId: string | null
  switchingId: string | null
  loading: boolean
  creating: boolean
}>()
const emit = defineEmits<{
  select: [a: SwitcherAssistant]
  create: [name: string]
  remove: [a: SwitcherAssistant]
}>()
const { t } = useI18n()

const naming = ref(false)
const name = ref('')
const input = ref<HTMLInputElement | null>(null)

async function startNaming() {
  naming.value = true
  name.value = ''
  await nextTick()
  input.value?.focus()
}

function submit() {
  const n = name.value.trim() || t('assistants.defaultName', { n: props.assistants.filter(a => a.custom).length + 1 })
  emit('create', n)
  naming.value = false
}

const isCurrent = (a: SwitcherAssistant) => !!a.sessionId && a.sessionId === props.currentSessionId
</script>

<template>
  <div class="max-h-[60vh] overflow-y-auto">
    <div v-if="loading && !assistants.length" class="px-3 py-2 text-xs text-muted-foreground flex items-center gap-2">
      <Loader2 class="w-3 h-3 animate-spin" /> {{ t('assistants.loading') }}
    </div>
    <div
      v-for="a in assistants"
      :key="a.id"
      class="group flex items-center hover:bg-secondary/30 transition-colors"
      :class="isCurrent(a) ? 'bg-primary/10' : ''"
    >
      <button
        :disabled="switchingId === a.id"
        class="flex-1 min-w-0 px-3 py-1.5 text-sm text-left flex items-center gap-2 disabled:opacity-50"
        @click="emit('select', a)"
      >
        <span class="w-1.5 h-1.5 rounded-full shrink-0" :class="isCurrent(a) ? 'bg-primary' : 'bg-muted-foreground/40'" />
        <span class="flex-1 truncate" :class="isCurrent(a) ? 'text-primary font-medium' : ''">{{ a.title }}</span>
        <Loader2 v-if="switchingId === a.id" class="w-3 h-3 animate-spin shrink-0" />
        <span
          v-else-if="!a.sessionId"
          class="text-[10px] uppercase tracking-wide text-muted-foreground/70 shrink-0"
        >{{ t('chatView.assistantNewBadge', 'new') }}</span>
      </button>
      <button
        v-if="a.custom"
        class="p-1.5 mr-1 rounded text-muted-foreground opacity-0 group-hover:opacity-100 focus:opacity-100 hover:text-red-500 transition"
        :title="t('assistants.delete')"
        @click.stop="emit('remove', a)"
      >
        <Trash2 class="w-3.5 h-3.5" />
      </button>
    </div>
  </div>

  <div class="border-t border-border/50 mt-1 pt-1">
    <form v-if="naming" class="px-2 py-1 flex gap-1" @submit.prevent="submit">
      <input
        ref="input"
        v-model="name"
        maxlength="80"
        class="flex-1 min-w-0 px-2 py-1 text-sm rounded-md bg-secondary border border-border focus:outline-none focus:ring-1 focus:ring-primary"
        :placeholder="t('assistants.namePlaceholder')"
        @keydown.esc.stop="naming = false"
      >
      <button type="submit" class="px-2 py-1 text-xs rounded-md bg-primary text-primary-foreground hover:bg-primary/90">
        {{ t('assistants.create') }}
      </button>
    </form>
    <button
      v-else
      :disabled="creating"
      data-tour="new-assistant"
      class="w-full px-3 py-1.5 text-sm text-left text-primary hover:bg-secondary/30 transition-colors flex items-center gap-2 disabled:opacity-50"
      @click="startNaming"
    >
      <Loader2 v-if="creating" class="w-3.5 h-3.5 animate-spin" />
      <Plus v-else class="w-3.5 h-3.5" />
      {{ t('assistants.new') }}
    </button>
  </div>
</template>
