<script setup lang="ts">
import { ref, computed } from "vue";
import { useI18n } from "vue-i18n";
import UniversalBadge from "@/components/UniversalBadge.vue";
import UniversalField from "@/components/UniversalField.vue";
import { useUniversal } from "@/composables/useUniversal";
import { useQuery, useMutation, useQueryClient } from "@tanstack/vue-query";
import { useResponsive } from "@/composables/useResponsive";
import {
  Mail,
  Plus,
  X,
  Loader2,
  Trash2,
  Edit3,
  ChevronRight,
  RefreshCw,
  Power,
  Upload,
  Paperclip,
  ArrowDownLeft,
  ArrowUpRight,
  PlugZap,
  CheckCircle2,
  AlertTriangle,
  FileText,
} from "lucide-vue-next";
import {
  emailApi,
  llmApi,
  type CloudProvider,
  type EmailInstance,
  type EmailTestResult,
} from "@/api";
import { wikiRagApi } from "@/api/wikiRag";
import { useToastStore } from "@/stores/toast";
import { useConfirmStore } from "@/stores/confirm";

const { t } = useI18n();
const queryClient = useQueryClient();
const toast = useToastStore();
const confirmStore = useConfirmStore();
const { isMobile } = useResponsive();

const showMobileList = ref(true);
const selectedId = ref<string | null>(null);
const activeTab = ref<"log" | "files">("log");
const showDialog = ref(false);
const editingId = ref<string | null>(null);
const dialogTab = ref<"mailbox" | "ai" | "rules">("mailbox");

// ─── Data ──────────────────────────────────────────────────

const { data: listData, isLoading } = useQuery({
  queryKey: ["email-instances"],
  queryFn: () => emailApi.list(),
  refetchInterval: 15000,
});
const instances = computed(() => listData.value?.instances || []);
const selected = computed(() => instances.value.find((i) => i.id === selectedId.value));

const {
  data: logData,
  refetch: refetchLog,
  isFetching: logLoading,
} = useQuery({
  queryKey: ["email-log", selectedId],
  queryFn: () => (selectedId.value ? emailApi.messages(selectedId.value, 100) : null),
  enabled: computed(() => !!selectedId.value),
  refetchInterval: 20000,
});
const log = computed(() => logData.value?.messages || []);

const { data: filesData, refetch: refetchFiles } = useQuery({
  queryKey: ["email-files", selectedId],
  queryFn: () => (selectedId.value ? emailApi.files(selectedId.value) : null),
  enabled: computed(() => !!selectedId.value),
});
const files = computed(() => filesData.value?.files || []);

const { data: providersData } = useQuery({
  queryKey: ["llm-providers"],
  queryFn: () => llmApi.getProviders(),
});
const cloudProviders = computed(() =>
  (providersData.value?.providers || []).filter((p: CloudProvider) => p.enabled)
);

const { data: collectionsData } = useQuery({
  queryKey: ["knowledge-collections"],
  queryFn: () => wikiRagApi.getCollections(),
});
const collections = computed(() => collectionsData.value?.collections || []);

// ─── Form ──────────────────────────────────────────────────

type Form = Partial<EmailInstance> & { allowedText: string; blockedText: string };

function emptyForm(): Form {
  return {
    name: "",
    description: "",
    enabled: false,
    email_address: "",
    display_name: "",
    imap_host: "",
    imap_port: 993,
    imap_ssl: true,
    imap_username: "",
    imap_password: "",
    imap_folder: "INBOX",
    smtp_host: "",
    smtp_port: 465,
    smtp_security: "ssl",
    smtp_username: "",
    smtp_password: "",
    save_to_sent: true,
    poll_interval: 60,
    llm_backend: "vllm",
    system_prompt: "",
    rag_mode: "all",
    knowledge_collection_ids: [],
    signature: "",
    max_replies_per_hour: 5,
    allowedText: "",
    blockedText: "",
  };
}

const form = ref<Form>(emptyForm());
const testResult = ref<EmailTestResult | null>(null);
const testing = ref(false);

