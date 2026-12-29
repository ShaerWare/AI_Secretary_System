import { computed, ref } from 'vue'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { useI18n } from 'vue-i18n'
import { universalApi, type UniversalInfo, type UniversalKind } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'

/** The «universal» checkbox of an instance form: shown, filled and applied on save. */
export function useUniversal(kind: UniversalKind, listKey: string) {
  const { t } = useI18n()
  const authStore = useAuthStore()
  const toast = useToastStore()
  const queryClient = useQueryClient()

  const { data } = useQuery({
    queryKey: ['universal-status'],
    queryFn: () => universalApi.status(),
    staleTime: 5 * 60_000,
  })
  const available = computed(() => !!data.value?.role && authStore.canManage('channels'))

  const wanted = ref(false)
  let current = false

  function init(instance?: { universal?: UniversalInfo | null } | null) {
    current = !!instance?.universal
    wanted.value = current
  }

  /** Call after the instance itself is saved: the switch sends the saved settings. */
  async function apply(id: string) {
    if (!available.value || wanted.value === current) return
    const enabled = wanted.value
    try {
      const { universal } = await universalApi.set(kind, id, enabled)
      current = enabled
      if (universal?.error) toast.error(universal.error)
      else toast.success(t(enabled ? 'universal.turnedOn' : 'universal.turnedOff'))
      for (const warning of universal?.warnings || []) toast.info(warning)
    } catch (e) {
      wanted.value = current
      toast.error(`${t('universal.failed')}: ${(e as Error).message}`)
    }
    queryClient.invalidateQueries({ queryKey: [listKey] })
  }

  return { available, wanted, init, apply }
}
