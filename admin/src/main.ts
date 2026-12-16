import { createApp } from 'vue'
import { createPinia } from 'pinia'
import piniaPluginPersistedstate from 'pinia-plugin-persistedstate'
import { VueQueryPlugin } from '@tanstack/vue-query'
import App from './App.vue'
import router from './router'
import { i18n } from './plugins/i18n'
import './assets/main.css'

const app = createApp(App)

// Pinia with persistence
const pinia = createPinia()
pinia.use(piniaPluginPersistedstate)

app.use(pinia)
// A 4xx (no permission, not found, bad request) will not change on a retry; the default
// 3 retries with 1-2-4 s backoff only occupied the browser's 6 HTTP/1.1 connections
// and delayed the chat's own requests on a slow link.
app.use(VueQueryPlugin, {
  queryClientConfig: {
    defaultOptions: {
      queries: {
        retry: (failureCount: number, error: unknown) => {
          const status = (error as { status?: number } | null)?.status
          if (status && status >= 400 && status < 500) return false
          return failureCount < 3
        },
      },
    },
  },
})
app.use(router)
app.use(i18n)

app.mount('#app')