/** Well-known providers: fill the servers in one click. */
const PRESETS: Record<string, Partial<EmailInstance>> = {
  yandex: {
    imap_host: "imap.yandex.ru",
    imap_port: 993,
    imap_ssl: true,
    smtp_host: "smtp.yandex.ru",
    smtp_port: 465,
    smtp_security: "ssl",
    save_to_sent: true,
  },
  mailru: {
    imap_host: "imap.mail.ru",
    imap_port: 993,
    imap_ssl: true,
    smtp_host: "smtp.mail.ru",
    smtp_port: 465,
    smtp_security: "ssl",
    save_to_sent: true,
  },
  gmail: {
    imap_host: "imap.gmail.com",
    imap_port: 993,
    imap_ssl: true,
    smtp_host: "smtp.gmail.com",
    smtp_port: 465,
    smtp_security: "ssl",
    save_to_sent: false,
  },
  outlook: {
    imap_host: "outlook.office365.com",
    imap_port: 993,
    imap_ssl: true,
    smtp_host: "smtp.office365.com",
    smtp_port: 587,
    smtp_security: "starttls",
    save_to_sent: false,
  },
};

function applyPreset(key: string) {
  Object.assign(form.value, PRESETS[key]);
}

function onSecurityChange() {
  form.value.smtp_port =
    form.value.smtp_security === "ssl" ? 465 : form.value.smtp_security === "starttls" ? 587 : 25;
}

