import type { DemoRoute } from "./types";

// The demo runs in the browser only: internet access is shown switched off.
const status = () => ({
  settings: {
    mode: "off",
    domains: [],
    acme_email: "",
    upstream_port: 8002,
    https_port: 18443,
    http_port: 18080,
    relay: { server_addr: "", server_port: 7000, token: "", client_id: "demo" },
  },
  platform: { os: "linux", arch: "amd64" },
  binaries: { caddy: null, frpc: null },
  processes: {},
  last_error: null,
  lan_ip: "192.168.1.10",
  tunnel: null,
});

export const networkRoutes: DemoRoute[] = [
  {
    method: "GET",
    pattern: /^\/admin\/network\/access$/,
    handler: status,
  },
  {
    method: "POST",
    pattern: /^\/admin\/network\/access\/check$/,
    handler: () => ({ mode: "off", domains: [] }),
  },
];
