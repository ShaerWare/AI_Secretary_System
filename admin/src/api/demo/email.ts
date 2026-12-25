import type { DemoRoute } from "./types";
import { minutesAgo } from "./store";
import type { EmailInstance, EmailLibraryFile, EmailLogEntry } from "../email";

const instances: EmailInstance[] = [
  {
    id: "sales-mail",
    name: "Отдел продаж",
    description: "Заявки с сайта и от постоянных клиентов",
    enabled: true,
    email_address: "sales@demo.kz",
    display_name: "Секретарь — Demo",
    imap_host: "imap.yandex.ru",
    imap_port: 993,
    imap_ssl: true,
    imap_username: "sales@demo.kz",
    imap_password_masked: "***ab",
    imap_folder: "INBOX",
    smtp_host: "smtp.yandex.ru",
    smtp_port: 465,
    smtp_security: "ssl",
    smtp_username: null,
    smtp_password_masked: "",
    save_to_sent: true,
    poll_interval: 60,
    llm_backend: "vllm",
    system_prompt: "Ты — менеджер по продажам. Отвечай вежливо и по делу.",
    rag_mode: "all",
    knowledge_collection_ids: [],
    signature: "С уважением,\nотдел продаж Demo\n+7 700 000 00 00",
    allowed_senders: [],
    blocked_senders: [],
    max_replies_per_hour: 5,
    last_poll_at: minutesAgo(1),
    last_error: null,
  },
];

const files: EmailLibraryFile[] = [
  { name: "Прайс-лист 2027.pdf", size: 482_113 },
  { name: "Карточка компании.pdf", size: 96_420 },
];

const log: EmailLogEntry[] = [
  {
    id: 2,
    instance_id: "sales-mail",
    direction: "out",
    address: "ivan@client.kz",
    subject: "Re: Запрос щита учёта",
    message_id: "<demo-2@demo.kz>",
    session_id: "chat_demo_mail_1",
    preview: "Добрый день, Иван! По фото это щит ЩУ-3Ф… Прайс во вложении.",
    attachments: ["Прайс-лист 2027.pdf"],
    status: "sent",
    note: null,
    created: minutesAgo(12),
  },
  {
    id: 1,
    instance_id: "sales-mail",
    direction: "in",
    address: "ivan@client.kz",
    subject: "Запрос щита учёта",
    message_id: "<demo-1@client.kz>",
    session_id: "chat_demo_mail_1",
    preview: "Здравствуйте! Нужен такой же щит, фото во вложении. Пришлите прайс.",
    attachments: ["щит.jpg"],
    status: "processed",
    note: null,
    created: minutesAgo(13),
  },
];

export const emailRoutes: DemoRoute[] = [
  { method: "GET", pattern: /^\/admin\/email\/instances$/, handler: () => ({ instances }) },
  {
    method: "GET",
    pattern: /^\/admin\/email\/instances\/[^/]+\/messages/,
    handler: () => ({ messages: log }),
  },
  {
    method: "GET",
    pattern: /^\/admin\/email\/instances\/[^/]+\/files$/,
    handler: () => ({ files }),
  },
  {
    method: "POST",
    pattern: /^\/admin\/email\/test$/,
    handler: () => ({ imap: { ok: true, messages: 128, sent_folder: "Sent" }, smtp: { ok: true } }),
  },
  {
    method: "POST",
    pattern: /^\/admin\/email\/instances\/[^/]+\/poll$/,
    handler: () => ({ status: "ok", handled: 0 }),
  },
];
