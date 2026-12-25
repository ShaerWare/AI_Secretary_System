<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import {
  Globe,
  Router,
  Cable,
  PowerOff,
  Download,
  RefreshCw,
  Save,
  Stethoscope,
  CheckCircle2,
  XCircle,
  Loader2,
  Eye,
  EyeOff,
} from "lucide-vue-next";
import { networkApi, type AccessCheck, type AccessMode, type AccessStatus } from "@/api/network";
import { useToastStore } from "@/stores/toast";

const { t } = useI18n();
const toast = useToastStore();

const status = ref<AccessStatus | null>(null);
const loading = ref(true);
const saving = ref(false);
const installing = ref(false);
const checking = ref(false);
const check = ref<AccessCheck | null>(null);

// form
const mode = ref<AccessMode>("off");
const domainsText = ref("");
const acmeEmail = ref("");
const httpsPort = ref(18443);
const httpPort = ref(18080);
const relayAddr = ref("");
const relayPort = ref(7000);
const relayToken = ref("");
const showToken = ref(false);
const clientId = ref("");

const modes: { value: AccessMode; icon: typeof Globe }[] = [
  { value: "off", icon: PowerOff },
  { value: "direct", icon: Router },
  { value: "relay", icon: Cable },
];

function fillForm(s: AccessStatus) {
  const cfg = s.settings;
  mode.value = cfg.mode;
  domainsText.value = cfg.domains.join("\n");
  acmeEmail.value = cfg.acme_email;
  httpsPort.value = cfg.https_port;
  httpPort.value = cfg.http_port;
  relayAddr.value = cfg.relay.server_addr;
  relayPort.value = cfg.relay.server_port;
  relayToken.value = cfg.relay.token;
  clientId.value = cfg.relay.client_id;
}

async function load(fill = true) {
  try {
    const s = await networkApi.getAccess();
    status.value = s;
    if (fill) fillForm(s);
  } catch (e) {
    toast.error(t("network.loadError"), (e as Error).message);
  } finally {
    loading.value = false;
  }
}

const domains = computed(() =>
  domainsText.value
    .split(/[\s,]+/)
    .map((d) => d.trim())
    .filter(Boolean)
);

const neededTools = computed<("caddy" | "frpc")[]>(() => {
  if (mode.value === "off") return [];
  return mode.value === "relay" ? ["caddy", "frpc"] : ["caddy"];
});
const missingTools = computed(() =>
  neededTools.value.filter((tool) => !status.value?.binaries[tool])
);

async function save() {
  saving.value = true;
  check.value = null;
  try {
    status.value = await networkApi.saveAccess({
      mode: mode.value,
      domains: domains.value,
      acme_email: acmeEmail.value,
      https_port: httpsPort.value,
      http_port: httpPort.value,
      relay: {
        server_addr: relayAddr.value,
        server_port: relayPort.value,
        token: relayToken.value.trim(),
        client_id: clientId.value,
      },
    });
    fillForm(status.value);
    if (status.value.last_error) toast.error(t("network.applyError"));
    else toast.success(t("network.saved"));
  } catch (e) {
    toast.error(t("network.saveError"), (e as Error).message);
  } finally {
    saving.value = false;
  }
}

async function install() {
  installing.value = true;
  try {
    const res = await networkApi.install(
      missingTools.value.length ? missingTools.value : undefined
    );
    status.value = res.status;
    toast.success(
      t("network.installed"),
      res.installed.map((i) => `${i.tool} ${i.version}`).join(", ")
    );
  } catch (e) {
    toast.error(t("network.installError"), (e as Error).message);
  } finally {
    installing.value = false;
  }
}

async function restart() {
  saving.value = true;
  try {
    status.value = await networkApi.restart();
  } finally {
    saving.value = false;
  }
}

async function runCheck() {
  checking.value = true;
  try {
    check.value = await networkApi.check();
  } catch (e) {
    toast.error(t("network.checkError"), (e as Error).message);
  } finally {
    checking.value = false;
  }
}

