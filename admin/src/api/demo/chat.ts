import type { DemoRoute } from './types'
import { getStore, generateId, nowISO, daysAgo, minutesAgo } from './store'
import type { ChatSessionData } from './store'

const defaultSessions: ChatSessionData[] = [
  {
    id: 'session-admin-1',
    title: 'Что умеет ассистент',
    pinned: true,
    source: 'admin',
    source_id: undefined,
    created: daysAgo(2),
    updated: minutesAgo(30),
    messages: [
      { id: 'msg-1', role: 'user', content: 'Привет! Что ты умеешь?', timestamp: daysAgo(2) },
      { id: 'msg-2', role: 'assistant', content: 'Здравствуйте! Я — AI-секретарь вашей компании. Коротко о главном:\n\n• **Отвечаю клиентам** в WhatsApp, Telegram и в виджете на сайте — 24/7, по вашей базе знаний\n• **Готовлю коммерческие предложения** прямо из переписки: беру товары и цены из живого каталога, менеджер утверждает КП одной кнопкой\n• **Помню клиентов** между диалогами — карточка клиента в CRM\n• **Ищу по базе знаний**: документы, кодексы, RSS-ленты, Google Drive\n• **Работаю с командой** в рабочем Telegram-боте: проекты, файлы, ветки чатов\n\nС чего начнём?', timestamp: daysAgo(2) },
      { id: 'msg-3', role: 'user', content: 'Как работает КП из WhatsApp?', timestamp: minutesAgo(35) },
      { id: 'msg-4', role: 'assistant', content: 'Клиент пишет в WhatsApp, например: «Нужен автомат ABB на 630А, 2 штуки».\n\n1. Я нахожу позицию в каталоге и проверяю наличие по фиду склада\n2. Собираю черновик КП с ценами только из каталога — ничего не выдумываю\n3. Менеджер получает уведомление в Telegram и жмёт «Утвердить», «Изменить» или «Отменить»\n4. После утверждения клиент получает ссылку на КП\n\nОчередь черновиков — в разделе **CRM → Подтверждение** и **CRM → КП**.', timestamp: minutesAgo(34) },
    ],
  },
  {
    id: 'session-wa-1',
    title: 'WhatsApp: ТОО «Энергосервис»',
    pinned: false,
    source: 'whatsapp',
    source_id: '77011234567',
    created: daysAgo(1),
    updated: minutesAgo(45),
    messages: [
      { id: 'msg-5', role: 'user', content: 'Здравствуйте, есть автомат АВР на 630А в наличии?', timestamp: daysAgo(1) },
      { id: 'msg-6', role: 'assistant', content: 'Здравствуйте! Да, есть ввод резерва ABB NXZM-630S/3B 3P 630A — в наличии на складе. Подготовить коммерческое предложение?', timestamp: daysAgo(1) },
      { id: 'msg-7', role: 'user', content: 'Да, на 2 штуки, с доставкой в Алматы', timestamp: minutesAgo(50) },
      { id: 'msg-8', role: 'assistant', content: 'Принято! Готовлю КП на 2 шт. с доставкой в Алматы. Менеджер проверит его и пришлёт вам ссылку в этот чат.', timestamp: minutesAgo(49) },
    ],
  },
  {
    id: 'session-tg-1',
    title: 'Telegram: Алексей',
    pinned: false,
    source: 'telegram',
    source_id: '123456789',
    created: daysAgo(1),
    updated: minutesAgo(120),
    messages: [
      { id: 'msg-9', role: 'user', content: 'Добрый день! Можно поставить ассистента на свой сервер?', timestamp: daysAgo(1) },
      { id: 'msg-10', role: 'assistant', content: 'Добрый день, Алексей! Да: система разворачивается у вас (Docker), работает с локальной моделью на GPU или с облачными LLM. Доступ из интернета — через собственный туннель, без белого IP.\n\nРассказать про требования к железу?', timestamp: daysAgo(1) },
      { id: 'msg-11', role: 'user', content: 'Да, какая видеокарта нужна?', timestamp: minutesAgo(125) },
      { id: 'msg-12', role: 'assistant', content: 'Для локальной модели хватает карты с 12 ГБ памяти (например, RTX 3060): модель Qwen + клонирование голоса. Без видеокарты система тоже работает — через облачных провайдеров (Gemini, Claude, OpenAI, DeepSeek).', timestamp: minutesAgo(124) },
    ],
  },
  {
    id: 'session-widget-1',
    title: 'Посетитель сайта',
    pinned: false,
    source: 'widget',
    source_id: 'widget-main',
    created: daysAgo(0),
    updated: minutesAgo(15),
    messages: [
      { id: 'msg-13', role: 'user', content: 'Нужен кабель ВВГнг 3х2.5, 500 метров', timestamp: minutesAgo(20) },
      { id: 'msg-14', role: 'assistant', content: 'Нашла в каталоге: **ВВГнг(А)-LS 3х2.5** — есть на складе. Цену и сроки поставки на 500 м уточнит менеджер в КП. Оставите телефон или WhatsApp для связи?', timestamp: minutesAgo(19) },
      { id: 'msg-15', role: 'user', content: '+7 701 555 00 11, WhatsApp', timestamp: minutesAgo(16) },
      { id: 'msg-16', role: 'assistant', content: 'Спасибо! Передала заявку менеджеру — КП придёт в WhatsApp на +7 701 555 00 11.', timestamp: minutesAgo(15) },
    ],
  },
  {
    id: 'session-assistant-1',
    title: 'Юрист РФ: договор поставки',
    pinned: false,
    source: 'assistant',
    source_id: 'lawyer-ru',
    created: daysAgo(3),
    updated: daysAgo(3),
    messages: [
      { id: 'msg-17', role: 'user', content: 'Какой срок исковой давности по договору поставки?', timestamp: daysAgo(3) },
      { id: 'msg-18', role: 'assistant', content: 'Общий срок исковой давности — **три года** (ст. 196 ГК РФ). Он начинает течь со дня, когда лицо узнало или должно было узнать о нарушении своего права (ст. 200 ГК РФ). Для договора поставки специального срока нет — применяется общий.\n\n_Источник: коллекция «Гражданский кодекс РФ»._', timestamp: daysAgo(3) },
    ],
  },
]

