import { api } from "./client";
import type { UniversalInfo } from "./universal";

/** A mailbox the assistant answers: IMAP in, SMTP out. */
export interface EmailInstance {
  id: string;
  name: string;
  description?: string | null;
  enabled: boolean;
  email_address: string;
  display_name?: string | null;
  imap_host: string;
  imap_port: number;
  imap_ssl: boolean;
  imap_username?: string | null;
  /** Write-only: never returned, empty on update keeps the saved one. */
  imap_password?: string;
  imap_password_masked?: string;
  imap_folder: string;
  smtp_host: string;
  smtp_port: number;
  smtp_security: "ssl" | "starttls" | "none";
  smtp_username?: string | null;
  smtp_password?: string;
  smtp_password_masked?: string;
  save_to_sent: boolean;
  poll_interval: number;
  llm_backend: string;
  system_prompt?: string | null;
  llm_params?: Record<string, unknown> | null;
  rag_mode: string;
  knowledge_collection_ids: number[];
  signature?: string | null;
  allowed_senders: string[];
  blocked_senders: string[];
  max_replies_per_hour: number;
  last_uid?: number;
  last_poll_at?: string | null;
  /** Kept on both machines (see api/universal.ts) */
  universal?: UniversalInfo | null;
  last_error?: string | null;
  owner_id?: number | null;
  created?: string | null;
  updated?: string | null;
}

export interface EmailLogEntry {
  id: number;
  instance_id: string;
  direction: "in" | "out";
  address: string;
  subject: string | null;
  message_id: string | null;
  session_id: string | null;
  preview: string | null;
  attachments: string[];
  status: "processed" | "skipped" | "error" | "sent" | "failed" | "queued";
  note: string | null;
  created: string | null;
}

export interface EmailLibraryFile {
  name: string;
  size: number;
}

export interface EmailTestResult {
  imap: { ok: boolean; error?: string; messages?: number; sent_folder?: string | null };
  smtp: { ok: boolean; error?: string };
}

export const emailApi = {
  list: () => api.get<{ instances: EmailInstance[] }>("/admin/email/instances"),

  create: (data: Partial<EmailInstance>) =>
    api.post<{ instance: EmailInstance }>("/admin/email/instances", data),

  update: (id: string, data: Partial<EmailInstance>) =>
    api.put<{ instance: EmailInstance }>(`/admin/email/instances/${id}`, data),

  delete: (id: string) => api.delete<{ status: string }>(`/admin/email/instances/${id}`),

  /** Check IMAP + SMTP with the form's values (blank passwords → saved ones). */
  test: (data: Partial<EmailInstance> & { instance_id?: string }) =>
    api.post<EmailTestResult>("/admin/email/test", data),

  pollNow: (id: string) =>
    api.post<{ status: string; handled?: number; error?: string }>(
      `/admin/email/instances/${id}/poll`
    ),

  messages: (id: string, limit = 100) =>
    api.get<{ messages: EmailLogEntry[] }>(`/admin/email/instances/${id}/messages?limit=${limit}`),

  files: (id: string) =>
    api.get<{ files: EmailLibraryFile[] }>(`/admin/email/instances/${id}/files`),

  uploadFile: (id: string, file: File) =>
    api.upload<{ file: EmailLibraryFile }>(`/admin/email/instances/${id}/files`, file),

  deleteFile: (id: string, name: string) =>
    api.delete<{ status: string }>(
      `/admin/email/instances/${id}/files/${encodeURIComponent(name)}`
    ),
};
