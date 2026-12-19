<script setup lang="ts">
// Login and self-registration page, styled like the landing (site/v2/src/index.html):
// same colours per theme, fonts, menu, footer, theme and language switches.
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useQueryClient } from '@tanstack/vue-query'
import { useAuthStore } from '@/stores/auth'
import { useToastStore } from '@/stores/toast'
import { useThemeStore } from '@/stores/theme'
import { setLocale } from '@/plugins/i18n'
import SignupPanel from '@/components/auth/SignupPanel.vue'
import { getSignupConfig, type SignupConfig } from '@/api/signup'

const router = useRouter()
const route = useRoute()
const queryClient = useQueryClient()
const authStore = useAuthStore()
const toastStore = useToastStore()
const themeStore = useThemeStore()
const { t, locale } = useI18n()

type Lang = 'ru' | 'en' | 'kk'
const LANGS: { code: Lang; label: string }[] = [
  { code: 'ru', label: 'RU' },
  { code: 'en', label: 'EN' },
  { code: 'kk', label: 'KZ' },
]
const lang = computed<Lang>(() => (['ru', 'en', 'kk'].includes(locale.value) ? locale.value : 'ru') as Lang)
// legal pages (/privacy-policy, /consent, /terms) are served in ru/en/kk by ?lang=
const legalQ = computed(() => (lang.value === 'ru' ? '' : `?lang=${lang.value}`))
const q = route.query.lang
if (typeof q === 'string' && ['ru', 'en', 'kk'].includes(q)) setLocale(q as Lang)

// Landing links: same site on ai-sekretar24.ru, the public site from any other install.
const SITE = /(^|\.)ai-sekretar24\.ru$/.test(location.hostname) ? '' : 'https://ai-sekretar24.ru'
const home = computed(() => `${SITE}${lang.value === 'ru' ? '/' : `/${lang.value}/`}`)
const nav = computed(() => [
  { href: `${home.value}#how`, label: t('loginPage.nav.how') },
  { href: `${home.value}#features`, label: t('loginPage.nav.features') },
  { href: `${home.value}#cases`, label: t('loginPage.nav.cases') },
  { href: `${home.value}#assistants`, label: t('loginPage.nav.assistants') },
  { href: `${home.value}#price`, label: t('loginPage.nav.price') },
  { href: `${home.value}#faq`, label: t('loginPage.nav.faq') },
  { href: `${home.value}docs/`, label: t('loginPage.nav.docs') },
])
const GH = 'https://github.com/ShaerWare/AI_Secretary_System'
const menuOpen = ref(false)

// Theme: one button cycles light → dark → night-eyes, shared with the landing via admin_theme.
const SKINS = ['light', 'dark', 'night-eyes'] as const
const skin = computed(() => themeStore.resolvedTheme)
const skinName = computed(() =>
  t(`loginPage.themes.${skin.value === 'night-eyes' ? 'nightEyes' : skin.value}`),
)
function nextSkin() {
  themeStore.setTheme(SKINS[(SKINS.indexOf(skin.value) + 1) % SKINS.length])
}

const isDemo = import.meta.env.VITE_DEMO_MODE === 'true'
const username = ref(isDemo ? 'admin' : '')
const password = ref(isDemo ? 'admin' : '')
const isLoading = ref(false)
const showPassword = ref(false)

// Self-registration (shown only when the backend has SELF_SIGNUP_ENABLED; never
// in a demo build — that one has no backend). admin/admin keeps opening the demo.
const mode = ref<'login' | 'register' | 'recover'>('login')
const signupConfig = ref<SignupConfig | null>(null)

// TZ Generator chat widget — mounted only on the login page
const WIDGET_INSTANCE = 'tz-generator'
let widgetScriptEl: HTMLScriptElement | null = null

function mountChatWidget() {
  if (isDemo) return
  if (document.querySelector('.ai-chat-widget')) return
  const s = document.createElement('script')
  s.src = `/widget.js?instance=${WIDGET_INSTANCE}`
  s.defer = true
  s.dataset.loginWidget = '1'
  document.body.appendChild(s)
  widgetScriptEl = s
}