/** Reply for a message typed in the demo chat: picks a topic by keywords. */
export function demoReply(text: string): string {
  const q = (text || '').toLowerCase()
  if (/кп|коммерческ|предложени|offer|quote/.test(q))
    return 'Это демо-режим, поэтому КП я не создаю. В рабочей системе я соберу черновик КП из диалога по живому каталогу, а менеджер утвердит его в Telegram или в разделе CRM → КП.'
  if (/цен|стоим|прайс|наличи|склад|price|stock/.test(q))
    return 'Цены и наличие я беру только из живого каталога и фида склада — по памяти ничего не называю. В демо каталог не подключён, но в CRM → Подтверждение видно, как выглядит такой ответ клиенту.'
  if (/whatsapp|ватсап|телеграм|telegram|виджет|widget|канал/.test(q))
    return 'Я работаю в WhatsApp (Meta Cloud API или свой провайдер по QR), в Telegram-ботах и в виджете на сайте. Настройки каждого канала — в соответствующих разделах слева.'
  if (/закон|кодекс|юрист|налог|бухгалт|право/.test(q))
    return 'Для таких вопросов есть готовые ассистенты: «Юрист РФ», «Бухгалтер РК» и другие — с базами знаний по кодексам. Переключиться можно кнопкой «Сменить ассистента» в шапке чата.'
  if (/привет|здравств|hello|hi\b/.test(q))
    return 'Здравствуйте! Это демо-версия AI-секретаря на тестовых данных. Спросите, что я умею, как работает КП из WhatsApp или откройте любой раздел слева.'
  return 'Это демо-режим на тестовых данных: ответы здесь заготовлены заранее. В рабочей системе ответит выбранная модель — локальная (Qwen) или облачная — с учётом базы знаний и истории диалога.'
}

export function initChatData() {
  const store = getStore()
  if (store.chatSessions.length === 0) {
    store.chatSessions = defaultSessions.map(s => ({ ...s, messages: [...s.messages] }))
  }
}

