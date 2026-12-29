import { api } from './client'

export interface LlmBackend {
  backend: string
  model: string
  api_url?: string | null
  provider_type?: string | null
  // Backend picked by hand in the admin ('vllm' | 'cloud:{id}'); null = automatic switching
  pinned?: string | null
}

// Cloud LLM Provider types
export interface CloudProvider {
  id: string
  name: string
  provider_type: string
  api_key_masked?: string
  api_key?: string
  base_url?: string | null
  model_name: string
  enabled: boolean
  is_default: boolean
  config?: Record<string, unknown>
  description?: string | null
  created?: string
  updated?: string
}

export interface ProviderType {
  name: string
  default_base_url: string | null
  default_models: string[]
  requires_base_url: boolean
  // sampling a local engine gets when its config sets none
  generation_defaults?: { temperature?: number; top_p?: number; top_k?: number }
}

export interface Persona {
  name: string
  full_name: string
}

// LLM Preset (vLLM generation parameters + system prompt)
export interface LlmPreset {
  id: string
  name: string
  description?: string | null
  system_prompt?: string | null
  temperature: number
  max_tokens: number
  top_p: number
  repetition_penalty: number
  is_default: boolean
  enabled: boolean
  created?: string
  updated?: string
}

export interface LlmParams {
  temperature: number
  max_tokens: number
  top_p: number
  top_k?: number
  repetition_penalty: number
}

export interface LlmModelInfo {
  id: string
  name: string
  full_name?: string
  description?: string
  size?: string
  features?: string[]
  start_flag?: string
  lora_support?: boolean
  vllm_model_name?: string
  lora?: string
  available?: boolean
}

// VLESS Proxy types
export interface ProxyInfo {
  index: number
  remark: string
  server: string
  security: string
  enabled: boolean
  fail_count: number
  is_current: boolean
}

export interface ProxyStatus {
  xray_available: boolean
  xray_path?: string | null
  is_running: boolean
  socks_port?: number
  http_port?: number
  configured: boolean
  fallback_enabled?: boolean
  total_proxies?: number
  enabled_proxies?: number
  current_proxy_index?: number
  current_proxy?: {
    remark: string
    server: string
    security: string
    fail_count: number
    enabled: boolean
  } | null
  proxies?: ProxyInfo[]
  // Legacy single proxy fields
  vless_server?: string | null
  vless_security?: string | null
}

export interface ProxyTestResult {
  status: string
  success: boolean
  message?: string
  error?: string
  proxy_index?: number
  proxy_remark?: string
  details?: {
    target?: string
    status_code?: number
  }
}

export interface ProxyTestMultipleResult {
  status: string
  total: number
  successful: number
  results: ProxyTestResult[]
  error?: string
}

export interface VlessValidation {
  valid: boolean
  error?: string
  config?: {
    server: string
    security: string
    transport: string
    remark: string
  }
}

export interface LlmModelsResponse {
  available_models: Record<string, LlmModelInfo>
  current_model: LlmModelInfo | null
  loaded_models: string[]
  backend: string
}

// LLM API
// Local engines (llama.cpp / Strata) sharing the workstation GPU
export interface LocalEngineProfile {
  id: string
  title: string
  engine: 'llamacpp' | 'strata'
  xtts: boolean
  port: number
  ncmoe: number | null
  mtp: boolean
  vram_reserve_mib: number | null
  base_url: string
  model: string
}

export interface LocalEnginesStatus {
  available: boolean
  active: string | null
  engine?: 'llamacpp' | 'strata' | null // what answers on the shared port now
  running: Record<string, boolean>
  switching_to?: string | null
  last_error?: string | null
  remote?: boolean // prod relaying to the workstation through the tunnel
  profiles: LocalEngineProfile[]
}

