import { api } from "./client";

// Workroom = the staff's Telegram bot workspace (projects with standing
// instructions, each with many chats). The app shows the same projects to an
// account linked to a staff member of a workroom bot.

export interface Workroom {
  bot_id: string;
  bot_name: string;
  name: string;
  admin: boolean;
}

export interface AvailableWorkroom {
  bot_id: string;
  bot_name: string;
  bot_username: string;
}

export interface MyWorkrooms {
  workrooms: Workroom[];
  available: AvailableWorkroom[];
}

export interface LinkCode {
  code: string;
  command: string;
  bot_username: string;
  expires_in: number;
}

export type ProjectVisibility = "shared" | "private";

export interface WorkProject {
  id: number;
  name: string;
  instructions: string;
  visibility: ProjectVisibility;
  owner_name: string;
  is_owner: boolean;
  can_manage: boolean;
  archived: boolean;
  chat_count: number;
  updated: string;
}

export interface WorkChat {
  session_id: string;
  title: string;
  author_name: string;
  is_mine: boolean;
  updated: string;
}

export interface WorkChatsPage {
  project: WorkProject;
  chats: WorkChat[];
  total: number;
  offset: number;
}

export interface SessionWorkroom {
  bot_id: string;
  project_id: number;
  project_name: string;
}

const enc = encodeURIComponent;

export const workroomApi = {
  getMy: () => api.get<MyWorkrooms>("/admin/workroom/my"),

  createLinkCode: (botId: string) =>
    api.post<LinkCode>("/admin/workroom/my/link-code", { bot_id: botId }),

  listProjects: (botId: string, archived = false) =>
    api.get<{ projects: WorkProject[] }>(
      `/admin/workroom/my/${enc(botId)}/projects?archived=${archived}`,
    ),

  createProject: (
    botId: string,
    data: { name: string; visibility: ProjectVisibility; instructions: string },
  ) =>
    api.post<{ project: WorkProject }>(
      `/admin/workroom/my/${enc(botId)}/projects`,
      data,
    ),

  updateProject: (
    botId: string,
    projectId: number,
    data: Partial<{
      name: string;
      instructions: string;
      visibility: ProjectVisibility;
      archived: boolean;
    }>,
  ) =>
    api.patch<{ project: WorkProject }>(
      `/admin/workroom/my/${enc(botId)}/projects/${projectId}`,
      data,
    ),

  listChats: (botId: string, projectId: number, offset = 0, limit = 30) =>
    api.get<WorkChatsPage>(
      `/admin/workroom/my/${enc(botId)}/projects/${projectId}/chats?offset=${offset}&limit=${limit}`,
    ),

  createChat: (botId: string, projectId: number) =>
    api.post<{ session_id: string; project: WorkProject }>(
      `/admin/workroom/my/${enc(botId)}/projects/${projectId}/chats`,
    ),
};