function unmountChatWidget() {
  widgetScriptEl?.remove()
  widgetScriptEl = null
  document.querySelectorAll('.ai-chat-widget').forEach((el) => el.remove())
  // styles injected by the widget script live in <head>; drop them so the
  // next mount re-applies fresh settings without duplicates
  document.querySelectorAll('style').forEach((el) => {
    if (el.textContent?.includes('.ai-chat-widget')) el.remove()
  })
  try {
    delete (window as unknown as { aiChatSettings?: unknown }).aiChatSettings
  } catch {
    /* ignore */
  }
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') menuOpen.value = false
}

onMounted(async () => {
  document.addEventListener('keydown', onKey)
  mountChatWidget()
  if (isDemo) return
  const cfg = await getSignupConfig()
  if (cfg?.enabled) {
    signupConfig.value = cfg
    if (route.query.signup === '1') mode.value = 'register'
  }
})

onUnmounted(() => {
  document.removeEventListener('keydown', onKey)
  unmountChatWidget()
})

const heading = computed(() =>
  mode.value === 'register'
    ? t('loginPage.tabRegister')
    : mode.value === 'recover'
      ? t('loginPage.signup.recoverTitle')
      : t('loginPage.title'),
)

async function handleSubmit() {
  if (!username.value || !password.value) {
    toastStore.warning(t('loginPage.needCreds'))
    return
  }
  isLoading.value = true
  try {
    const success = await authStore.login(username.value, password.value)
    if (success) {
      // Clear stale query cache so ChatView fetches fresh data with new token
      queryClient.clear()
      toastStore.success(t('loginPage.welcome'), t('loginPage.welcomeAs', { name: username.value }))
      const redirect = (route.query.redirect as string) || '/'
      router.push(redirect)
    } else {
      toastStore.error(t('loginPage.loginError'), authStore.error || t('loginPage.badCreds'))
    }
  } catch {
    toastStore.error(t('loginPage.loginError'), t('loginPage.connError'))
  } finally {
    isLoading.value = false
  }
}
</script>

