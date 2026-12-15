import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { activateDemoMode, isDemoActive, deactivateDemoMode } from '@/api/client'

// member = self-registered from the login page (backend modules/core/signup.py)
export type UserRole = 'admin' | 'user' | 'web' | 'guest' | 'member'

export interface User {
  id: number
  username: string
  role: UserRole
  workspace_id: number
}

// Check if we're in dev mode (Vite sets this)
const isDev = import.meta.env.DEV
const isDemo = import.meta.env.VITE_DEMO_MODE === 'true'

export type DeploymentMode = 'full' | 'cloud' | 'local'

const LEVEL_ORDER: Record<string, number> = { view: 1, edit: 2, manage: 3 }

function errorText(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

// JWT segments are base64url; plain atob() rejects '-' and '_'.
function decodeJwtPayload(jwt: string): Record<string, unknown> {
  const part = jwt.split('.')[1]
  if (!part) throw new Error('в ответе нет JWT')
  const b64 = part.replace(/-/g, '+').replace(/_/g, '/')
  return JSON.parse(atob(b64.padEnd(b64.length + ((4 - (b64.length % 4)) % 4), '=')))
}

function describeNetworkError(e: unknown): string {
  if (typeof navigator !== 'undefined' && !navigator.onLine) {
    return 'Нет подключения к интернету — браузер офлайн.'
  }
  return (
    `Запрос не дошёл до сервера ${location.host} (${errorText(e)}). ` +
    'Сервер ответа не получил: проверьте сеть, VPN/прокси и DNS; ' +
    'если панель открылась из кэша PWA — обновите страницу с очисткой кэша.'
  )
}

// Turn a non-2xx login response into the real reason. The body is not always JSON:
// nginx answers 502/504 with an HTML page while the orchestrator restarts.
async function describeHttpError(response: Response): Promise<string> {
  const status = `HTTP ${response.status}${response.statusText ? ' ' + response.statusText : ''}`
  let detail = ''
  const body = await response.text().catch(() => '')
  try {
    const data = JSON.parse(body)
    const d = data?.detail ?? data?.error ?? data?.message
    detail = typeof d === 'string' ? d : d ? JSON.stringify(d) : ''
  } catch {
    // not JSON
  }

  if (response.status === 401) return detail || 'Неверный логин или пароль'
  if (response.status === 429) {
    return `Слишком много попыток входа, подождите минуту (${status}${detail ? ': ' + detail : ''})`
  }
  if (response.status === 502 || response.status === 503 || response.status === 504) {
    return (
      `Бэкенд не отвечает (${status}): nginx работает, но сервис за ним недоступен — ` +
      'скорее всего перезапускается, попробуйте через пару минут.'
    )
  }
  if (detail) return `${detail} (${status})`
  if (response.status >= 500) return `Внутренняя ошибка сервера (${status}) — смотрите логи сервиса.`
  return `Сервер отклонил вход (${status})`
}

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string | null>(localStorage.getItem('admin_token'))
  const user = ref<User | null>(null)
  const deploymentMode = ref<DeploymentMode>('full')
  const isLoading = ref(false)
  const error = ref<string | null>(null)
  const permissions = ref<Record<string, string>>({})

  const isAuthenticated = computed(() => !!token.value)
  const isAdmin = computed(() => canManage('users'))
  const isCloudMode = computed(() => deploymentMode.value === 'cloud')
  const isChatOnlyUser = computed(() => {
    // Once permissions loaded, use RBAC check
    if (Object.keys(permissions.value).length > 0) return !isAdmin.value
    // Before permissions load, use JWT role as early hint
    return isAuthenticated.value && user.value?.role !== 'admin'
  })

  function hasModule(module: string): boolean {
    return module in permissions.value
  }
  function canView(module: string): boolean {
    return (LEVEL_ORDER[permissions.value[module]] ?? 0) >= 1
  }
  function canEdit(module: string): boolean {
    return (LEVEL_ORDER[permissions.value[module]] ?? 0) >= 2
  }
  function canManage(module: string): boolean {
    return (LEVEL_ORDER[permissions.value[module]] ?? 0) >= 3
  }

  // Fetch deployment mode from backend
  async function fetchDeploymentMode() {
    try {
      const response = await fetch('/admin/deployment-mode')
      if (response.ok) {
        const data = await response.json()
        deploymentMode.value = data.mode || 'full'
      }
    } catch {
      // Default to full if backend unreachable
    }
  }

  // Fetch permissions from backend
  async function fetchPermissions() {
    try {
      const resp = await fetch('/admin/auth/permissions', { headers: getAuthHeaders() })
      if (resp.ok) {
        permissions.value = await resp.json()
      } else if (resp.status === 401) {
        // Token invalid/expired/session revoked — force logout
        logout()
      }
    } catch { /* default empty */ }
  }

  // Initialize from localStorage
  if (token.value) {
    try {
      const payload = JSON.parse(atob(token.value.split('.')[1]))
      user.value = {
        id: payload.user_id || 0,
        username: payload.sub,
        role: payload.role,
        workspace_id: payload.workspace_id || 1,
      }
      if (payload.demo) {
        // Demo session — use demo interceptor, don't hit backend
        deploymentMode.value = 'full'
        activateDemoMode().then(() => fetchPermissions())
      } else {
        // Real session — fetch from backend
        fetchDeploymentMode()
        fetchPermissions()
      }
    } catch {
      token.value = null
      localStorage.removeItem('admin_token')
    }
  }

  // Create a mock JWT for dev mode when backend is unavailable
  function createDevToken(username: string): string {
    const header = btoa(JSON.stringify({ alg: 'HS256', typ: 'JWT' }))
    const payload = btoa(JSON.stringify({
      sub: username,
      user_id: 0,
      role: 'admin',
      workspace_id: 1,
      exp: Math.floor(Date.now() / 1000) + 86400, // 24 hours
      iat: Math.floor(Date.now() / 1000),
      demo: true,
    }))
    const signature = btoa('demo-signature')
    return `${header}.${payload}.${signature}`
  }

  async function loginAsDemo(username: string): Promise<boolean> {
    await activateDemoMode()
    const devToken = createDevToken(username)
    token.value = devToken
    localStorage.setItem('admin_token', devToken)
    user.value = { id: 0, username, role: 'admin' as UserRole, workspace_id: 1 }
    deploymentMode.value = 'full'
    // Fetch permissions from demo interceptor
    await fetchPermissions()
    localStorage.removeItem('chat-fullscreen')
    error.value = null
    return true
  }

  async function login(username: string, password: string): Promise<boolean> {
    isLoading.value = true
    error.value = null

    try {
      // admin/admin always enters demo mode (offline, mock data)
      if (username === 'admin' && password === 'admin') {
        return await loginAsDemo(username)
      }

      let response: Response
      try {
        response = await fetch('/admin/auth/login', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ username, password })
        })
      } catch (e) {
        // The request never got an HTTP answer: no network, DNS, VPN/proxy, blocked by the
        // browser. The page itself may still render from the PWA cache.
        if (isDev || isDemo) {
          console.warn('⚠️ Dev/Demo mode: Backend unavailable, using mock authentication')
          return await loginAsDemo(username)
        }
        error.value = describeNetworkError(e)
        return false
      }

      if (!response.ok) {
        error.value = await describeHttpError(response)
        return false
      }

      let data: { access_token?: string }
      let payload: Record<string, unknown>
      try {
        data = await response.json()
        payload = decodeJwtPayload(data.access_token ?? '')
      } catch (e) {
        error.value = `Сервер ответил ${response.status}, но ответ не похож на токен входа: ${errorText(e)}`
        return false
      }
      await applyToken(data.access_token ?? '', payload)
      return true
    } catch (e) {
      // Anything left here is a bug on our side, not a dead backend — say what it was.
      console.error('Login failed', e)
      error.value = `Ошибка входа в самой панели: ${errorText(e)}`
      return false
    } finally {
      isLoading.value = false
    }
  }

  async function applyToken(accessToken: string, payload: Record<string, unknown>) {
    token.value = accessToken || null
    localStorage.setItem('admin_token', accessToken)
    user.value = {
      id: (payload.user_id as number) || 0,
      username: payload.sub as string,
      role: payload.role as UserRole,
      workspace_id: (payload.workspace_id as number) || 1,
    }

    // Fetch deployment mode and permissions from backend
    await fetchDeploymentMode()
    await fetchPermissions()

    // Clear stale zen mode from localStorage to prevent stuck fullscreen
    localStorage.removeItem('chat-fullscreen')
  }

  // Sign in with a token the backend already issued (self-registration, recovery).
  async function loginWithToken(accessToken: string): Promise<void> {
    error.value = null
    await applyToken(accessToken, decodeJwtPayload(accessToken))
  }

  // Swap in a token reissued by the backend (e.g. after a password change revokes
  // every existing session) without a full re-login.
  function setToken(newToken: string) {
    token.value = newToken
    localStorage.setItem('admin_token', newToken)
  }

  function logout() {
    if (isDemoActive()) {
      deactivateDemoMode()
    }
    token.value = null
    user.value = null
    permissions.value = {}
    localStorage.removeItem('admin_token')
  }

  function getAuthHeaders(): Record<string, string> {
    if (token.value) {
      return { 'Authorization': `Bearer ${token.value}` }
    }
    return {}
  }

  // Check if token is expired
  function isTokenExpired(): boolean {
    if (!token.value) return true
    try {
      const payload = JSON.parse(atob(token.value.split('.')[1]))
      return payload.exp * 1000 < Date.now()
    } catch {
      return true
    }
  }

  return {
    token,
    user,
    deploymentMode,
    isLoading,
    error,
    permissions,
    isAuthenticated,
    isAdmin,
    isCloudMode,
    isChatOnlyUser,
    hasModule,
    canView,
    canEdit,
    canManage,
    login,
    loginWithToken,
    logout,
    setToken,
    getAuthHeaders,
    isTokenExpired
  }
})
