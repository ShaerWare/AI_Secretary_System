<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { ArrowLeftRight, CheckCircle2, CloudOff } from 'lucide-vue-next'
import { failoverApi, type CloudProvider } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'

const props = defineProps<{ providers: CloudProvider[] }>()
const { t } = useI18n()
const toast = useToastStore()
const authStore = useAuthStore()
const queryClient = useQueryClient()

const { data } = useQuery({
  queryKey: ['llm-failover'],
  queryFn: () => failoverApi.get(),
  refetchInterval: 5000,
})

const LOCAL = ['llamacpp', 'strata']
const hasLocal = computed(() => props.providers.some((p) => LOCAL.includes(p.provider_type)))
const cloud = computed(() =>
  props.providers.filter((p) => p.enabled && !LOCAL.includes(p.provider_type)),
)
const down = computed(() => data.value?.engines.find((e) => e.up === false))
const standIn = computed(() => {
  const first = data.value?.candidates[0]
  return first ? first.name || first.id : null
})

const save = useMutation({
  mutationFn: (v: { enabled: boolean; backend: string }) => failoverApi.set(v.enabled, v.backend),
  onSuccess: (res) => {
    queryClient.setQueryData(['llm-failover'], res)
    toast.success(t('failover.saved'))
  },
  onError: (e: Error) => toast.error(e.message),
})
</script>

<template>
  <div v-if="data && hasLocal" class="bg-card rounded-lg border border-border p-4 space-y-3">
    <div class="flex items-start justify-between gap-3">
      <div>
        <h2 class="text-lg font-semibold flex items-center gap-2">
          <ArrowLeftRight class="w-5 h-5" />
          {{ t('failover.title') }}
        </h2>
        <p class="text-sm text-muted-foreground mt-1">{{ t('failover.hint') }}</p>
      </div>
      <input
        type="checkbox"
        class="w-5 h-5 mt-1 shrink-0"
        :aria-label="t('failover.title')"
        :checked="data.enabled"
        :disabled="save.isPending.value || !authStore.canManage('llm')"
        @change="save.mutate({ enabled: !data.enabled, backend: data.backend })"
      />
    </div>

    <template v-if="data.enabled">
      <label class="flex flex-wrap items-center gap-2 text-sm">
        {{ t('failover.standIn') }}
        <select
          class="px-3 py-1.5 bg-secondary rounded-lg"
          :value="data.backend"
          :disabled="save.isPending.value || !authStore.canManage('llm')"
          @change="
            save.mutate({ enabled: true, backend: ($event.target as HTMLSelectElement).value })
          "
        >
          <option value="auto">{{ t('failover.auto') }}</option>
          <option v-if="data.server_url" value="server">{{ t('failover.server') }}</option>
          <option v-for="p in cloud" :key="p.id" :value="`cloud:${p.id}`">{{ p.name }}</option>
        </select>
      </label>
      <p v-if="!standIn" class="flex items-center gap-2 text-sm text-red-500">
        <CloudOff class="w-4 h-4 shrink-0" /> {{ t('failover.noCandidate') }}
      </p>
      <p v-else-if="down" class="flex items-center gap-2 text-sm text-yellow-600">
        <CloudOff class="w-4 h-4 shrink-0" />
        {{ t('failover.down', { name: standIn }) }}
      </p>
      <p v-else class="flex items-center gap-2 text-sm text-green-600">
        <CheckCircle2 class="w-4 h-4 shrink-0" />
        {{ t('failover.up', { name: standIn }) }}
      </p>
    </template>
  </div>
</template>
