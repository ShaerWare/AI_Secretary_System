<script setup lang="ts">
import { ref } from "vue";
import {
  workroomApi,
  type AvailableWorkroom,
  type LinkCode,
} from "@/api/workroom";

// Links this app account to a staff member of a workroom Telegram bot: the
// server issues a one-time code, the user sends "/link <code>" to the bot,
// then taps "Проверить" (the parent refetches /admin/workroom/my).
const props = defineProps<{ bot: AvailableWorkroom; checking?: boolean }>();
const emit = defineEmits<{ check: [] }>();

const code = ref<LinkCode | null>(null);
const isLoading = ref(false);
const error = ref<string | null>(null);
const copied = ref(false);

async function requestCode() {
  if (isLoading.value) return;
  isLoading.value = true;
  error.value = null;
  try {
    code.value = await workroomApi.createLinkCode(props.bot.bot_id);
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось получить код";
  } finally {
    isLoading.value = false;
  }
}

function username(): string {
  return (code.value?.bot_username || props.bot.bot_username || "").replace(/^@/, "");
}

async function copyCommand() {
  if (!code.value) return;
  try {
    await navigator.clipboard.writeText(code.value.command);
    copied.value = true;
    setTimeout(() => (copied.value = false), 1500);
  } catch {
    // clipboard unavailable — the command is visible and selectable anyway
  }
}

function openBot() {
  const u = username();
  if (u) window.open(`https://t.me/${u}`, "_system");
}
</script>

<template>
  <div class="p-3 rounded-xl bg-stone-800/60 border border-stone-700/50">
    <div class="flex items-center gap-3">
      <div class="shrink-0 w-9 h-9 rounded-lg bg-amber-600/15 flex items-center justify-center text-amber-500">
        <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
          <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
        </svg>
      </div>
      <div class="flex-1 min-w-0">
        <span class="font-medium text-sm text-white truncate block">{{ bot.bot_name }}</span>
        <span v-if="bot.bot_username" class="text-xs text-stone-500 truncate block">{{ "@" + bot.bot_username.replace(/^@/, "") }}</span>
      </div>
      <button
        v-if="!code"
        class="shrink-0 px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 active:bg-amber-800 text-white text-xs font-medium transition-colors disabled:opacity-60"
        :disabled="isLoading"
        @click="requestCode"
      >
        <span v-if="isLoading" class="inline-block w-3 h-3 border-2 border-white border-t-transparent rounded-full animate-spin" />
        <span v-else>Подключить</span>
      </button>
    </div>

    <p v-if="!code" class="mt-2 text-xs text-stone-500 leading-relaxed">
      Привяжите аккаунт к рабочему Telegram-боту, чтобы видеть его проекты и чаты здесь.
    </p>

    <div v-if="code" class="mt-3 space-y-2">
      <p class="text-xs text-stone-400 leading-relaxed">
        Откройте бота <span class="text-amber-300">{{ "@" + username() }}</span> и отправьте:
      </p>
      <div class="flex items-center gap-2">
        <code class="flex-1 min-w-0 px-3 py-2 rounded-lg bg-stone-900 border border-stone-700 text-amber-200 text-sm font-mono select-all truncate">{{ code.command }}</code>
        <button
          class="shrink-0 px-3 py-2 rounded-lg bg-stone-700 hover:bg-stone-600 text-stone-200 text-xs transition-colors"
          @click="copyCommand"
        >
          {{ copied ? "Скопировано" : "Копировать" }}
        </button>
      </div>
      <p class="text-[11px] text-stone-500">Код действует {{ Math.round(code.expires_in / 60) }} мин.</p>
      <div class="flex gap-2">
        <button
          class="flex-1 py-2 rounded-lg bg-sky-700/80 hover:bg-sky-700 text-white text-xs font-medium transition-colors"
          @click="openBot"
        >
          Открыть в Telegram
        </button>
        <button
          class="flex-1 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-medium transition-colors disabled:opacity-60 flex items-center justify-center gap-1.5"
          :disabled="checking"
          @click="emit('check')"
        >
          <span v-if="checking" class="inline-block w-3 h-3 border-2 border-white border-t-transparent rounded-full animate-spin" />
          Проверить
        </button>
      </div>
      <button class="text-xs text-stone-500 hover:text-stone-300" :disabled="isLoading" @click="requestCode">
        Новый код
      </button>
    </div>
    <p v-if="error" class="mt-2 text-xs text-red-400">{{ error }}</p>
  </div>
</template>
