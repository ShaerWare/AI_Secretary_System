<script setup lang="ts">
// Registration and recovery on the login page (backend: modules/core/signup.py).
// Recovery has exactly one way: the 12 words shown once at registration.
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useQueryClient } from '@tanstack/vue-query'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'
import {
  prepareProof,
  recover,
  register,
  type Proof,
  type SignupConfig,
} from '@/api/signup'

const props = defineProps<{ mode: 'register' | 'recover'; config: SignupConfig }>()
const emit = defineEmits<{ switch: [mode: 'login' | 'register' | 'recover'] }>()

const router = useRouter()
const queryClient = useQueryClient()
const authStore = useAuthStore()
const toast = useToastStore()

const username = ref('')
const password = ref('')
const password2 = ref('')
const phraseInput = ref('')
const website = ref('') // honeypot — people never see it
const busy = ref(false)
const error = ref<string | null>(null)

// Proof-of-work runs in the background from the moment the form opens.
const proof = ref<Promise<Proof> | null>(null)
const proofReady = ref(false)
const proofFailed = ref<string | null>(null)
function newProof() {
  proofReady.value = false
  proofFailed.value = null
  const p = prepareProof(props.config.min_seconds ?? 3)
  proof.value = p
  p.then(
    () => { if (proof.value === p) proofReady.value = true },
    (e: Error) => { if (proof.value === p) proofFailed.value = e.message },
  )
}
onMounted(newProof)

// After registration: the phrase screen. The token is applied only once the
// person confirms they saved the words — there is no second chance to see them.
const issuedPhrase = ref<string[] | null>(null)
const issuedToken = ref<string | null>(null)
const savedConfirmed = ref(false)
const recoveredLogin = ref<string | null>(null)

const passwordsOk = computed(
  () => password.value.length >= props.config.password_min && password.value === password2.value,
)

async function withProof<T>(fn: (p: Proof) => Promise<T>): Promise<T | null> {
  error.value = null
  busy.value = true
  try {
    if (!proof.value) newProof()
    const p = await proof.value!
    return await fn(p)
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
    newProof() // challenges are single-use
    return null
  } finally {
    busy.value = false
  }
}

async function submitRegister() {
  if (!passwordsOk.value) {
    error.value = password.value !== password2.value
      ? 'Пароли не совпадают'
      : `Пароль — не короче ${props.config.password_min} символов`
    return
  }
  const res = await withProof((p) =>
    register({ username: username.value.trim(), password: password.value, website: website.value, ...p }),
  )
  if (res) {
    issuedPhrase.value = res.recovery_phrase
    issuedToken.value = res.access_token
  }
}

async function submitRecover() {
  if (!passwordsOk.value) {
    error.value = password.value !== password2.value
      ? 'Пароли не совпадают'
      : `Пароль — не короче ${props.config.password_min} символов`
    return
  }
  const res = await withProof((p) =>
    recover({ phrase: phraseInput.value, new_password: password.value, website: website.value, ...p }),
  )
  if (res) {
    recoveredLogin.value = res.username
    issuedToken.value = res.access_token
  }
}

const phraseText = computed(() =>
  (issuedPhrase.value ?? []).map((w, i) => `${i + 1}. ${w}`).join('\n'),
)

async function copyPhrase() {
  try {
    await navigator.clipboard.writeText((issuedPhrase.value ?? []).join(' '))
    toast.success('Фраза скопирована')
  } catch {
    toast.warning('Не удалось скопировать — перепишите слова вручную')
  }
}

function downloadPhrase() {
  const text =
    `AI-Секретарь — фраза восстановления\nЛогин: ${username.value.trim()}\n\n${phraseText.value}\n\n` +
    'Храните в надёжном месте. Это единственный способ вернуть доступ.\n'
  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = 'ai-secretary-recovery.txt'
  a.click()
  URL.revokeObjectURL(url)
}

async function enter() {
  if (!issuedToken.value) return
  await authStore.loginWithToken(issuedToken.value)
  queryClient.clear()
  router.push('/chat')
}

const inputClass =
  'block w-full rounded-lg border-0 bg-zinc-800 px-3 py-2 text-white shadow-sm ring-1 ring-inset ring-zinc-700 placeholder:text-gray-500 focus:ring-2 focus:ring-inset focus:ring-orange-500 sm:text-sm sm:leading-6'
