import type { DemoRoute } from './types'
import { minutesAgo, daysAgo } from './store'

const demoCalls = [
  {
    id: 'call-1', direction: 'incoming', state: 'completed', caller_number: '+77011234567',
    started_at: minutesAgo(42), answered_at: minutesAgo(42), ended_at: minutesAgo(39), duration_seconds: 184,
    transcript_preview: 'Клиент спросил про автомат ABB на 630А, ассистент предложил подготовить КП и выслать в WhatsApp',
    sms_sent: true, has_recording: false,
    analysis: { status: 'done', kp_needed: true, kp_quote_id: null, has_summary: true },
  },
  {
    id: 'call-2', direction: 'incoming', state: 'missed', caller_number: '+77027654321',
    started_at: minutesAgo(180), answered_at: null, ended_at: minutesAgo(179), duration_seconds: 0,
    transcript_preview: null, sms_sent: true,
  },
  {
    id: 'call-3', direction: 'outgoing', state: 'completed', caller_number: '+77015550011',
    started_at: daysAgo(1), answered_at: daysAgo(1), ended_at: daysAgo(1), duration_seconds: 96,
    transcript_preview: 'Напоминание о встрече по поставке кабеля ВВГнг — клиент подтвердил', sms_sent: false,
  },
]

const demoSms = [
  { id: 1, direction: 'outgoing', number: '+77027654321', text: 'Здравствуйте! Вы звонили в компанию, мы перезвоним в течение 15 минут.', sent_at: minutesAgo(178), status: 'sent' },
  { id: 2, direction: 'incoming', number: '+77027654321', text: 'Спасибо, жду звонка', sent_at: minutesAgo(170), status: 'received' },
  { id: 3, direction: 'outgoing', number: '+77011234567', text: 'КП по автомату ABB 630А подготовлено, ссылка придёт в WhatsApp после проверки менеджером.', sent_at: minutesAgo(38), status: 'sent' },
]

