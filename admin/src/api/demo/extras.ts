import type { DemoRoute } from "./types";
import { getStore, daysAgo, minutesAgo, nowISO } from "./store";

// Mocks for endpoints the admin calls on page load that had no demo answer:
// without them a demo page fell back to {status: 'ok'} and showed empty lists.

// ── Chat: personas, branches, session roles ─────────────────────────

const demoPersonas = [
  {
    id: "anna",
    name: "Анна",
    description: "Дружелюбный секретарь: отвечает клиентам, собирает заявки",
    system_prompt: "Ты — Анна, вежливый AI-секретарь компании. Отвечай кратко и по делу.",
    params: { temperature: 0.7, max_tokens: 1024 },
  },
  {
    id: "marina",
    name: "Марина",
    description: "Строгий деловой стиль для B2B-переписки",
    system_prompt: "Ты — Марина, деловой ассистент отдела продаж. Пиши официально.",
    params: { temperature: 0.5, max_tokens: 1024 },
  },
  {
    id: "sales",
    name: "Менеджер по продажам",
    description: "Подбирает товар по каталогу и предлагает подготовить КП",
    system_prompt:
      "Ты — менеджер по продажам электротехники. Цены и наличие называй только из каталога.",
    params: { temperature: 0.4, max_tokens: 1500 },
  },
];

// Session roles: named system prompts, one active per session
interface DemoPrompt {
  id: number;
  session_id: string;
  name: string | null;
  content: string;
  is_active: boolean;
  position: number;
  created: string;
  updated: string;
}
const demoPrompts: DemoPrompt[] = [
  {
    id: 1,
    session_id: "session-admin-1",
    name: "Секретарь",
    content: "Ты — AI-секретарь компании. Отвечай кратко, на языке собеседника.",
    is_active: true,
    position: 0,
    created: daysAgo(2),
    updated: daysAgo(2),
  },
  {
    id: 2,
    session_id: "session-admin-1",
    name: "Аналитик",
    content: "Ты — аналитик. Отвечай структурированно: выводы, цифры, риски.",
    is_active: false,
    position: 1,
    created: daysAgo(1),
    updated: daysAgo(1),
  },
];
let promptSeq = 100;

function branchTree(sessionId: string) {
  const session = getStore().chatSessions.find((s) => s.id === sessionId);
  const msgs = session?.messages ?? [];
  // Linear history as a chain of single-child nodes
  let tree: unknown[] = [];
  for (let i = msgs.length - 1; i >= 0; i--) {
    const m = msgs[i];
    tree = [
      {
        id: m.id,
        role: m.role,
        content_preview: m.content.slice(0, 80),
        is_active: true,
        children: tree,
      },
    ];
  }
  return tree;
}

// ── Mobile app instances ("assistants") ─────────────────────────────

const demoMobileInstances = [
  {
    id: "mobile-sales",
    name: "Помощник менеджера",
    description: "Подбор товаров по каталогу и черновики КП",
    enabled: true,
    llm_backend: "vllm",
    llm_persona: "sales",
    system_prompt: "Ты — помощник менеджера по продажам. Цены только из каталога.",
    tts_engine: "xtts",
    tts_voice: "anna",
    rag_mode: "selected",
    knowledge_collection_ids: [2],
    owner_id: null,
    share_count: 3,
    created: daysAgo(30),
    updated: daysAgo(2),
  },
  {
    id: "mobile-lawyer",
    name: "Юрист РФ",
    description: "Ответы по ГК РФ со ссылками на статьи",
    enabled: true,
    llm_backend: "cloud:gemini-1",
    llm_persona: "marina",
    system_prompt: "Ты — юридический ассистент по праву РФ. Ссылайся на статьи.",
    tts_engine: "piper",
    tts_voice: "irina",
    rag_mode: "selected",
    knowledge_collection_ids: [101],
    owner_id: null,
    share_count: 1,
    created: daysAgo(20),
    updated: daysAgo(5),
  },
  {
    id: "mobile-accountant",
    name: "Бухгалтер РК",
    description: "Налоговый кодекс РК 2026, учёт и отчётность",
    enabled: true,
    llm_backend: "cloud:gemini-1",
    llm_persona: "marina",
    system_prompt: "Ты — бухгалтер-консультант по законодательству РК.",
    tts_engine: "piper",
    tts_voice: "irina",
    rag_mode: "selected",
    knowledge_collection_ids: [102],
    owner_id: null,
    share_count: 0,
    created: daysAgo(15),
    updated: daysAgo(15),
  },
];

// ── Profile, Google, WooCommerce ────────────────────────────────────

const demoProfile = {
  id: 0,
  username: "admin",
  display_name: "Администратор (демо)",
  role: "admin",
  created: "2026-01-15T10:00:00Z",
  last_login: nowISO(),
};