export const llmApi = {
  getBackend: () =>
    api.get<LlmBackend>('/admin/llm/backend'),

  setBackend: (backend: string, stopUnused: boolean = false) =>
    api.post<{
      status: string
      backend: string
      model?: string
      message?: string
      provider_id?: string
      provider_type?: string
    }>('/admin/llm/backend', { backend, stop_unused: stopUnused }),

  // Drop the manual pin: InternetMonitor switches the backend automatically again
  clearBackendPin: () =>
    api.delete<{ status: string; pinned: null; message?: string }>('/admin/llm/backend/pin'),

  getModels: () =>
    api.get<LlmModelsResponse>('/admin/llm/models'),

  // vLLM Model Selection
  getVllmModel: () =>
    api.get<{ model: string; source: string; env_model: string }>('/admin/llm/vllm-model'),

  setVllmModel: (model: string) =>
    api.post<{ status: string; model: string; message: string; container_id?: string }>(
      '/admin/llm/vllm-model',
      { model }
    ),

  getPersonas: () =>
    api.get<{ personas: Record<string, Persona> }>('/admin/llm/personas'),

  getCurrentPersona: () =>
    api.get<{ id: string; name: string }>('/admin/llm/persona'),

  setPersona: (persona: string) =>
    api.post<{ status: string; persona: string }>('/admin/llm/persona', { persona }),

  getParams: () =>
    api.get<{ params: LlmParams; provider_id?: string | null }>('/admin/llm/params'),

  setParams: (params: Partial<LlmParams>) =>
    api.post<{ status: string; params: LlmParams }>('/admin/llm/params', params),

  getPrompt: (persona: string) =>
    api.get<{ persona: string; prompt: string }>(`/admin/llm/prompt/${persona}`),

  setPrompt: (persona: string, prompt: string) =>
    api.post<{ status: string; persona: string }>(`/admin/llm/prompt/${persona}`, { prompt }),

  resetPrompt: (persona: string) =>
    api.post<{ status: string }>(`/admin/llm/prompt/${persona}/reset`),

  getHistory: () =>
    api.get<{ history: Array<{ role: string; content: string }>; count: number }>('/admin/llm/history'),

  clearHistory: () =>
    api.delete<{ status: string; cleared_messages: number }>('/admin/llm/history'),

  // Cloud LLM Providers API
  getProviders: (enabledOnly = false) =>
    api.get<{ providers: CloudProvider[]; provider_types: Record<string, ProviderType> }>(
      `/admin/llm/providers?enabled_only=${enabledOnly}`
    ),

  getProvider: (providerId: string, includeKey = false) =>
    api.get<{ provider: CloudProvider }>(
      `/admin/llm/providers/${providerId}?include_key=${includeKey}`
    ),

  createProvider: (data: Partial<CloudProvider>) =>
    api.post<{ status: string; provider: CloudProvider }>('/admin/llm/providers', data),

  updateProvider: (providerId: string, data: Partial<CloudProvider>) =>
    api.put<{ status: string; provider: CloudProvider }>(
      `/admin/llm/providers/${providerId}`,
      data
    ),

  deleteProvider: (providerId: string) =>
    api.delete<{ status: string; message: string }>(`/admin/llm/providers/${providerId}`),

  testProvider: (providerId: string) =>
    api.post<{ status: string; available: boolean; test_response?: string; message?: string }>(
      `/admin/llm/providers/${providerId}/test`
    ),

  setDefaultProvider: (providerId: string) =>
    api.post<{ status: string; message: string }>(
      `/admin/llm/providers/${providerId}/set-default`
    ),

  // VLESS Proxy API
  getProxyStatus: () =>
    api.get<{ status: string; proxy: ProxyStatus }>('/admin/llm/proxy/status'),

  testProxy: (vlessUrl: string) =>
    api.post<ProxyTestResult>('/admin/llm/proxy/test', { vless_url: vlessUrl }),

  testMultipleProxies: (vlessUrls: string[]) =>
    api.post<ProxyTestMultipleResult>('/admin/llm/proxy/test-multiple', { vless_urls: vlessUrls }),

  validateVlessUrl: (vlessUrl: string) =>
    api.get<VlessValidation>(`/admin/llm/proxy/validate?vless_url=${encodeURIComponent(vlessUrl)}`),

  resetProxies: () =>
    api.post<{ status: string; message: string }>('/admin/llm/proxy/reset'),

  switchToNextProxy: () =>
    api.post<{ status: string; proxy: ProxyStatus }>('/admin/llm/proxy/switch-next'),

  // Bridge API
  getBridgeStatus: () =>
    api.get<{ is_running: boolean; pid: number | null; port: number; url: string; uptime: number | null; permission_level: string }>(
      '/admin/llm/bridge/status'
    ),

  startBridge: () =>
    api.post<{ status: string; message?: string; error?: string }>('/admin/llm/bridge/start'),

  stopBridge: () =>
    api.post<{ status: string; message?: string }>('/admin/llm/bridge/stop'),

  // Local engines API
  getLocalEngines: () => api.get<LocalEnginesStatus>('/admin/llm/local-engines'),

  startLocalEngine: (profileId: string) =>
    api.post<{ status: string; profile: string }>(`/admin/llm/local-engines/${profileId}/start`),

  stopLocalEngines: (freeGpu: boolean) =>
    api.post<{ status: string; gpu_freed?: boolean }>(
      `/admin/llm/local-engines/stop${freeGpu ? '?free_gpu=true' : ''}`,
    ),

  // LLM Presets API
  getPresets: () =>
    api.get<{ presets: LlmPreset[] }>('/admin/llm/presets'),

  getPreset: (presetId: string) =>
    api.get<LlmPreset>(`/admin/llm/presets/${presetId}`),

  getCurrentPreset: () =>
    api.get<{ current: LlmPreset | null }>('/admin/llm/presets/current'),

  createPreset: (data: Partial<LlmPreset>) =>
    api.post<LlmPreset>('/admin/llm/presets', data),

  updatePreset: (presetId: string, data: Partial<LlmPreset>) =>
    api.put<LlmPreset>(`/admin/llm/presets/${presetId}`, data),

  deletePreset: (presetId: string) =>
    api.delete<{ status: string; deleted: string }>(`/admin/llm/presets/${presetId}`),

  activatePreset: (presetId: string) =>
    api.post<{ status: string; preset: LlmPreset; message: string }>(
      `/admin/llm/presets/${presetId}/activate`
    ),
}
