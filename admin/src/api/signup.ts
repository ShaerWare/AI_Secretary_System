// Self-registration from the login page (backend: modules/core/router_auth.py,
// modules/core/signup.py). Public endpoints — no token, plain fetch.

export interface SignupConfig {
  enabled: boolean
  model_label: string
  phrase_words: number
  password_min: number
  min_seconds?: number
}

export interface SignupResult {
  access_token: string
  recovery_phrase: string[]
  model_label: string
}

export interface RecoverResult {
  access_token: string
  username: string
}

interface Challenge {
  challenge: string
  bits: number
}

async function errorFrom(resp: Response): Promise<Error> {
  if (resp.status === 429) return new Error('Слишком много попыток с этого адреса — попробуйте позже')
  try {
    const data = await resp.json()
    if (typeof data?.detail === 'string') return new Error(data.detail)
  } catch {
    // not JSON
  }
  return new Error(`Сервер ответил ${resp.status}`)
}

async function postJson<T>(url: string, body?: unknown): Promise<T> {
  const resp = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!resp.ok) throw await errorFrom(resp)
  return resp.json()
}

export async function getSignupConfig(): Promise<SignupConfig | null> {
  try {
    const resp = await fetch('/admin/auth/signup/config')
    if (!resp.ok) return null
    const data = await resp.json()
    return typeof data?.enabled === 'boolean' ? data : null
  } catch {
    return null
  }
}

function leadingZeroBits(bytes: Uint8Array): number {
  let bits = 0
  for (const b of bytes) {
    if (b === 0) {
      bits += 8
      continue
    }
    return bits + Math.clz32(b) - 24
  }
  return bits
}

// Proof-of-work: find a nonce so that sha256(`${challenge}:${nonce}`) starts with
// `bits` zero bits. ~2^bits hashes on average — a second or two for a person,
// real money for someone registering thousands of accounts.
async function solve({ challenge, bits }: Challenge): Promise<string> {
  if (!crypto?.subtle) throw new Error('Браузер не поддерживает проверку (нужен HTTPS)')
  const enc = new TextEncoder()
  const BATCH = 2000
  for (let start = 0; start < 1 << 30; start += BATCH) {
    const tries = Array.from({ length: BATCH }, (_, i) => start + i)
    const digests = await Promise.all(
      tries.map((n) => crypto.subtle.digest('SHA-256', enc.encode(`${challenge}:${n}`))),
    )
    const hit = digests.findIndex((d) => leadingZeroBits(new Uint8Array(d)) >= bits)
    if (hit >= 0) return String(tries[hit])
  }
  throw new Error('Не удалось пройти проверку')
}

export interface Proof {
  challenge: string
  nonce: string
}

// Fetched and solved in the background as soon as the form opens: the server
// refuses a challenge answered faster than a person can fill the form, and the
// work is done by the time they press the button. Single-use — after any
// submit, prepare a new one.
export function prepareProof(minSeconds = 3): Promise<Proof> {
  return postJson<Challenge>('/admin/auth/signup/challenge').then(async (ch) => {
    const issued = Date.now()
    const nonce = await solve(ch)
    // The server refuses an answer that comes faster than a person fills the form;
    // with autofill a person can be that fast, so wait out the rest instead of failing.
    const wait = (minSeconds + 0.5) * 1000 - (Date.now() - issued)
    if (wait > 0) await new Promise((r) => setTimeout(r, wait))
    return { challenge: ch.challenge, nonce }
  })
}

export function register(body: {
  username: string
  password: string
  challenge: string
  nonce: string
  website: string
}): Promise<SignupResult> {
  return postJson('/admin/auth/register', body)
}

export function recover(body: {
  phrase: string
  new_password: string
  challenge: string
  nonce: string
  website: string
}): Promise<RecoverResult> {
  return postJson('/admin/auth/recover', body)
}