</script>

<template>
  <!-- ── Phrase shown once after registration ── -->
  <div v-if="issuedPhrase" class="space-y-5">
    <div>
      <h2 class="text-lg font-semibold text-white">Ваша фраза восстановления</h2>
      <p class="mt-1 text-sm text-gray-400">
        Запишите эти {{ issuedPhrase.length }} слов по порядку и сохраните в надёжном месте.
      </p>
    </div>

    <ol class="grid grid-cols-2 sm:grid-cols-3 gap-2">
      <li
        v-for="(w, i) in issuedPhrase"
        :key="i"
        class="flex items-center gap-2 rounded-lg bg-zinc-800 ring-1 ring-zinc-700 px-2.5 py-1.5 font-mono text-sm text-white phrase-word"
        :style="{ animationDelay: i * 60 + 'ms' }"
      >
        <span class="text-xs text-gray-500 w-5 text-right">{{ i + 1 }}</span>{{ w }}
      </li>
    </ol>

    <div class="flex gap-2">
      <button type="button" class="flex-1 rounded-lg bg-zinc-800 px-3 py-2 text-sm text-gray-200 ring-1 ring-zinc-700 hover:bg-zinc-700" @click="copyPhrase">
        Скопировать
      </button>
      <button type="button" class="flex-1 rounded-lg bg-zinc-800 px-3 py-2 text-sm text-gray-200 ring-1 ring-zinc-700 hover:bg-zinc-700" @click="downloadPhrase">
        Скачать .txt
      </button>
    </div>

    <div class="rounded-lg bg-red-950/60 ring-1 ring-red-800/60 p-3 text-sm text-red-300 space-y-1">
      <p class="font-semibold">Это единственный способ восстановить доступ.</p>
      <p>Забудете логин или пароль — понадобится эта фраза. Без неё аккаунт не вернуть: ни почты, ни телефона, ни поддержки. Мы показываем её один раз и не храним в открытом виде.</p>
    </div>

    <label class="flex items-start gap-2 text-sm text-gray-300 cursor-pointer">
      <input v-model="savedConfirmed" type="checkbox" class="mt-0.5 rounded border-zinc-600 bg-zinc-800 text-orange-600 focus:ring-orange-500">
      Я записал(а) фразу и понимаю, что без неё доступ не восстановить
    </label>

    <button
      type="button"
      :disabled="!savedConfirmed"
      class="flex w-full justify-center rounded-lg bg-orange-700 px-3 py-2.5 text-sm font-semibold text-white hover:bg-orange-600 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
      @click="enter"
    >
      Перейти в чат
    </button>
  </div>

  <!-- ── Recovered: show the login ── -->
  <div v-else-if="recoveredLogin" class="space-y-5 text-center">
    <div class="text-4xl">🔓</div>
    <h2 class="text-lg font-semibold text-white">Доступ восстановлен</h2>
    <p class="text-sm text-gray-400">Ваш логин:</p>
    <p class="font-mono text-xl text-orange-400 select-all">{{ recoveredLogin }}</p>
    <p class="text-xs text-gray-500">Пароль изменён на новый, остальные сеансы завершены.</p>
    <button
      type="button"
      class="flex w-full justify-center rounded-lg bg-orange-700 px-3 py-2.5 text-sm font-semibold text-white hover:bg-orange-600 transition-colors"
      @click="enter"
    >
      Войти
    </button>
  </div>

  <!-- ── Forms ── -->
  <form v-else class="space-y-5" @submit.prevent="mode === 'register' ? submitRegister() : submitRecover()">
    <!-- Local model notice -->
    <div v-if="mode === 'register'" class="flex items-start gap-3 rounded-lg bg-orange-500/10 ring-1 ring-orange-500/30 p-3">
      <span class="relative mt-1 flex h-2.5 w-2.5 shrink-0">
        <span class="absolute inline-flex h-full w-full animate-ping rounded-full bg-orange-400 opacity-60" />
        <span class="relative inline-flex h-2.5 w-2.5 rounded-full bg-orange-500" />
      </span>
      <p class="text-sm text-gray-300">
        Вам будет подключена <span class="font-semibold text-orange-400">{{ config.model_label }}</span> —
        она работает на нашем собственном сервере, без облачных сервисов.
      </p>
    </div>
    <p v-else class="text-sm text-gray-400">
      Забыли логин или пароль? Введите {{ config.phrase_words }} слов, которые вы получили при регистрации, и задайте новый пароль — логин мы покажем.
    </p>

    <div v-if="mode === 'register'">
      <label for="su-username" class="block text-sm font-medium text-gray-300">Логин</label>
      <input
        id="su-username"
        v-model="username"
        type="text"
        autocomplete="username"
        required
        minlength="3"
        maxlength="50"
        pattern="[a-zA-Z0-9_.\-]+"
        title="Латинские буквы, цифры, точка, дефис, подчёркивание"
        :class="['mt-2', inputClass]"
        placeholder="ivan.petrov"
      >
    </div>

    <div v-else>
      <label for="su-phrase" class="block text-sm font-medium text-gray-300">Фраза восстановления</label>
      <textarea
        id="su-phrase"
        v-model="phraseInput"
        rows="3"
        required
        autocomplete="off"
        autocapitalize="off"
        spellcheck="false"
        :class="['mt-2 font-mono', inputClass]"
        placeholder="слово1 слово2 … слово12"
      />
    </div>

    <div>
      <label for="su-password" class="block text-sm font-medium text-gray-300">
        {{ mode === 'register' ? 'Пароль' : 'Новый пароль' }}
      </label>
      <input
        id="su-password"
        v-model="password"
        type="password"
        autocomplete="new-password"
        required
        :minlength="config.password_min"
        :class="['mt-2', inputClass]"
        :placeholder="`не короче ${config.password_min} символов`"
      >
    </div>
    <div>
      <label for="su-password2" class="block text-sm font-medium text-gray-300">Повторите пароль</label>
      <input
        id="su-password2"
        v-model="password2"
        type="password"
        autocomplete="new-password"
        required
        :class="['mt-2', inputClass]"
      >
    </div>

    <!-- Honeypot: off-screen, skipped by keyboard and screen readers -->
    <div class="absolute -left-[9999px] w-px h-px overflow-hidden" aria-hidden="true">
      <label for="su-website">Website</label>
      <input id="su-website" v-model="website" type="text" name="website" tabindex="-1" autocomplete="off">
    </div>

    <div class="flex items-center gap-2 text-xs" :class="proofFailed ? 'text-red-400' : proofReady ? 'text-green-500' : 'text-gray-500'">
      <svg v-if="!proofReady && !proofFailed" class="animate-spin h-3.5 w-3.5" fill="none" viewBox="0 0 24 24">
        <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
        <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
      </svg>
      <span v-else>{{ proofFailed ? '✕' : '✓' }}</span>
      {{ proofFailed ? proofFailed : proofReady ? 'Проверка «я не бот» пройдена' : 'Проверяем, что вы не бот…' }}
      <button v-if="proofFailed" type="button" class="underline" @click="newProof">повторить</button>
    </div>

    <div v-if="error" class="rounded-lg bg-red-900/50 p-3 space-y-2">
      <p class="text-sm text-red-400">{{ error }}</p>
      <button
        v-if="mode === 'recover'"
        type="button"
        class="text-xs text-orange-400 hover:underline"
        @click="emit('switch', 'register')"
      >
        Зарегистрировать новый аккаунт →
      </button>
    </div>

    <button
      type="submit"
      :disabled="busy"
      class="flex w-full justify-center rounded-lg bg-orange-700 px-3 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-orange-600 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
    >
      {{ busy ? 'Подождите…' : mode === 'register' ? 'Зарегистрироваться' : 'Восстановить доступ' }}
    </button>

    <p class="text-center text-xs text-gray-500">
      <button type="button" class="hover:text-orange-400" @click="emit('switch', 'login')">← Назад ко входу</button>
    </p>
  </form>
</template>

<style scoped>
.phrase-word {
  animation: phrase-in 0.35s ease-out both;
}
@keyframes phrase-in {
  from { opacity: 0; transform: translateY(6px); }
}
</style>