export const extrasRoutes: DemoRoute[] = [
  {
    method: "GET",
    pattern: /^\/admin\/chat\/personas$/,
    handler: () => ({ personas: demoPersonas, can_edit: true }),
  },
  {
    method: "GET",
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/branches$/,
    handler: ({ matches }) => ({ branches: branchTree(matches[1]) }),
  },
  {
    method: "GET",
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/branches\/search$/,
    handler: ({ searchParams }) => ({ matches: [], query: searchParams.get("q") ?? "", total: 0 }),
  },
  {
    method: "GET",
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/default-mobile-users$/,
    handler: () => ({ users: [] }),
  },
  {
    method: "GET",
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/prompts$/,
    handler: ({ matches }) => ({
      prompts: demoPrompts
        .filter((p) => p.session_id === matches[1])
        .sort((a, b) => a.position - b.position),
    }),
  },
  {
    method: "POST",
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/prompts$/,
    handler: ({ matches, body }) => {
      const b = (body || {}) as { name?: string | null; content?: string };
      const own = demoPrompts.filter((p) => p.session_id === matches[1]);
      const prompt: DemoPrompt = {
        id: ++promptSeq,
        session_id: matches[1],
        name: b.name ?? null,
        content: b.content ?? "",
        is_active: own.length === 0,
        position: own.length,
        created: nowISO(),
        updated: nowISO(),
      };
      demoPrompts.push(prompt);
      return { prompt };
    },
  },
  {
    method: "PATCH",
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/prompts\/(\d+)$/,
    handler: ({ matches, body }) => {
      const prompt = demoPrompts.find((p) => p.id === Number(matches[2]));
      if (prompt) Object.assign(prompt, body as object, { updated: nowISO() });
      return { prompt };
    },
  },
  {
    method: "POST",
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/prompts\/(\d+)\/activate$/,
    handler: ({ matches }) => {
      for (const p of demoPrompts) {
        if (p.session_id === matches[1]) p.is_active = p.id === Number(matches[2]);
      }
      return { prompt: demoPrompts.find((p) => p.id === Number(matches[2])) };
    },
  },
  {
    method: "DELETE",
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/prompts\/(\d+)$/,
    handler: ({ matches }) => {
      const i = demoPrompts.findIndex((p) => p.id === Number(matches[2]));
      if (i >= 0) demoPrompts.splice(i, 1);
      return { status: "ok" };
    },
  },

  // Mobile assistants
  {
    method: "GET",
    pattern: /^\/admin\/mobile\/my-instances$/,
    handler: () => ({
      instances: demoMobileInstances.map((i) => ({ id: i.id, name: i.name, enabled: i.enabled })),
    }),
  },
  {
    method: "GET",
    pattern: /^\/admin\/mobile\/my-config$/,
    handler: () => ({ instance: demoMobileInstances[0] }),
  },
  {
    method: "GET",
    pattern: /^\/admin\/mobile\/instances$/,
    handler: () => ({ instances: demoMobileInstances }),
  },
  {
    method: "GET",
    pattern: /^\/admin\/mobile\/instances\/([^/]+)\/shares$/,
    handler: () => ({
      shares: [
        {
          id: 1,
          resource_type: "mobile",
          resource_id: "mobile-sales",
          user_id: 2,
          username: "operator",
          display_name: "Оператор Мария",
          permission: "view",
          shared_by: 1,
          shared_at: daysAgo(3),
        },
      ],
    }),
  },
  {
    method: "GET",
    pattern: /^\/admin\/mobile\/instances\/([^/]+)\/my-session$/,
    handler: ({ matches }) => {
      // Find-or-create the caller's private session for this assistant
      const store = getStore();
      const inst = demoMobileInstances.find((i) => i.id === decodeURIComponent(matches[1]));
      const id = `session-mobile-${matches[1]}`;
      if (!store.chatSessions.some((s) => s.id === id)) {
        store.chatSessions.unshift({
          id,
          title: inst?.name ?? "Ассистент",
          pinned: false,
          source: "mobile",
          source_id: inst?.id,
          created: nowISO(),
          updated: nowISO(),
          messages: [],
        });
      }
      return { session_id: id };
    },
  },
  {
    method: "GET",
    pattern: /^\/admin\/mobile\/instances\/([^/]+)$/,
    handler: ({ matches }) => ({
      instance: demoMobileInstances.find((i) => i.id === decodeURIComponent(matches[1])) ?? null,
    }),
  },

  // Profile
  {
    method: "GET",
    pattern: /^\/admin\/auth\/profile$/,
    handler: () => demoProfile,
  },
  {
    method: "PUT",
    pattern: /^\/admin\/auth\/profile$/,
    handler: ({ body }) => {
      Object.assign(demoProfile, body as object);
      return demoProfile;
    },
  },

  // Google OAuth
  {
    method: "GET",
    pattern: /^\/admin\/google\/status$/,
    handler: () => ({
      connected: true,
      google_email: "demo.company@gmail.com",
      scopes: ["drive.readonly", "documents", "spreadsheets"],
    }),
  },

  // WooCommerce
  {
    method: "GET",
    pattern: /^\/admin\/woocommerce\/config$/,
    handler: () => ({
      config: {
        id: 1,
        store_url: "https://shop.example.kz",
        consumer_key_masked: "ck_****a1f3",
        consumer_secret_masked: "cs_****9b2e",
        is_connected: true,
        sync_enabled: true,
        last_sync_at: minutesAgo(90),
        products_count: 1240,
        categories_count: 38,
        orders_count: 312,
        created: daysAgo(60),
        updated: minutesAgo(90),
      },
    }),
  },
  {
    method: "GET",
    pattern: /^\/admin\/woocommerce\/dataset-status$/,
    handler: () => ({
      synced: true,
      collection_id: 2,
      collection_name: "Каталог и прайсы",
      documents: 1240,
      total_sections: 3720,
      last_sync: minutesAgo(90),
      files: ["woocommerce-products.md", "woocommerce-categories.md"],
    }),
  },

  // Usage per user
  {
    method: "GET",
    pattern: /^\/admin\/usage\/by-user$/,
    handler: () => ({
      period_start: daysAgo(30),
      period_end: nowISO(),
      users: [
        { user_id: 1, username: "admin", tokens: 412300, requests: 892 },
        { user_id: 2, username: "operator1", tokens: 158900, requests: 341 },
        { user_id: 3, username: "demo", tokens: 12400, requests: 27 },
        { user_id: 4, username: "ivan", tokens: 3100, requests: 9 },
      ],
    }),
  },
];