// Demo share storage
const demoShares: Record<string, Array<{ id: number; session_id: string; user_id: number; permission: string; shared_by: number; shared_at: string; username: string; display_name: string | null }>> = {}
let shareIdCounter = 100

const demoShareableUsers = [
  { id: 2, username: 'operator', display_name: 'Оператор Иван', role: 'user' },
  { id: 3, username: 'manager', display_name: 'Менеджер Анна', role: 'user' },
  { id: 4, username: 'viewer', display_name: null, role: 'user' },
]

function sessionToSummary(s: ChatSessionData) {
  return {
    id: s.id,
    title: s.title,
    pinned: s.pinned,
    message_count: s.messages.length,
    last_message: s.messages[s.messages.length - 1]?.content?.slice(0, 100),
    source: s.source,
    source_id: s.source_id,
    owner_id: null,
    created: s.created,
    updated: s.updated,
    is_shared_with_me: false,
    share_permission: 'owner',
    share_count: (demoShares[s.id] || []).length,
  }
}

function sortByPinned<T extends { pinned?: boolean; updated?: string }>(arr: T[]): T[] {
  return [...arr].sort((a, b) => {
    if (a.pinned && !b.pinned) return -1
    if (!a.pinned && b.pinned) return 1
    return (b.updated || '').localeCompare(a.updated || '')
  })
}

const demoAssistantPresets = [
  {
    slug: 'lawyer-ru',
    name: 'Юрист РФ',
    description: 'Российское право: Конституция, кодексы, федеральные законы.',
    icon: 'scale',
    system_prompt: 'Ты — юридический ассистент по праву Российской Федерации.',
    rag_mode: 'selected',
    collections: [{ id: 101, slug: 'ru-gk', name: 'Гражданский кодекс РФ' }],
    knowledge_collection_ids: [101],
    ready: true,
  },
  {
    slug: 'accountant-kz',
    name: 'Бухгалтер РК',
    description: 'Налоговый кодекс РК 2026, учёт и отчётность.',
    icon: 'calculator',
    system_prompt: 'Ты — бухгалтер-консультант по законодательству Республики Казахстан.',
    rag_mode: 'selected',
    collections: [{ id: 102, slug: 'kz-nk', name: 'Налоговый кодекс РК' }],
    knowledge_collection_ids: [102],
    ready: true,
  },
  {
    slug: 'marketer',
    name: 'SEO-маркетолог',
    description: 'Продвижение сайтов, семантика, контент.',
    icon: 'search',
    system_prompt: 'Ты — SEO-специалист.',
    rag_mode: 'selected',
    collections: [{ id: 103, slug: 'ru-sbup-seo', name: 'SEO от А до Я' }],
    knowledge_collection_ids: [103],
    ready: true,
  },
]

