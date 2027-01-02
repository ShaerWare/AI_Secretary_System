import { createRouter, createWebHashHistory } from "vue-router";
import { useAuthStore } from "./stores/auth";
import { isPathAllowed } from "./config/productVariant";
import DashboardView from "./views/DashboardView.vue";
import ChatView from "./views/ChatView.vue";
import ServicesView from "./views/ServicesView.vue";
import LlmView from "./views/LlmView.vue";
import TtsView from "./views/TtsView.vue";
import FaqView from "./views/FaqView.vue";
import FinetuneView from "./views/FinetuneView.vue";
import MonitoringView from "./views/MonitoringView.vue";
import ModelsView from "./views/ModelsView.vue";
import WidgetView from "./views/WidgetView.vue";
import TelegramView from "./views/TelegramView.vue";
import WhatsAppView from "./views/WhatsAppView.vue";
import EmailView from "./views/EmailView.vue";
import MobileAppView from "./views/MobileAppView.vue";
import GSMView from "./views/GSMView.vue";
import AuditView from "./views/AuditView.vue";
import UsageView from "./views/UsageView.vue";
import SettingsView from "./views/SettingsView.vue";
import LoginView from "./views/LoginView.vue";
import CrmView from "./views/CrmView.vue";
import KanbanView from "./views/KanbanView.vue";
import SalesView from "./views/SalesView.vue";
import WooCommerceView from "./views/WooCommerceView.vue";
import AboutView from "./views/AboutView.vue";
import UsersView from "./views/UsersView.vue";
import InviteView from "./views/InviteView.vue";

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    {
      path: "/login",
      name: "login",
      component: LoginView,
      meta: { title: "Login", public: true },
    },
    {
      // Landing "Демо админки": straight into the offline demo, the guard below
      // logs in before anything renders (the component is never shown)
      path: "/demo",
      name: "demo",
      component: LoginView,
      meta: { title: "Demo", public: true },
    },
    {
      path: "/",
      redirect: { name: "chat" },
    },
    {
      path: "/dashboard",
      name: "dashboard",
      component: DashboardView,
      meta: { title: "Dashboard", icon: "LayoutDashboard", module: "dashboard", localOnly: true },
    },
    {
      path: "/chat",
      name: "chat",
      component: ChatView,
      meta: { title: "Chat", icon: "MessageCircle", module: "chat" },
    },
    {
      path: "/services",
      name: "services",
      component: ServicesView,
      meta: {
        title: "Services",
        icon: "Server",
        module: "system",
        minLevel: "manage",
        localOnly: true,
      },
    },
    {
      path: "/llm",
      name: "llm",
      component: LlmView,
      meta: { title: "LLM", icon: "Brain", module: "llm" },
    },
    {
      path: "/tts",
      name: "tts",
      component: TtsView,
      meta: { title: "TTS", icon: "Mic", module: "speech", localOnly: true },
    },
    {
      path: "/wiki",
      name: "wiki",
      component: FaqView,
      meta: { title: "Wiki", icon: "BookOpen", module: "faq" },
    },
    {
      path: "/finetune",
      name: "finetune",
      component: FinetuneView,
      meta: { title: "Fine-tune", icon: "Sparkles", module: "llm" },
    },
    {
      path: "/monitoring",
      name: "monitoring",
      component: MonitoringView,
      meta: { title: "Monitoring", icon: "Activity", module: "system", localOnly: true },
    },
    {
      path: "/models",
      name: "models",
      component: ModelsView,
      meta: {
        title: "Models",
        icon: "HardDrive",
        module: "system",
        minLevel: "manage",
        localOnly: true,
      },
    },
    {
      path: "/widget",
      name: "widget",
      component: WidgetView,
      meta: { title: "Widget", icon: "Code2", module: "channels" },
    },
    {
      path: "/telegram",
      name: "telegram",
      component: TelegramView,
      meta: { title: "Telegram", icon: "Send", module: "channels" },
    },
    {
      path: "/whatsapp",
      name: "whatsapp",
      component: WhatsAppView,
      meta: { title: "WhatsApp", icon: "MessageCircle", module: "channels" },
    },
    {
      path: "/email",
      name: "email",
      component: EmailView,
      meta: { title: "Email", icon: "Mail", module: "channels" },
    },
    {
      path: "/mobile-app",
      name: "mobile-app",
      component: MobileAppView,
      meta: { title: "Mobile App", icon: "Smartphone", module: "channels" },
    },
    {
      path: "/gsm",
      name: "gsm",
      component: GSMView,
      meta: { title: "GSM Telephony", icon: "Phone", module: "gsm", localOnly: true },
    },
    {
      path: "/site-visits",
      name: "site-visits",
      component: () => import("./views/SiteVisitsView.vue"),
      meta: { title: "Site visitors", icon: "ChartColumn", module: "users", minLevel: "manage" },
    },
    {
      path: "/audit",
      name: "audit",
      component: AuditView,
      meta: { title: "Audit", icon: "FileText", module: "audit" },
    },
    {
      path: "/usage",
      name: "usage",
      component: UsageView,
      meta: { title: "Usage", icon: "BarChart3", module: "usage" },
    },
    {
      path: "/settings",
      name: "settings",
      component: SettingsView,
      meta: { title: "Settings", icon: "Settings" },
    },
    {
      path: "/crm",
      name: "crm",
      component: CrmView,
      meta: { title: "CRM", icon: "Users", module: "sales" },
    },
    {
      path: "/kanban",
      name: "kanban",
      component: KanbanView,
      meta: { title: "Kanban", icon: "ClipboardList", module: "kanban" },
    },
    {
      path: "/sales",
      name: "sales",
      component: SalesView,
      meta: { title: "Sales", icon: "ShoppingCart", module: "sales" },
    },
    {
      path: "/woocommerce",
      name: "woocommerce",
      component: WooCommerceView,
      meta: { title: "WooCommerce", icon: "ShoppingBag", module: "sales" },
    },
    {
      path: "/users",
      name: "users",
      component: UsersView,
      meta: { title: "Users", icon: "UserCog", module: "users", minLevel: "view" },
    },
    {
      path: "/invite/:code",
      name: "invite",
      component: InviteView,
      meta: { title: "Invite", public: true },
    },
    {
      path: "/about",
      name: "about",
      component: AboutView,
      meta: { title: "About", icon: "Info" },
    },
  ],
});

