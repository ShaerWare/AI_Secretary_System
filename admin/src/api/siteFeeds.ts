import { api } from './client'

/** A site's knowledge feed mirrored into a collection (token is write-only). */
export interface SiteFeed {
  id: number
  name: string
  url: string
  has_token: boolean
  collection_id: number | null
  enabled: boolean
  last_synced: string | null
  last_error: string | null
  sync_status: string
  document_count: number
  generated_at: string | null
  workspace_id: number
  created: string | null
  updated: string | null
}

export interface SiteFeedCreate {
  name: string
  url: string
  token?: string
  collection_id: number
  enabled?: boolean
}

export interface SiteFeedUpdate {
  name?: string
  url?: string
  token?: string
  collection_id?: number
  enabled?: boolean
}

export interface SiteFeedSyncResult {
  feed_id: number
  created: number
  updated: number
  deleted: number
  documents?: number
  skipped?: string[]
  error?: string
}

export const siteFeedsApi = {
  list: () => api.get<{ feeds: SiteFeed[] }>('/admin/site-feeds'),
  create: (data: SiteFeedCreate) => api.post<SiteFeed>('/admin/site-feeds', data),
  update: (id: number, data: SiteFeedUpdate) => api.patch<SiteFeed>(`/admin/site-feeds/${id}`, data),
  remove: (id: number) => api.delete<{ status: string }>(`/admin/site-feeds/${id}`),
  sync: (id: number) => api.post<SiteFeedSyncResult>(`/admin/site-feeds/${id}/sync`),
}