<template>
  <div class="lp" :data-skin="skin">
    <nav :class="{ open: menuOpen }" :aria-label="t('loginPage.menu')">
      <div class="wrap">
        <a class="logo" :href="home" :aria-label="t('loginPage.brand')">
          <svg viewBox="0 0 512 512" aria-hidden="true">
            <path
              fill-rule="evenodd"
              d="M431.8 217.4 484.1 226.3V285.7L431.8 294.6 407.6 353 438.3 396.3 396.3 438.3 353 407.6 294.6 431.8 285.7 484.1H226.3L217.4 431.8 159 407.6 115.7 438.3 73.7 396.3 104.4 353 80.2 294.6 27.9 285.7V226.3L80.2 217.4 104.4 159 73.7 115.7 115.7 73.7 159 104.4 217.4 80.2 226.3 27.9H285.7L294.6 80.2 353 104.4 396.3 73.7 438.3 115.7 407.6 159ZM341 256A85 85 0 1 0 171 256 85 85 0 1 0 341 256Z"
            />
          </svg>
          <span>{{ t('loginPage.brand') }}</span>
        </a>
        <div class="links">
          <a v-for="l in nav" :key="l.href" :href="l.href">{{ l.label }}</a>
        </div>
        <button class="tbtn" type="button" :aria-label="t('loginPage.theme')" :title="skinName" @click="nextSkin">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <template v-if="skin === 'light'">
              <circle cx="12" cy="12" r="4" />
              <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
            </template>
            <path v-else-if="skin === 'dark'" d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
            <template v-else>
              <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" />
              <circle cx="12" cy="12" r="3" />
            </template>
          </svg>
        </button>
        <div class="seg" role="group" :aria-label="t('loginPage.lang')">
          <button
            v-for="l in LANGS"
            :key="l.code"
            type="button"
            :lang="l.code"
            :aria-pressed="lang === l.code"
            :class="{ on: lang === l.code }"
            @click="setLocale(l.code)"
          >
            {{ l.label }}
          </button>
        </div>
        <router-link class="btn in" to="/demo">{{ t('loginPage.demo') }}</router-link>
        <button
          class="tbtn burger"
          type="button"
          :aria-expanded="menuOpen"
          aria-controls="lp-mnav"
          :aria-label="t('loginPage.menu')"
          @click="menuOpen = !menuOpen"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <path d="M4 7h16M4 12h16M4 17h16" />
          </svg>
        </button>
      </div>
      <div id="lp-mnav" class="mnav">
        <a v-for="l in nav" :key="l.href" :href="l.href" @click="menuOpen = false">{{ l.label }}</a>
        <div class="cta">
          <router-link class="btn p" to="/demo">{{ t('loginPage.demo') }}</router-link>
        </div>
      </div>
    </nav>

    <main>
      <section class="hero">
        <div class="wrap split">
          <div>
            <h1>{{ heading }}</h1>
            <p class="lead">{{ t('loginPage.lead') }}</p>
            <ul class="ch">
              <li>{{ t('loginPage.p1') }}</li>
              <li>{{ t('loginPage.p2') }}</li>
              <li>{{ t('loginPage.p3') }}</li>
            </ul>
          </div>

          <div>
            <div class="panel">
              <div v-if="signupConfig && mode !== 'recover'" class="tabs" role="tablist">
                <button
                  v-for="m in (['login', 'register'] as const)"
                  :key="m"
                  type="button"
                  role="tab"
                  :aria-selected="mode === m"
                  :class="{ on: mode === m }"
                  @click="mode = m"
                >
                  {{ m === 'login' ? t('loginPage.tabLogin') : t('loginPage.tabRegister') }}
                </button>
              </div>

              <SignupPanel
                v-if="signupConfig && mode !== 'login'"
                :key="mode"
                :mode="mode"
                :config="signupConfig"
                @switch="mode = $event"
              />

              <form v-else class="form" @submit.prevent="handleSubmit">
                <label>
                  <span>{{ t('loginPage.username') }}</span>
                  <input
                    id="username"
                    v-model="username"
                    name="username"
                    type="text"
                    autocomplete="username"
                    required
                  >
                </label>
                <label>
                  <span>{{ t('loginPage.password') }}</span>
                  <span class="pw">
                    <input
                      id="password"
                      v-model="password"
                      name="password"
                      :type="showPassword ? 'text' : 'password'"
                      autocomplete="current-password"
                      required
                    >
                    <button
                      type="button"
                      :aria-label="showPassword ? t('loginPage.hidePassword') : t('loginPage.showPassword')"
                      :title="showPassword ? t('loginPage.hidePassword') : t('loginPage.showPassword')"
                      @click="showPassword = !showPassword"
                    >
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" />
                        <circle cx="12" cy="12" r="3" />
                        <path v-if="showPassword" d="M3 3l18 18" />
                      </svg>
                    </button>
                  </span>
                </label>

                <p v-if="authStore.error" class="err" role="alert">{{ authStore.error }}</p>

                <button class="btn p" type="submit" :disabled="isLoading">
                  {{ isLoading ? t('loginPage.submitting') : t('loginPage.submit') }}
                </button>

                <button v-if="signupConfig" type="button" class="link" @click="mode = 'recover'">
                  {{ t('loginPage.forgot') }}
                </button>
              </form>
            </div>
            <p class="note demo">
              {{ t('loginPage.demoNote') }}
              <router-link to="/demo">{{ t('loginPage.demoBtn') }}</router-link>
            </p>
          </div>
        </div>
      </section>
    </main>

    <footer>
      <div class="wrap">
        <div class="cols">
          <div>
            <b>{{ t('loginPage.brand') }}</b>
            <p>{{ t('loginPage.footer.about') }}</p>
          </div>
          <div>
            <b>{{ t('loginPage.footer.product') }}</b>
            <a :href="`${home}#features`">{{ t('loginPage.nav.features') }}</a>
            <a :href="`${home}#assistants`">{{ t('loginPage.nav.assistants') }}</a>
            <a :href="`${home}#price`">{{ t('loginPage.nav.price') }}</a>
            <a :href="`${GH}/releases/latest`">Android APK</a>
          </div>
          <div>
            <b>{{ t('loginPage.footer.resources') }}</b>
            <a :href="GH">GitHub</a>
            <a :href="`${home}docs/`">{{ t('loginPage.nav.docs') }}</a>
            <a href="https://t.me/shaerware">Telegram</a>
            <a href="tel:+79045460346">+7 904 546-03-46</a>
            <a href="https://wa.me/79045460346" target="_blank" rel="noopener">WhatsApp</a>
            <a href="https://shaerware.ru">shaerware.ru</a>
          </div>
          <div>
            <b>{{ t('loginPage.footer.legal') }}</b>
            <a :href="`/privacy-policy${legalQ}`">{{ t('loginPage.footer.privacy') }}</a>
            <a :href="`/consent${legalQ}`">{{ t('loginPage.footer.consent') }}</a>
            <a :href="`/terms${legalQ}`">{{ t('loginPage.footer.terms') }}</a>
            <a :href="`${GH}/blob/main/LICENSE`">{{ t('loginPage.footer.license') }}</a>
          </div>
        </div>
        <div class="cp">
          © 2026 {{ t('loginPage.brand') }} · {{ t('loginPage.footer.dev') }}
          <a class="inl" href="https://shaerware.ru">ShaerWare</a><br>{{ t('loginPage.footer.req') }}
        </div>
      </div>
    </footer>
  </div>