function lines(text: string): string[] {
  return text
    .split(/[\n,;]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function openCreate() {
  universal.init(null);
  editingId.value = null;
  form.value = emptyForm();
  testResult.value = null;
  dialogTab.value = "mailbox";
  showDialog.value = true;
}

function openEdit() {
  universal.init(selected.value);
  const inst = selected.value;
  if (!inst) return;
  editingId.value = inst.id;
  form.value = {
    ...emptyForm(),
    ...inst,
    imap_password: "",
    smtp_password: "",
    system_prompt: inst.system_prompt || "",
    signature: inst.signature || "",
    description: inst.description || "",
    display_name: inst.display_name || "",
    imap_username: inst.imap_username || "",
    smtp_username: inst.smtp_username || "",
    knowledge_collection_ids: [...(inst.knowledge_collection_ids || [])],
    allowedText: (inst.allowed_senders || []).join("\n"),
    blockedText: (inst.blocked_senders || []).join("\n"),
  };
  testResult.value = null;
  dialogTab.value = "mailbox";
  showDialog.value = true;
}

function payload(): Partial<EmailInstance> {
  const { allowedText, blockedText, ...rest } = form.value;
  const data: Partial<EmailInstance> = {
    ...rest,
    allowed_senders: lines(allowedText),
    blocked_senders: lines(blockedText),
  };
  // Server-side fields that are not part of the form
  for (const key of [
    "id",
    "last_uid",
    "last_poll_at",
    "last_error",
    "owner_id",
    "created",
    "updated",
    "imap_password_masked",
    "smtp_password_masked",
  ] as const) {
    delete data[key];
  }
  return data;
}

const universal = useUniversal("email", "email-instances");
const universalWanted = universal.wanted;

const saveMutation = useMutation({
  mutationFn: () =>
    editingId.value ? emailApi.update(editingId.value, payload()) : emailApi.create(payload()),
  onSuccess: (res) => {
    toast.success(t("email.saved"));
    universal.apply(res.instance.id);
    queryClient.invalidateQueries({ queryKey: ["email-instances"] });
    queryClient.invalidateQueries({ queryKey: ["outbound-monitor"] });
    selectedId.value = res.instance.id;
    showDialog.value = false;
  },
  onError: (e: Error) => toast.error(e.message || t("email.saveFailed")),
});

async function runTest() {
  testing.value = true;
  testResult.value = null;
  try {
    testResult.value = await emailApi.test({
      ...payload(),
      instance_id: editingId.value || undefined,
    });
  } catch (e) {
    toast.error(e instanceof Error ? e.message : t("email.testFailed"));
  } finally {
    testing.value = false;
  }
}

const toggleMutation = useMutation({
  mutationFn: (inst: EmailInstance) => emailApi.update(inst.id, { enabled: !inst.enabled }),
  onSuccess: (res) => {
    toast.success(res.instance.enabled ? t("email.enabledToast") : t("email.disabledToast"));
    queryClient.invalidateQueries({ queryKey: ["email-instances"] });
  },
  onError: (e: Error) => toast.error(e.message),
});

const pollMutation = useMutation({
  mutationFn: (id: string) => emailApi.pollNow(id),
  onSuccess: (res) => {
    if (res.status === "error") toast.error(res.error || t("email.pollFailed"));
    else if (res.status === "initialized") toast.success(t("email.pollInitialized"));
    else if (res.status === "busy") toast.info(t("email.pollBusy"));
    else toast.success(t("email.pollDone", { n: res.handled ?? 0 }));
    queryClient.invalidateQueries({ queryKey: ["email-instances"] });
    refetchLog();
  },
  onError: (e: Error) => toast.error(e.message || t("email.pollFailed")),
});

async function confirmDelete() {
  const inst = selected.value;
  if (!inst) return;
  const ok = await confirmStore.confirm({
    title: t("email.deleteTitle"),
    message: t("email.deleteConfirm", { name: inst.name }),
    confirmText: t("common.delete"),
    type: "danger",
  });
  if (!ok) return;
  try {
    await emailApi.delete(inst.id);
    selectedId.value = null;
    queryClient.invalidateQueries({ queryKey: ["email-instances"] });
    toast.success(t("email.deleted"));
  } catch (e) {
    toast.error(e instanceof Error ? e.message : t("email.saveFailed"));
  }
}

// ─── Library ───────────────────────────────────────────────

const fileInput = ref<HTMLInputElement | null>(null);
const uploading = ref(false);

async function onFilesPicked(ev: Event) {
  const input = ev.target as HTMLInputElement;
  if (!selectedId.value || !input.files?.length) return;
  uploading.value = true;
  try {
    for (const file of Array.from(input.files)) {
      await emailApi.uploadFile(selectedId.value, file);
    }
    toast.success(t("email.filesUploaded"));
    refetchFiles();
  } catch (e) {
    toast.error(e instanceof Error ? e.message : t("email.uploadFailed"));
  } finally {
    uploading.value = false;
    input.value = "";
  }
}

async function removeFile(name: string) {
  if (!selectedId.value) return;
  try {
    await emailApi.deleteFile(selectedId.value, name);
    refetchFiles();
  } catch (e) {
    toast.error(e instanceof Error ? e.message : t("email.saveFailed"));
  }
}

// ─── Helpers ───────────────────────────────────────────────

function selectInstance(id: string) {
  selectedId.value = id;
  if (isMobile.value) showMobileList.value = false;
}

function formatDate(iso?: string | null): string {
  return iso ? new Date(iso).toLocaleString() : "—";
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function backendLabel(backend?: string): string {
  if (!backend) return "—";
  if (backend.startsWith("cloud:")) {
    const p = cloudProviders.value.find((c: CloudProvider) => `cloud:${c.id}` === backend);
    return p ? p.name : backend;
  }
  return backend;
}

function statusClass(status: string): string {
  switch (status) {
    case "sent":
    case "processed":
      return "bg-green-500/20 text-green-500";
    case "queued":
      return "bg-yellow-500/20 text-yellow-500";
    case "skipped":
      return "bg-secondary text-muted-foreground";
    default:
      return "bg-red-500/20 text-red-500";
  }
}

function toggleCollection(id: number) {
  const ids = form.value.knowledge_collection_ids || [];
  form.value.knowledge_collection_ids = ids.includes(id)
    ? ids.filter((x) => x !== id)
    : [...ids, id];
}

const markerExample = "[[файл: Прайс-лист.pdf]]";
const inputClass = "w-full px-3 py-2 rounded-lg border border-border bg-background text-sm";
</script>

<template>
  <div class="flex h-full">
    <!-- Mailbox list -->
    <div
      v-show="!isMobile || showMobileList"
      :class="[
        'flex flex-col border-r border-border bg-card',
        isMobile ? 'w-full' : 'w-72 shrink-0',
      ]"
    >
      <div class="flex items-center justify-between p-4 border-b border-border">
        <div>
          <h2 class="font-semibold">{{ t("email.title") }}</h2>
          <p class="text-xs text-muted-foreground">{{ t("email.subtitle") }}</p>
        </div>
        <button
          class="p-2 rounded-lg bg-primary text-primary-foreground hover:bg-primary/90"
          @click="openCreate"
        >
          <Plus class="w-4 h-4" />
        </button>
      </div>
      <div class="flex-1 overflow-y-auto p-2 space-y-1">
        <div v-if="isLoading" class="flex items-center justify-center p-8">
          <Loader2 class="w-6 h-6 animate-spin text-muted-foreground" />
        </div>
        <div v-else-if="!instances.length" class="p-8 text-center text-muted-foreground text-sm">
          {{ t("email.empty") }}
        </div>
        <button
          v-for="inst in instances"
          :key="inst.id"
          :class="[
            'w-full text-left p-3 rounded-lg transition-colors',
            selectedId === inst.id
              ? 'bg-secondary text-foreground'
              : 'hover:bg-secondary/50 text-muted-foreground',
          ]"
          @click="selectInstance(inst.id)"
        >
          <div class="flex items-center gap-2">
            <Mail class="w-4 h-4 shrink-0" />
            <span class="font-medium truncate text-sm">{{ inst.name }}</span>
            <UniversalBadge :info="inst.universal" compact />
            <span
              :class="[
                'w-2 h-2 rounded-full ml-auto shrink-0',
                !inst.enabled ? 'bg-gray-400' : inst.last_error ? 'bg-red-500' : 'bg-green-500',
              ]"
            />
          </div>
          <p class="text-xs text-muted-foreground mt-1 truncate pl-6">{{ inst.email_address }}</p>
        </button>
      </div>
    </div>

    <!-- Detail -->
    <div v-show="!isMobile || !showMobileList" class="flex-1 flex flex-col overflow-hidden">
      <div v-if="!selected" class="flex items-center justify-center h-full text-muted-foreground">
        <div class="text-center max-w-md px-6">
          <Mail class="w-12 h-12 mx-auto mb-4 opacity-30" />
          <p>{{ t("email.selectHint") }}</p>
        </div>
      </div>

      <template v-else>
        <div class="flex items-center gap-3 p-4 border-b border-border">
          <button
            v-if="isMobile"
            class="p-1 rounded hover:bg-secondary"
            @click="showMobileList = true"
          >
            <ChevronRight class="w-5 h-5 rotate-180" />
          </button>
          <Mail class="w-6 h-6 text-blue-500" />
          <div class="flex-1 min-w-0">
            <h2 class="font-semibold truncate">{{ selected.name }}</h2>
            <p class="text-xs text-muted-foreground truncate">{{ selected.email_address }}</p>
          </div>
          <span
            :class="[
              'px-2 py-0.5 rounded-full text-xs font-medium',
              selected.enabled
                ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400'
                : 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400',
            ]"
          >
            {{ selected.enabled ? t("email.on") : t("email.off") }}
          </span>
          <UniversalBadge :info="selected.universal" />
          <div class="flex items-center gap-1">
            <button
              :class="[
                'p-2 rounded-lg hover:bg-secondary',
                selected.enabled ? 'text-red-500' : 'text-green-600',
              ]"
              :title="selected.enabled ? t('email.disable') : t('email.enable')"
              :disabled="toggleMutation.isPending.value"
              @click="toggleMutation.mutate(selected)"
            >
              <Power class="w-4 h-4" />
            </button>
            <button
              class="p-2 rounded-lg text-muted-foreground hover:bg-secondary"
              :title="t('email.pollNow')"
              :disabled="
                !selected.enabled ||
                selected.universal?.runs_on === 'server' ||
                pollMutation.isPending.value
              "
              @click="pollMutation.mutate(selected.id)"
            >
              <RefreshCw :class="['w-4 h-4', pollMutation.isPending.value && 'animate-spin']" />
            </button>
            <button
              class="p-2 rounded-lg text-muted-foreground hover:bg-secondary"
              :title="t('common.edit')"
              @click="openEdit"
            >
              <Edit3 class="w-4 h-4" />
            </button>
            <button
              class="p-2 rounded-lg text-red-500 hover:bg-red-50 dark:hover:bg-red-900/20"
              :title="t('common.delete')"
              @click="confirmDelete"
            >
              <Trash2 class="w-4 h-4" />
            </button>
          </div>
        </div>

        <div
          v-if="selected.enabled && selected.last_error"
          class="mx-4 mt-4 p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-sm text-red-500 flex gap-2"
        >
          <AlertTriangle class="w-4 h-4 shrink-0 mt-0.5" />
          <span>{{ selected.last_error }}</span>
        </div>

        <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 p-4">
          <div class="bg-card rounded-xl border border-border p-3">
            <div class="text-xs text-muted-foreground">{{ t("email.lastPoll") }}</div>
            <div class="font-semibold mt-1 text-sm">{{ formatDate(selected.last_poll_at) }}</div>
          </div>
          <div class="bg-card rounded-xl border border-border p-3">
            <div class="text-xs text-muted-foreground">{{ t("email.interval") }}</div>
            <div class="font-semibold mt-1">
              {{ t("email.seconds", { n: selected.poll_interval }) }}
            </div>
          </div>
          <div class="bg-card rounded-xl border border-border p-3">
            <div class="text-xs text-muted-foreground">{{ t("email.llm") }}</div>
            <div class="font-semibold mt-1 truncate">{{ backendLabel(selected.llm_backend) }}</div>
          </div>
          <div class="bg-card rounded-xl border border-border p-3">
            <div class="text-xs text-muted-foreground">{{ t("email.library") }}</div>
            <div class="font-semibold mt-1">{{ files.length }}</div>
          </div>
        </div>

        <div class="flex border-b border-border px-4 gap-1">
          <button
            v-for="tab in ['log', 'files'] as const"
            :key="tab"
            :class="[
              'px-3 py-2 text-sm font-medium border-b-2 transition-colors -mb-px',
              activeTab === tab
                ? 'border-primary text-foreground'
                : 'border-transparent text-muted-foreground hover:text-foreground',
            ]"
            @click="activeTab = tab"
          >
            {{ t(`email.tabs.${tab}`) }}
          </button>
        </div>

        <div class="flex-1 overflow-y-auto p-4">
          <!-- Letter log -->
          <div v-if="activeTab === 'log'" class="space-y-2">
            <div class="flex items-center justify-between">
              <p class="text-xs text-muted-foreground">{{ t("email.logHint") }}</p>
              <button
                class="p-1.5 rounded-lg text-muted-foreground hover:bg-secondary"
                @click="refetchLog()"
              >
                <RefreshCw :class="['w-4 h-4', logLoading && 'animate-spin']" />
              </button>
            </div>
            <div v-if="!log.length" class="py-10 text-center text-sm text-muted-foreground">
              {{ t("email.logEmpty") }}
            </div>
            <div v-for="m in log" :key="m.id" class="rounded-lg border border-border p-3">
              <div class="flex flex-wrap items-center gap-2 text-sm">
                <ArrowDownLeft v-if="m.direction === 'in'" class="w-4 h-4 text-blue-500" />
                <ArrowUpRight v-else class="w-4 h-4 text-green-500" />
                <span class="font-medium">{{ m.address || "—" }}</span>
                <span class="text-muted-foreground truncate max-w-xs">{{ m.subject }}</span>
                <span
                  :class="['px-2 py-0.5 rounded-full text-xs font-medium', statusClass(m.status)]"
                >
                  {{ t(`email.status.${m.status}`) }}
                </span>
                <span class="ml-auto text-xs text-muted-foreground">{{
                  formatDate(m.created)
                }}</span>
              </div>
              <p
                v-if="m.preview"
                class="text-sm text-muted-foreground mt-1.5 whitespace-pre-wrap line-clamp-3"
              >
                {{ m.preview }}
              </p>
              <div v-if="m.attachments.length" class="flex flex-wrap gap-1 mt-1.5">
                <span
                  v-for="a in m.attachments"
                  :key="a"
                  class="inline-flex items-center gap-1 text-xs bg-secondary px-2 py-0.5 rounded-full"
                >
                  <Paperclip class="w-3 h-3" />{{ a }}
                </span>
              </div>
              <p v-if="m.note" class="text-xs mt-1.5 text-yellow-600 dark:text-yellow-400">
                {{ m.note }}
              </p>
            </div>
          </div>

          <!-- File library -->
          <div v-if="activeTab === 'files'" class="space-y-3 max-w-2xl">
            <p class="text-sm text-muted-foreground">
              {{ t("email.libraryHint") }}
              <code class="px-1 rounded bg-secondary">{{ markerExample }}</code>
            </p>
            <input ref="fileInput" type="file" multiple class="hidden" @change="onFilesPicked" />
            <button
              class="px-3 py-2 rounded-lg bg-primary text-primary-foreground text-sm flex items-center gap-2 disabled:opacity-50"
              :disabled="uploading"
              @click="fileInput?.click()"
            >
              <Loader2 v-if="uploading" class="w-4 h-4 animate-spin" />
              <Upload v-else class="w-4 h-4" />
              {{ t("email.upload") }}
            </button>
            <div v-if="!files.length" class="text-sm text-muted-foreground py-4">
              {{ t("email.libraryEmpty") }}
            </div>
            <div
              v-for="f in files"
              :key="f.name"
              class="flex items-center gap-3 p-3 rounded-lg border border-border"
            >
              <FileText class="w-4 h-4 text-muted-foreground shrink-0" />
              <span class="text-sm flex-1 truncate">{{ f.name }}</span>
              <span class="text-xs text-muted-foreground">{{ formatSize(f.size) }}</span>
              <button
                class="p-1.5 rounded text-red-500 hover:bg-red-50 dark:hover:bg-red-900/20"
                @click="removeFile(f.name)"
              >
                <Trash2 class="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      </template>
    </div>

    <!-- Create / edit dialog -->
    <div
      v-if="showDialog"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      @click.self="showDialog = false"
    >
      <div
        class="bg-card rounded-xl border border-border w-full max-w-2xl max-h-[90vh] flex flex-col"
      >
        <div class="flex items-center justify-between p-4 border-b border-border">
          <h3 class="font-semibold">
            {{ editingId ? t("email.editTitle") : t("email.createTitle") }}
          </h3>
          <button class="p-1 rounded hover:bg-secondary" @click="showDialog = false">
            <X class="w-5 h-5" />
          </button>
        </div>

        <div class="flex border-b border-border px-4 gap-1">
          <button
            v-for="tab in ['mailbox', 'ai', 'rules'] as const"
            :key="tab"
            :class="[
              'px-3 py-2 text-sm font-medium border-b-2 -mb-px',
              dialogTab === tab
                ? 'border-primary text-foreground'
                : 'border-transparent text-muted-foreground',
            ]"
            @click="dialogTab = tab"
          >
            {{ t(`email.dialogTabs.${tab}`) }}
          </button>
        </div>

        <div class="flex-1 overflow-y-auto p-4 space-y-4">
          <!-- Mailbox -->
          <template v-if="dialogTab === 'mailbox'">
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label class="block text-xs text-muted-foreground mb-1"
                  >{{ t("email.name") }} *</label
                >
                <input v-model="form.name" :class="inputClass" />
              </div>
              <div>
                <label class="block text-xs text-muted-foreground mb-1"
                  >{{ t("email.address") }} *</label
                >
                <input
                  v-model="form.email_address"
                  type="email"
                  :class="inputClass"
                  placeholder="sales@company.kz"
                />
              </div>
              <div>
                <label class="block text-xs text-muted-foreground mb-1">{{
                  t("email.displayName")
                }}</label>
                <input v-model="form.display_name" :class="inputClass" />
              </div>
              <div>
                <label class="block text-xs text-muted-foreground mb-1">{{
                  t("email.description")
                }}</label>
                <input v-model="form.description" :class="inputClass" />
              </div>
            </div>

            <div>
              <label class="block text-xs text-muted-foreground mb-1">{{
                t("email.preset")
              }}</label>
              <div class="flex flex-wrap gap-2">
                <button
                  v-for="(label, key) in {
                    yandex: 'Яндекс',
                    mailru: 'Mail.ru',
                    gmail: 'Gmail',
                    outlook: 'Outlook / Microsoft 365',
                  }"
                  :key="key"
                  class="px-3 py-1.5 rounded-lg border border-border text-xs hover:bg-secondary"
                  @click="applyPreset(key)"
                >
                  {{ label }}
                </button>
              </div>
              <p class="text-xs text-muted-foreground mt-1">{{ t("email.appPasswordHint") }}</p>
            </div>

            <div class="rounded-lg border border-border p-3 space-y-3">
              <div class="text-sm font-medium">{{ t("email.imapTitle") }}</div>
              <div class="grid grid-cols-3 gap-3">
                <div class="col-span-2">
                  <label class="block text-xs text-muted-foreground mb-1">{{
                    t("email.host")
                  }}</label>
                  <input
                    v-model="form.imap_host"
                    :class="inputClass"
                    placeholder="imap.yandex.ru"
                  />
                </div>
                <div>
                  <label class="block text-xs text-muted-foreground mb-1">{{
                    t("email.port")
                  }}</label>
                  <input v-model.number="form.imap_port" type="number" :class="inputClass" />
                </div>
                <div>
                  <label class="block text-xs text-muted-foreground mb-1">{{
                    t("email.login")
                  }}</label>
                  <input
                    v-model="form.imap_username"
                    :class="inputClass"
                    :placeholder="form.email_address || ''"
                  />
                </div>
                <div>
                  <label class="block text-xs text-muted-foreground mb-1">{{
                    t("email.password")
                  }}</label>
                  <input
                    v-model="form.imap_password"
                    type="password"
                    autocomplete="new-password"
                    :class="inputClass"
                    :placeholder="editingId ? form.imap_password_masked || '' : ''"
                  />
                </div>
                <div>
                  <label class="block text-xs text-muted-foreground mb-1">{{
                    t("email.folder")
                  }}</label>
                  <input v-model="form.imap_folder" :class="inputClass" />
                </div>
              </div>
              <label class="flex items-center gap-2 text-sm">
                <input v-model="form.imap_ssl" type="checkbox" class="w-4 h-4" /> SSL/TLS
              </label>
            </div>

            <div class="rounded-lg border border-border p-3 space-y-3">
              <div class="text-sm font-medium">{{ t("email.smtpTitle") }}</div>
              <div class="grid grid-cols-3 gap-3">
                <div class="col-span-2">
                  <label class="block text-xs text-muted-foreground mb-1">{{
                    t("email.host")
                  }}</label>
                  <input
                    v-model="form.smtp_host"
                    :class="inputClass"
                    placeholder="smtp.yandex.ru"
                  />
                </div>
                <div>
                  <label class="block text-xs text-muted-foreground mb-1">{{
                    t("email.port")
                  }}</label>
                  <input v-model.number="form.smtp_port" type="number" :class="inputClass" />
                </div>
                <div>
                  <label class="block text-xs text-muted-foreground mb-1">{{
                    t("email.security")
                  }}</label>
                  <select
                    v-model="form.smtp_security"
                    :class="inputClass"
                    @change="onSecurityChange"
                  >
                    <option value="ssl">SSL/TLS (465)</option>
                    <option value="starttls">STARTTLS (587)</option>
                    <option value="none">{{ t("email.noEncryption") }}</option>
                  </select>
                </div>
                <div>
                  <label class="block text-xs text-muted-foreground mb-1">{{
                    t("email.login")
                  }}</label>
                  <input
                    v-model="form.smtp_username"
                    :class="inputClass"
                    :placeholder="t('email.sameAsImap')"
                  />
                </div>
                <div>
                  <label class="block text-xs text-muted-foreground mb-1">{{
                    t("email.password")
                  }}</label>
                  <input
                    v-model="form.smtp_password"
                    type="password"
                    autocomplete="new-password"
                    :class="inputClass"
                    :placeholder="t('email.sameAsImap')"
                  />
                </div>
              </div>
              <label class="flex items-center gap-2 text-sm">
                <input v-model="form.save_to_sent" type="checkbox" class="w-4 h-4" />
                {{ t("email.saveToSent") }}
              </label>
            </div>

            <div class="flex flex-wrap items-center gap-3">
              <button
                class="px-3 py-2 rounded-lg border border-border text-sm flex items-center gap-2 hover:bg-secondary disabled:opacity-50"
                :disabled="testing"
                @click="runTest"
              >
                <Loader2 v-if="testing" class="w-4 h-4 animate-spin" />
                <PlugZap v-else class="w-4 h-4" />
                {{ t("email.test") }}
              </button>
              <template v-if="testResult">
                <span
                  v-for="side in ['imap', 'smtp'] as const"
                  :key="side"
                  class="text-xs flex items-center gap-1"
                >
                  <CheckCircle2 v-if="testResult[side].ok" class="w-4 h-4 text-green-500" />
                  <AlertTriangle v-else class="w-4 h-4 text-red-500" />
                  {{ side.toUpperCase() }}:
                  <template v-if="testResult[side].ok">
                    OK<template v-if="side === 'imap'">
                      ·
                      {{ t("email.testMessages", { n: testResult.imap.messages ?? 0 }) }}</template
                    >
                  </template>
                  <template v-else>{{ testResult[side].error }}</template>
                </span>
              </template>
            </div>
          </template>

          <!-- AI -->
          <template v-if="dialogTab === 'ai'">
            <div>
              <label class="block text-xs text-muted-foreground mb-1">{{ t("email.llm") }}</label>
              <select v-model="form.llm_backend" :class="inputClass">
                <option value="vllm">{{ t("email.llmDefault") }}</option>
                <option v-for="p in cloudProviders" :key="p.id" :value="`cloud:${p.id}`">
                  {{ p.name }} ({{ p.model_name }})
                </option>
              </select>
              <p class="text-xs text-muted-foreground mt-1">{{ t("email.visionHint") }}</p>
            </div>
            <div>
              <label class="block text-xs text-muted-foreground mb-1">{{
                t("email.systemPrompt")
              }}</label>
              <textarea
                v-model="form.system_prompt"
                rows="6"
                :class="inputClass"
                :placeholder="t('email.systemPromptHint')"
              />
            </div>
            <div>
              <label class="block text-xs text-muted-foreground mb-1">{{
                t("email.knowledge")
              }}</label>
              <select v-model="form.rag_mode" :class="inputClass">
                <option value="all">{{ t("email.ragAll") }}</option>
                <option value="selected">{{ t("email.ragSelected") }}</option>
                <option value="none">{{ t("email.ragNone") }}</option>
              </select>
              <div
                v-if="form.rag_mode === 'selected'"
                class="mt-2 max-h-48 overflow-y-auto space-y-1 rounded-lg border border-border p-2"
              >
                <label v-for="c in collections" :key="c.id" class="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    class="w-4 h-4"
                    :checked="(form.knowledge_collection_ids || []).includes(c.id)"
                    @change="toggleCollection(c.id)"
                  />
                  {{ c.name }}
                </label>
              </div>
            </div>
            <div>
              <label class="block text-xs text-muted-foreground mb-1">{{
                t("email.signature")
              }}</label>
              <textarea v-model="form.signature" rows="3" :class="inputClass" />
            </div>
          </template>

          <!-- Rules -->
          <template v-if="dialogTab === 'rules'">
            <p class="text-sm text-muted-foreground">{{ t("email.approvalHint") }}</p>
            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="block text-xs text-muted-foreground mb-1">{{
                  t("email.interval")
                }}</label>
                <input
                  v-model.number="form.poll_interval"
                  type="number"
                  min="30"
                  :class="inputClass"
                />
              </div>
              <div>
                <label class="block text-xs text-muted-foreground mb-1">{{
                  t("email.maxReplies")
                }}</label>
                <input
                  v-model.number="form.max_replies_per_hour"
                  type="number"
                  min="0"
                  :class="inputClass"
                />
              </div>
            </div>
            <div>
              <label class="block text-xs text-muted-foreground mb-1">{{
                t("email.allowed")
              }}</label>
              <textarea
                v-model="form.allowedText"
                rows="3"
                :class="inputClass"
                :placeholder="'ivan@client.kz\n@partner.kz'"
              />
              <p class="text-xs text-muted-foreground mt-1">{{ t("email.allowedHint") }}</p>
            </div>
            <div>
              <label class="block text-xs text-muted-foreground mb-1">{{
                t("email.blocked")
              }}</label>
              <textarea v-model="form.blockedText" rows="3" :class="inputClass" />
            </div>
            <p class="text-xs text-muted-foreground">{{ t("email.robotsHint") }}</p>
          </template>
        </div>

        <div v-if="universal.available.value" class="px-4 pb-3">
          <UniversalField v-model="universalWanted" />
        </div>

        <div class="flex items-center justify-between gap-3 p-4 border-t border-border">
          <label class="flex items-center gap-2 text-sm">
            <input v-model="form.enabled" type="checkbox" class="w-4 h-4" />
            {{ t("email.enableAfterSave") }}
          </label>
          <div class="flex gap-2">
            <button
              class="px-4 py-2 rounded-lg border border-border text-sm"
              @click="showDialog = false"
            >
              {{ t("common.cancel") }}
            </button>
            <button
              class="px-4 py-2 rounded-lg bg-primary text-primary-foreground text-sm disabled:opacity-50 flex items-center gap-2"
              :disabled="!form.name || !form.email_address || saveMutation.isPending.value"
              @click="saveMutation.mutate()"
            >
              <Loader2 v-if="saveMutation.isPending.value" class="w-4 h-4 animate-spin" />
              {{ t("common.save") }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
