/**
 * AI Secretary Chat Widget — https://github.com/ShaerWare/AI_Secretary_System
 * Embeddable chat for any website, backed by your own AI Secretary instance.
 *
 * Usage:
 * <script>
 *   window.aiChatSettings = {
 *     apiUrl: 'https://your-ai-secretary.example.com',
 *     title: 'AI Ассистент',
 *     greeting: 'Здравствуйте! Чем могу помочь?',
 *     placeholder: 'Введите сообщение...',
 *     primaryColor: '#c2410c'
 *   };
 * </script>
 * <script src="ai-chat-widget.js"></script>
 */

(async function() {
  'use strict';

  const defaultSettings = {
    apiUrl: '',
    title: 'AI Ассистент',
    greeting: 'Здравствуйте! Чем могу помочь?',
    placeholder: 'Введите сообщение...',
    primaryColor: '#c2410c',
    placeholderColor: '',
    placeholderFont: '',
    buttonIcon: 'chat', // chat, headset, robot, comment, support, wave
    position: 'right', // 'left' or 'right'
    buttonSize: 60,
    buttonOffsetBottom: 20,
    buttonOffsetSide: 20,
    sessionKey: 'ai_chat_session'
  };

  const BUTTON_ICONS = {
    chat: '<svg viewBox="0 0 24 24"><path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zm0 14H5.2L4 17.2V4h16v12z"/></svg>',
    headset: '<svg viewBox="0 0 24 24"><path d="M12 1a9 9 0 0 0-9 9v7c0 1.66 1.34 3 3 3h3v-8H5v-2c0-3.87 3.13-7 7-7s7 3.13 7 7v2h-4v8h3c1.66 0 3-1.34 3-3v-7a9 9 0 0 0-9-9z"/></svg>',
    robot: '<svg viewBox="0 0 24 24"><path d="M12 2a2 2 0 0 1 2 2c0 .74-.4 1.39-1 1.73V7h1a7 7 0 0 1 7 7h1a1 1 0 0 1 1 1v3a1 1 0 0 1-1 1h-1v1a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-1H2a1 1 0 0 1-1-1v-3a1 1 0 0 1 1-1h1a7 7 0 0 1 7-7h1V5.73c-.6-.34-1-.99-1-1.73a2 2 0 0 1 2-2zM7.5 13A2.5 2.5 0 0 0 5 15.5 2.5 2.5 0 0 0 7.5 18a2.5 2.5 0 0 0 2.5-2.5A2.5 2.5 0 0 0 7.5 13zm9 0a2.5 2.5 0 0 0-2.5 2.5 2.5 2.5 0 0 0 2.5 2.5 2.5 2.5 0 0 0 2.5-2.5 2.5 2.5 0 0 0-2.5-2.5z"/></svg>',
    comment: '<svg viewBox="0 0 24 24"><path d="M12 3C6.5 3 2 6.6 2 11c0 2.5 1.4 4.7 3.5 6.2-.3 1.6-1.2 3-2.4 4 2.2-.1 4.4-1 6-2.5.9.2 1.9.3 2.9.3 5.5 0 10-3.6 10-8s-4.5-8-10-8z"/></svg>',
    support: '<svg viewBox="0 0 24 24"><path d="M11.5 2C6.8 2 3 5.8 3 10.5c0 1.6.4 3.1 1.2 4.4L2 21l6.1-2.2c1.3.8 2.8 1.2 4.4 1.2h.5c4.2-.3 7.5-3.8 7.5-8 0-4.7-3.8-8.5-8.5-8.5h-.5zm5 11h-9c-.3 0-.5-.2-.5-.5s.2-.5.5-.5h9c.3 0 .5.2.5.5s-.2.5-.5.5zm0-3h-9c-.3 0-.5-.2-.5-.5s.2-.5.5-.5h9c.3 0 .5.2.5.5s-.2.5-.5.5z"/></svg>',
    wave: '<svg viewBox="0 0 24 24"><path d="M7.03 4.95c-.29-.29-.77-.29-1.06 0L4.89 6.03c-2.34 2.34-2.34 6.14 0 8.49l4.59 4.59c2.34 2.34 6.14 2.34 8.49 0l1.08-1.08c.29-.29.29-.77 0-1.06L7.03 4.95zm14.46 6.02c.39-.39.39-1.02 0-1.41L18.95 7.01c-.39-.39-1.02-.39-1.41 0-.39.39-.39 1.02 0 1.41l1.06 1.06-4.23 4.23 1.06 1.06 4.23-4.23 1.06 1.06c.39.39 1.02.39 1.41 0l.36-.37zM8.44 17.8c-.39.39-.39 1.02 0 1.41.39.39 1.02.39 1.41 0l4.23-4.23-1.06-1.06-4.58 3.88z"/></svg>'
  };

  const settings = { ...defaultSettings, ...(window.aiChatSettings || {}) };

  // Footer credit in the host page's language (<html lang>); anything else gets Russian
  const POWERED_BY = {
    ru: { url: 'https://ai-sekretar24.ru/', text: 'Ваш персональный ИИ-ассистент' },
    en: { url: 'https://ai-sekretar24.ru/en/', text: 'Your personal AI assistant' },
    kk: { url: 'https://ai-sekretar24.ru/kk/', text: 'Сіздің жеке ЖИ-ассистентіңіз' }
  };
  const pageLang = (document.documentElement.lang || '').toLowerCase().slice(0, 2);
  const poweredBy = POWERED_BY[pageLang] || POWERED_BY.ru;

  // Per-instance session key to avoid collisions between multiple widgets
  if (settings.instanceId) {
    settings.sessionKey = `ai_chat_session_${settings.instanceId}`;
  }

  if (!settings.apiUrl) {
    console.error('AI Chat Widget: apiUrl is required in window.aiChatSettings');
    return;
  }

  // Runtime check: is widget enabled on the server?
  try {
    const instanceParam = settings.instanceId || 'default';
    const statusRes = await fetch(`${settings.apiUrl}/widget/status?instance=${instanceParam}`);
    if (statusRes.ok) {
      const statusData = await statusRes.json();
      if (!statusData.enabled) {
        return; // Widget is disabled — don't render
      }
    }
  } catch (e) {
    // If check fails (network error, CORS, etc.) — render anyway (fail-open)
  }

  // Collect visitor metadata for CRM
  function collectMetadata() {
    const params = new URLSearchParams(window.location.search);
    const meta = {
      page_url: window.location.href,
      page_title: document.title,
      referrer: document.referrer || undefined,
      utm_source: params.get('utm_source') || undefined,
      utm_medium: params.get('utm_medium') || undefined,
      utm_campaign: params.get('utm_campaign') || undefined,
      language: navigator.language,
      screen: screen.width + 'x' + screen.height,
    };
    // Remove undefined values
    Object.keys(meta).forEach(k => { if (!meta[k]) delete meta[k]; });
    return meta;
  }

  // State
  let isOpen = false;
  let sessionId = getCookie(settings.sessionKey) || localStorage.getItem(settings.sessionKey);
  let messages = [];
  let isStreaming = false;
  let aiResponseCount = 0; // Track AI responses for contact form trigger
  const contactFormKey = settings.sessionKey + '_contact_form';

  // Create styles
  const styles = document.createElement('style');
  styles.textContent = `
    .ai-chat-widget {
      --ai-primary: ${settings.primaryColor};
      --ai-primary-hover: ${adjustColor(settings.primaryColor, -15)};
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      font-size: 14px;
      line-height: 1.5;
      z-index: 999999;
      /* виджет всегда светлый: на сайте с color-scheme: dark поля ввода иначе темнеют */
      color-scheme: light;
    }

    .ai-chat-button {
      position: fixed !important;
      bottom: ${settings.buttonOffsetBottom}px !important;
      ${settings.position}: ${settings.buttonOffsetSide}px !important;
      width: ${settings.buttonSize}px !important;
      height: ${settings.buttonSize}px !important;
      border-radius: 50% !important;
      background: var(--ai-primary) !important;
      border: none !important;
      cursor: pointer !important;
      box-shadow: 0 4px 20px rgba(0,0,0,0.25) !important;
      transition: transform 0.2s, background 0.2s;
      display: flex !important;
      align-items: center !important;
      justify-content: center !important;
      z-index: 999999 !important;
      opacity: 1 !important;
      visibility: visible !important;
      pointer-events: auto !important;
    }

    .ai-chat-button:hover {
      transform: scale(1.05);
      background: var(--ai-primary-hover);
    }

    .ai-chat-button svg {
      width: ${Math.round(settings.buttonSize * 0.47)}px;
      height: ${Math.round(settings.buttonSize * 0.47)}px;
      fill: white;
    }

    .ai-chat-button.has-unread::after {
      content: '';
      position: absolute;
      top: 0;
      right: 0;
      width: 16px;
      height: 16px;
      background: #ef4444;
      border-radius: 50%;
      border: 3px solid white;
    }

    .ai-chat-window {
      position: fixed;
      bottom: ${settings.buttonOffsetBottom + settings.buttonSize + 10}px;
      ${settings.position}: ${settings.buttonOffsetSide}px;
      width: 380px;
      max-width: calc(100vw - 40px);
      height: 680px;
      max-height: calc(100vh - 90px);
      background: white;
      border-radius: 16px;
      box-shadow: 0 10px 40px rgba(0,0,0,0.2);
      display: none;
      flex-direction: column;
      overflow: hidden;
      z-index: 999999;
    }

    .ai-chat-window.open {
      display: flex;
      animation: ai-slide-up 0.3s ease-out;
    }

    @keyframes ai-slide-up {
      from {
        opacity: 0;
        transform: translateY(20px);
      }
      to {
        opacity: 1;
        transform: translateY(0);
      }
    }

    .ai-chat-header {
      background: var(--ai-primary);
      color: white;
      padding: 6px 14px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }

    .ai-chat-header-title {
      font-weight: 600;
      font-size: 16px;
      display: flex;
      align-items: center;
      gap: 10px;
    }

    .ai-chat-header-title::before {
      content: '';
      width: 10px;
      height: 10px;
      background: #22c55e;
      border-radius: 50%;
    }

    .ai-chat-close {
      background: none;
      border: none;
      color: white;
      cursor: pointer;
      padding: 4px;
      opacity: 0.8;
      transition: opacity 0.2s;
    }

    .ai-chat-close:hover {
      opacity: 1;
    }

    .ai-chat-close svg {
      width: 20px;
      height: 20px;
    }

    .ai-chat-messages {
      flex: 1;
      overflow-y: auto;
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 12px;
      background: #f9fafb;
    }

    .ai-chat-message {
      max-width: 85%;
      padding: 10px 14px;
      border-radius: 12px;
      word-wrap: break-word;
      white-space: pre-wrap;
    }

    .ai-chat-message.user {
      align-self: flex-end;
      background: var(--ai-primary);
      color: white;
      border-bottom-right-radius: 4px;
    }

    .ai-chat-message.assistant {
      align-self: flex-start;
      background: white;
      color: #1f2937;
      border-bottom-left-radius: 4px;
      box-shadow: 0 1px 3px rgba(0,0,0,0.1);
    }

    .ai-chat-message.typing {
      display: flex;
      align-items: center;
      gap: 4px;
      padding: 12px 16px;
    }

    .ai-chat-message.typing .ai-typing-text {
      font-size: 13px;
      font-style: normal;
      color: #6b7280;
      margin-right: 6px;
    }

    .ai-chat-message.typing span {
      width: 8px;
      height: 8px;
      background: #9ca3af;
      border-radius: 50%;
      animation: ai-typing 1s infinite;
    }

    .ai-chat-message.typing span:nth-child(2) {
      animation-delay: 0.2s;
    }

    .ai-chat-message.typing span:nth-child(3) {
      animation-delay: 0.4s;
    }

    @keyframes ai-typing {
      0%, 100% { opacity: 0.4; transform: scale(1); }
      50% { opacity: 1; transform: scale(1.1); }
    }

    .ai-chat-input-area {
      padding: 6px 10px;
      background: white;
      border-top: 1px solid #e5e7eb;
      display: flex;
      gap: 10px;
    }

    .ai-chat-input {
      flex: 1;
      padding: 10px 14px;
      border: 1px solid #e5e7eb;
      border-radius: 24px;
      outline: none;
      font-size: 14px;
      color: #1f2937;
      background: white;
      resize: none;
      max-height: 100px;
      font-family: inherit;
    }

    .ai-chat-input::placeholder {
      color: ${settings.placeholderColor || '#9ca3af'};
      ${settings.placeholderFont ? `font-family: '${settings.placeholderFont}', sans-serif;` : ''}
    }

    .ai-chat-input:focus {
      border-color: var(--ai-primary);
    }

    .ai-chat-send {
      width: 40px;
      height: 40px;
      border-radius: 50%;
      background: var(--ai-primary);
      border: none;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      transition: background 0.2s, transform 0.1s;
    }

    .ai-chat-send:hover:not(:disabled) {
      background: var(--ai-primary-hover);
    }

    .ai-chat-send:active:not(:disabled) {
      transform: scale(0.95);
    }

    .ai-chat-send:disabled {
      opacity: 0.5;
      cursor: not-allowed;
    }

    .ai-chat-send svg {
      width: 18px;
      height: 18px;
      fill: white;
    }

    .ai-chat-error {
      background: #fef2f2;
      color: #dc2626;
      padding: 8px 12px;
      border-radius: 8px;
      font-size: 13px;
      text-align: center;
    }

    .ai-chat-error.ai-chat-busy {
      background: #fffbeb;
      color: #92400e;
    }

    .ai-chat-powered {
      text-align: center;
      padding: 4px;
      font-size: 11px;
      color: #9ca3af;
      background: white;
    }

    .ai-chat-powered a {
      color: var(--ai-primary);
      text-decoration: none;
    }

    .ai-chat-contact-form {
      align-self: flex-start;
      background: white;
      border: 1px solid #e5e7eb;
      border-radius: 12px;
      padding: 14px;
      max-width: 90%;
      box-shadow: 0 1px 3px rgba(0,0,0,0.1);
    }

    .ai-chat-contact-form p {
      margin: 0 0 10px 0;
      font-size: 13px;
      color: #374151;
      font-weight: 500;
    }

    .ai-chat-contact-form input {
      display: block;
      width: 100%;
      padding: 7px 10px;
      margin-bottom: 8px;
      border: 1px solid #d1d5db;
      border-radius: 8px;
      min-height: 0;
      font-size: 13px;
      font-family: inherit;
      color: #1f2937;
      background: white;
      outline: none;
      box-sizing: border-box;
    }

    .ai-chat-contact-form input:focus {
      border-color: var(--ai-primary);
    }

    .ai-chat-contact-form .ai-cf-buttons {
      display: flex;
      gap: 8px;
    }

    .ai-chat-contact-form .ai-cf-submit {
      flex: 1;
      padding: 7px 12px;
      background: var(--ai-primary);
      color: white;
      border: none;
      border-radius: 8px;
      cursor: pointer;
      font-size: 13px;
      font-family: inherit;
    }

    .ai-chat-contact-form .ai-cf-submit:disabled {
      opacity: 0.5;
      cursor: not-allowed;
    }

    .ai-chat-contact-form .ai-cf-skip {
      padding: 7px 12px;
      background: #f3f4f6;
      color: #6b7280;
      border: none;
      border-radius: 8px;
      cursor: pointer;
      font-size: 13px;
      font-family: inherit;
    }

    .ai-chat-contact-form .ai-cf-error {
      color: #dc2626;
      font-size: 12px;
      margin-bottom: 6px;
    }

    .ai-chat-contact-form .ai-cf-success {
      color: #059669;
      font-size: 13px;
      text-align: center;
      padding: 8px 0;
    }

    @media (max-width: 480px) {
      .ai-chat-window {
        bottom: 0;
        ${settings.position}: 0;
        width: 100%;
        max-width: 100%;
        height: 100%;
        max-height: 100%;
        border-radius: 0;
      }

      .ai-chat-button {
        bottom: ${Math.min(settings.buttonOffsetBottom, 15)}px;
        ${settings.position}: ${Math.min(settings.buttonOffsetSide, 15)}px;
      }
    }
  `;
  document.head.appendChild(styles);

  // Create widget HTML
  const widget = document.createElement('div');
  widget.className = 'ai-chat-widget';
  widget.innerHTML = `
    <button class="ai-chat-button" aria-label="Open chat">
      ${BUTTON_ICONS[settings.buttonIcon] || BUTTON_ICONS.chat}
    </button>
    <div class="ai-chat-window">
      <div class="ai-chat-header">
        <span class="ai-chat-header-title">${escapeHtml(settings.title)}</span>
        <button class="ai-chat-close" aria-label="Close chat">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M18 6L6 18M6 6l12 12"/>
          </svg>
        </button>
      </div>
      <div class="ai-chat-messages" id="ai-chat-messages"></div>
      <div class="ai-chat-input-area">
        <textarea class="ai-chat-input" placeholder="${escapeHtml(settings.placeholder)}" rows="1"></textarea>
        <button class="ai-chat-send" aria-label="Send message">
          <svg viewBox="0 0 24 24"><path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z"/></svg>
        </button>
      </div>
      <div class="ai-chat-powered">
        <a href="${poweredBy.url}" target="_blank" rel="noopener">${poweredBy.text}</a>
      </div>
    </div>
  `;
  document.body.appendChild(widget);

  // Elements
  const button = widget.querySelector('.ai-chat-button');
  const window_ = widget.querySelector('.ai-chat-window');
  const closeBtn = widget.querySelector('.ai-chat-close');
  const messagesEl = widget.querySelector('#ai-chat-messages');
  const input = widget.querySelector('.ai-chat-input');
  const sendBtn = widget.querySelector('.ai-chat-send');

  // Event handlers
  button.addEventListener('click', toggleChat);
  closeBtn.addEventListener('click', toggleChat);
  sendBtn.addEventListener('click', sendMessage);
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });

  // Auto-resize input
  input.addEventListener('input', () => {
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight, 100) + 'px';
  });

  let historyLoaded = false;
  // Cache for preloaded history (fetched on page load, rendered on open)
  let pendingHistory = null;
  // Ids of messages already on screen (or waiting in pendingHistory)
  const seenIds = new Set();

  async function preloadHistory() {
    if (historyLoaded || !sessionId) return;
    historyLoaded = true;

    try {
      const res = await fetch(`${settings.apiUrl}/widget/chat/session/${sessionId}`);
      if (res.ok) {
        const data = await res.json();
        const history = data.session && data.session.messages;
        if (history && history.length > 0) {
          pendingHistory = history;
          history.forEach(m => seenIds.add(m.id));
          // Count existing AI responses for contact form trigger
          aiResponseCount = history.filter(m => m.role === 'assistant').length;
          return;
        }
      } else if (res.status === 404) {
        // Stale session — clear and start fresh
        sessionId = null;
        deleteCookie(settings.sessionKey);
        localStorage.removeItem(settings.sessionKey);
        sessionStorage.removeItem(settings.sessionKey + '_open');
      }
    } catch (e) {
      // Network error — allow retry on next open
      historyLoaded = false;
    }
  }

  function renderHistory() {
    if (messages.length > 0) return; // Already rendered
    addMessage('assistant', settings.greeting);
    if (pendingHistory) {
      for (const msg of pendingHistory) {
        if (msg.role === 'user' || msg.role === 'assistant') {
          addMessage(msg.role, msg.content);
        }
      }
      pendingHistory = null;
    }
  }

  function toggleChat() {
    isOpen = !isOpen;
    window_.classList.toggle('open', isOpen);
    button.classList.remove('has-unread');
    // Remember open/closed state across page navigations
    if (isOpen) {
      sessionStorage.setItem(settings.sessionKey + '_open', '1');
    } else {
      sessionStorage.removeItem(settings.sessionKey + '_open');
    }

    if (isOpen && messages.length === 0) {
      renderHistory();
    }
  }

  // Preload history immediately on page load
  const historyReady = preloadHistory();

  // Auto-open if chat was open before page navigation
  if (sessionStorage.getItem(settings.sessionKey + '_open') === '1') {
    historyReady.then(() => {
      isOpen = true;
      window_.classList.toggle('open', true);
      renderHistory();
    });
  }

  // Messages that arrive on their own — a manager approved an offer, say — are
  // not part of any stream. Ask for them while the visitor is around: the tab is
  // visible and they wrote something during the last two hours.
  const PUSH_POLL_MS = 20000;
  const PUSH_WINDOW_MS = 2 * 60 * 60 * 1000;
  const lastSentKey = settings.sessionKey + '_last_sent';
  let pushUnsupported = false;

  async function checkPushed() {
    if (pushUnsupported || !sessionId || isStreaming || document.hidden) return;
    const lastSent = Number(sessionStorage.getItem(lastSentKey) || 0);
    if (Date.now() - lastSent > PUSH_WINDOW_MS) return;
    const asked = sessionId;
    try {
      const res = await fetch(`${settings.apiUrl}/widget/chat/session/${asked}/pushed`);
      if (res.status === 404) pushUnsupported = true; // older backend
      if (!res.ok) return;
      const data = await res.json();
      // The visitor may have sent a message or reset the chat meanwhile
      if (isStreaming || sessionId !== asked) return;
      for (const msg of data.messages || []) {
        if (seenIds.has(msg.id)) continue;
        seenIds.add(msg.id);
        if (messages.length === 0) {
          // The chat has not been opened on this page yet
          (pendingHistory = pendingHistory || []).push({ role: 'assistant', content: msg.content });
        } else {
          addMessage('assistant', msg.content);
        }
        if (!isOpen) button.classList.add('has-unread');
      }
    } catch (e) {
      // Network error — the next tick tries again
    }
  }
  setInterval(checkPushed, PUSH_POLL_MS);
  document.addEventListener('visibilitychange', checkPushed);

  // Plain text with clickable http(s) links. Built from DOM nodes, never innerHTML:
  // the text comes from a model and from other people.
  function renderText(el, text) {
    el.textContent = '';
    let last = 0;
    for (const match of text.matchAll(/https?:\/\/[^\s<>"'«»]+/g)) {
      const url = match[0].replace(/[.,;:!?)\]*]+$/, '');
      el.appendChild(document.createTextNode(text.slice(last, match.index)));
      const link = document.createElement('a');
      link.href = url;
      link.textContent = url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      link.style.cssText = 'color: inherit; text-decoration: underline; word-break: break-all;';
      el.appendChild(link);
      last = match.index + url.length;
    }
    el.appendChild(document.createTextNode(text.slice(last)));
  }

  function addMessage(role, content, isTemp = false) {
    if (!isTemp) {
      messages.push({ role, content });
    }

    const messageEl = document.createElement('div');
    messageEl.className = `ai-chat-message ${role}`;

    if (content === '...') {
      messageEl.classList.add('typing');
      messageEl.innerHTML =
        '<em class="ai-typing-text">печатает ответ</em><span></span><span></span><span></span>';
    } else {
      renderText(messageEl, content);
    }

    if (isTemp) {
      messageEl.id = 'ai-chat-typing';
    }

    messagesEl.appendChild(messageEl);
    messagesEl.scrollTop = messagesEl.scrollHeight;

    return messageEl;
  }

  function removeTyping() {
    const typing = document.getElementById('ai-chat-typing');
    if (typing) typing.remove();
  }

  // Contact form: show after 2nd AI response, unless already shown/submitted/skipped
  function shouldShowContactForm() {
    const state = sessionStorage.getItem(contactFormKey);
    // Already submitted, skipped, or shown
    if (state) return false;
    // Show after 2nd AI response
    return aiResponseCount >= 2;
  }

  function showContactForm() {
    if (!shouldShowContactForm()) return;
    sessionStorage.setItem(contactFormKey, 'shown');

    const formEl = document.createElement('div');
    formEl.className = 'ai-chat-contact-form';
    formEl.innerHTML = `
      <p>Оставьте контакты, чтобы мы могли с вами связаться</p>
      <input type="text" class="ai-cf-name" placeholder="Ваше имя *" />
      <input type="tel" class="ai-cf-phone" placeholder="Телефон" />
      <input type="email" class="ai-cf-email" placeholder="Email" />
      <div class="ai-cf-error" style="display:none"></div>
      <div class="ai-cf-buttons">
        <button class="ai-cf-submit">Отправить</button>
        <button class="ai-cf-skip">Пропустить</button>
      </div>
    `;

    messagesEl.appendChild(formEl);
    messagesEl.scrollTop = messagesEl.scrollHeight;

    const nameInput = formEl.querySelector('.ai-cf-name');
    const phoneInput = formEl.querySelector('.ai-cf-phone');
    const emailInput = formEl.querySelector('.ai-cf-email');
    const errorDiv = formEl.querySelector('.ai-cf-error');
    const submitBtn = formEl.querySelector('.ai-cf-submit');
    const skipBtn = formEl.querySelector('.ai-cf-skip');

    submitBtn.addEventListener('click', async () => {
      const name = nameInput.value.trim();
      const phone = phoneInput.value.trim();
      const email = emailInput.value.trim();

      // Validate
      if (!name) {
        errorDiv.textContent = 'Укажите имя';
        errorDiv.style.display = 'block';
        return;
      }
      if (!phone && !email) {
        errorDiv.textContent = 'Укажите телефон или email';
        errorDiv.style.display = 'block';
        return;
      }
      errorDiv.style.display = 'none';
      submitBtn.disabled = true;

      try {
        await fetch(`${settings.apiUrl}/widget/chat/session/${sessionId}/contacts`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name, phone, email })
        });
        sessionStorage.setItem(contactFormKey, 'submitted');
        formEl.innerHTML = '<div class="ai-cf-success">Спасибо! Мы свяжемся с вами.</div>';
        setTimeout(() => formEl.remove(), 3000);
      } catch (e) {
        errorDiv.textContent = 'Ошибка отправки. Попробуйте ещё раз.';
        errorDiv.style.display = 'block';
        submitBtn.disabled = false;
      }
    });

    skipBtn.addEventListener('click', () => {
      sessionStorage.setItem(contactFormKey, 'skipped');
      formEl.remove();
    });
  }

  async function sendMessage() {
    const content = input.value.trim();
    if (!content || isStreaming) return;

    input.value = '';
    input.style.height = 'auto';
    addMessage('user', content);
    sessionStorage.setItem(lastSentKey, String(Date.now()));

    isStreaming = true;
    sendBtn.disabled = true;
    addMessage('assistant', '...', true);

    try {
      // Build headers with auth token if available
      const hdrs = { 'Content-Type': 'application/json' };
      const jwt = localStorage.getItem('admin_token');
      if (jwt) hdrs['Authorization'] = 'Bearer ' + jwt;

      // Create session if needed
      if (!sessionId) {
        const body = {};
        if (settings.instanceId) {
          body.source = 'widget';
          body.source_id = settings.instanceId;
        }
        // Collect visitor metadata for CRM lead creation
        body.metadata = collectMetadata();

        // Use public widget endpoint if no JWT, else use admin endpoint
        const createUrl = jwt
          ? `${settings.apiUrl}/admin/chat/sessions`
          : `${settings.apiUrl}/widget/chat/session`;
        const sessionRes = await fetchOrBusy(createUrl, {
          method: 'POST',
          headers: hdrs,
          body: JSON.stringify(body)
        });
        checkStatus(sessionRes);
        // Прокси при упавшем бэкенде отдаёт HTML-страницу ошибки, а не JSON
        const sessionData = await sessionRes.json().catch(() => null);
        if (!sessionData || !sessionData.session) throw new Error('BUSY');
        sessionId = sessionData.session.id;
        setCookie(settings.sessionKey, sessionId, SESSION_TTL_DAYS);
        localStorage.setItem(settings.sessionKey, sessionId);
      }

      // Stream response
      const streamBody = { content };
      if (settings.instanceId) {
        streamBody.widget_instance_id = settings.instanceId;
      }
      // Use public widget endpoint if no JWT
      const streamUrl = jwt
        ? `${settings.apiUrl}/admin/chat/sessions/${sessionId}/stream`
        : `${settings.apiUrl}/widget/chat/session/${sessionId}/stream`;
      const response = await fetchOrBusy(streamUrl, {
        method: 'POST',
        headers: hdrs,
        body: JSON.stringify(streamBody)
      });
      checkStatus(response);

      removeTyping();

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let assistantContent = '';
      let messageEl = null;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        const chunk = decoder.decode(value);
        const lines = chunk.split('\n');

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            let data;
            try {
              data = JSON.parse(line.slice(6));
            } catch (e) {
              continue; // неполный чанк
            }
            // Ошибка модели посреди потока: раньше её глотал catch разбора JSON,
            // и посетитель оставался без ответа и без объяснения
            if (data.type === 'error') throw new Error('BUSY');

            if (data.type === 'chunk' && data.content) {
              assistantContent += data.content;

              if (!messageEl) {
                messageEl = addMessage('assistant', assistantContent);
                messages.pop(); // Remove empty message added by addMessage
              } else {
                renderText(messageEl, assistantContent);
              }
              messagesEl.scrollTop = messagesEl.scrollHeight;
            } else if (data.type === 'done' || data.type === 'assistant_message') {
              if (assistantContent) {
                messages.push({ role: 'assistant', content: assistantContent });
                aiResponseCount++;
                // Show contact form after 2nd AI response
                showContactForm();
              }
            }
          }
        }
      }

      // Поток закрылся, не дав ни слова, — модель не ответила
      if (!assistantContent) throw new Error('BUSY');

    } catch (error) {
      console.error('AI Chat error:', error);
      removeTyping();

      const errorEl = document.createElement('div');
      errorEl.className = 'ai-chat-error';
      const busy = error.message === 'BUSY';
      if (error.message === 'RATE_LIMIT') {
        errorEl.textContent = 'Превышен лимит сообщений. Пожалуйста, попробуйте позже.';
      } else if (busy) {
        errorEl.className = 'ai-chat-error ai-chat-busy';
        errorEl.textContent =
          'Ассистент сейчас перегружен запросами — все мощности заняты. ' +
          'Подождите минуту и отправьте сообщение ещё раз.';
      } else {
        errorEl.textContent = 'Не удалось отправить сообщение. Попробуйте позже.';
      }
      messagesEl.appendChild(errorEl);
      messagesEl.scrollTop = messagesEl.scrollHeight;

      // Вернуть текст в поле, чтобы не набирать заново
      if (!input.value) input.value = content;

      setTimeout(() => errorEl.remove(), busy ? 10000 : 5000);

      // Clear invalid session on auth/not-found errors
      if (error.message.includes('404') || error.message.includes('401') || error.message.includes('Session')) {
        sessionId = null;
        deleteCookie(settings.sessionKey);
        localStorage.removeItem(settings.sessionKey);
      }
    } finally {
      isStreaming = false;
      sendBtn.disabled = false;
    }
  }

  // Сеть упала или прокси не достучался до бэкенда (туннель лёг) —
  // для посетителя это «ассистент занят», как очередь на бесплатных тарифах
  async function fetchOrBusy(url, opts) {
    try {
      return await fetch(url, opts);
    } catch (e) {
      throw new Error('BUSY');
    }
  }

  function checkStatus(res) {
    if (res.ok) return;
    if (res.status === 429) throw new Error('RATE_LIMIT');
    if (res.status >= 500) throw new Error('BUSY');
    throw new Error(`HTTP ${res.status}`);
  }

  // Helpers
  function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  }

  function adjustColor(color, percent) {
    const num = parseInt(color.replace('#', ''), 16);
    const amt = Math.round(2.55 * percent);
    const R = Math.max(0, Math.min(255, (num >> 16) + amt));
    const G = Math.max(0, Math.min(255, ((num >> 8) & 0x00FF) + amt));
    const B = Math.max(0, Math.min(255, (num & 0x0000FF) + amt));
    return '#' + (0x1000000 + R * 0x10000 + G * 0x100 + B).toString(16).slice(1);
  }

  // Cookie helpers for cross-origin session persistence
  const SESSION_TTL_DAYS = 30;

  function setCookie(name, value, days) {
    const expires = new Date(Date.now() + days * 864e5).toUTCString();
    document.cookie = name + '=' + encodeURIComponent(value) + ';expires=' + expires + ';path=/;SameSite=None;Secure';
  }

  function getCookie(name) {
    const match = document.cookie.match(new RegExp('(?:^|; )' + name.replace(/([.$?*|{}()[\]\\/+^])/g, '\\$1') + '=([^;]*)'));
    return match ? decodeURIComponent(match[1]) : null;
  }

  function deleteCookie(name) {
    document.cookie = name + '=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/;SameSite=None;Secure';
  }

  // Expose API
  window.aiChat = {
    open: () => { if (!isOpen) toggleChat(); },
    close: () => { if (isOpen) toggleChat(); },
    clearSession: () => {
      sessionId = null;
      messages = [];
      historyLoaded = false;
      pendingHistory = null;
      seenIds.clear();
      aiResponseCount = 0;
      deleteCookie(settings.sessionKey);
      localStorage.removeItem(settings.sessionKey);
      sessionStorage.removeItem(settings.sessionKey + '_open');
      sessionStorage.removeItem(contactFormKey);
      messagesEl.innerHTML = '';
    }
  };

})();
