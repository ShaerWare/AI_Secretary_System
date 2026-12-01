<script setup lang="ts">
/**
 * "Projects" section of the chat sidebar: workroom projects of the staff Telegram bot
 * (shared/private, standing instructions, many chats each). Chats are ordinary chat
 * sessions; clicking one emits `open-session` and ChatView opens it in the main pane.
 * Hidden entirely when the account has no workroom and none is available to link.
 */
import { ref, computed, watch } from 'vue'
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { useI18n } from 'vue-i18n'
import {
  FolderOpen,
  Plus,
  ChevronDown,
  ChevronRight,
  ChevronLeft,
  Lock,
  Users,
  Archive,
  ArchiveRestore,
  Edit3,
  Copy,
  RefreshCw,
  Loader2,
  X,
  Link2,
} from 'lucide-vue-next'
import {
  workroomApi,
  type WorkroomProject,
  type WorkroomChat,
  type WorkroomLinkCode,
  type WorkroomSessionInfo,
} from '@/api/workroom'
import { useToastStore } from '@/stores/toast'
import { useConfirmStore } from '@/stores/confirm'

const props = defineProps<{
  currentSessionId: string | null
  /** Workroom info of the session open in the main pane (null for ordinary chats). */
  activeWorkroom?: WorkroomSessionInfo | null
}>()

const emit = defineEmits<{
  (e: 'open-session', sessionId: string): void
}>()

const { t, locale } = useI18n()
const toast = useToastStore()
const confirmStore = useConfirmStore()
const queryClient = useQueryClient()

const CHATS_PAGE = 30

// ── Persisted UI state ────────────────────────────────────────────────
function readLs(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}
function writeLs(key: string, value: string) {
  try {
    localStorage.setItem(key, value)
  } catch {
    /* storage unavailable — not critical */
  }
}

const collapsed = ref(readLs('chat-workroom-collapsed') === '1')
watch(collapsed, (v) => writeLs('chat-workroom-collapsed', v ? '1' : '0'))

const selectedBotId = ref<string>(readLs('chat-workroom-bot') || '')
watch(selectedBotId, (v) => writeLs('chat-workroom-bot', v))

const showArchived = ref(false)
const openProjectId = ref<number | null>(null)

// ── Workrooms of this account ─────────────────────────────────────────
const { data: myData, refetch: refetchMy, isFetching: myFetching } = useQuery({
  queryKey: ['workroom', 'my'],
  queryFn: () => workroomApi.my(),
  staleTime: 60_000,
  retry: false,
})

const workrooms = computed(() => myData.value?.workrooms ?? [])
const available = computed(() => myData.value?.available ?? [])
const visible = computed(() => workrooms.value.length > 0 || available.value.length > 0)

interface BotOption {
  bot_id: string
  label: string
  linked: boolean
  bot_username?: string
}
const botOptions = computed<BotOption[]>(() => [
  ...workrooms.value.map((w) => ({ bot_id: w.bot_id, label: w.bot_name, linked: true })),
  ...available.value.map((a) => ({
    bot_id: a.bot_id,
    label: a.bot_name,
    linked: false,
    bot_username: a.bot_username,
  })),
])
const selectedBot = computed(() => botOptions.value.find((b) => b.bot_id === selectedBotId.value))
const isLinked = computed(() => selectedBot.value?.linked === true)

// Keep the selection valid; prefer a linked bot.
watch(
  botOptions,
  (opts) => {
    if (!opts.length) return
    const current = opts.find((o) => o.bot_id === selectedBotId.value)
    if (!current || (!current.linked && opts.some((o) => o.linked))) {
      selectedBotId.value = (opts.find((o) => o.linked) ?? opts[0]).bot_id
    }
  },
  { immediate: true },
)

watch(selectedBotId, () => {
  openProjectId.value = null
  linkCode.value = null
})

// ── Projects ──────────────────────────────────────────────────────────
const projectsEnabled = computed(() => isLinked.value && !!selectedBotId.value)
const {
  data: projectsData,
  refetch: refetchProjects,
  isLoading: projectsLoading,
} = useQuery({
  queryKey: computed(() => ['workroom', 'projects', selectedBotId.value, showArchived.value]),
  queryFn: () => workroomApi.listProjects(selectedBotId.value, showArchived.value),
  enabled: projectsEnabled,
  staleTime: 30_000,
  retry: false,
})
const projects = computed(() => projectsData.value?.projects ?? [])