export const gsmRoutes: DemoRoute[] = [
  {
    method: 'GET',
    pattern: /^\/admin\/gsm\/status$/,
    handler: () => ({
      state: 'ready',
      signal_strength: 22,
      signal_percent: 71,
      sim_status: 'READY',
      network_name: 'Beeline KZ',
      network_registered: true,
      phone_number: '+77070000000',
      at_port: '/dev/ttyUSB2',
      audio_port: '/dev/ttyUSB4',
      module_info: 'SIMCOM SIM7600E-H',
      last_error: null,
      network_mode: 'LTE',
    }),
  },
  {
    method: 'POST',
    pattern: /^\/admin\/gsm\/initialize$/,
    handler: () => ({
      status: 'ok',
      message: 'Модуль инициализирован (демо)',
    }),
  },
  {
    method: 'GET',
    pattern: /^\/admin\/gsm\/config$/,
    handler: () => ({
      at_port: '/dev/ttyUSB2',
      audio_port: '/dev/ttyUSB4',
      baud_rate: 115200,
      auto_answer: true,
      auto_answer_rings: 2,
      allowed_numbers: [],
      blocked_numbers: [],
      greeting_message: 'Здравствуйте! Вы позвонили в компанию. Чем могу помочь?',
      goodbye_message: 'Спасибо за звонок! До свидания.',
      busy_message: 'Извините, все операторы заняты. Перезвоните позже.',
      silence_timeout: 10,
      max_call_duration: 300,
      sms_enabled: true,
      sms_notify_number: '+79991234567',
      sms_missed_call_template: 'Пропущенный звонок от {number} в {time}',
      sms_voicemail_template: 'Голосовое сообщение от {number}: {text}',
      llm_backend: 'vllm',
      llm_persona: 'anna',
      tts_voice: 'anna',
      tts_preset: 'natural',
    }),
  },
  {
    method: 'PUT',
    pattern: /^\/admin\/gsm\/config$/,
    handler: ({ body }) => body,
  },
  {
    method: 'GET',
    pattern: /^\/admin\/gsm\/calls$/,
    handler: () => ({
      calls: demoCalls,
      total: demoCalls.length,
      limit: 50,
      offset: 0,
    }),
  },
  {
    method: 'GET',
    pattern: /^\/admin\/gsm\/calls\/active$/,
    handler: () => null,
  },
  {
    method: 'POST',
    pattern: /^\/admin\/gsm\/calls\/(answer|hangup)$/,
    handler: () => ({
      status: 'error',
      message: 'No active call',
    }),
  },
  {
    method: 'POST',
    pattern: /^\/admin\/gsm\/calls\/dial/,
    handler: () => ({
      status: 'error',
      message: 'GSM module not connected',
    }),
  },
  {
    method: 'GET',
    pattern: /^\/admin\/gsm\/sms$/,
    handler: () => ({
      messages: demoSms,
      total: demoSms.length,
      limit: 50,
      offset: 0,
    }),
  },
  {
    method: 'POST',
    pattern: /^\/admin\/gsm\/sms$/,
    handler: () => ({
      status: 'error',
      message: 'GSM module not connected',
    }),
  },
  {
    method: 'POST',
    pattern: /^\/admin\/gsm\/at$/,
    handler: ({ body }) => ({
      command: (body as { command: string }).command,
      response: ['OK'],
      success: true,
    }),
  },
  {
    method: 'GET',
    pattern: /^\/admin\/gsm\/ports$/,
    handler: () => ({
      usb_ports: ['/dev/ttyUSB0', '/dev/ttyUSB1', '/dev/ttyUSB2', '/dev/ttyUSB3', '/dev/ttyUSB4'],
      acm_ports: [],
      total: 5,
    }),
  },
  {
    method: 'GET',
    pattern: /^\/admin\/gsm\/calls\/([^/]+)$/,
    handler: ({ matches }) => {
      const call = demoCalls.find(c => c.id === matches[1])
      if (!call) return null
      const analysis = call.id === 'call-1'
        ? {
            call_id: call.id, status: 'done', stt_engine: 'whisper', error: null, updated_at: minutesAgo(38),
            transcript: [
              { speaker: 'client', start: 0, end: 4, text: 'Добрый день, нужен автомат ABB на 630 ампер, два штуки.' },
              { speaker: 'us', start: 4.5, end: 8, text: 'Здравствуйте! Подготовим коммерческое предложение и пришлём в WhatsApp.' },
              { speaker: 'client', start: 8.5, end: 10, text: 'Да, отлично, жду.' },
            ],
            summary: '• Клиент запросил автомат ABB 630 А, 2 шт.\n• Договорились прислать КП в WhatsApp.',
            kp_needed: true, kp_reason: 'Клиент просит цену на конкретную позицию и количество',
            kp_request: null, kp_quote_id: null,
          }
        : null
      return { call, analysis, quote: null, pim_configured: false, queue: { running: null, queued: 0 } }
    },
  },
  {
    method: 'GET',
    pattern: /^\/admin\/gsm\/conversations$/,
    handler: () => {
      const numbers = [...new Set([...demoCalls.map(c => c.caller_number), ...demoSms.map(m => m.number)])]
      const conversations = numbers.map(number => {
        const sms = demoSms.filter(m => m.number === number)
        const calls = demoCalls.filter(c => c.caller_number === number)
        const last = sms[sms.length - 1]
        return {
          number,
          last_message: last?.text ?? (calls[0]?.transcript_preview || 'Звонок'),
          last_direction: last?.direction ?? calls[0]?.direction ?? 'incoming',
          last_time: last?.sent_at ?? calls[0]?.started_at ?? null,
          message_count: sms.length,
          call_count: calls.length,
        }
      })
      return { conversations, total: conversations.length, limit: 50, offset: 0 }
    },
  },
  {
    method: 'GET',
    pattern: /^\/admin\/gsm\/conversations\/([^/]+)$/,
    handler: ({ matches }) => {
      const number = decodeURIComponent(matches[1])
      return {
        number,
        messages: demoSms.filter(m => m.number === number),
        calls: demoCalls.filter(c => c.caller_number === number),
      }
    },
  },
  {
    method: 'GET',
    pattern: /^\/admin\/gsm\/voice-call\/config$/,
    handler: () => ({
      available: true,
      auto_answer: true,
      auto_answer_rings: 2,
      greeting: 'Здравствуйте! Вы позвонили в компанию. Я голосовой ассистент, чем могу помочь?',
      system_prompt: 'Ты — голосовой ассистент отдела продаж. Отвечай коротко, цены называй только из каталога.',
      tts_voice: 'xtts',
      piper_voice: 'irina',
      rag_mode: 'all',
      knowledge_collection_ids: [],
      llm_backend: null,
      sms_auto_reply: true,
      stt_available: true,
      tts_xtts_available: true,
      tts_piper_available: true,
    }),
  },
  {
    method: 'PUT',
    pattern: /^\/admin\/gsm\/voice-call\/config$/,
    handler: ({ body }) => ({ available: true, ...(body as object) }),
  },
  {
    method: 'GET',
    pattern: /^\/admin\/gsm\/voice-call\/status$/,
    handler: () => ({
      available: true,
      active: false,
      auto_answer: true,
      tts_voice: 'xtts',
      piper_voice: 'irina',
      rag_mode: 'all',
      stt_available: true,
      tts_xtts_available: true,
      tts_piper_available: true,
      pcm_connected: true,
      session_id: null,
    }),
  },
]
