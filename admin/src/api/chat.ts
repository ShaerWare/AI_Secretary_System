import { api, createSSE, getAuthHeaders } from "./client";
import type { WorkroomSessionInfo } from "./workroom";

export interface ChatImage {
  id: string;
  url: string;
  thumb_url?: string | null;
  ocr_text?: string | null;
  width: number;
  height: number;
  original_name: string;
  size?: number;
  mime_type?: string;
  is_image?: boolean;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  timestamp: string;
  edited?: boolean;
  parent_id?: string | null;
  is_active?: boolean;
  metadata?: {
    images?: ChatImage[];
  } | null;
}

export interface SiblingInfo {
  index: number;
  total: number;
  siblings: string[];
}

export interface BranchNode {
  id: string;
  role: string;
  content_preview: string;
  is_active: boolean;
  is_pinned?: boolean;
  branch_name?: string;
  children: BranchNode[];
}

export interface BranchSearchMatch {
  id: string;
  role: string;
  content_preview: string;
  is_active: boolean;
  branch_name?: string;
  match_count: number;
  parent_id?: string | null;
}

export interface TokenUsage {
  tokens: number;
  context_window: number;
  percent: number;
  trimmed?: boolean;
}

/** Persona (LLM preset) attachable to a chat: prompt + generation params. */
export interface ChatPersona {
  id: string;
  name: string;
  description?: string | null;
  system_prompt: string;
  params: {
    temperature?: number;
    max_tokens?: number;
    top_p?: number;
    repetition_penalty?: number;
  };
}

export interface ChatSession {
  id: string;
  title: string;
  messages: ChatMessage[];
  system_prompt?: string;
  /** Attached LLMPreset id; empty/absent = no persona. */
  llm_persona?: string | null;
  pinned?: boolean;
  context_files?: { name: string; content: string }[];
  source?: "admin" | "telegram" | "widget" | "whatsapp" | null;
  source_id?: string;
  owner_id?: number | null;
  rag_mode?: string | null;
  knowledge_collection_ids?: number[] | null;
  web_search_enabled?: boolean;
  created: string;
  updated: string;
  sibling_info?: Record<string, SiblingInfo>;
  token_usage?: TokenUsage;
  is_shared_with_me?: boolean;
  share_permission?: string;
  share_count?: number;
  /** Set when the chat belongs to a workroom project (prompt and LLM forced by the server). */
  workroom?: WorkroomSessionInfo | null;
}

export interface ChatSessionSummary {
  id: string;
  title: string;
  pinned?: boolean;
  message_count: number;
  last_message?: string;
  source?: "admin" | "telegram" | "widget" | "whatsapp" | null;
  source_id?: string;
  owner_id?: number | null;
  created: string;
  updated: string;
  is_shared_with_me?: boolean;
  share_permission?: string;
  share_count?: number;
  is_default_mobile?: boolean;
}

export interface ChatShare {
  id: number;
  session_id: string;
  user_id: number;
  permission: string;
  shared_by: number | null;
  shared_at: string;
  username: string;
  display_name: string | null;
}

export interface ShareableUser {
  id: number;
  username: string;
  display_name: string | null;
  role: string;
}

export interface ChatSessionPrompt {
  id: number;
  session_id: string;
  name: string | null;
  content: string;
  is_active: boolean;
  position: number;
  created?: string;
  updated?: string;
}

export interface GroupedSessions {
  admin: ChatSessionSummary[];
  telegram: ChatSessionSummary[];
  widget: ChatSessionSummary[];
  whatsapp: ChatSessionSummary[];
  unknown: ChatSessionSummary[];
}

// Chat API
// <img>/<a download> requests can't carry an Authorization header, so the backend
// also accepts the JWT as a ?token= query param on served files. Append it to
// same-origin chat image URLs as they enter the app (token is valid for hours, so
// it stays live for the render that immediately follows).
function tokenizeImageUrl(url?: string | null): string | null | undefined {
  if (!url || !url.startsWith("/admin/chat/images/")) return url;
  const token = localStorage.getItem("admin_token");
  if (!token) return url;
  return `${url}${url.includes("?") ? "&" : "?"}token=${encodeURIComponent(token)}`;
}

function tokenizeSessionImages(session: ChatSession): ChatSession {
  // Эндпоинты, которые раньше возвращали session, могут её больше не отдавать —
  // не роняем весь вызов из-за отсутствующего тела ответа.
  if (!session) return session;
  for (const m of session.messages || []) {
    for (const img of m.metadata?.images || []) {
      img.url = tokenizeImageUrl(img.url) as string;
      img.thumb_url = tokenizeImageUrl(img.thumb_url);
    }
  }
  return session;
}