</template>

<style>
/* Landing look (site/v2/src/index.html). Not scoped: SignupPanel renders inside .lp
   and uses the same classes. Keep the colours in step with the landing. */
@font-face {
  font-family: Inter;
  src: url('../assets/fonts/inter.woff2') format('woff2');
  font-weight: 400 600;
  font-display: swap;
}
@font-face {
  font-family: Manrope;
  src: url('../assets/fonts/manrope.woff2') format('woff2');
  font-weight: 600 800;
  font-display: swap;
}
@font-face {
  font-family: Inter-fb;
  src: local('Arial'), local('Liberation Sans'), local('Helvetica');
  size-adjust: 106.87%;
  ascent-override: 90.65%;
  descent-override: 22.57%;
  line-gap-override: 0%;
}
@font-face {
  font-family: Manrope-fb;
  src: local('Arial Bold'), local('Liberation Sans Bold'), local('Arial'), local('Liberation Sans');
  size-adjust: 104.78%;
  ascent-override: 101.74%;
  descent-override: 28.63%;
  line-gap-override: 0%;
}

.lp,
.lp[data-skin='dark'] {
  color-scheme: dark;
  --bg: #020817; --bg2: #0a1428; --card: #0b1630; --line: #1e293b; --line2: #273449;
  --ink: #f8fafc; --mut: #94a3b8; --soft: #cbd5e1; --pri: #2563eb; --pri2: #60a5fa;
  --prh: #1d4ed8; --onp: #fff; --nav: rgba(2, 8, 23, 0.82); --bad: #f87171;
}
.lp[data-skin='night-eyes'] {
  color-scheme: dark;
  --bg: #17120e; --bg2: #1f1913; --card: #231c16; --line: #352b22; --line2: #45392d;
  --ink: #ece1d3; --mut: #a8977f; --soft: #d6c8b5; --pri: #e8a03a; --pri2: #f0b558;
  --prh: #d18a22; --onp: #1a130c; --nav: rgba(23, 18, 14, 0.85); --bad: #f0907a;
}
.lp[data-skin='light'] {
  color-scheme: light;
  --bg: #fff; --bg2: #f5f8fc; --card: #fff; --line: #e2e8f0; --line2: #cbd5e1;
  --ink: #0f172a; --mut: #5b6b82; --soft: #334155; --pri: #2563eb; --pri2: #1d4ed8;
  --prh: #1e40af; --onp: #fff; --nav: rgba(255, 255, 255, 0.88); --bad: #b91c1c;
}

.lp {
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace;
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--bg);
  color: var(--ink);
  font: 16px/1.6 Inter, Inter-fb, system-ui, sans-serif;
  overflow-x: clip;
}
.lp *, .lp *::before, .lp *::after { box-sizing: border-box; min-width: 0; }
.lp main { flex: 1; }
.lp h1, .lp h2 {
  font-family: Manrope, Manrope-fb, Inter, Inter-fb, sans-serif;
  line-height: 1.08; margin: 0; letter-spacing: -0.01em;
}
.lp h1 { font-size: clamp(32px, 4.4vw, 46px); font-weight: 800; }
.lp h2 { font-size: 22px; font-weight: 800; }
.lp p { margin: 0; }
.lp a { color: var(--pri2); }
.lp .wrap { max-width: 1240px; margin: 0 auto; padding: 0 20px; }
.lp .lead { color: var(--mut); font-size: 18px; max-width: 64ch; margin-top: 18px; }
.lp .note { font-size: 14px; color: var(--mut); }

