<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { AlertCircle, ArrowLeftRight } from 'lucide-vue-next'
import type { UniversalInfo } from '@/api'

const props = defineProps<{ info?: UniversalInfo | null; compact?: boolean }>()
const { t } = useI18n()

const trouble = computed(() => !!props.info?.error || !!props.info?.warnings.length)
const hint = computed(() => {
  if (!props.info) return ''
  const lines = [t(props.info.runs_on === 'server' ? 'universal.runsOnServer' : 'universal.runsHere')]
  if (props.info.error) lines.push(props.info.error)
  return [...lines, ...props.info.warnings].join('\n')
})
</script>

<template>
  <span
    v-if="info"
    :title="hint"
    :class="[
      'inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium rounded-full shrink-0',
      info.error ? 'bg-yellow-500/20 text-yellow-600' : 'bg-blue-500/20 text-blue-500',
    ]"
  >
    <AlertCircle v-if="trouble" class="w-3 h-3" />
    <ArrowLeftRight v-else class="w-3 h-3" />
    <span :class="{ 'sr-only': compact }">{{ t('universal.badge') }}</span>
  </span>
</template>