function invalidateProjects() {
  queryClient.invalidateQueries({ queryKey: ['workroom', 'projects', selectedBotId.value] })
}

// ── Chats of the open project ─────────────────────────────────────────
const openProject = ref<WorkroomProject | null>(null)
const chats = ref<WorkroomChat[]>([])
const chatsTotal = ref(0)
const chatsLoading = ref(false)
const creatingChat = ref(false)
let chatsRequest = 0

async function loadChats(reset: boolean) {
  const projectId = openProjectId.value
  const botId = selectedBotId.value
  if (projectId == null || !botId) return
  const req = ++chatsRequest
  chatsLoading.value = true
  try {
    const offset = reset ? 0 : chats.value.length
    const res = await workroomApi.listChats(botId, projectId, offset, CHATS_PAGE)
    if (req !== chatsRequest) return
    openProject.value = res.project ?? openProject.value
    chats.value = reset ? res.chats : [...chats.value, ...res.chats]
    chatsTotal.value = res.total
  } catch (e) {
    if (req === chatsRequest) toast.error(t('workroomProjects.loadError'), errorText(e))
  } finally {
    if (req === chatsRequest) chatsLoading.value = false
  }
}

function openProjectById(project: WorkroomProject) {
  openProject.value = project
  chats.value = []
  chatsTotal.value = 0
  openProjectId.value = project.id
  loadChats(true)
}

function backToProjects() {
  openProjectId.value = null
  openProject.value = null
  chats.value = []
  invalidateProjects()
}

async function newChat() {
  if (openProjectId.value == null || creatingChat.value) return
  creatingChat.value = true
  try {
    const res = await workroomApi.createChat(selectedBotId.value, openProjectId.value)
    if (res.project) openProject.value = res.project
    emit('open-session', res.session_id)
    await loadChats(true)
    invalidateProjects()
  } catch (e) {
    toast.error(t('workroomProjects.error'), errorText(e))
  } finally {
    creatingChat.value = false
  }
}

function refresh() {
  if (openProjectId.value != null) loadChats(true)
  else refetchProjects()
}

// Follow the chat opened in the main pane: jump to its project (only when the project
// changes, so going back to the list is not undone by every session refetch).
watch(
  () => (props.activeWorkroom ? `${props.activeWorkroom.bot_id}:${props.activeWorkroom.project_id}` : ''),
  (key) => {
    const wr = props.activeWorkroom
    if (!key || !wr) return
    if (!botOptions.value.some((b) => b.bot_id === wr.bot_id && b.linked)) return
    if (openProjectId.value === wr.project_id && selectedBotId.value === wr.bot_id) return
    const open = () => {
      const known = projects.value.find((p) => p.id === wr.project_id)
      openProjectById(
        known ?? {
          id: wr.project_id,
          name: wr.project_name,
          instructions: '',
          visibility: 'shared',
          owner_name: '',
          is_owner: false,
          can_manage: false,
          archived: false,
          chat_count: 0,
          updated: '',
        },
      )
    }
    if (selectedBotId.value !== wr.bot_id) {
      selectedBotId.value = wr.bot_id
      // the selectedBotId watcher resets the open project on its flush — open after it
      setTimeout(open, 0)
    } else {
      open()
    }
  },
)

// A chat opened elsewhere (or just titled by its first answer) — refresh the open list.
watch(
  () => props.currentSessionId,
  (id) => {
    if (!id || openProjectId.value == null) return
    if (props.activeWorkroom?.project_id !== openProjectId.value) return
    if (!chats.value.some((c) => c.session_id === id)) loadChats(true)
  },
)

// ── Archive ───────────────────────────────────────────────────────────
async function toggleArchive(project: WorkroomProject) {
  if (!project.can_manage) return
  if (!project.archived) {
    const ok = await confirmStore.confirm({
      title: t('workroomProjects.archiveConfirmTitle'),
      message: t('workroomProjects.archiveConfirm', { name: project.name }),
      confirmText: t('workroomProjects.archive'),
      type: 'warning',
    })
    if (!ok) return
  }
  try {
    const res = await workroomApi.updateProject(selectedBotId.value, project.id, {
      archived: !project.archived,
    })
    toast.success(
      res.project.archived ? t('workroomProjects.archivedToast') : t('workroomProjects.restoredToast'),
    )
    if (openProject.value?.id === project.id) {
      if (res.project.archived && !showArchived.value) backToProjects()
      else openProject.value = res.project
    }
    invalidateProjects()
  } catch (e) {
    toast.error(t('workroomProjects.error'), errorText(e))
  }
}