function uptime(sec: number | null) {
  if (sec == null) return "";
  if (sec < 120) return `${sec} s`;
  if (sec < 7200) return `${Math.round(sec / 60)} min`;
  return `${Math.round(sec / 3600)} h`;
}

let timer: ReturnType<typeof setInterval> | undefined;
onMounted(() => {
  load();
  timer = setInterval(() => load(false), 10000);
});
onUnmounted(() => clearInterval(timer));

const inputCls =
  "w-full px-3 py-2 bg-secondary rounded-lg border border-border text-sm focus:outline-none focus:ring-2 focus:ring-primary";
</script>

<template>
  <div class="space-y-4">
    <div v-if="loading" class="flex justify-center py-12">
      <Loader2 class="w-6 h-6 animate-spin text-muted-foreground" />
    </div>

    <template v-else>
      <!-- Mode -->
      <div class="bg-card rounded-xl border border-border p-6 space-y-4">
        <div>
          <h3 class="font-semibold flex items-center gap-2">
            <Globe class="w-5 h-5" />
            {{ t("network.title") }}
          </h3>
          <p class="text-sm text-muted-foreground mt-1">{{ t("network.intro") }}</p>
        </div>

        <div class="grid gap-3 sm:grid-cols-3">
          <button
            v-for="m in modes"
            :key="m.value"
            type="button"
            :class="[
              'text-left p-4 rounded-lg border transition-colors',
              mode === m.value
                ? 'border-primary bg-primary/10'
                : 'border-border hover:bg-secondary/50',
            ]"
            @click="mode = m.value"
          >
            <div class="flex items-center gap-2 font-medium">
              <component :is="m.icon" class="w-4 h-4" />
              {{ t(`network.mode.${m.value}.title`) }}
            </div>
            <p class="text-xs text-muted-foreground mt-1">
              {{ t(`network.mode.${m.value}.hint`) }}
            </p>
          </button>
        </div>
      </div>

      <!-- Form -->
      <div v-if="mode !== 'off'" class="bg-card rounded-xl border border-border p-6 space-y-4">
        <div>
          <label class="text-sm font-medium">{{ t("network.domains") }}</label>
          <textarea
            v-model="domainsText"
            rows="2"
            :class="inputCls + ' font-mono'"
            placeholder="secretary.example.com"
          />
          <p class="text-xs text-muted-foreground mt-1">{{ t("network.domainsHint") }}</p>
        </div>
        <div>
          <label class="text-sm font-medium">{{ t("network.acmeEmail") }}</label>
          <input v-model="acmeEmail" type="email" :class="inputCls" />
          <p class="text-xs text-muted-foreground mt-1">{{ t("network.acmeEmailHint") }}</p>
        </div>

        <template v-if="mode === 'relay'">
          <div class="grid gap-4 sm:grid-cols-3">
            <div class="sm:col-span-2">
              <label class="text-sm font-medium">{{ t("network.relayAddr") }}</label>
              <input
                v-model="relayAddr"
                :class="inputCls + ' font-mono'"
                placeholder="203.0.113.7"
              />
            </div>
            <div>
              <label class="text-sm font-medium">{{ t("network.relayPort") }}</label>
              <input v-model.number="relayPort" type="number" :class="inputCls" />
            </div>
          </div>
          <div class="grid gap-4 sm:grid-cols-3">
            <div class="sm:col-span-2">
              <label class="text-sm font-medium">{{ t("network.relayToken") }}</label>
              <!-- Not type=password: Firefox ignores autocomplete="off" on password fields
                   and fills in the saved admin login password, which then fails validation. -->
              <div class="relative">
                <input
                  v-model="relayToken"
                  type="text"
                  name="frp-relay-token"
                  autocomplete="off"
                  autocapitalize="off"
                  spellcheck="false"
                  data-lpignore="true"
                  data-1p-ignore
                  :class="inputCls + ' font-mono pr-10'"
                  :style="showToken ? '' : '-webkit-text-security: disc'"
                />
                <button
                  type="button"
                  class="absolute inset-y-0 right-0 flex items-center px-3 text-muted-foreground hover:text-foreground"
                  :aria-pressed="showToken"
                  @click="showToken = !showToken"
                >
                  <EyeOff v-if="showToken" class="h-4 w-4" />
                  <Eye v-else class="h-4 w-4" />
                </button>
              </div>
            </div>
            <div>
              <label class="text-sm font-medium">{{ t("network.clientId") }}</label>
              <input v-model="clientId" :class="inputCls + ' font-mono'" />
            </div>
          </div>
        </template>

        <details class="text-sm">
          <summary class="cursor-pointer text-muted-foreground">
            {{ t("network.advanced") }}
          </summary>
          <div class="grid gap-4 sm:grid-cols-2 mt-3">
            <div>
              <label class="text-sm font-medium">{{ t("network.httpsPort") }}</label>
              <input v-model.number="httpsPort" type="number" :class="inputCls" />
            </div>
            <div>
              <label class="text-sm font-medium">{{ t("network.httpPort") }}</label>
              <input v-model.number="httpPort" type="number" :class="inputCls" />
            </div>
          </div>
        </details>

        <!-- What to do outside the secretary -->
        <div class="rounded-lg bg-secondary/50 p-4 text-sm space-y-1">
          <p class="font-medium">{{ t("network.steps") }}</p>
          <template v-if="mode === 'direct'">
            <p>
              1.
              {{
                t("network.directForward", {
                  lan: status?.lan_ip || "LAN-IP",
                  https: httpsPort,
                  http: httpPort,
                })
              }}
            </p>
            <p>2. {{ t("network.directDns") }}</p>
          </template>
          <template v-else>
            <p>
              1. {{ t("network.relayInstall") }}
              <code class="font-mono text-xs">services/tunnel-relay/install.sh</code>
            </p>
            <p>2. {{ t("network.relayDns") }}</p>
          </template>
          <p>3. {{ t("network.widgetUrl") }}</p>
        </div>
      </div>

      <!-- Components -->
      <div v-if="mode !== 'off'" class="bg-card rounded-xl border border-border p-6 space-y-3">
        <h3 class="font-semibold">{{ t("network.components") }}</h3>
        <div v-for="tool in neededTools" :key="tool" class="flex items-center gap-2 text-sm">
          <CheckCircle2 v-if="status?.binaries[tool]" class="w-4 h-4 text-green-500" />
          <XCircle v-else class="w-4 h-4 text-red-500" />
          <span class="font-mono">{{ tool }}</span>
          <span class="text-muted-foreground truncate">
            {{ status?.binaries[tool] || t("network.notInstalled") }}
          </span>
        </div>
        <button
          class="flex items-center gap-2 px-3 py-2 bg-secondary hover:bg-secondary/80 rounded-lg text-sm disabled:opacity-50"
          :disabled="installing"
          @click="install"
        >
          <Loader2 v-if="installing" class="w-4 h-4 animate-spin" />
          <Download v-else class="w-4 h-4" />
          {{ missingTools.length ? t("network.install") : t("network.update") }}
          <span class="text-muted-foreground"
            >({{ status?.platform.os }}/{{ status?.platform.arch }})</span
          >
        </button>
      </div>

      <!-- Actions -->
      <div class="flex flex-wrap gap-2">
        <button
          class="flex items-center gap-2 px-4 py-2 bg-primary text-primary-foreground rounded-lg text-sm disabled:opacity-50"
          :disabled="saving"
          @click="save"
        >
          <Loader2 v-if="saving" class="w-4 h-4 animate-spin" />
          <Save v-else class="w-4 h-4" />
          {{ t("network.save") }}
        </button>
        <button
          v-if="status?.settings.mode !== 'off'"
          class="flex items-center gap-2 px-4 py-2 bg-secondary hover:bg-secondary/80 rounded-lg text-sm disabled:opacity-50"
          :disabled="saving"
          @click="restart"
        >
          <RefreshCw class="w-4 h-4" />
          {{ t("network.restart") }}
        </button>
        <button
          v-if="status?.settings.mode !== 'off'"
          class="flex items-center gap-2 px-4 py-2 bg-secondary hover:bg-secondary/80 rounded-lg text-sm disabled:opacity-50"
          :disabled="checking"
          @click="runCheck"
        >
          <Loader2 v-if="checking" class="w-4 h-4 animate-spin" />
          <Stethoscope v-else class="w-4 h-4" />
          {{ t("network.check") }}
        </button>
      </div>

      <!-- Live status -->
      <div
        v-if="status && status.settings.mode !== 'off'"
        class="bg-card rounded-xl border border-border p-6 space-y-3"
      >
        <h3 class="font-semibold">{{ t("network.status") }}</h3>
        <div v-for="(p, name) in status.processes" :key="name" class="text-sm">
          <div class="flex items-center gap-2">
            <span :class="['w-2 h-2 rounded-full', p.running ? 'bg-green-500' : 'bg-red-500']" />
            <span class="font-mono">{{ name }}</span>
            <span class="text-muted-foreground">
              {{
                p.running
                  ? t("network.running", { uptime: uptime(p.uptime_seconds) })
                  : t("network.stopped")
              }}
              <template v-if="p.restarts">
                · {{ t("network.restarts", { n: p.restarts }) }}</template
              >
            </span>
          </div>
          <pre
            v-if="!p.running && p.log_tail"
            class="mt-2 text-xs bg-secondary/50 rounded p-2 overflow-x-auto whitespace-pre-wrap"
            >{{ p.log_tail }}</pre
          >
        </div>
        <div v-if="status.tunnel" class="text-sm space-y-1">
          <div v-for="px in status.tunnel" :key="px.name" class="flex items-center gap-2">
            <span
              :class="[
                'w-2 h-2 rounded-full',
                px.status === 'running' ? 'bg-green-500' : 'bg-yellow-500',
              ]"
            />
            <span class="font-mono">{{ px.name }}</span>
            <span class="text-muted-foreground">{{ px.status }}</span>
            <span v-if="px.error" class="text-red-400">{{ px.error }}</span>
          </div>
        </div>
        <pre
          v-if="status.last_error"
          class="text-xs text-red-400 bg-red-500/10 rounded p-2 whitespace-pre-wrap"
          >{{ status.last_error }}</pre
        >
      </div>

      <!-- Check result -->
      <div
        v-if="check && check.domains.length"
        class="bg-card rounded-xl border border-border p-6 space-y-2"
      >
        <h3 class="font-semibold">{{ t("network.checkTitle") }}</h3>
        <p class="text-xs text-muted-foreground">
          {{ t("network.expectedIp", { ip: (check.expected_ip || []).join(", ") || "?" }) }}
        </p>
        <div v-for="d in check.domains" :key="d.domain" class="text-sm border-t border-border pt-2">
          <div class="font-mono font-medium">{{ d.domain }}</div>
          <div class="flex items-center gap-2">
            <CheckCircle2 v-if="d.dns_ok" class="w-4 h-4 text-green-500" />
            <XCircle v-else class="w-4 h-4 text-red-500" />
            DNS: {{ d.resolved.join(", ") || t("network.noDns") }}
          </div>
          <div class="flex items-center gap-2">
            <CheckCircle2 v-if="d.https.ok" class="w-4 h-4 text-green-500" />
            <XCircle v-else class="w-4 h-4 text-red-500" />
            HTTPS: {{ d.https.status ?? d.https.error }}
          </div>
        </div>
        <p v-if="check.mode === 'direct'" class="text-xs text-muted-foreground">
          {{ t("network.hairpin") }}
        </p>
      </div>
    </template>
  </div>
</template>
