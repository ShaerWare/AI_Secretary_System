<script setup lang="ts">
import { ref, computed, onMounted, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  workroomApi,
  type WorkProject,
  type WorkChat,
  type ProjectVisibility,
} from "@/api/workroom";
import { formatShortDate } from "@/utils/date";

const PAGE = 30;

const route = useRoute();
const router = useRouter();

const botId = computed(() => route.params.botId as string);
const projectId = computed(() => Number(route.params.projectId));

const project = ref<WorkProject | null>(null);
const chats = ref<WorkChat[]>([]);
const total = ref(0);
const isLoading = ref(false);
const isLoadingMore = ref(false);
const error = ref<string | null>(null);
const actionError = ref<string | null>(null);

const isCreatingChat = ref(false);
const showInstructions = ref(false);

// Edit (name + instructions — any member of a shared project may edit them)
const isEditing = ref(false);
const editName = ref("");
const editInstructions = ref("");
const isSaving = ref(false);

const hasMore = computed(() => chats.value.length < total.value);

async function load() {
  isLoading.value = true;
  error.value = null;
  try {
    const data = await workroomApi.listChats(botId.value, projectId.value, 0, PAGE);
    project.value = data.project;
    chats.value = data.chats || [];
    total.value = data.total ?? chats.value.length;
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось загрузить проект";
  } finally {
    isLoading.value = false;
  }
}

async function loadMore() {
  if (isLoadingMore.value || !hasMore.value) return;
  isLoadingMore.value = true;
  try {
    const data = await workroomApi.listChats(
      botId.value,
      projectId.value,
      chats.value.length,
      PAGE,
    );
    const seen = new Set(chats.value.map((c) => c.session_id));
    chats.value.push(...(data.chats || []).filter((c) => !seen.has(c.session_id)));
    total.value = data.total ?? total.value;
    project.value = data.project || project.value;
  } catch (e) {
    actionError.value = e instanceof Error ? e.message : "Не удалось загрузить чаты";
  } finally {
    isLoadingMore.value = false;
  }
}

async function newChat() {
  if (isCreatingChat.value) return;
  isCreatingChat.value = true;
  actionError.value = null;
  try {
    const res = await workroomApi.createChat(botId.value, projectId.value);
    router.push(`/chat/${res.session_id}`);
  } catch (e) {
    actionError.value = e instanceof Error ? e.message : "Не удалось создать чат";
  } finally {
    isCreatingChat.value = false;
  }
}

function openChat(c: WorkChat) {
  router.push(`/chat/${c.session_id}`);
}

function startEdit() {
  if (!project.value) return;
  editName.value = project.value.name;
  editInstructions.value = project.value.instructions || "";
  isEditing.value = true;
  showInstructions.value = true;
}

async function saveEdit() {
  if (!project.value || isSaving.value) return;
  const name = editName.value.trim();
  if (!name) return;
  isSaving.value = true;
  actionError.value = null;
  try {
    const patch: { name?: string; instructions?: string } = {};
    if (name !== project.value.name) patch.name = name;
    if (editInstructions.value !== (project.value.instructions || "")) {
      patch.instructions = editInstructions.value;
    }
    if (Object.keys(patch).length) {
      const res = await workroomApi.updateProject(botId.value, projectId.value, patch);
      project.value = res.project;
    }
    isEditing.value = false;
  } catch (e) {
    actionError.value = e instanceof Error ? e.message : "Не удалось сохранить";
  } finally {
    isSaving.value = false;
  }
}

async function patchManaged(data: { visibility?: ProjectVisibility; archived?: boolean }) {
  if (!project.value || isSaving.value) return;
  isSaving.value = true;
  actionError.value = null;
  try {
    const res = await workroomApi.updateProject(botId.value, projectId.value, data);
    project.value = res.project;
  } catch (e) {
    actionError.value = e instanceof Error ? e.message : "Не удалось сохранить";
  } finally {
    isSaving.value = false;
  }
}

function toggleVisibility() {
  if (!project.value) return;
  const next: ProjectVisibility = project.value.visibility === "private" ? "shared" : "private";
  const msg =
    next === "shared"
      ? "Сделать проект общим? Все сотрудники увидят его и все его чаты."
      : "Сделать проект личным? Остальные сотрудники перестанут его видеть.";
  if (!confirm(msg)) return;
  patchManaged({ visibility: next });
}