// ── Create / edit dialog ──────────────────────────────────────────────
const dialogOpen = ref(false)
const dialogProject = ref<WorkroomProject | null>(null)
const form = ref({ name: '', visibility: 'shared' as 'shared' | 'private', instructions: '' })
const saving = ref(false)

function openCreate() {
  dialogProject.value = null
  form.value = { name: '', visibility: 'shared', instructions: '' }
  dialogOpen.value = true
}

function openEdit(project: WorkroomProject) {
  dialogProject.value = project
  form.value = {
    name: project.name,
    visibility: project.visibility,
    instructions: project.instructions || '',
  }
  dialogOpen.value = true
}

const visibilityLocked = computed(() => !!dialogProject.value && !dialogProject.value.can_manage)

async function saveDialog() {
  const name = form.value.name.trim()
  if (!name || saving.value) return
  saving.value = true
  try {
    if (dialogProject.value) {
      const p = dialogProject.value
      const patch: Record<string, unknown> = {}
      if (name !== p.name) patch.name = name
      if (form.value.instructions !== (p.instructions || '')) patch.instructions = form.value.instructions
      if (p.can_manage && form.value.visibility !== p.visibility) patch.visibility = form.value.visibility
      if (Object.keys(patch).length) {
        const res = await workroomApi.updateProject(selectedBotId.value, p.id, patch)
        if (openProject.value?.id === p.id) openProject.value = res.project
      }
      toast.success(t('workroomProjects.saved'))
    } else {
      const res = await workroomApi.createProject(selectedBotId.value, {
        name,
        visibility: form.value.visibility,
        instructions: form.value.instructions,
      })
      toast.success(t('workroomProjects.created'))
      if (res.project) openProjectById(res.project)
    }
    dialogOpen.value = false
    invalidateProjects()
  } catch (e) {
    toast.error(t('workroomProjects.error'), errorText(e))
  } finally {
    saving.value = false
  }
}

// ── Linking ───────────────────────────────────────────────────────────
const linkCode = ref<WorkroomLinkCode | null>(null)
const linkLoading = ref(false)
const checking = ref(false)

async function requestLinkCode() {
  if (!selectedBotId.value || linkLoading.value) return
  linkLoading.value = true
  try {
    linkCode.value = await workroomApi.linkCode(selectedBotId.value)
  } catch (e) {
    toast.error(t('workroomProjects.error'), errorText(e))
  } finally {
    linkLoading.value = false
  }
}

async function copyCommand() {
  if (!linkCode.value) return
  try {
    await navigator.clipboard.writeText(linkCode.value.command)
    toast.success(t('workroomProjects.copied'))
  } catch {
    toast.error(t('workroomProjects.copyFailed'))
  }
}

async function checkLink() {
  checking.value = true
  const botId = selectedBotId.value
  try {
    await refetchMy()
    if (workrooms.value.some((w) => w.bot_id === botId)) {
      linkCode.value = null
      toast.success(t('workroomProjects.linked'))
    } else {
      toast.info(t('workroomProjects.notLinkedYet'))
    }
  } finally {
    checking.value = false
  }
}

// ── Helpers ───────────────────────────────────────────────────────────
function errorText(e: unknown): string | undefined {
  return e instanceof Error ? e.message : undefined
}

function formatDate(value: string): string {
  if (!value) return ''
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return ''
  const now = new Date()
  const sameDay = d.toDateString() === now.toDateString()
  const loc = locale.value === 'kk' ? 'kk-KZ' : locale.value === 'en' ? 'en-GB' : 'ru-RU'
  return sameDay
    ? d.toLocaleTimeString(loc, { hour: '2-digit', minute: '2-digit' })
    : d.toLocaleDateString(loc, { day: '2-digit', month: '2-digit', year: '2-digit' })
}

const hasMoreChats = computed(() => chats.value.length < chatsTotal.value)
</script>

