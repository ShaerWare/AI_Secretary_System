import type { DemoRoute } from './types'
import { getStore } from './store'

const defaultFaq: Record<string, string> = {
  'привет': 'Здравствуйте! Я — виртуальный AI-секретарь. Чем могу помочь?',
  'здравствуйте': 'Добрый день! Рада вас приветствовать. Задайте ваш вопрос.',
  'цены': 'Секретарь24 бесплатный, без подписки:\n• Сами — 0 ₽: открытый код (MIT), все функции, установка по инструкции\n• Установка под ключ — 5 000 ₽ разово: за один рабочий день, WhatsApp, Telegram, виджет, языковая модель\n• Кастомизация — от 50 000 ₽: каталог, 1С/YML, amoCRM, КП, телефония\nПлатите отдельно только за облачную языковую модель, если выберете её.',
  'функции': 'AI-секретарь умеет:\n• Отвечать на вопросы 24/7\n• Клонировать голос (XTTS v2)\n• Принимать звонки (GSM)\n• Работать в Telegram, на сайте и по телефону\n• Вести CRM и принимать оплату',
  'часы работы': 'AI-секретарь работает круглосуточно, 24/7, без выходных и праздников.',
  'запись': 'Для записи напишите дату и время, удобные вам, и я передам менеджеру. Или позвоните по телефону +7 (999) 123-45-67.',
  'оплата': 'Принимаем оплату:\n• Банковские карты (Visa, MasterCard, МИР)\n• YooKassa / YooMoney\n• Telegram Stars\n• Безналичный расчёт для юр. лиц',
  'интеграции': 'Поддерживаемые интеграции:\n• Telegram (мультибот)\n• Чат-виджет для сайта\n• GSM телефония (SIM7600E-H)\n• amoCRM (в разработке)\n• Произвольные webhook',
  'голосовой клон': 'Мы клонируем голос с помощью XTTS v2. Нужно 5-10 минут аудиозаписей хорошего качества. Результат готов за 2-4 часа обучения на GPU.',
  'техподдержка': 'Связаться с нами:\n• Telegram: @shaerware\n• Телефон и WhatsApp: +7 904 546-03-46\n• Заявка на сайте: ai-sekretar24.ru\nОтвечаем в течение рабочего дня.',
  'демо': 'Вы сейчас находитесь в демо-версии! Все функции доступны для просмотра, но данные не сохраняются между сессиями.',
  'подключение': 'Этапы подключения:\n1. Заявка на сайте ai-sekretar24.ru или в Telegram @shaerware\n2. Созвон: какие каналы и модель нужны\n3. Установка на ваш сервер — один рабочий день\n4. Подключение WhatsApp, Telegram и виджета, показ админки\n5. Доработки под ваш процесс — по желанию',
}

export function initFaqData() {
  const store = getStore()
  if (Object.keys(store.faq).length === 0) {
    Object.assign(store.faq, defaultFaq)
  }
}

export const faqRoutes: DemoRoute[] = [
  {
    method: 'GET',
    pattern: /^\/admin\/faq$/,
    handler: () => {
      initFaqData()
      return { faq: getStore().faq }
    },
  },
  {
    method: 'POST',
    pattern: /^\/admin\/faq$/,
    handler: ({ body }) => {
      initFaqData()
      const { trigger, response } = body as { trigger: string; response: string }
      getStore().faq[trigger] = response
      return { status: 'ok', trigger }
    },
  },
  {
    method: 'PUT',
    pattern: /^\/admin\/faq\/([^/]+)$/,
    handler: ({ matches, body }) => {
      initFaqData()
      const oldTrigger = decodeURIComponent(matches[1])
      const { trigger, response } = body as { trigger: string; response: string }
      const store = getStore()
      delete store.faq[oldTrigger]
      store.faq[trigger] = response
      return { status: 'ok', trigger }
    },
  },
  {
    method: 'DELETE',
    pattern: /^\/admin\/faq\/([^/]+)$/,
    handler: ({ matches }) => {
      initFaqData()
      const trigger = decodeURIComponent(matches[1])
      delete getStore().faq[trigger]
      return { status: 'ok', deleted: trigger }
    },
  },
  {
    method: 'POST',
    pattern: /^\/admin\/faq\/reload$/,
    handler: () => {
      initFaqData()
      return { status: 'ok', count: Object.keys(getStore().faq).length }
    },
  },
  {
    method: 'POST',
    pattern: /^\/admin\/faq\/test$/,
    handler: ({ body }) => {
      initFaqData()
      const { text } = body as { text: string }
      const lower = text.toLowerCase()
      const store = getStore()
      for (const [trigger, response] of Object.entries(store.faq)) {
        if (lower.includes(trigger.toLowerCase())) {
          return { match: true, response }
        }
      }
      return { match: false, response: null }
    },
  },
]