function toggleArchive() {
  if (!project.value) return;
  const archived = !project.value.archived;
  if (archived && !confirm("Отправить проект в архив?")) return;
  patchManaged({ archived });
}

function goBack() {
  const target = `/projects?bot=${encodeURIComponent(botId.value)}`;
  const back = (window.history.state as { back?: string } | null)?.back;
  if (back && back.startsWith("/projects")) router.back();
  else router.replace(target);
}

watch([botId, projectId], ([b, p], [ob, op]) => {
  if (b && p && (b !== ob || p !== op)) {
    isEditing.value = false;
    load();
  }
});

onMounted(load);
</script>

<template>
  <div class="h-full flex flex-col">
    <!-- Header -->
    <div class="shrink-0 flex items-center gap-2 px-3 py-3 border-b border-stone-800">
      <button class="p-1 text-stone-400 hover:text-white transition-colors" title="К проектам" @click="goBack">
        <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="15 18 9 12 15 6" />
        </svg>
      </button>
      <span v-if="project" class="text-base shrink-0">{{ project.visibility === "private" ? "🔒" : "👥" }}</span>
      <h1 class="flex-1 min-w-0 text-lg font-semibold text-white truncate">
        {{ project?.name || "Проект" }}
      </h1>
      <button
        v-if="project && !isEditing"
        class="p-1.5 rounded-lg text-stone-400 hover:text-white transition-colors"
        title="Изменить"
        @click="startEdit"
      >
        <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" /><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" />
        </svg>
      </button>
    </div>

    <div class="flex-1 overflow-y-auto">
      <div v-if="isLoading && !project" class="flex items-center justify-center h-32">
        <div class="w-6 h-6 border-2 border-amber-500 border-t-transparent rounded-full animate-spin" />
      </div>
      <div v-else-if="error && !project" class="p-4 text-center">
        <p class="text-red-400 text-sm">{{ error }}</p>
        <button class="mt-2 text-amber-400 text-sm" @click="load">Повторить</button>
      </div>

      <template v-else-if="project">
        <!-- Meta -->
        <div class="px-4 pt-3 text-xs text-stone-500 flex flex-wrap items-center gap-x-2 gap-y-1">
          <span>{{ project.visibility === "private" ? "Личный проект" : "Общий проект" }}</span>
          <span v-if="project.owner_name">· владелец: {{ project.is_owner ? "вы" : project.owner_name }}</span>
          <span v-if="project.archived" class="text-amber-400/80">· в архиве</span>
        </div>

        <!-- Instructions: view -->
        <div v-if="!isEditing" class="mx-4 mt-3 rounded-xl bg-stone-800/60 border border-stone-700/50">
          <button
            class="w-full flex items-center justify-between px-3 py-2.5 text-left"
            @click="showInstructions = !showInstructions"
          >
            <span class="text-xs font-medium text-stone-400 uppercase tracking-wide">Инструкции</span>
            <svg
              xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"
              class="text-stone-500 transition-transform"
              :class="showInstructions ? 'rotate-180' : ''"
            >
              <polyline points="6 9 12 15 18 9" />
            </svg>
          </button>
          <div class="px-3 pb-3">
            <p
              v-if="project.instructions"
              class="text-sm text-stone-300 whitespace-pre-wrap break-words"
              :class="showInstructions ? '' : 'line-clamp-2'"
            >{{ project.instructions }}</p>
            <p v-else class="text-sm text-stone-500 italic">
              Инструкций нет.
              <button class="text-amber-400 not-italic" @click="startEdit">Добавить</button>
            </p>
          </div>
        </div>

        <!-- Instructions: edit -->
        <div v-else class="mx-4 mt-3 p-3 rounded-xl bg-stone-800/60 border border-amber-600/30 space-y-3">
          <div>
            <label class="block text-xs text-stone-400 mb-1">Название</label>
            <input
              v-model="editName"
              type="text"
              maxlength="200"
              class="w-full rounded-lg bg-stone-900 border border-stone-700 px-3 py-2 text-sm text-stone-200 focus:outline-none focus:border-amber-500"
            />
          </div>
          <div>
            <label class="block text-xs text-stone-400 mb-1">Инструкции</label>
            <textarea
              v-model="editInstructions"
              rows="8"
              class="w-full resize-y rounded-lg bg-stone-900 border border-stone-700 px-3 py-2 text-sm text-stone-200 placeholder-stone-500 focus:outline-none focus:border-amber-500"
              placeholder="Что ассистент должен помнить во всех чатах этого проекта"
            />
          </div>
          <div class="flex gap-2">
            <button
              class="flex-1 py-2 rounded-lg bg-stone-700 hover:bg-stone-600 text-stone-200 text-sm transition-colors"
              :disabled="isSaving"
              @click="isEditing = false"
            >
              Отмена
            </button>
            <button
              class="flex-1 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 disabled:bg-stone-700 disabled:text-stone-500 text-white text-sm font-medium transition-colors flex items-center justify-center gap-2"
              :disabled="!editName.trim() || isSaving"
              @click="saveEdit"
            >
              <span v-if="isSaving" class="inline-block w-3 h-3 border-2 border-white border-t-transparent rounded-full animate-spin" />
              Сохранить
            </button>
          </div>

          <!-- Owner / admin only -->
          <div v-if="project.can_manage" class="pt-3 border-t border-stone-700/60 flex gap-2">
            <button
              class="flex-1 py-2 rounded-lg bg-stone-900 border border-stone-700 hover:border-stone-500 text-stone-300 text-xs transition-colors"
              :disabled="isSaving"
              @click="toggleVisibility"
            >
              {{ project.visibility === "private" ? "👥 Сделать общим" : "🔒 Сделать личным" }}
            </button>
            <button
              class="flex-1 py-2 rounded-lg bg-stone-900 border text-xs transition-colors"
              :class="project.archived ? 'border-stone-700 hover:border-stone-500 text-stone-300' : 'border-red-900/60 hover:border-red-700 text-red-300'"
              :disabled="isSaving"
              @click="toggleArchive"
            >
              {{ project.archived ? "Вернуть из архива" : "В архив" }}
            </button>
          </div>
        </div>

        <!-- New chat -->
        <div class="px-4 mt-4">
          <button
            class="w-full py-2.5 rounded-xl bg-amber-600 hover:bg-amber-700 active:bg-amber-800 text-white text-sm font-medium transition-colors flex items-center justify-center gap-2 disabled:opacity-60"
            :disabled="isCreatingChat"
            @click="newChat"
          >
            <div v-if="isCreatingChat" class="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
            <svg v-else xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />
            </svg>
            Новый чат
          </button>
          <p v-if="actionError" class="mt-2 text-xs text-red-400">{{ actionError }}</p>
        </div>

        <!-- Chats -->
        <div class="px-4 pt-4 pb-1">
          <span class="text-xs text-stone-500 uppercase tracking-wide">Чаты · {{ total }}</span>
        </div>
        <div v-if="!chats.length" class="px-4 py-6 text-center text-sm text-stone-500">
          В проекте пока нет чатов
        </div>
        <div v-else>
          <button
            v-for="c in chats"
            :key="c.session_id"
            class="w-full text-left px-4 py-3 border-b border-stone-800/50 hover:bg-stone-800/50 active:bg-stone-800 transition-colors"
            @click="openChat(c)"
          >
            <div class="flex items-center justify-between mb-0.5">
              <span class="font-medium text-sm text-white truncate mr-2">{{ c.title || "Новый чат" }}</span>
              <span class="text-xs text-stone-500 shrink-0">{{ formatShortDate(c.updated) }}</span>
            </div>
            <p class="text-xs truncate" :class="c.is_mine ? 'text-amber-400/70' : 'text-stone-400'">
              {{ c.is_mine ? "вы" : c.author_name }}
            </p>
          </button>
          <div v-if="hasMore" class="p-4 flex justify-center">
            <button
              class="px-4 py-2 rounded-lg bg-stone-800 hover:bg-stone-700 text-stone-300 text-sm transition-colors flex items-center gap-2"
              :disabled="isLoadingMore"
              @click="loadMore"
            >
              <span v-if="isLoadingMore" class="inline-block w-3 h-3 border-2 border-amber-500 border-t-transparent rounded-full animate-spin" />
              Показать ещё
            </button>
          </div>
        </div>
        <div class="h-6" />
      </template>
    </div>
  </div>
</template>
