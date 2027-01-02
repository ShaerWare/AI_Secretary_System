import { computed, watch } from 'vue'
import { useQuery } from '@tanstack/vue-query'
import { isDemoActive, siteVisitsApi } from '@/api'
import { useAuthStore } from '@/stores/auth'

/** Does this install count visits of the public site (SITE_VISITS_SECRET on the server)?
 *  The menu asks on every start of the panel, which also tells the counter that this
 *  browser and address are the owner's (site/v2/src/index.html skips `s24_own`). */
export function useSiteVisitsEnabled() {
  const authStore = useAuthStore()
  const { data } = useQuery({
    queryKey: ['site-visits-enabled'],
    queryFn: async () => (await siteVisitsApi.get(1)).enabled,
    enabled: computed(() => authStore.isAdmin),
    staleTime: 3_600_000,
    retry: false,
  })
  watch(
    data,
    (on) => {
      if (on && !isDemoActive()) localStorage.setItem('s24_own', '1')
    },
    { immediate: true },
  )
  return computed(() => data.value === true)
}