export const chatApi = {
  // Sessions
  listSessions: (source?: string, excludeSource?: string) => {
    const params = new URLSearchParams();
    if (source) params.set("source", source);
    if (excludeSource) params.set("exclude_source", excludeSource);
    const qs = params.toString();
    return api.get<{ sessions: ChatSessionSummary[] }>(`/admin/chat/sessions${qs ? `?${qs}` : ""}`);
  },

  listSessionsGrouped: () =>
    api.get<{ sessions: GroupedSessions; grouped: true }>("/admin/chat/sessions?group_by=source"),

  /** `llmBackend` (`cloud:<id>`) sizes `token_usage` for the model the chat answers with. */
  getSession: (sessionId: string, llmBackend?: string) =>
    api
      .get<{
        session: ChatSession;
      }>(`/admin/chat/sessions/${sessionId}` + (llmBackend ? `?llm_backend=${encodeURIComponent(llmBackend)}` : ""))
      .then((r) => ({ session: tokenizeSessionImages(r.session) })),

  createSession: (
    title?: string,
    systemPrompt?: string,
    source?: string,
    sourceId?: string,
    options?: { knowledgeCollectionIds?: number[]; ragMode?: string | null }
  ) =>
    api.post<{ session: ChatSession }>("/admin/chat/sessions", {
      title,
      system_prompt: systemPrompt,
      source,
      source_id: sourceId,
      knowledge_collection_ids: options?.knowledgeCollectionIds,
      rag_mode: options?.ragMode,
    }),

  listPersonas: () =>
    api.get<{ personas: ChatPersona[]; can_edit: boolean }>("/admin/chat/personas"),

  updateSession: (
    sessionId: string,
    data: {
      title?: string;
      system_prompt?: string;
      llm_persona?: string;
      pinned?: boolean;
      context_files?: { name: string; content: string }[];
      rag_mode?: string;
      knowledge_collection_ids?: number[];
      web_search_enabled?: boolean;
    }
  ) => api.put<{ session: ChatSession }>(`/admin/chat/sessions/${sessionId}`, data),

  deleteSession: (sessionId: string) =>
    api.delete<{ status: string }>(`/admin/chat/sessions/${sessionId}`),

  bulkDeleteSessions: (sessionIds: string[]) =>
    api.post<{ status: string; deleted: number }>("/admin/chat/sessions/bulk-delete", {
      session_ids: sessionIds,
    }),

  // Messages
  sendMessage: (sessionId: string, content: string) =>
    api.post<{ message: ChatMessage; response: ChatMessage }>(
      `/admin/chat/sessions/${sessionId}/messages`,
      { content }
    ),

  editMessage: (sessionId: string, messageId: string, content: string) =>
    api.put<{ message: ChatMessage; response?: ChatMessage }>(
      `/admin/chat/sessions/${sessionId}/messages/${messageId}`,
      { content }
    ),

  deleteMessage: (sessionId: string, messageId: string) =>
    api.delete<{ status: string }>(`/admin/chat/sessions/${sessionId}/messages/${messageId}`),

  regenerateResponse: (sessionId: string, messageId: string) =>
    api.post<{ response: ChatMessage }>(
      `/admin/chat/sessions/${sessionId}/messages/${messageId}/regenerate`
    ),

  summarizeBranch: (sessionId: string, messageId: string) =>
    api.post<{ summary: string }>(
      `/admin/chat/sessions/${sessionId}/messages/${messageId}/summarize`
    ),

  // Branches
  getBranches: (sessionId: string) =>
    api.get<{ branches: BranchNode[] }>(`/admin/chat/sessions/${sessionId}/branches`),

  // Бэкенд отдаёт только {status}: сессию и ветки фронт всё равно рефетчит
  // сразу после переключения (см. switchBranchMutation в ChatView).
  switchBranch: (sessionId: string, messageId: string) =>
    api.post<{ status: string }>(`/admin/chat/sessions/${sessionId}/branches/switch`, {
      message_id: messageId,
    }),

  newBranchFromScratch: (sessionId: string) =>
    api
      .post<{
        status: string;
        session: ChatSession;
      }>(`/admin/chat/sessions/${sessionId}/branches/new`)
      .then((r) => ({ ...r, session: tokenizeSessionImages(r.session) })),

  renameBranch: (sessionId: string, messageId: string, branchName: string) =>
    api.put<{ status: string; branch_name: string | null }>(
      `/admin/chat/sessions/${sessionId}/branches/${messageId}/rename`,
      { branch_name: branchName }
    ),

  pinBranch: (sessionId: string, messageId: string, pinned: boolean) =>
    api.put<{ status: string; pinned: boolean }>(
      `/admin/chat/sessions/${sessionId}/branches/${messageId}/pin`,
      { pinned }
    ),

  searchBranches: (sessionId: string, query: string, matchCase = false) =>
    api.get<{ matches: BranchSearchMatch[]; query: string; total: number }>(
      `/admin/chat/sessions/${sessionId}/branches/search?q=${encodeURIComponent(query)}&match_case=${matchCase}`
    ),

  // Streaming chat
  streamMessage: (
    sessionId: string,
    content: string,
    onChunk: (data: {
      type: string;
      content?: string;
      message?: ChatMessage;
      token_usage?: TokenUsage;
      query?: string;
      name?: string;
      found?: boolean;
    }) => void,
    llmOverride?: { llm_backend?: string; system_prompt?: string },
    widgetInstanceId?: string,
    imageIds?: string[]
  ) => {
    const controller = new AbortController();

    const body: Record<string, unknown> = { content };
    if (llmOverride) {
      body.llm_override = llmOverride;
    }
    if (widgetInstanceId) {
      body.widget_instance_id = widgetInstanceId;
    }
    if (imageIds?.length) {
      body.image_ids = imageIds;
    }

    fetch(`/admin/chat/sessions/${sessionId}/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...getAuthHeaders(),
      },
      body: JSON.stringify(body),
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) throw new Error("Stream failed");

        const reader = response.body?.getReader();
        if (!reader) return;

        const decoder = new TextDecoder();
        let buffer = "";
        let receivedDone = false;

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() || "";

          for (const line of lines) {
            if (line.startsWith("data: ")) {
              const data = line.slice(6);
              if (data === "[DONE]") {
                receivedDone = true;
                onChunk({ type: "done" });
              } else {
                try {
                  const parsed = JSON.parse(data);
                  if (
                    parsed.type === "done" ||
                    parsed.type === "assistant_message" ||
                    parsed.type === "error"
                  ) {
                    receivedDone = true;
                  }
                  onChunk(parsed);
                } catch {
                  // Ignore parse errors
                }
              }
            }
          }
        }

        // Stream ended without a terminal event — treat as error
        if (!receivedDone) {
          onChunk({ type: "error", content: "Stream ended unexpectedly" });
        }
      })
      .catch((e) => {
        if (e.name !== "AbortError") {
          onChunk({ type: "error", content: e.message });
        }
      });

    return { abort: () => controller.abort() };
  },

  // Get default system prompt
  getDefaultPrompt: () => api.get<{ prompt: string; persona: string }>("/admin/llm/prompt"),

  // Sharing
  getShares: (sessionId: string) =>
    api.get<{ shares: ChatShare[] }>(`/admin/chat/sessions/${sessionId}/shares`),

  shareSession: (sessionId: string, userId: number, permission: string = "read") =>
    api.post<{ share: ChatShare }>(`/admin/chat/sessions/${sessionId}/shares`, {
      user_id: userId,
      permission,
    }),

  updateSharePermission: (sessionId: string, userId: number, permission: string) =>
    api.put<{ status: string }>(`/admin/chat/sessions/${sessionId}/shares/${userId}`, {
      permission,
    }),

  removeShare: (sessionId: string, userId: number) =>
    api.delete<{ status: string }>(`/admin/chat/sessions/${sessionId}/shares/${userId}`),

  forkSession: (sessionId: string, title?: string) =>
    api.post<{ session: ChatSession }>(`/admin/chat/sessions/${sessionId}/fork`, { title }),

  getShareableUsers: (includeSelf = false) =>
    api.get<{ users: ShareableUser[] }>(
      `/admin/chat/shareable-users${includeSelf ? "?include_self=true" : ""}`
    ),

  // Default mobile chat
  getDefaultMobileUsers: (sessionId: string) =>
    api.get<{ users: { user_id: number; username: string; display_name: string }[] }>(
      `/admin/chat/sessions/${sessionId}/default-mobile-users`
    ),

  setDefaultMobile: (sessionId: string, userIds: number[]) =>
    api.put(`/admin/chat/sessions/${sessionId}/default-mobile`, { user_ids: userIds }),

  unsetDefaultMobile: (sessionId: string, userId: number) =>
    api.delete(`/admin/chat/sessions/${sessionId}/default-mobile/${userId}`),

  getMyDefaultMobileSession: () =>
    api.get<{ session_id: string | null }>("/admin/chat/my-default-mobile-session"),

  // Image upload
  uploadImage: (sessionId: string, file: File) =>
    api
      .upload<{ image: ChatImage }>(`/admin/chat/sessions/${sessionId}/upload-image`, file)
      .then((r) => {
        r.image.url = tokenizeImageUrl(r.image.url) as string;
        r.image.thumb_url = tokenizeImageUrl(r.image.thumb_url);
        return r;
      }),

  // Session prompts (named "roles")
  listPrompts: (sessionId: string) =>
    api.get<{ prompts: ChatSessionPrompt[] }>(`/admin/chat/sessions/${sessionId}/prompts`),

  createPrompt: (sessionId: string, data: { name?: string | null; content?: string }) =>
    api.post<{ prompt: ChatSessionPrompt }>(`/admin/chat/sessions/${sessionId}/prompts`, data),

  updatePrompt: (
    sessionId: string,
    promptId: number,
    data: { name?: string | null; content?: string }
  ) =>
    api.patch<{ prompt: ChatSessionPrompt }>(
      `/admin/chat/sessions/${sessionId}/prompts/${promptId}`,
      data
    ),

  activatePrompt: (sessionId: string, promptId: number) =>
    api.post<{ prompt: ChatSessionPrompt }>(
      `/admin/chat/sessions/${sessionId}/prompts/${promptId}/activate`,
      {}
    ),

  deletePrompt: (sessionId: string, promptId: number) =>
    api.delete<{ status: string }>(`/admin/chat/sessions/${sessionId}/prompts/${promptId}`),
};