.lp .btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 8px;
  min-height: 48px; padding: 0 22px; border-radius: 10px;
  font: 600 16px Inter, Inter-fb, sans-serif; text-decoration: none;
  border: 1px solid var(--line2); color: var(--ink); background: var(--bg2); cursor: pointer;
}
.lp .btn:hover { border-color: var(--pri); }
.lp .btn.p { background: var(--pri); border-color: var(--pri); color: var(--onp); }
.lp .btn.p:hover { background: var(--prh); }
.lp .btn:disabled { opacity: 0.5; cursor: not-allowed; }
.lp .btn:focus-visible, .lp button:focus-visible, .lp a:focus-visible,
.lp input:focus-visible, .lp textarea:focus-visible {
  outline: 2px solid var(--pri2); outline-offset: 2px;
}

/* nav */
.lp nav {
  position: sticky; top: 0; z-index: 5; background: var(--nav);
  backdrop-filter: blur(10px); border-bottom: 1px solid var(--line);
}
.lp nav .wrap { display: flex; align-items: center; gap: 16px; height: 64px; }
.lp .logo {
  display: flex; align-items: center; gap: 10px; margin-right: auto; white-space: nowrap;
  font: 800 19px Manrope, Manrope-fb, sans-serif; color: var(--ink); text-decoration: none;
}
.lp .logo svg { width: 30px; height: 30px; fill: var(--pri); }
.lp nav .links { display: flex; gap: 20px; }
.lp nav .links a { color: var(--mut); text-decoration: none; font-size: 15px; }
.lp nav .links a:hover { color: var(--ink); }
.lp nav .btn { min-height: 40px; padding: 0 14px; font-size: 15px; }
.lp .seg { display: flex; border: 1px solid var(--line2); border-radius: 9px; overflow: hidden; }
.lp .seg button {
  background: none; border: 0; color: var(--mut); font: 600 13px Inter, Inter-fb, sans-serif;
  min-width: 36px; height: 36px; padding: 0 8px; cursor: pointer;
}
.lp .seg button.on { background: var(--pri); color: var(--onp); }
.lp .tbtn {
  width: 40px; height: 40px; flex: none; display: grid; place-items: center;
  border: 1px solid var(--line2); border-radius: 9px; background: none; color: var(--ink); cursor: pointer;
}
.lp .tbtn:hover { border-color: var(--pri); }
.lp .tbtn svg { width: 18px; height: 18px; }
.lp .burger { display: none; }
.lp .mnav { display: none; border-top: 1px solid var(--line); background: var(--bg); padding: 8px 20px 18px; }
.lp .mnav a {
  display: block; padding: 12px 4px; color: var(--ink); text-decoration: none;
  font-size: 17px; border-bottom: 1px solid var(--line);
}
.lp .mnav .cta { display: flex; margin-top: 16px; }
.lp .mnav .cta .btn { flex: 1; border-bottom: 1px solid var(--pri); }
.lp nav.open .mnav { display: block; }
@media (max-width: 1100px) {
  .lp nav .links { display: none; }
  .lp .burger { display: grid; }
}
@media (max-width: 620px) {
  .lp nav .in { display: none; }
  .lp .logo span { display: none; }
  .lp nav .wrap { gap: 8px; padding: 0 14px; }
}

/* main block */
.lp .hero {
  padding: 72px 0 88px;
  background: radial-gradient(900px 500px at 85% 10%, color-mix(in srgb, var(--pri) 18%, transparent), transparent 60%);
}
.lp .split {
  display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 460px);
  gap: 56px; align-items: center;
}
@media (max-width: 900px) {
  .lp .split { grid-template-columns: minmax(0, 1fr); gap: 32px; }
  .lp .hero { padding: 40px 0 56px; }
}
.lp ul.ch { list-style: none; padding: 0; margin: 24px 0 0; display: grid; gap: 12px; }
.lp ul.ch li { padding-left: 30px; position: relative; color: var(--soft); }
.lp ul.ch li::before {
  content: ''; position: absolute; left: 0; top: 5px; width: 18px; height: 18px; border-radius: 50%;
  background: rgba(34, 197, 94, 0.18)
    url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2322c55e' stroke-width='3'%3E%3Cpath d='M5 12l5 5 9-10'/%3E%3C/svg%3E")
    center/12px no-repeat;
}
.lp .panel { background: var(--bg2); border: 1px solid var(--line); border-radius: 14px; padding: 26px; }
.lp .demo { margin-top: 14px; text-align: center; }

