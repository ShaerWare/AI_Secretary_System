import { api } from './client'

/** Workroom bot where this admin account is linked to a staff member. */
export interface MyWorkroom {
  bot_id: string
  bot_name: string
  name: string
  admin: boolean
}

/** Enabled workroom bot in the user's workspace that this account is not linked to yet. */
export interface AvailableWorkroom {
  bot_id: string
  bot_name: string
  bot_username: string
}

export interface WorkroomProject {
  id: number
  name: string
  instructions: string
  visibility: 'shared' | 'private'
  owner_name: string
  is_owner: boolean
  can_manage: boolean
  archived: boolean
  chat_count: number
  updated: string
}

export interface WorkroomChat {
  session_id: string
  title: string
  author_name: string
  is_mine: boolean
  updated: string
}

export interface WorkroomLinkCode {
  code: string
  command: string
  bot_username: string
  expires_in: number
}

/** Present on a chat session that belongs to a workroom project. */
export interface WorkroomSessionInfo {
  bot_id: string
  project_id: number
  project_name: string
}

export interface WorkroomProjectInput {
  name?: string
  instructions?: string
  visibility?: 'shared' | 'private'
  archived?: boolean
}

const base = (botId: string) => `/admin/workroom/my/${encodeURIComponent(botId)}`

export const workroomApi = {
  my: () =>
    api.get<{ workrooms: MyWorkroom[]; available: AvailableWorkroom[] }>('/admin/workroom/my'),

  linkCode: (botId: string) =>
    api.post<WorkroomLinkCode>('/admin/workroom/my/link-code', { bot_id: botId }),

  listProjects: (botId: string, archived = false) =>
    api.get<{ projects: WorkroomProject[] }>(`${base(botId)}/projects?archived=${archived}`),

  createProject: (
    botId: string,
    data: { name: string; visibility: 'shared' | 'private'; instructions: string },
  ) => api.post<{ project: WorkroomProject }>(`${base(botId)}/projects`, data),

  updateProject: (botId: string, projectId: number, data: WorkroomProjectInput) =>
    api.patch<{ project: WorkroomProject }>(`${base(botId)}/projects/${projectId}`, data),

  listChats: (botId: string, projectId: number, offset = 0, limit = 30) =>
    api.get<{ project: WorkroomProject; chats: WorkroomChat[]; total: number; offset: number }>(
      `${base(botId)}/projects/${projectId}/chats?offset=${offset}&limit=${limit}`,
    ),

  createChat: (botId: string, projectId: number) =>
    api.post<{ session_id: string; project: WorkroomProject }>(
      `${base(botId)}/projects/${projectId}/chats`,
    ),
}
