import { api } from './client'

export type UniversalKind = 'telegram' | 'widget' | 'email'

/** Added by the API to an instance kept on both the workstation and the server. */
export interface UniversalInfo {
  state: 'active' | 'moving'
  /** The workstation shows "server": the instance works there, never in both places. */
  runs_on: 'here' | 'server'
  warnings: string[]
  error: string | null
  synced_at: string | null
}

export interface FailoverStatus {
  enabled: boolean
  backend: string
  role: 'workstation' | 'server' | null
  server_url: string | null
  engines: { base_url: string; up: boolean | null; since: number | null; error: string | null }[]
  candidates: { id: string; name?: string; model?: string }[]
}

export const universalApi = {
  /** role === null — a single machine, nothing to share with */
  status: () => api.get<{ role: 'workstation' | 'server' | null }>('/admin/universal'),

  set: (kind: UniversalKind, id: string, enabled: boolean) =>
    api.put<{ universal: UniversalInfo | null }>(
      `/admin/universal/${kind}/${encodeURIComponent(id)}`,
      { enabled },
    ),
}

export const failoverApi = {
  get: () => api.get<FailoverStatus>('/admin/llm/failover'),
  set: (enabled: boolean, backend: string) =>
    api.put<FailoverStatus>('/admin/llm/failover', { enabled, backend }),
}