/* login / register switch */
.lp .tabs {
  display: grid; grid-template-columns: 1fr 1fr; margin-bottom: 22px;
  border: 1px solid var(--line2); border-radius: 10px; overflow: hidden;
}
.lp .tabs button {
  background: none; border: 0; min-height: 42px; color: var(--mut); cursor: pointer;
  font: 600 15px Inter, Inter-fb, sans-serif;
}
.lp .tabs button.on { background: var(--pri); color: var(--onp); }

/* forms */
.lp .form { display: grid; gap: 14px; position: relative; }
.lp label { font-size: 14px; color: var(--mut); display: grid; gap: 6px; }
.lp input:not([type='checkbox']), .lp textarea {
  font: 16px Inter, Inter-fb, sans-serif; color: var(--ink); background: var(--bg);
  border: 1px solid var(--line2); border-radius: 10px; min-height: 48px; padding: 0 14px; width: 100%;
}
.lp textarea { padding: 12px 14px; font-family: var(--mono); font-size: 15px; resize: vertical; }
.lp input:focus, .lp textarea:focus { border-color: var(--pri); outline: none; }
.lp input::placeholder, .lp textarea::placeholder { color: var(--mut); opacity: 0.7; }
.lp .pw { position: relative; display: block; }
.lp .pw input { padding-right: 48px; }
.lp .pw button {
  position: absolute; top: 0; right: 0; width: 48px; height: 48px; display: grid; place-items: center;
  background: none; border: 0; color: var(--mut); cursor: pointer;
}
.lp .pw button:hover { color: var(--ink); }
.lp .pw svg { width: 20px; height: 20px; }
.lp .link {
  background: none; border: 0; padding: 0; justify-self: center; cursor: pointer;
  color: var(--mut); font: 14px Inter, Inter-fb, sans-serif;
}
.lp .link:hover { color: var(--pri2); text-decoration: underline; }
.lp .err {
  padding: 12px 14px; border-radius: 10px; font-size: 14px; color: var(--bad);
  background: color-mix(in srgb, var(--bad) 12%, transparent);
  border: 1px solid color-mix(in srgb, var(--bad) 35%, transparent);
}
.lp .info {
  padding: 12px 14px; border-radius: 10px; font-size: 14px; color: var(--soft);
  background: color-mix(in srgb, var(--pri) 10%, transparent);
  border: 1px solid color-mix(in srgb, var(--pri) 30%, transparent);
}
.lp .info b { color: var(--pri2); }
.lp .ok { color: #16a34a; }
.lp[data-skin='dark'] .ok, .lp[data-skin='night-eyes'] .ok { color: #4ade80; }
.lp .chk { display: flex; gap: 10px; align-items: flex-start; font-size: 14px; color: var(--soft); cursor: pointer; }
.lp .chk input { width: 20px; height: 20px; flex: none; margin: 2px 0 0; accent-color: var(--pri); }
.lp .hp { position: absolute; left: -9999px; width: 1px; height: 1px; overflow: hidden; }
.lp .words { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
@media (max-width: 420px) { .lp .words { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.lp .words li {
  display: flex; gap: 8px; align-items: baseline; padding: 8px 10px; border-radius: 8px;
  background: var(--bg); border: 1px solid var(--line2); font: 15px var(--mono); color: var(--ink);
}
.lp .words li span { color: var(--mut); font-size: 12px; width: 18px; text-align: right; }
.lp .row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.lp .login-shown { font: 600 22px var(--mono); color: var(--pri2); user-select: all; text-align: center; }

/* footer */
.lp footer { border-top: 1px solid var(--line); padding: 44px 0 30px; color: var(--mut); font-size: 14px; }
.lp footer .cols { display: grid; grid-template-columns: 2fr repeat(3, minmax(0, 1fr)); gap: 28px; }
@media (max-width: 760px) { .lp footer .cols { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.lp footer b { display: block; color: var(--ink); margin-bottom: 10px; }
.lp footer a { display: block; color: var(--mut); text-decoration: none; padding: 3px 0; }
.lp footer a:hover { color: var(--ink); }
.lp footer a.inl { display: inline; }
.lp footer .cp { margin-top: 30px; padding-top: 20px; border-top: 1px solid var(--line); }
</style>