<template>
  <div v-if="visible" class="border-b border-border">
    <!-- Section header -->
    <div class="flex items-center gap-1 px-3 py-1.5 bg-primary/5 border-b border-border/50">
      <button
        class="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-primary/80 hover:text-primary"
        @click="collapsed = !collapsed"
      >
        <ChevronRight v-if="collapsed" class="w-3 h-3" />
        <ChevronDown v-else class="w-3 h-3" />
        <FolderOpen class="w-3 h-3" />
        {{ t('workroomProjects.title') }}
      </button>
      <div class="ml-auto flex items-center gap-0.5">
        <button
          v-if="!collapsed && isLinked"
          class="p-1 rounded hover:bg-secondary text-muted-foreground"
          :title="t('workroomProjects.refresh')"
          @click="refresh"
        >
          <RefreshCw :class="['w-3 h-3', chatsLoading ? 'animate-spin' : '']" />
        </button>
        <button
          v-if="!collapsed && isLinked && openProjectId == null && !showArchived"
          class="flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[11px] text-primary hover:bg-primary/10"
          :title="t('workroomProjects.newProject')"
          @click="openCreate"
        >
          <Plus class="w-3 h-3" />
          {{ t('workroomProjects.newProjectShort') }}
        </button>
      </div>
    </div>

    <div v-if="!collapsed" class="max-h-[50vh] overflow-y-auto">
      <!-- Bot selector (several workrooms, or linked + linkable) -->
      <div v-if="botOptions.length > 1" class="px-3 pt-2">
        <select
          v-model="selectedBotId"
          class="w-full px-2 py-1 text-xs rounded-md bg-secondary border border-border focus:outline-none focus:ring-1 focus:ring-primary"
          :title="t('workroomProjects.bot')"
        >
          <option v-for="b in botOptions" :key="b.bot_id" :value="b.bot_id">
            {{ b.label }}{{ b.linked ? '' : ` — ${t('workroomProjects.notLinkedBadge')}` }}
          </option>
        </select>
      </div>

      <!-- Link card -->
      <div v-if="selectedBot && !selectedBot.linked" class="m-3 rounded-lg border border-border p-3 space-y-2">
        <p class="text-sm font-medium flex items-center gap-1.5">
          <Link2 class="w-4 h-4 text-primary" />
          {{ t('workroomProjects.linkTitle') }}
        </p>
        <p class="text-xs text-muted-foreground">
          {{ t('workroomProjects.linkHint', { bot: selectedBot.label }) }}
        </p>
        <template v-if="!linkCode">
          <button
            :disabled="linkLoading"
            class="w-full flex items-center justify-center gap-1.5 px-3 py-1.5 text-xs rounded-md bg-primary text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
            @click="requestLinkCode"
          >
            <Loader2 v-if="linkLoading" class="w-3.5 h-3.5 animate-spin" />
            {{ t('workroomProjects.getCode') }}
          </button>
        </template>
        <template v-else>
          <p class="text-xs">
            {{ t('workroomProjects.linkInstruction', { username: linkCode.bot_username }) }}
          </p>
          <div class="flex items-center gap-1">
            <code class="flex-1 min-w-0 px-2 py-1 rounded bg-secondary text-sm font-mono truncate select-all">
              {{ linkCode.command }}
            </code>
            <button
              class="p-1.5 rounded hover:bg-secondary text-muted-foreground"
              :title="t('workroomProjects.copy')"
              @click="copyCommand"
            >
              <Copy class="w-3.5 h-3.5" />
            </button>
          </div>
          <p class="text-[11px] text-muted-foreground">
            {{ t('workroomProjects.codeExpires', { min: Math.max(1, Math.round(linkCode.expires_in / 60)) }) }}
          </p>
          <div class="flex gap-2">
            <button
              :disabled="checking || myFetching"
              class="flex-1 flex items-center justify-center gap-1.5 px-3 py-1.5 text-xs rounded-md bg-primary text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
              @click="checkLink"
            >
              <Loader2 v-if="checking" class="w-3.5 h-3.5 animate-spin" />
              {{ t('workroomProjects.check') }}
            </button>
            <button
              :disabled="linkLoading"
              class="px-3 py-1.5 text-xs rounded-md bg-secondary hover:bg-secondary/80 disabled:opacity-50"
              @click="requestLinkCode"
            >
              {{ t('workroomProjects.newCode') }}
            </button>
          </div>
        </template>
      </div>

      <!-- Project list -->
      <template v-else-if="isLinked && openProjectId == null">
        <div v-if="projectsLoading" class="p-3 flex justify-center">
          <Loader2 class="w-4 h-4 animate-spin text-muted-foreground" />
        </div>
        <template v-else>
          <div
            v-for="p in projects"
            :key="p.id"
            :class="[
              'px-3 py-2 cursor-pointer border-b border-border/50 hover:bg-secondary/50 transition-colors group',
              activeWorkroom?.project_id === p.id ? 'bg-primary/5' : '',
            ]"
            @click="openProjectById(p)"
          >
            <div class="flex items-center gap-2">
              <Lock
                v-if="p.visibility === 'private'"
                class="w-3.5 h-3.5 text-amber-500 shrink-0"
                :title="t('workroomProjects.private')"
              />
              <Users v-else class="w-3.5 h-3.5 text-blue-400 shrink-0" :title="t('workroomProjects.shared')" />
              <span class="text-sm truncate flex-1" :class="p.archived ? 'text-muted-foreground' : ''">
                {{ p.name }}
              </span>
              <Archive
                v-if="p.archived"
                class="w-3 h-3 text-muted-foreground shrink-0"
                :title="t('workroomProjects.archivedBadge')"
              />
              <span class="text-[10px] text-muted-foreground shrink-0" :title="t('workroomProjects.chatsCount', { n: p.chat_count })">
                {{ p.chat_count }}
              </span>
            </div>
          </div>
          <p v-if="!projects.length" class="px-3 py-3 text-xs text-muted-foreground text-center">
            {{ showArchived ? t('workroomProjects.noArchived') : t('workroomProjects.noProjects') }}
          </p>
        </template>
        <label class="flex items-center gap-1.5 px-3 py-1.5 text-[11px] text-muted-foreground cursor-pointer select-none">
          <input v-model="showArchived" type="checkbox" class="rounded border-border w-3 h-3" />
          {{ t('workroomProjects.showArchived') }}
        </label>
      </template>

      <!-- Open project: its chats -->
      <template v-else-if="isLinked && openProject">
        <div class="px-3 py-2 border-b border-border/50 space-y-1">
          <div class="flex items-center gap-1">
            <button
              class="p-0.5 rounded hover:bg-secondary text-muted-foreground"
              :title="t('workroomProjects.back')"
              @click="backToProjects"
            >
              <ChevronLeft class="w-4 h-4" />
            </button>
            <Lock v-if="openProject.visibility === 'private'" class="w-3.5 h-3.5 text-amber-500 shrink-0" />
            <Users v-else class="w-3.5 h-3.5 text-blue-400 shrink-0" />
            <span class="text-sm font-medium truncate flex-1">{{ openProject.name }}</span>
            <button
              class="p-1 rounded hover:bg-secondary text-muted-foreground"
              :title="t('workroomProjects.edit')"
              @click="openEdit(openProject)"
            >
              <Edit3 class="w-3 h-3" />
            </button>
            <button
              v-if="openProject.can_manage"
              class="p-1 rounded hover:bg-secondary text-muted-foreground"
              :title="openProject.archived ? t('workroomProjects.unarchive') : t('workroomProjects.archive')"
              @click="toggleArchive(openProject)"
            >
              <ArchiveRestore v-if="openProject.archived" class="w-3 h-3" />
              <Archive v-else class="w-3 h-3" />
            </button>
          </div>
          <p
            class="text-[11px] text-muted-foreground line-clamp-2 cursor-pointer hover:text-foreground"
            :title="openProject.instructions || t('workroomProjects.noInstructions')"
            @click="openEdit(openProject)"
          >
            {{ openProject.instructions || t('workroomProjects.noInstructions') }}
          </p>
          <p v-if="openProject.owner_name && !openProject.is_owner" class="text-[10px] text-muted-foreground">
            {{ t('workroomProjects.owner', { name: openProject.owner_name }) }}
          </p>
          <button
            v-if="!openProject.archived"
            :disabled="creatingChat"
            class="w-full flex items-center justify-center gap-1 mt-1 px-2 py-1 text-xs rounded-md bg-primary text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
            @click="newChat"
          >
            <Loader2 v-if="creatingChat" class="w-3 h-3 animate-spin" />
            <Plus v-else class="w-3 h-3" />
            {{ t('workroomProjects.newChat') }}
          </button>
        </div>

        <div
          v-for="c in chats"
          :key="c.session_id"
          :class="[
            'px-3 py-1.5 cursor-pointer border-b border-border/50 transition-colors',
            currentSessionId === c.session_id
              ? 'bg-primary/10 border-l-2 border-l-primary'
              : 'hover:bg-secondary/50',
          ]"
          @click="emit('open-session', c.session_id)"
        >
          <p class="text-xs truncate">{{ c.title || t('workroomProjects.untitled') }}</p>
          <p class="text-[10px] text-muted-foreground flex gap-1">
            <span class="truncate">{{ c.is_mine ? t('workroomProjects.me') : c.author_name }}</span>
            <span class="ml-auto shrink-0">{{ formatDate(c.updated) }}</span>
          </p>
        </div>

        <div v-if="chatsLoading" class="p-2 flex justify-center">
          <Loader2 class="w-4 h-4 animate-spin text-muted-foreground" />
        </div>
        <p v-else-if="!chats.length" class="px-3 py-3 text-xs text-muted-foreground text-center">
          {{ t('workroomProjects.noChats') }}
        </p>
        <button
          v-if="hasMoreChats && !chatsLoading"
          class="w-full py-1.5 text-xs text-primary hover:bg-secondary/50"
          @click="loadChats(false)"
        >
          {{ t('workroomProjects.more') }}
        </button>
      </template>
    </div>

    <!-- Create / edit project dialog -->
    <Teleport to="body">
      <div v-if="dialogOpen" class="fixed inset-0 z-50 flex items-center justify-center p-4">
        <div class="fixed inset-0 bg-black/60" @click="dialogOpen = false" />
        <div class="relative w-full max-w-md rounded-lg bg-card border border-border shadow-xl p-4 space-y-3">
          <div class="flex items-center justify-between">
            <h3 class="text-base font-semibold">
              {{ dialogProject ? t('workroomProjects.dialogEdit') : t('workroomProjects.dialogCreate') }}
            </h3>
            <button class="p-1 rounded hover:bg-secondary text-muted-foreground" @click="dialogOpen = false">
              <X class="w-4 h-4" />
            </button>
          </div>

          <div class="space-y-1">
            <label class="text-xs font-medium">{{ t('workroomProjects.name') }}</label>
            <input
              v-model="form.name"
              type="text"
              maxlength="200"
              :placeholder="t('workroomProjects.namePlaceholder')"
              class="w-full px-3 py-2 text-sm rounded-md bg-background border border-border focus:outline-none focus:ring-1 focus:ring-primary"
              @keydown.enter="saveDialog"
            />
          </div>

          <div class="space-y-1">
            <label class="text-xs font-medium">{{ t('workroomProjects.visibility') }}</label>
            <div class="flex flex-col gap-1">
              <label class="flex items-center gap-2 text-sm" :class="visibilityLocked ? 'opacity-60' : 'cursor-pointer'">
                <input v-model="form.visibility" type="radio" value="shared" :disabled="visibilityLocked" />
                <Users class="w-3.5 h-3.5 text-blue-400" />
                {{ t('workroomProjects.visibilityShared') }}
              </label>
              <label class="flex items-center gap-2 text-sm" :class="visibilityLocked ? 'opacity-60' : 'cursor-pointer'">
                <input v-model="form.visibility" type="radio" value="private" :disabled="visibilityLocked" />
                <Lock class="w-3.5 h-3.5 text-amber-500" />
                {{ t('workroomProjects.visibilityPrivate') }}
              </label>
            </div>
            <p v-if="visibilityLocked" class="text-[11px] text-muted-foreground">
              {{ t('workroomProjects.visibilityLocked') }}
            </p>
          </div>

          <div class="space-y-1">
            <label class="text-xs font-medium">{{ t('workroomProjects.instructions') }}</label>
            <textarea
              v-model="form.instructions"
              rows="6"
              :placeholder="t('workroomProjects.instructionsPlaceholder')"
              class="w-full px-3 py-2 text-sm rounded-md bg-background border border-border focus:outline-none focus:ring-1 focus:ring-primary resize-y"
            />
            <p class="text-[11px] text-muted-foreground">{{ t('workroomProjects.instructionsHint') }}</p>
          </div>

          <div class="flex justify-end gap-2 pt-1">
            <button class="px-3 py-1.5 text-sm rounded-md bg-secondary hover:bg-secondary/80" @click="dialogOpen = false">
              {{ t('workroomProjects.cancel') }}
            </button>
            <button
              :disabled="!form.name.trim() || saving"
              class="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-md bg-primary text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
              @click="saveDialog"
            >
              <Loader2 v-if="saving" class="w-3.5 h-3.5 animate-spin" />
              {{ dialogProject ? t('workroomProjects.save') : t('workroomProjects.create') }}
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>