const LVL: Record<string, number> = { view: 1, edit: 2, manage: 3 };

// Navigation guard for authentication and authorization
router.beforeEach((to, from, next) => {
  const authStore = useAuthStore();

  if (to.name === "demo") {
    if (localStorage.getItem("admin_token")) {
      // An existing session may still have requests in flight (a 401 would log out
      // the new demo session) and cached data: drop it and start clean on #/demo.
      localStorage.removeItem("admin_token");
      window.location.reload();
      return;
    }
    // admin/admin always opens the offline demo (stores/auth.ts)
    authStore.login("admin", "admin").then(() => next({ name: "chat" }));
    return;
  }

  // Check if route requires auth
  const isPublicRoute = to.meta.public === true;

  if (!isPublicRoute && !authStore.isAuthenticated) {
    // Check if token is in localStorage but store not initialized
    const token = localStorage.getItem("admin_token");
    if (token && !authStore.isTokenExpired()) {
      // Token exists and valid, check permissions below
    } else {
      // Redirect to login
      next({ name: "login", query: { redirect: to.fullPath } });
      return;
    }
  } else if (to.name === "login" && authStore.isAuthenticated) {
    // Already logged in, redirect to landing page
    next({ name: "chat" });
    return;
  }

  // Chat-only users can only access /chat
  // Use isChatOnlyUser (permission-based) when loaded, fall back to JWT role
  const chatOnly = authStore.isChatOnlyUser
    || (authStore.isAuthenticated && authStore.user?.role !== "admin" && Object.keys(authStore.permissions).length === 0);
  if (!isPublicRoute && chatOnly && to.name !== "chat") {
    next({ name: "chat" });
    return;
  }

  // Check deployment mode (localOnly routes hidden in cloud mode)
  if (to.meta.localOnly && authStore.isCloudMode) {
    next({ name: "chat" });
    return;
  }

  // Product variant gate — `lite` build exposes only whitelisted paths.
  if (!isPublicRoute && !isPathAllowed(to.path)) {
    next({ name: "chat" });
    return;
  }

  // Module + level check (skip if permissions not loaded yet — avoid redirect loops)
  const mod = to.meta.module as string | undefined;
  if (mod && Object.keys(authStore.permissions).length > 0) {
    const minLvl = (to.meta.minLevel as string) || "view";
    if ((LVL[authStore.permissions[mod]] ?? 0) < (LVL[minLvl] ?? 1)) {
      next({ name: "chat" });
      return;
    }
  }

  next();
});

export default router;
