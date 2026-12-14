import { api } from "./client";

export type AccessMode = "off" | "direct" | "relay";

export interface RelaySettings {
  server_addr: string;
  server_port: number;
  token: string; // masked when stored; send '' or the mask to keep it
  client_id: string;
}

export interface AccessSettings {
  mode: AccessMode;
  domains: string[];
  acme_email: string;
  upstream_port: number;
  https_port: number;
  http_port: number;
  relay: RelaySettings;
}

export interface AccessProcess {
  running: boolean;
  pid: number | null;
  uptime_seconds: number | null;
  restarts: number;
  last_exit: number | null;
  log_file: string;
  log_tail?: string;
}

export interface TunnelProxy {
  name: string;
  type: string;
  status: string;
  error: string | null;
}

export interface AccessStatus {
  settings: AccessSettings;
  platform: { os: string; arch: string };
  binaries: Record<"caddy" | "frpc", string | null>;
  processes: Record<string, AccessProcess>;
  last_error: string | null;
  lan_ip: string | null;
  tunnel: TunnelProxy[] | null;
}

export interface AccessCheck {
  mode: AccessMode;
  expected_ip?: string[];
  target?: string;
  domains: {
    domain: string;
    resolved: string[];
    dns_ok: boolean;
    https: { ok: boolean; status?: number; error?: string };
  }[];
}

export type AccessSettingsIn = Omit<AccessSettings, "upstream_port">;

export const networkApi = {
  getAccess: () => api.get<AccessStatus>("/admin/network/access"),
  saveAccess: (settings: AccessSettingsIn) =>
    api.put<AccessStatus>("/admin/network/access", settings),
  restart: () => api.post<AccessStatus>("/admin/network/access/restart"),
  install: (tools?: string[]) =>
    api.post<{
      installed: { tool: string; version: string; path: string }[];
      status: AccessStatus;
    }>("/admin/network/access/install", tools ? { tools } : {}),
  check: () => api.post<AccessCheck>("/admin/network/access/check"),
};
