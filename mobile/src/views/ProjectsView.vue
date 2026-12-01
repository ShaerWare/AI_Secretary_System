<script setup lang="ts">
import { ref, computed, onMounted, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { workroomApi, type WorkProject, type ProjectVisibility } from "@/api/workroom";
import { useWorkroomStore } from "@/stores/workroom";
import WorkroomLinkCard from "@/components/WorkroomLinkCard.vue";
import { formatShortDate, plural } from "@/utils/date";

const route = useRoute();
const router = useRouter();
const workroom = useWorkroomStore();

const isLoadingMy = ref(false);
const isChecking = ref(false);
const checkMessage = ref<string | null>(null);

const botId = computed<string | null>(() => {
  const q = route.query.bot;
  const wanted = typeof q === "string" ? q : null;
  if (wanted && workroom.workrooms.some((w) => w.bot_id === wanted)) return wanted;
  return workroom.workrooms[0]?.bot_id ?? null;
});
const currentWorkroom = computed(
  () => workroom.workrooms.find((w) => w.bot_id === botId.value) || null,
);

const projects = ref<WorkProject[]>([]);
const isLoading = ref(false);
const error = ref<string | null>(null);
const showArchived = ref(false);

// Create sheet
const showCreate = ref(false);
const newName = ref("");
const newVisibility = ref<ProjectVisibility>("shared");
const newInstructions = ref("");
const isCreating = ref(false);
const createError = ref<string | null>(null);

async function loadMy() {
  isLoadingMy.value = true;
  try {
    await workroom.load();
  } finally {
    isLoadingMy.value = false;
  }
}

async function loadProjects() {
  if (!botId.value) {
    projects.value = [];
    return;
  }
  isLoading.value = true;
  error.value = null;
  try {
    const data = await workroomApi.listProjects(botId.value, showArchived.value);
    projects.value = data.projects || [];
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось загрузить проекты";
  } finally {
    isLoading.value = false;
  }
}

async function checkLink(linkBotId: string) {
  isChecking.value = true;
  checkMessage.value = null;
  try {
    await workroom.load();
    if (workroom.workrooms.some((w) => w.bot_id === linkBotId)) {
      await router.replace({ path: "/projects", query: { bot: linkBotId } });
      await loadProjects();
    } else {
      checkMessage.value = "Пока не привязано — отправьте команду боту и нажмите «Проверить» ещё раз.";
    }
  } finally {
    isChecking.value = false;
  }
}

function selectBot(id: string) {
  if (id === botId.value) return;
  router.replace({ path: "/projects", query: { bot: id } });
}

function openProject(p: WorkProject) {
  if (!botId.value) return;
  router.push(`/projects/${encodeURIComponent(botId.value)}/${p.id}`);
}

function openCreate() {
  newName.value = "";
  newVisibility.value = "shared";
  newInstructions.value = "";
  createError.value = null;
  showCreate.value = true;
}

async function createProject() {
  const name = newName.value.trim();
  if (!name || !botId.value || isCreating.value) return;
  isCreating.value = true;
  createError.value = null;
  try {
    const res = await workroomApi.createProject(botId.value, {
      name,
      visibility: newVisibility.value,
      instructions: newInstructions.value.trim(),
    });
    showCreate.value = false;
    router.push(`/projects/${encodeURIComponent(botId.value)}/${res.project.id}`);
  } catch (e) {
    createError.value = e instanceof Error ? e.message : "Не удалось создать проект";
  } finally {
    isCreating.value = false;
  }
}

function goBack() {
  const back = (window.history.state as { back?: string } | null)?.back;
  if (back) router.back();
  else router.replace("/chats");
}

watch(botId, () => loadProjects());
watch(showArchived, () => loadProjects());

onMounted(async () => {
  await loadMy();
  await loadProjects();
});
</script>

<template>
  <div class="h-full flex flex-col">
    <!-- Header -->
    <div class="shrink-0 flex items-center gap-2 px-3 py-3 border-b border-stone-800">
      <button class="p-1 text-stone-400 hover:text-white transition-colors" title="Назад" @click="goBack">
        <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="15 18 9 12 15 6" />
        </svg>
      </button>
      <div class="flex-1 min-w-0">
        <h1 class="text-lg font-semibold text-white truncate">Проекты</h1>
        <p v-if="currentWorkroom" class="text-xs text-stone-500 truncate -mt-0.5">
          {{ currentWorkroom.bot_name }}<template v-if="currentWorkroom.name"> · {{ currentWorkroom.name }}</template>
        </p>
      </div>
      <button
        v-if="botId"
        class="text-amber-400 hover:text-amber-300 transition-colors p-1"
        title="Новый проект"
        @click="openCreate"
      >
        <svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />
        </svg>
      </button>
    </div>

    <div class="flex-1 overflow-y-auto">
      <div v-if="isLoadingMy && !workroom.loaded" class="flex items-center justify-center h-32">
        <div class="w-6 h-6 border-2 border-amber-500 border-t-transparent rounded-full animate-spin" />
      </div>

      <template v-else>
        <!-- Bot switcher (only when linked to several workroom bots) -->
        <div v-if="workroom.workrooms.length > 1" class="flex gap-2 px-4 pt-3 overflow-x-auto">
          <button
            v-for="w in workroom.workrooms"
            :key="w.bot_id"
            class="shrink-0 px-3 py-1.5 rounded-full text-xs transition-colors border"
            :class="w.bot_id === botId ? 'bg-amber-600/20 border-amber-600/50 text-amber-300' : 'bg-stone-800 border-stone-700 text-stone-400'"
            @click="selectBot(w.bot_id)"
          >
            {{ w.bot_name }}
          </button>
        </div>

        <!-- Projects of the selected bot -->
        <template v-if="botId">
          <div class="flex items-center justify-between px-4 pt-3 pb-1">
            <span class="text-xs text-stone-500 uppercase tracking-wide">
              {{ showArchived ? "Архив" : "Ваши проекты" }}
            </span>
            <label class="flex items-center gap-2 text-xs text-stone-400 select-none">
              <input v-model="showArchived" type="checkbox" class="accent-amber-600" />
              Архив
            </label>
          </div>

          <div v-if="isLoading && !projects.length" class="flex items-center justify-center h-24">
            <div class="w-6 h-6 border-2 border-amber-500 border-t-transparent rounded-full animate-spin" />
          </div>
          <div v-else-if="error" class="p-4 text-center">
            <p class="text-red-400 text-sm">{{ error }}</p>
            <button class="mt-2 text-amber-400 text-sm" @click="loadProjects">Повторить</button>
          </div>
          <div v-else-if="!projects.length" class="flex flex-col items-center justify-center py-12 text-stone-500">
            <span class="text-4xl mb-3 opacity-60">📁</span>
            <p class="text-sm mb-3">{{ showArchived ? "В архиве пусто" : "Пока нет проектов" }}</p>
            <button
              v-if="!showArchived"
              class="px-4 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-sm transition-colors"
              @click="openCreate"
            >
              Создать проект
            </button>
          </div>
          <div v-else class="px-4 py-2 space-y-2">
            <button
              v-for="p in projects"
              :key="p.id"
              class="w-full text-left p-3 rounded-xl bg-stone-800/60 border border-stone-700/50 hover:border-amber-600/40 hover:bg-stone-800 active:bg-stone-700/80 transition-all group"
              @click="openProject(p)"
            >
              <div class="flex items-center gap-3">
                <div class="shrink-0 w-9 h-9 rounded-lg bg-amber-600/15 flex items-center justify-center text-base">
                  {{ p.visibility === "private" ? "🔒" : "👥" }}
                </div>
                <div class="flex-1 min-w-0">
                  <div class="flex items-center gap-2">
                    <span class="font-medium text-sm text-white truncate group-hover:text-amber-200 transition-colors">{{ p.name }}</span>
                    <span v-if="p.archived" class="shrink-0 text-[10px] uppercase tracking-wide text-stone-500">архив</span>
                  </div>
                  <span class="text-xs text-stone-500 truncate block">
                    {{ p.chat_count }} {{ plural(p.chat_count, "чат", "чата", "чатов") }}
                    <template v-if="!p.is_owner && p.owner_name"> · {{ p.owner_name }}</template>
                    <template v-if="p.updated"> · {{ formatShortDate(p.updated) }}</template>
                  </span>
                </div>
                <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="text-stone-600 group-hover:text-amber-500 shrink-0 transition-colors">
                  <polyline points="9 18 15 12 9 6" />
                </svg>
              </div>
            </button>
          </div>
        </template>

        <!-- Link cards for workroom bots not linked yet -->
        <div v-if="workroom.linkable.length" class="px-4 pt-4 pb-6 space-y-2">
          <p class="text-xs text-stone-500 uppercase tracking-wide">
            {{ botId ? "Другие рабочие боты" : "Подключите рабочего бота" }}
          </p>
          <WorkroomLinkCard
            v-for="b in workroom.linkable"
            :key="b.bot_id"
            :bot="b"
            :checking="isChecking"
            @check="checkLink(b.bot_id)"
          />
          <p v-if="checkMessage" class="text-xs text-amber-300/80">{{ checkMessage }}</p>
        </div>

        <div
          v-if="workroom.loaded && !botId && !workroom.linkable.length"
          class="flex flex-col items-center justify-center h-64 text-stone-500 px-6 text-center"
        >
          <p class="text-sm">Проекты недоступны для этого аккаунта.</p>
        </div>
      </template>
    </div>

    <!-- Create project sheet -->
    <template v-if="showCreate">
      <div class="fixed inset-0 bg-black/40 z-40" @click="showCreate = false" />
      <div class="fixed left-0 right-0 bottom-0 z-50 bg-stone-900/95 border-t border-stone-700 flex flex-col max-h-[90vh] safe-bottom">
        <div class="shrink-0 flex items-center justify-between px-4 py-3 border-b border-stone-800">
          <span class="text-xs font-medium text-stone-400 uppercase tracking-wide">Новый проект</span>
          <button class="text-stone-500 hover:text-white transition-colors" @click="showCreate = false">
            <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>
        <div class="flex-1 overflow-y-auto p-4 space-y-4">
          <div>
            <label class="block text-xs text-stone-400 mb-1">Название</label>
            <input
              v-model="newName"
              type="text"
              maxlength="200"
              class="w-full rounded-lg bg-stone-800 border border-stone-700 px-3 py-2 text-sm text-stone-200 placeholder-stone-500 focus:outline-none focus:border-amber-500"
              placeholder="Например, Тендер ЖК «Север»"
              @keydown.enter.prevent="createProject"
            />
          </div>
          <div>
            <label class="block text-xs text-stone-400 mb-1">Доступ</label>
            <div class="grid grid-cols-2 gap-2">
              <button
                class="py-2 rounded-lg text-sm border transition-colors"
                :class="newVisibility === 'shared' ? 'bg-amber-600/20 border-amber-600/50 text-amber-300' : 'bg-stone-800 border-stone-700 text-stone-400'"
                @click="newVisibility = 'shared'"
              >
                👥 Общий
              </button>
              <button
                class="py-2 rounded-lg text-sm border transition-colors"
                :class="newVisibility === 'private' ? 'bg-amber-600/20 border-amber-600/50 text-amber-300' : 'bg-stone-800 border-stone-700 text-stone-400'"
                @click="newVisibility = 'private'"
              >
                🔒 Личный
              </button>
            </div>
            <p class="mt-1 text-[11px] text-stone-500">
              {{ newVisibility === "shared" ? "Все сотрудники видят проект и его чаты." : "Проект видите только вы." }}
            </p>
          </div>
          <div>
            <label class="block text-xs text-stone-400 mb-1">Инструкции</label>
            <textarea
              v-model="newInstructions"
              rows="5"
              class="w-full resize-none rounded-lg bg-stone-800 border border-stone-700 px-3 py-2 text-sm text-stone-200 placeholder-stone-500 focus:outline-none focus:border-amber-500"
              placeholder="Что ассистент должен помнить во всех чатах этого проекта"
            />
          </div>
          <p v-if="createError" class="text-xs text-red-400">{{ createError }}</p>
          <button
            class="w-full py-2.5 rounded-xl bg-amber-600 hover:bg-amber-700 active:bg-amber-800 disabled:bg-stone-700 disabled:text-stone-500 text-white text-sm font-medium transition-colors flex items-center justify-center gap-2"
            :disabled="!newName.trim() || isCreating"
            @click="createProject"
          >
            <span v-if="isCreating" class="inline-block w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
            Создать
          </button>
        </div>
      </div>
    </template>
  </div>
</template>
