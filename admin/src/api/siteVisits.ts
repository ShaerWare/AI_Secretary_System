import { api } from './client'

export interface SiteVisitsDay {
  date: string
  has_data: boolean
  estimated: boolean
  people: number
  views: number
  silent: number
  bots: number
  own: number
}

export interface SiteVisits {
  enabled: boolean
  days: SiteVisitsDay[]
  sources: Array<{ name: string; people: number }>
  pages: Array<{ path: string; people: number }>
  recent: Array<{
    time: string
    source: string
    device: 'desktop' | 'mobile'
    pages: string[]
    seconds: number | null
  }>
}

export const siteVisitsApi = {
  get: (days: number) => api.get<SiteVisits | { enabled: false }>(`/admin/site-visits?days=${days}`),
}
