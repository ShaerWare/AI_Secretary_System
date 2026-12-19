<script setup lang="ts">
// Registration and recovery on the login page (backend: modules/core/signup.py).
// Recovery has exactly one way: the 12 words shown once at registration.
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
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
const { t } = useI18n()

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
      ? t('loginPage.signup.mismatch')
      : t('loginPage.signup.tooShort', { n: props.config.password_min })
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
      ? t('loginPage.signup.mismatch')
      : t('loginPage.signup.tooShort', { n: props.config.password_min })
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
    toast.success(t('loginPage.signup.copied'))
  } catch {
    toast.warning(t('loginPage.signup.copyFail'))
  }
}

function downloadPhrase() {
  const text =
    `${t('loginPage.signup.fileHeader')}\n${t('loginPage.username')}: ${username.value.trim()}\n\n` +
    `${phraseText.value}\n\n${t('loginPage.signup.fileKeep')}\n`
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
</script>

<template>
  <!-- ── Phrase shown once after registration ── -->
  <div v-if="issuedPhrase" class="form">
    <h2>{{ t('loginPage.signup.phraseTitle') }}</h2>
    <p class="note">{{ t('loginPage.signup.phraseLead', { n: issuedPhrase.length }) }}</p>

    <ol class="words">
      <li v-for="(w, i) in issuedPhrase" :key="i"><span>{{ i + 1 }}</span>{{ w }}</li>
    </ol>

    <div class="row2">
      <button type="button" class="btn" @click="copyPhrase">{{ t('loginPage.signup.copy') }}</button>
      <button type="button" class="btn" @click="downloadPhrase">{{ t('loginPage.signup.download') }}</button>
    </div>

    <div class="err">
      <p><b>{{ t('loginPage.signup.warnTitle') }}</b></p>
      <p>{{ t('loginPage.signup.warnText') }}</p>
    </div>

    <label class="chk">
      <input v-model="savedConfirmed" type="checkbox">
      <span>{{ t('loginPage.signup.savedConfirm') }}</span>
    </label>

    <button type="button" class="btn p" :disabled="!savedConfirmed" @click="enter">
      {{ t('loginPage.signup.toChat') }}
    </button>
  </div>

  <!-- ── Recovered: show the login ── -->
  <div v-else-if="recoveredLogin" class="form">
    <h2>{{ t('loginPage.signup.recovered') }}</h2>
    <p class="note">{{ t('loginPage.signup.yourLogin') }}</p>
    <p class="login-shown">{{ recoveredLogin }}</p>
    <p class="note">{{ t('loginPage.signup.recoveredNote') }}</p>
    <button type="button" class="btn p" @click="enter">{{ t('loginPage.submit') }}</button>
  </div>

  <!-- ── Forms ── -->
  <form v-else class="form" @submit.prevent="mode === 'register' ? submitRegister() : submitRecover()">
    <i18n-t v-if="mode === 'register'" keypath="loginPage.signup.localModel" tag="p" class="info">
      <template #model><b>{{ config.model_label }}</b></template>
    </i18n-t>
    <p v-else class="note">{{ t('loginPage.signup.recoverIntro', { n: config.phrase_words }) }}</p>

    <label v-if="mode === 'register'">
      <span>{{ t('loginPage.username') }}</span>
      <input
        id="su-username"
        v-model="username"
        type="text"
        autocomplete="username"
        required
        minlength="3"
        maxlength="50"
        pattern="[a-zA-Z0-9_.\-]+"
        :title="t('loginPage.signup.usernameHint')"
        placeholder="ivan.petrov"
      >
    </label>

    <label v-else>
      <span>{{ t('loginPage.signup.phrase') }}</span>
      <textarea
        id="su-phrase"
        v-model="phraseInput"
        rows="3"
        required
        autocomplete="off"
        autocapitalize="off"
        spellcheck="false"
        :placeholder="t('loginPage.signup.phrasePh')"
      />
    </label>

    <label>
      <span>{{ mode === 'register' ? t('loginPage.password') : t('loginPage.signup.newPassword') }}</span>
      <input
        id="su-password"
        v-model="password"
        type="password"
        autocomplete="new-password"
        required
        :minlength="config.password_min"
        :placeholder="t('loginPage.signup.passwordPh', { n: config.password_min })"
      >
    </label>
    <label>
      <span>{{ t('loginPage.signup.password2') }}</span>
      <input id="su-password2" v-model="password2" type="password" autocomplete="new-password" required>
    </label>

    <!-- Honeypot: off-screen, skipped by keyboard and screen readers -->
    <div class="hp" aria-hidden="true">
      <label for="su-website">Website</label>
      <input id="su-website" v-model="website" type="text" name="website" tabindex="-1" autocomplete="off">
    </div>

    <p class="note" :class="{ ok: proofReady }" :style="proofFailed ? 'color: var(--bad)' : ''">
      <template v-if="proofFailed">
        ✕ {{ proofFailed }}
        <button type="button" class="link" @click="newProof">{{ t('loginPage.signup.retry') }}</button>
      </template>
      <template v-else-if="proofReady">✓ {{ t('loginPage.signup.botOk') }}</template>
      <template v-else>{{ t('loginPage.signup.botChecking') }}</template>
    </p>

    <div v-if="error" class="err">
      <p>{{ error }}</p>
      <button v-if="mode === 'recover'" type="button" class="link" @click="emit('switch', 'register')">
        {{ t('loginPage.signup.registerNew') }}
      </button>
    </div>

    <button type="submit" class="btn p" :disabled="busy">
      {{ busy ? t('loginPage.signup.wait') : mode === 'register' ? t('loginPage.signup.register') : t('loginPage.signup.recover') }}
    </button>

    <button type="button" class="link" @click="emit('switch', 'login')">{{ t('loginPage.signup.back') }}</button>
  </form>
</template>