export const chatRoutes: DemoRoute[] = [
  {
    method: 'GET',
    pattern: /^\/admin\/chat\/assistant-presets$/,
    handler: () => ({ presets: demoAssistantPresets }),
  },
  {
    method: 'GET',
    pattern: /^\/admin\/chat\/sessions$/,
    handler: ({ searchParams }) => {
      initChatData()
      const store = getStore()
      let filtered = store.chatSessions
      const source = searchParams.get('source')
      const excludeSource = searchParams.get('exclude_source')
      if (source) {
        filtered = filtered.filter(s => s.source === source)
      }
      if (excludeSource) {
        filtered = filtered.filter(s => s.source !== excludeSource && s.source != null)
      }
      const sorted = sortByPinned(filtered)
      if (searchParams.get('group_by') === 'source') {
        const grouped = { admin: [] as unknown[], telegram: [] as unknown[], widget: [] as unknown[], whatsapp: [] as unknown[], unknown: [] as unknown[] }
        for (const s of sorted) {
          const key = s.source && s.source in grouped ? s.source : 'unknown'
          grouped[key as keyof typeof grouped].push(sessionToSummary(s))
        }
        return { sessions: grouped, grouped: true }
      }
      return { sessions: sorted.map(sessionToSummary) }
    },
  },
  {
    method: 'GET',
    pattern: /^\/admin\/chat\/sessions\/([^/?]+)$/,
    handler: ({ matches }) => {
      initChatData()
      const session = getStore().chatSessions.find(s => s.id === matches[1]) || getStore().chatSessions[0]
      if (session) {
        const tokens = session.messages.reduce((sum, m) => sum + Math.ceil(m.content.length / 4), 0) + 200
        const context_window = 200_000
        const shares = demoShares[session.id] || []
        return {
          session: {
            ...session,
            owner_id: null,
            is_shared_with_me: false,
            share_permission: 'owner',
            share_count: shares.length,
            token_usage: {
              tokens,
              context_window,
              percent: Math.round(tokens / context_window * 1000) / 10,
              trimmed: false,
            },
          },
        }
      }
      return { session }
    },
  },
  // Shareable users
  {
    method: 'GET',
    pattern: /^\/admin\/chat\/shareable-users$/,
    handler: () => ({ users: demoShareableUsers }),
  },
  // Get shares
  {
    method: 'GET',
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/shares$/,
    handler: ({ matches }) => {
      const sessionId = matches[1]
      return { shares: demoShares[sessionId] || [] }
    },
  },
  // Add share
  {
    method: 'POST',
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/shares$/,
    handler: ({ matches, body }) => {
      const sessionId = matches[1]
      const { user_id, permission } = body as { user_id: number; permission: string }
      const user = demoShareableUsers.find(u => u.id === user_id)
      const share = {
        id: ++shareIdCounter,
        session_id: sessionId,
        user_id,
        permission: permission || 'read',
        shared_by: 1,
        shared_at: nowISO(),
        username: user?.username || 'unknown',
        display_name: user?.display_name || null,
      }
      if (!demoShares[sessionId]) demoShares[sessionId] = []
      demoShares[sessionId].push(share)
      return { share }
    },
  },
  // Update share permission
  {
    method: 'PUT',
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/shares\/(\d+)$/,
    handler: ({ matches, body }) => {
      const sessionId = matches[1]
      const userId = parseInt(matches[2])
      const { permission } = body as { permission: string }
      const shares = demoShares[sessionId] || []
      const share = shares.find(s => s.user_id === userId)
      if (share) share.permission = permission
      return { status: 'ok' }
    },
  },
  // Delete share
  {
    method: 'DELETE',
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/shares\/(\d+)$/,
    handler: ({ matches }) => {
      const sessionId = matches[1]
      const userId = parseInt(matches[2])
      if (demoShares[sessionId]) {
        demoShares[sessionId] = demoShares[sessionId].filter(s => s.user_id !== userId)
      }
      return { status: 'ok' }
    },
  },
  // Fork session
  {
    method: 'POST',
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/fork$/,
    handler: ({ matches, body }) => {
      initChatData()
      const store = getStore()
      const source = store.chatSessions.find(s => s.id === matches[1])
      const { title } = (body || {}) as { title?: string }
      if (source) {
        const forked: ChatSessionData = {
          id: generateId(),
          title: title || `${source.title} (fork)`,
          messages: source.messages.map(m => ({ ...m, id: generateId() })),
          pinned: false,
          source: 'admin',
          created: nowISO(),
          updated: nowISO(),
        }
        store.chatSessions.push(forked)
        return { session: forked }
      }
      return { session: null }
    },
  },
  {
    method: 'POST',
    pattern: /^\/admin\/chat\/sessions\/bulk-delete$/,
    handler: ({ body }) => {
      const { session_ids } = body as { session_ids: string[] }
      const store = getStore()
      store.chatSessions = store.chatSessions.filter(s => !session_ids.includes(s.id))
      return { status: 'ok', deleted: session_ids.length }
    },
  },
  {
    method: 'POST',
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/messages\/([^/]+)\/regenerate$/,
    handler: () => ({
      response: {
        id: generateId(),
        role: 'assistant',
        content: 'Пожалуйста, уточните ваш вопрос, и я постараюсь помочь!',
        timestamp: nowISO(),
      },
    }),
  },
  {
    method: 'POST',
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/messages\/([^/]+)\/summarize$/,
    handler: () => ({
      summary: '# Итоги диалога\n\n## Основные темы\n- Обсуждение функциональности системы\n\n## Ключевые решения\n- Принято решение о реализации\n\n## Выводы\n- Задача выполнена успешно\n\n## Открытые вопросы\n- Нет',
    }),
  },
  {
    method: 'POST',
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/branches\/new$/,
    handler: ({ matches }) => {
      initChatData()
      const session = getStore().chatSessions.find(s => s.id === matches[1])
      if (session) session.messages = []
      return { status: 'ok', session }
    },
  },
  {
    method: 'POST',
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/stream$/,
    handler: ({ matches, body }) => {
      // Keep the exchange in the store, so a refetch of the session doesn't drop it
      const content = (body as { content?: string } | null)?.content ?? ''
      const reply = demoReply(content)
      const session = getStore().chatSessions.find(s => s.id === matches[1])
      if (session) {
        session.messages.push(
          { id: generateId(), role: 'user', content, timestamp: nowISO() },
          { id: generateId(), role: 'assistant', content: reply, timestamp: nowISO() },
        )
        session.updated = nowISO()
      }
      return '__STREAM__' + reply
    },
  },
  {
    method: 'POST',
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/messages$/,
    handler: ({ matches, body }) => {
      initChatData()
      const store = getStore()
      const session = store.chatSessions.find(s => s.id === matches[1])
      const { content } = body as { content: string }
      const userMsg = { id: generateId(), role: 'user' as const, content, timestamp: nowISO() }
      const assistantMsg = {
        id: generateId(),
        role: 'assistant' as const,
        content: demoReply(content),
        timestamp: nowISO(),
      }
      if (session) {
        session.messages.push(userMsg, assistantMsg)
        session.updated = nowISO()
      }
      return { message: userMsg, response: assistantMsg }
    },
  },
  {
    method: 'PUT',
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/messages\/([^/]+)$/,
    handler: ({ matches, body }) => {
      initChatData()
      const { content } = body as { content: string }
      const store = getStore()
      const session = store.chatSessions.find(s => s.id === matches[1])
      const originalMsg = session?.messages.find(m => m.id === matches[2])
      const role = originalMsg?.role || 'user'
      const editedMsg = { id: matches[2], role, content, timestamp: nowISO(), edited: true }
      if (role === 'assistant') {
        // Assistant edit: no LLM regeneration
        return { message: editedMsg }
      }
      return { message: editedMsg }
    },
  },
  {
    method: 'DELETE',
    pattern: /^\/admin\/chat\/sessions\/([^/]+)\/messages\/([^/]+)$/,
    handler: ({ matches }) => {
      const store = getStore()
      const session = store.chatSessions.find(s => s.id === matches[1])
      if (session) {
        session.messages = session.messages.filter(m => m.id !== matches[2])
      }
      return { status: 'ok' }
    },
  },
  {
    method: 'POST',
    pattern: /^\/admin\/chat\/sessions$/,
    handler: ({ body }) => {
      initChatData()
      const data = body as Record<string, string>
      const session: ChatSessionData = {
        id: generateId(),
        title: data.title || 'Новая сессия',
        messages: [],
        system_prompt: data.system_prompt,
        pinned: false,
        source: (data.source as 'admin') || 'admin',
        created: nowISO(),
        updated: nowISO(),
      }
      getStore().chatSessions.push(session)
      return { session }
    },
  },
  {
    method: 'PUT',
    pattern: /^\/admin\/chat\/sessions\/([^/?]+)$/,
    handler: ({ matches, body }) => {
      initChatData()
      const store = getStore()
      const session = store.chatSessions.find(s => s.id === matches[1])
      if (session) {
        Object.assign(session, body, { updated: nowISO() })
        return { session }
      }
      return { session: { id: matches[1], ...(body as object) } }
    },
  },
  {
    method: 'DELETE',
    pattern: /^\/admin\/chat\/sessions\/([^/?]+)$/,
    handler: ({ matches }) => {
      const store = getStore()
      store.chatSessions = store.chatSessions.filter(s => s.id !== matches[1])
      return { status: 'ok' }
    },
  },
]
