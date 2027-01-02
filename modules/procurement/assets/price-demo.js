/* «КП по моему прайсу»: a tab on the left edge and a panel that slides out from it.
   The visitor drops a price list and sees a quote made of their own goods; no person takes part.

   <script defer src="/widget/price-demo.js"></script>

   Opens from the tab, from any [data-price-demo] element, from links to #price-demo and from
   that hash in the address. Without the script such links just lead to the lead form.
   Lives in a shadow root; colours come from the page's --pri, --card, --ink… if it has them.
   Tells the page what happened with the «price-demo» event on window (detail: open | file | ask |
   pdf | lead) — the landing turns them into Metrika goals. */
(() => {
'use strict';
if (window.__priceDemo || location.protocol === 'file:') return;
window.__priceDemo = true;

const API = new URL('/widget/', document.currentScript ? document.currentScript.src : location.href).href;
const LANG = ({ en: 'en', kk: 'kk' })[(document.documentElement.lang || 'ru').slice(0, 2)] || 'ru';
const MAX_MB = 5;
const SLOT = 's24_price_demo';

const T = {
ru: {
  tab: 'КП по моему прайсу', title: 'КП по вашему прайсу', close: 'Закрыть',
  lead: 'Загрузите прайс — через несколько секунд увидите предложение на своих товарах. Без регистрации и звонков.',
  drop: 'Перетащите прайс сюда', pick: 'Выбрать файл', formats: 'XLSX, XLS или CSV, до 5 МБ. Хватит и 20 позиций',
  paste: 'Вставить строки текстом', paste_ph: 'Стол письменный — 8 500\nКресло офисное — 12 900', paste_go: 'Собрать КП',
  cur: 'Валюта', sample: 'Нет прайса под рукой? Показать на примере',
  trust: 'Закупочные цены не нужны. Прайс видим только мы, храним не дольше 7 дней. Удалить его можно сразу.',
  model: 'По умолчанию запросы читает Qwen4 на нашем компьютере. Если он выключен — облачный Claude. Модель видит названия товаров, но не цены.',
  s1: 'Читаем прайс', s2: 'Создаём каталог', s3: 'Собираем КП',
  cols: 'Покажите, где что', cols_unknown: 'Не уверены, в какой колонке цена. Выберите — и продолжим.',
  cols_purchase: 'Похоже, в файле закупочная цена. Её увидел бы клиент, поэтому сами мы её не берём. Выберите колонку с ценой продажи.',
  cols_no_price: 'В этой колонке не нашлось цен. Выберите другую.',
  c_name: 'Наименование', c_price: 'Цена для клиента', c_n: 'Колонка', go: 'Продолжить', back: 'Другой файл',
  ready: n => `Каталог готов: позиций — ${n}`, noprice: n => `без цены — ${n}, в КП они не попадут`, trunc: 'взяли первые 300',
  hi: 'Здравствуйте! Нужны:', bye: 'Пришлите КП, пожалуйста.', client: 'Клиент', bot: 'Секретарь', made: 'Запрос составлен из ваших товаров',
  kp: 'Коммерческое предложение', total: 'Итого', pcs: '×', pdf: 'Скачать PDF',
  none: 'Ничего не подобрал с уверенностью, поэтому КП пустое: чужих товаров и цен секретарь не подставляет.',
  miss: 'Не вошло — решит менеджер:', check: 'Уточнить количество или срок:', note: 'В работе черновик сначала видит менеджер: отправить, изменить или отменить.',
  ask: 'Напишите как ваш клиент', ask_ph: 'Например: кресло офисное — 4 шт', send: 'Отправить',
  chip: 'Спросить то, чего нет в прайсе', chip_q: 'Нужен вертолёт — 1 шт', think: 'Ищу в вашем прайсе…',
  cta: 'Хочу так же в WhatsApp и Telegram', cta_p: 'Ставим за один рабочий день — 5 000 ₽. Прайс уже загружен, повторно присылать не нужно.',
  name: 'Имя', contact: 'Телефон или @Telegram', c1: 'Я даю', c2: 'согласие на обработку персональных данных',
  lead_go: 'Оставить заявку', lead_ok: 'Заявка у нас. Ответим в течение рабочего дня.', need: 'Укажите имя и контакт', nocons: 'Нужно согласие на обработку данных',
  again: 'Загрузить другой прайс', del: 'Удалить мой прайс', deled: 'Прайс удалён.',
  e_net: 'Сервер не ответил. Попробуйте ещё раз или пришлите прайс в Telegram: @shaerware', e_big: 'Файл больше 5 МБ. Пришлите часть прайса — хватит и 20 позиций.',
  photo: 'Прайс на фото или в PDF? Пришлите в', or: 'или', stock: { yes: 'В наличии', ask: 'Срок уточняется', days: n => `${n} дн.` },
},
en: {
  tab: 'Quote from my price list', title: 'A quote from your price list', close: 'Close',
  lead: 'Upload a price list and see a quote with your own goods in a few seconds. No sign-up, no calls.',
  drop: 'Drop your price list here', pick: 'Choose a file', formats: 'XLSX, XLS or CSV, up to 5 MB. 20 items are enough',
  paste: 'Paste lines as text', paste_ph: 'Writing desk — 8500\nOffice chair — 12900', paste_go: 'Make a quote',
  cur: 'Currency', sample: 'No price list at hand? Show an example',
  trust: 'No purchase prices needed. Only we can see the list, and we keep it for 7 days at most. You can delete it right away.',
  model: 'By default requests are read by Qwen4 on our own computer. When it is off, by Claude in the cloud. The model sees product names, not prices.',
  s1: 'Reading the price list', s2: 'Creating a catalog', s3: 'Making the quote',
  cols: 'Show us what is where', cols_unknown: 'We are not sure which column is the price. Choose it and we will go on.',
  cols_purchase: 'This looks like a purchase price. A client would see it, so we never take it on our own. Choose the selling price column.',
  cols_no_price: 'There are no prices in this column. Choose another one.',
  c_name: 'Item name', c_price: 'Price for the client', c_n: 'Column', go: 'Continue', back: 'Another file',
  ready: n => `Catalog ready, items: ${n}`, noprice: n => `without a price: ${n}, they will not be quoted`, trunc: 'the first 300 taken',
  hi: 'Hello! I need:', bye: 'Please send a quote.', client: 'Client', bot: 'Secretary', made: 'This request is made of your goods',
  kp: 'Quote', total: 'Total', pcs: '×', pdf: 'Download PDF (in Russian)',
  none: 'Nothing matched with certainty, so the quote is empty: the secretary never makes up goods or prices.',
  miss: 'Left out, a manager decides:', check: 'Confirm the quantity or delivery time:', note: 'In real work a manager sees the draft first: send, edit or cancel.',
  ask: 'Write as your client would', ask_ph: 'For example: office chair — 4 pcs', send: 'Send',
  chip: 'Ask for something you don’t sell', chip_q: 'I need a helicopter — 1 pcs', think: 'Searching your price list…',
  cta: 'I want this in WhatsApp and Telegram', cta_p: 'Installed in one working day for 5,000 ₽. Your price list is already here, no need to send it again.',
  name: 'Name', contact: 'Phone or @Telegram', c1: 'I give', c2: 'consent to personal data processing',
  lead_go: 'Send request', lead_ok: 'We have your request and will reply within one working day.', need: 'Enter your name and contact', nocons: 'Consent to data processing is required',
  again: 'Upload another price list', del: 'Delete my price list', deled: 'The price list is deleted.',
  e_net: 'The server did not answer. Try again or send the price list on Telegram: @shaerware', e_big: 'The file is over 5 MB. Send a part of it: 20 items are enough.',
  photo: 'Only a photo or a PDF? Send it on', or: 'or', stock: { yes: 'In stock', ask: 'Delivery time to be confirmed', days: n => `${n} days` },
  err: { file: 'We could not read this file. XLSX, XLS and CSV work.', empty: 'There is no table with data in the file.', format: 'No prices found. One item per line: “Name — price”.', limit: 'Too many attempts for today. Write to us and we will show it ourselves.', gone: 'The price list is already deleted. Upload it again.', no_items: 'Write what you need and how many: “Writing desk — 3 pcs”.', columns: 'Choose two different columns.', busy: 'The service is busy. Try again in a minute.' },
},
kk: {
  tab: 'Менің прайсым бойынша КҰ', title: 'Прайсыңыз бойынша КҰ', close: 'Жабу',
  lead: 'Прайсты жүктеңіз — бірнеше секундта өз тауарларыңызбен ұсынысты көресіз. Тіркелусіз және қоңыраусыз.',
  drop: 'Прайсты осында сүйреңіз', pick: 'Файлды таңдау', formats: 'XLSX, XLS немесе CSV, 5 МБ дейін. 20 позиция жеткілікті',
  paste: 'Жолдарды мәтінмен қою', paste_ph: 'Жазу үстелі — 45 000\nКеңсе креслосы — 69 000', paste_go: 'КҰ жинау',
  cur: 'Валюта', sample: 'Прайс қолыңызда жоқ па? Мысалмен көрсету',
  trust: 'Сатып алу бағалары керек емес. Прайсты тек біз көреміз, 7 күннен артық сақтамаймыз. Оны бірден жоюға болады.',
  model: 'Әдепкіде сұрауларды өз компьютеріміздегі Qwen4 оқиды. Ол өшірулі болса — бұлттық Claude. Модель тауар атауларын көреді, бағаларды көрмейді.',
  s1: 'Прайсты оқып жатырмыз', s2: 'Каталог жасап жатырмыз', s3: 'КҰ жинап жатырмыз',
  cols: 'Қай баған не екенін көрсетіңіз', cols_unknown: 'Баға қай бағанда екеніне сенімді емеспіз. Таңдаңыз — жалғастырамыз.',
  cols_purchase: 'Бұл сатып алу бағасына ұқсайды. Оны клиент көрер еді, сондықтан өзіміз алмаймыз. Сату бағасы бар бағанды таңдаңыз.',
  cols_no_price: 'Бұл бағанда баға табылмады. Басқасын таңдаңыз.',
  c_name: 'Атауы', c_price: 'Клиентке арналған баға', c_n: 'Баған', go: 'Жалғастыру', back: 'Басқа файл',
  ready: n => `Каталог дайын, позиция саны: ${n}`, noprice: n => `бағасыз: ${n}, олар КҰ-ға кірмейді`, trunc: 'алғашқы 300 алынды',
  hi: 'Сәлеметсіз бе! Керегі:', bye: 'КҰ жіберіңізші.', client: 'Клиент', bot: 'Хатшы', made: 'Сұрау өз тауарларыңыздан құралды',
  kp: 'Коммерциялық ұсыныс', total: 'Барлығы', pcs: '×', pdf: 'PDF жүктеу (орысша)',
  none: 'Нақты сәйкестік табылмады, сондықтан КҰ бос: хатшы тауар мен бағаны ойдан шығармайды.',
  miss: 'Кірмеді — менеджер шешеді:', check: 'Санын немесе мерзімін нақтылау керек:', note: 'Жұмыста жобаны алдымен менеджер көреді: жіберу, өзгерту немесе бас тарту.',
  ask: 'Клиентіңіз сияқты жазыңыз', ask_ph: 'Мысалы: кеңсе креслосы — 4 дана', send: 'Жіберу',
  chip: 'Сізде жоқ нәрсені сұрау', chip_q: 'Тікұшақ — 1 дана', think: 'Прайсыңыздан іздеп жатырмын…',
  cta: 'WhatsApp пен Telegram-да осылай болсын', cta_p: 'Бір жұмыс күнінде орнатамыз — 5 000 ₽. Прайс жүктелген, қайта жіберудің қажеті жоқ.',
  name: 'Атыңыз', contact: 'Телефон немесе @Telegram', c1: 'Мен', c2: 'дербес деректерді өңдеуге келісім беремін',
  lead_go: 'Өтінім қалдыру', lead_ok: 'Өтінім бізде. Бір жұмыс күні ішінде жауап береміз.', need: 'Атыңыз бен байланысыңызды көрсетіңіз', nocons: 'Деректерді өңдеуге келісім қажет',
  again: 'Басқа прайс жүктеу', del: 'Прайсымды жою', deled: 'Прайс жойылды.',
  e_net: 'Сервер жауап бермеді. Қайталап көріңіз немесе прайсты Telegram-ға жіберіңіз: @shaerware', e_big: 'Файл 5 МБ-тан үлкен. Прайстың бір бөлігін жіберіңіз: 20 позиция жеткілікті.',
  photo: 'Прайс фотода немесе PDF-те ме? Жіберіңіз:', or: 'немесе', stock: { yes: 'Қолда бар', ask: 'Мерзімі нақтыланады', days: n => `${n} күн` },
  err: { file: 'Файлды оқи алмадық. XLSX, XLS және CSV жарайды.', empty: 'Файлда деректері бар кесте жоқ.', format: 'Баға табылмады. Әр жолға бір тауар: «Атауы — баға».', limit: 'Бүгінге әрекет тым көп. Бізге жазыңыз — өзіміз көрсетеміз.', gone: 'Прайс жойылған. Қайта жүктеңіз.', no_items: 'Не керек және қанша екенін жазыңыз: «Жазу үстелі — 3 дана».', columns: 'Екі түрлі бағанды таңдаңыз.', busy: 'Сервис бос емес. Бір минуттан кейін қайталаңыз.' },
},
};
const t = T[LANG];

const EXAMPLE = {
  ru: ['Стол письменный 120 см\t8500\t14', 'Стол письменный 140 см\t9900\t6', 'Кресло офисное Престиж\t12900\t25', 'Кресло руководителя кожаное\t24500\t4', 'Тумба выкатная белая\t4300\t18', 'Шкаф для документов\t15000\t7', 'Стеллаж металлический\t6200\t30', 'Стул для посетителей\t2400\t60', 'Лампа настольная светодиодная\t1900\t40', 'Доска магнитная 90х120\t3700\t11'],
  en: ['Writing desk 120 cm\t8500\t14', 'Writing desk 140 cm\t9900\t6', 'Office chair Prestige\t12900\t25', 'Executive leather chair\t24500\t4', 'Mobile pedestal white\t4300\t18', 'Filing cabinet\t15000\t7', 'Metal shelving\t6200\t30', 'Visitor chair\t2400\t60', 'Desk lamp LED\t1900\t40', 'Magnetic board 90x120\t3700\t11'],
  kk: ['Жазу үстелі 120 см\t45000\t14', 'Жазу үстелі 140 см\t52000\t6', 'Кеңсе креслосы Престиж\t69000\t25', 'Басшы креслосы былғары\t128000\t4', 'Жылжымалы тумба ақ\t23000\t18', 'Құжат шкафы\t79000\t7', 'Металл стеллаж\t33000\t30', 'Келушілер орындығы\t12500\t60', 'Үстел шамы\t9900\t40', 'Магнитті тақта 90х120\t19500\t11'],
}[LANG];

/* ── DOM helpers: text only through textContent, the file is the visitor's ── */
const h = (tag, props, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === false || v == null) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids.flat(Infinity).filter(x => x != null && x !== false));
  return el;
};
const icon = d => {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true');
  const p = document.createElementNS(s.namespaceURI, 'path'); p.setAttribute('d', d); s.append(p);
  return s;
};
const I = {
  doc: 'M14 3H6v18h12V7zM14 3v4h4M9 12h6M9 16h6', x: 'M6 6l12 12M18 6L6 18',
  up: 'M12 16V4M7 9l5-5 5 5M4 16v4h16v-4', send: 'M4 12l16-8-6 16-3-7z', ok: 'M5 12l5 5 9-11',
};
const fmt = n => Number(n).toLocaleString(LANG === 'en' ? 'en-US' : 'ru-RU', { maximumFractionDigits: 2 });
const tell = what => window.dispatchEvent(new CustomEvent('price-demo', { detail: what }));
const store = {
  get() { try { return sessionStorage.getItem(SLOT) } catch (e) { return null } },
  set(v) { try { v ? sessionStorage.setItem(SLOT, v) : sessionStorage.removeItem(SLOT) } catch (e) {} },
};

const CSS = `
:host{all:initial;--p:var(--pri,#2563eb);--p2:var(--pri2,#1d4ed8);--on:var(--onp,#fff);--c:var(--card,#fff);--b:var(--bg2,#f5f8fc);--i:var(--ink,#0f172a);--m:var(--mut,#5b6b82);--l:var(--line2,#cbd5e1);--hl:var(--hi,#e8f0ff)}
*{box-sizing:border-box}
.root{font:15px/1.5 Inter,Inter-fb,system-ui,sans-serif;color:var(--i)}
svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round;flex:none}
button,input,select,textarea{font:inherit;color:inherit}
button{cursor:pointer}
:focus-visible{outline:2px solid var(--p2);outline-offset:2px}
.tab{position:fixed;left:0;top:50%;z-index:7;transform:translateY(-50%) rotate(180deg);writing-mode:vertical-rl;display:flex;align-items:center;gap:8px;border:0;border-radius:10px 0 0 10px;padding:16px 7px;background:var(--p);color:var(--on);font-weight:600;font-size:14px;line-height:1.3;box-shadow:0 6px 24px rgba(0,0,0,.25);transition:padding .18s}
.tab svg{transform:rotate(90deg);width:18px;height:18px}
.tab:hover{padding-left:12px}
.tab[hidden]{display:none}
@media(max-width:1299px){.tab{padding:12px 3px;font-size:12px;gap:0}.tab svg{display:none}.tab:hover{padding-left:6px}}
@media(max-width:760px){.tab.has-bar{display:none}}
.veil{position:fixed;inset:0;z-index:2147483000;background:rgba(2,8,23,.55);opacity:0;visibility:hidden;transition:opacity .25s,visibility .25s}
.panel{position:fixed;inset:0 auto 0 0;z-index:2147483001;width:min(480px,100vw);height:100dvh;display:flex;flex-direction:column;background:var(--c);box-shadow:12px 0 48px rgba(0,0,0,.35);transform:translateX(-102%);visibility:hidden;transition:transform .28s cubic-bezier(.2,.8,.2,1),visibility .28s}
.on .veil{opacity:1;visibility:visible}.on .panel{transform:none;visibility:visible}
@media(prefers-reduced-motion:reduce){.panel,.veil,.tab{transition:none}.bar i,.dots i{animation:none!important}}
header{display:flex;align-items:center;gap:12px;padding:14px 12px 14px 20px;border-bottom:1px solid var(--l)}
header h2{flex:1}
h2{margin:0;font:700 19px/1.25 Manrope,Manrope-fb,Inter,sans-serif}
.ic{display:grid;place-items:center;width:44px;height:44px;border:0;border-radius:10px;background:none;color:var(--m)}
.ic:hover{background:var(--b);color:var(--i)}
.body{flex:1;overflow-y:auto;overscroll-behavior:contain;padding:18px 20px 24px;display:flex;flex-direction:column;gap:14px}
p{margin:0}.mut{color:var(--m);font-size:13.5px}
a{color:var(--p2)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:44px;padding:9px 18px;border:1px solid var(--l);border-radius:10px;background:none;font-weight:600;text-decoration:none;color:var(--i)}
.btn:hover{border-color:var(--p2)}
.btn.p{background:var(--p);border-color:var(--p);color:var(--on)}
.btn.w{width:100%}
.btn:disabled{opacity:.6;cursor:default}
.lnk{border:0;background:none;padding:6px 0;color:var(--p2);text-decoration:underline;text-underline-offset:3px;text-align:left}
.drop{display:flex;flex-direction:column;align-items:center;gap:10px;padding:28px 16px;border:2px dashed var(--l);border-radius:14px;background:var(--b);text-align:center}
.drop.over{border-color:var(--p2);background:var(--hl)}
.drop>svg{width:34px;height:34px;color:var(--p2)}
@media(hover:none){.drop .dd{display:none}}
label{display:block;font-size:13.5px;color:var(--m)}
input:not([type=checkbox]),select,textarea{display:block;width:100%;margin-top:4px;min-height:44px;padding:10px 12px;border:1px solid var(--l);border-radius:10px;background:var(--b);color:var(--i);font-size:16px}
textarea{resize:vertical;min-height:120px}
.row{display:flex;gap:10px;align-items:end;justify-content:space-between;flex-wrap:wrap}
.err{padding:10px 12px;border-radius:10px;border:1px solid #ef4444;background:rgba(239,68,68,.12)}
.steps{display:flex;flex-direction:column;gap:12px;padding:20px 0}
.steps div{display:flex;gap:10px;align-items:center;color:var(--m)}
.steps .now{color:var(--i);font-weight:600}.steps .done{color:var(--i)}
.steps svg{color:#22c55e;visibility:hidden}.steps .done svg{visibility:visible}
.bar{height:4px;border-radius:4px;background:var(--l);overflow:hidden}
.bar i{display:block;width:40%;height:100%;background:var(--p2);animation:run 1.2s ease-in-out infinite}
@keyframes run{from{transform:translateX(-100%)}to{transform:translateX(260%)}}
.stat{display:flex;gap:8px;padding:10px 12px;border-radius:10px;background:var(--hl);font-size:14px}
.stat svg{color:#22c55e}
.log{display:flex;flex-direction:column;gap:12px}
.who{font-size:12px;color:var(--m);margin-bottom:3px}
.me{align-self:flex-end;max-width:88%}.me .who{text-align:right}
.say{padding:10px 14px;border-radius:14px 14px 4px 14px;background:var(--p);color:var(--on);white-space:pre-line;overflow-wrap:anywhere}
.kp{border:1px solid var(--l);border-radius:14px 14px 14px 4px;padding:14px;background:var(--b)}
.kp b.t{display:block;font:700 15px Manrope,Manrope-fb,Inter,sans-serif;margin-bottom:8px}
.it{display:grid;grid-template-columns:1fr auto;gap:2px 12px;padding:8px 0;border-top:1px solid var(--l)}
.it span{overflow-wrap:anywhere}.it .n{text-align:right;white-space:nowrap;font-weight:600}
.sum{display:flex;justify-content:space-between;padding-top:10px;border-top:2px solid var(--i);font-weight:700;font-size:17px}
.miss{margin-top:10px;padding:10px 12px;border-radius:10px;border:1px solid #f59e0b;background:rgba(245,158,11,.12);font-size:14px}
.miss ul{margin:4px 0 0;padding-left:18px;overflow-wrap:anywhere}
.dots i{display:inline-block;width:6px;height:6px;margin-right:4px;border-radius:50%;background:var(--m);animation:dot 1s infinite alternate}
.dots i:nth-child(2){animation-delay:.2s}.dots i:nth-child(3){animation-delay:.4s}
@keyframes dot{from{opacity:.25}to{opacity:1}}
.chip{border:1px solid var(--l);border-radius:20px;background:none;padding:8px 14px;font-size:13.5px}
.chip:hover{border-color:var(--p2)}
.cta{display:flex;flex-direction:column;gap:10px;padding:16px;border:1px solid var(--p2);border-radius:14px}
.cta h3{margin:0;font:700 17px/1.3 Manrope,Manrope-fb,Inter,sans-serif}
.chk{display:flex;gap:10px;align-items:flex-start;color:var(--i)}
.chk input{width:20px;height:20px;margin:1px 0 0;flex:none;accent-color:var(--p)}
.hp{position:absolute!important;left:-9999px}
form.ask{display:flex;gap:8px;padding:12px 16px calc(12px + env(safe-area-inset-bottom));border-top:1px solid var(--l)}
form.ask input{margin:0;flex:1}
form.ask .btn{padding:0 14px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
`;

/* ── Shell ── */
const host = document.createElement('div');
host.className = 'ym-hide-content';  // prices must not get into Metrika's session recordings
const shadow = host.attachShadow({ mode: 'open' });
const root = h('div', { class: 'root', lang: LANG });
const tab = h('button', { class: 'tab', type: 'button', 'aria-haspopup': 'dialog', onclick: () => open() }, icon(I.doc), t.tab);
if (document.getElementById('mcta')) tab.classList.add('has-bar');  // the phone has its own button bar
const title = h('h2', { id: 'pd-title' }, t.title);
const body = h('div', { class: 'body' });
const foot = h('div', {});
const live = h('div', { class: 'sr', 'aria-live': 'polite' });
const panel = h('div', { class: 'panel', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'pd-title', tabindex: '-1' },
  h('header', {}, title, h('button', { class: 'ic', type: 'button', 'aria-label': t.close, onclick: () => close() }, icon(I.x))), body, foot, live);
root.append(tab, h('div', { class: 'veil', onclick: () => close() }), panel);
shadow.append(h('style', {}, CSS), root);

let token = null, source = null, shown = false, opener = null, lock = '', busy = 0;

function open() {
  if (shown) return;
  shown = true; opener = shadow.activeElement || document.activeElement;
  lock = document.documentElement.style.overflow; document.documentElement.style.overflow = 'hidden';
  root.classList.add('on'); tab.hidden = true;
  if (!body.childNodes.length) restore();
  panel.focus({ preventScroll: true }); tell('open');
}
function close() {
  if (!shown) return;
  shown = false; document.documentElement.style.overflow = lock;
  root.classList.remove('on'); tab.hidden = false;
  if (opener && opener.focus) opener.focus({ preventScroll: true });
}
document.addEventListener('keydown', e => {
  if (!shown) return;
  if (e.key === 'Escape') { e.stopPropagation(); return close(); }
  if (e.key !== 'Tab') return;
  const all = [...panel.querySelectorAll('button,a[href],input,select,textarea')].filter(x => !x.disabled && x.offsetParent && x.tabIndex >= 0);
  const first = all[0], last = all[all.length - 1], cur = shadow.activeElement;
  if (e.shiftKey && (cur === first || cur === panel || !cur)) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && (cur === last || !cur)) { e.preventDefault(); first.focus(); }
}, true);
document.addEventListener('click', e => {
  const a = e.target.closest && e.target.closest('[data-price-demo],a[href$="#price-demo"]');
  if (a && !e.ctrlKey && !e.metaKey && !e.shiftKey) { e.preventDefault(); open(); }
});
const byHash = () => { if (location.hash === '#price-demo') open(); };
addEventListener('hashchange', byHash);

/* ── Talking to the server ── */
async function api(path, opts) {
  let r;
  try { r = await fetch(API + path, opts); } catch (e) { throw new Error(t.e_net); }
  const data = await r.json().catch(() => null);
  if (r.ok && data) return data;
  const d = data && data.detail;
  const err = new Error(r.status === 413 ? t.e_big : (d && d.code && ((t.err && t.err[d.code]) || (!t.err && d.message))) || t.e_net);
  err.code = d && d.code;
  throw err;
}
const show = (kids, ask) => { body.replaceChildren(...kids.flat().filter(Boolean)); foot.replaceChildren(...(ask ? [ask] : [])); body.scrollTop = 0; };
const errBox = m => h('div', { class: 'err', role: 'alert' }, m);

async function restore() {
  const saved = store.get();
  upload();
  if (!saved) return;
  const mine = ++busy;
  try { const d = await api('price-demo/' + encodeURIComponent(saved)); if (mine === busy) ready(d); }
  catch (e) { if (e.code === 'gone') store.set(null); }
}

/* ── Step 1: the price list ── */
function upload(error, pasted) {
  token = null;
  const input = h('input', { type: 'file', accept: '.xlsx,.xls,.csv,.txt', class: 'sr', tabindex: '-1', 'aria-hidden': 'true', onchange: () => input.files[0] && send({ file: input.files[0] }) });
  const cur = h('select', { 'aria-label': t.cur }, ['RUB', 'KZT', 'USD', 'EUR', 'BYN'].map(c => h('option', { value: c, selected: c === (LANG === 'kk' ? 'KZT' : 'RUB') }, { RUB: '₽', KZT: '₸', USD: '$', EUR: '€', BYN: 'Br' }[c])));
  const drop = h('div', { class: 'drop' }, icon(I.up), h('b', { class: 'dd' }, t.drop),
    h('button', { class: 'btn p', type: 'button', onclick: () => input.click() }, t.pick), h('span', { class: 'mut' }, t.formats), input);
  let depth = 0;
  drop.addEventListener('dragenter', e => { e.preventDefault(); depth++; drop.classList.add('over'); });
  drop.addEventListener('dragover', e => e.preventDefault());
  drop.addEventListener('dragleave', () => { if (--depth <= 0) { depth = 0; drop.classList.remove('over'); } });
  drop.addEventListener('drop', e => { e.preventDefault(); depth = 0; drop.classList.remove('over'); const f = e.dataTransfer.files[0]; if (f) send({ file: f }); });
  const area = h('textarea', { placeholder: t.paste_ph, 'aria-label': t.paste, maxlength: '20000' });
  const box = h('div', { hidden: !pasted }, area, h('div', { class: 'row', style: 'margin-top:10px' },
    h('label', { style: 'width:90px' }, t.cur, cur),
    h('button', { class: 'btn p', type: 'button', onclick: () => area.value.trim() ? send({ text: area.value, currency: cur.value }) : area.focus() }, t.paste_go)));
  if (pasted) area.value = pasted;
  const more = h('button', { class: 'lnk', type: 'button', 'aria-expanded': String(!!pasted), onclick: () => { box.hidden = !box.hidden; more.setAttribute('aria-expanded', String(!box.hidden)); if (!box.hidden) area.focus(); } }, t.paste);
  show([h('p', {}, t.lead), error && errBox(error), drop, h('div', {}, more, box),
    h('button', { class: 'btn w', type: 'button', onclick: () => send({ text: EXAMPLE_TABLE, currency: LANG === 'kk' ? 'KZT' : 'RUB', example: true }) }, t.sample),
    h('p', { class: 'mut' }, t.trust + ' ' + t.model),
    h('p', { class: 'mut' }, t.photo + ' ', h('a', { href: 'https://wa.me/79045460346', target: '_blank', rel: 'noopener' }, 'WhatsApp'), ` ${t.or} `, h('a', { href: 'https://t.me/shaerware', target: '_blank', rel: 'noopener' }, 'Telegram'))]);
}
const EXAMPLE_TABLE = 'Наименование\tЦена\tОстаток\n' + EXAMPLE.join('\n');

async function send(what, columns) {
  if (what.file && what.file.size > MAX_MB * 1024 * 1024) return upload(t.e_big);
  const mine = ++busy;
  source = what;
  const steps = [t.s1, t.s2, t.s3].map(s => h('div', {}, icon(I.ok), s));
  show([h('div', { class: 'steps' }, steps), h('div', { class: 'bar' }, h('i'))]);
  live.textContent = t.s1;
  let at = 0;
  const tick = () => steps.forEach((s, n) => { s.className = n < at ? 'done' : n === at ? 'now' : ''; });
  tick();
  const timer = setInterval(() => { if (at < 2) { at++; tick(); } }, 700);
  const form = new FormData();
  if (what.file) form.append('file', what.file); else form.append('text', what.text);
  form.append('currency', what.currency || (LANG === 'kk' ? 'KZT' : 'RUB'));
  if (columns) form.append('columns', JSON.stringify(columns));
  try {
    const d = await api('price-demo', { method: 'POST', body: form });
    if (mine !== busy) return;
    if (d.status === 'columns') return choose(d, columns);
    if (!what.example) tell('file');
    store.set(d.token); ready(d);
  } catch (e) {
    if (mine === busy) upload(e.message, what.file || what.example ? '' : what.text);
  } finally { clearInterval(timer); }
}

/* ── Step 1½: which column is the price ── */
function choose(d, before) {
  const pick = (label, value) => h('label', {}, label, h('select', {}, h('option', { value: '' }, '—'), d.columns.map(c =>
    h('option', { value: c.index, selected: c.index === value }, `${c.title || t.c_n + ' ' + (c.index + 1)}${c.samples.length ? ': ' + c.samples.slice(0, 2).join(', ') : ''}`.slice(0, 80)))));
  const g = d.guess || {};
  const name = pick(t.c_name, before ? before.name : g.name), price = pick(t.c_price, d.reason === 'no_price' ? null : g.price);
  const go = () => {
    const a = name.querySelector('select'), b = price.querySelector('select');
    if (a.value === '') return a.focus();
    if (b.value === '' || b.value === a.value) return b.focus();
    send(source, { header_row: d.header_row, name: +a.value, price: +b.value });
  };
  show([h('h2', {}, t.cols), h('p', {}, t['cols_' + d.reason] || t.cols_unknown), name, price,
    h('button', { class: 'btn p w', type: 'button', onclick: go }, t.go), h('button', { class: 'lnk', type: 'button', onclick: () => upload() }, t.back)]);
  live.textContent = t.cols;
}

/* ── Step 2: the quote ── */
function delivery(s) {
  const days = /^(\d+) дн/.exec(s || '');
  return days ? t.stock.days(days[1]) : s === 'В наличии' ? t.stock.yes : s ? t.stock.ask : '';
}
function card(kp) {
  const missed = kp.flags.filter(f => !f.quoted), check = kp.flags.filter(f => f.quoted);
  return h('div', {}, h('div', { class: 'who' }, t.bot), h('div', { class: 'kp' },
    kp.items.length ? [h('b', { class: 't' }, t.kp),
      kp.items.map(i => h('div', { class: 'it' }, h('span', {}, i.name), h('span', { class: 'n' }, `${fmt(i.price * i.count)} ${kp.currency}`),
        h('span', { class: 'mut' }, [i.sku, delivery(i.delivery)].filter(Boolean).join(' · ')), h('span', { class: 'mut', style: 'text-align:right' }, `${i.count} ${t.pcs} ${fmt(i.price)}`))),
      h('div', { class: 'sum' }, h('span', {}, t.total), h('span', {}, `${fmt(kp.total)} ${kp.currency}`))] : h('p', {}, t.none),
    check.length ? h('p', { class: 'mut' }, t.check + ' ' + check.map(f => LANG === 'ru' ? f.text : f.query).join('; ')) : null,
    missed.length ? h('div', { class: 'miss' }, t.miss, h('ul', {}, missed.map(f => h('li', {}, LANG === 'ru' ? f.text : f.query)))) : null,
    kp.items.length ? h('a', { class: 'btn', style: 'margin-top:12px', href: `${API}price-demo/${token}/pdf`, target: '_blank', rel: 'noopener', onclick: () => tell('pdf') }, t.pdf) : null));
}
const says = (text, hint) => h('div', { class: 'me' }, h('div', { class: 'who' }, hint ? `${t.client} · ${hint}` : t.client), h('div', { class: 'say' }, text));

function ready(d) {
  token = d.token;
  const kp = d.kp;
  const asked = kp.sample ? `${t.hi}\n${kp.items.map(i => `${i.name} — ${i.count}`).join('\n')}\n${t.bye}` : kp.text;
  const log = h('div', { class: 'log' }, kp.sample && !kp.items.length ? null : [says(asked, kp.sample && t.made), card(kp)]);
  const field = h('input', { type: 'text', placeholder: t.ask_ph, 'aria-label': t.ask, maxlength: '1000', enterkeyhint: 'send' });
  const go = h('button', { class: 'btn p', type: 'submit', 'aria-label': t.send }, icon(I.send));
  const ask = async text => {
    if (go.disabled || !text.trim()) return;
    go.disabled = true; field.value = '';
    // the PDF is always of the last quote
    log.querySelectorAll('.kp a.btn').forEach(a => a.remove());
    const wait = h('div', {}, h('div', { class: 'who' }, t.think), h('div', { class: 'dots' }, h('i'), h('i'), h('i')));
    const mine = says(text); log.append(mine, wait); wait.scrollIntoView({ block: 'nearest' });
    live.textContent = t.think; tell('ask');
    try {
      const got = card(await api(`price-demo/${token}/ask`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }) }));
      wait.replaceWith(got); live.textContent = got.textContent; mine.scrollIntoView({ block: 'start' });
    } catch (e) {
      if (e.code === 'gone') { store.set(null); if (token === d.token) upload(e.message); return; }
      wait.replaceWith(errBox(e.message));
    } finally { go.disabled = false; }
  };
  show([h('div', { class: 'stat' }, icon(I.ok), h('span', {}, [t.ready(d.positions), d.truncated && t.trunc, d.without_price > 0 && t.noprice(d.without_price)].filter(Boolean).join('; '))),
    log, h('p', { class: 'mut' }, t.note), h('div', {}, h('button', { class: 'chip', type: 'button', onclick: () => ask(t.chip_q) }, t.chip)), h('p', { class: 'mut' }, t.model),
    lead(), h('div', { class: 'row' }, h('button', { class: 'lnk', type: 'button', onclick: () => { store.set(null); upload(); } }, t.again),
      h('button', { class: 'lnk', type: 'button', onclick: remove }, t.del))],
  h('form', { class: 'ask', onsubmit: e => { e.preventDefault(); ask(field.value); } }, field, go));
  live.textContent = t.ready(d.positions);
}
async function remove() {
  try { await api('price-demo/' + token, { method: 'DELETE' }); }
  catch (e) { if (e.code !== 'gone') { body.append(errBox(e.message)); body.scrollTop = body.scrollHeight; return; } }
  store.set(null); upload();
  body.prepend(h('div', { class: 'stat', role: 'status' }, icon(I.ok), t.deled));
}

/* ── Step 3: the contact, only after the result ── */
function lead() {
  const name = h('input', { autocomplete: 'name', class: 'ym-disable-keys', maxlength: '200' });
  const contact = h('input', { autocomplete: 'tel', class: 'ym-disable-keys', maxlength: '200' });
  const trap = h('input', { class: 'hp', name: 'company', tabindex: '-1', autocomplete: 'off', 'aria-hidden': 'true' });
  const yes = h('input', { type: 'checkbox' });
  const msg = h('div', { role: 'status' });
  const go = h('button', { class: 'btn p w', type: 'submit' }, t.lead_go);
  const doc = '/consent' + (LANG === 'ru' ? '' : '?lang=' + LANG);
  const form = h('form', { novalidate: true, style: 'display:flex;flex-direction:column;gap:10px' }, trap, h('label', {}, t.name, name), h('label', {}, t.contact, contact),
    h('label', { class: 'chk' }, yes, h('span', {}, t.c1 + ' ', h('a', { href: doc, target: '_blank', rel: 'noopener' }, t.c2))), go, msg);
  form.addEventListener('submit', async e => {
    e.preventDefault();
    if (!name.value.trim() || !contact.value.trim()) { msg.replaceChildren(errBox(t.need)); return (name.value.trim() ? contact : name).focus(); }
    if (!yes.checked) { msg.replaceChildren(errBox(t.nocons)); return yes.focus(); }
    go.disabled = true; msg.replaceChildren();
    let src = {}; try { src = Object.assign({}, JSON.parse(localStorage.getItem('s24_src') || '{}')); delete src.ts; } catch (x) {}
    try {
      await api('lead', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: name.value.trim(), contact: contact.value.trim(), role: 'КП по прайсу (автодемо)', company: trap.value, consent: true, locale: LANG, page: location.href, source: src, price_demo: token }) });
      form.replaceWith(h('div', { class: 'stat', role: 'status' }, icon(I.ok), t.lead_ok)); tell('lead');
    } catch (x) { msg.replaceChildren(errBox(x.message)); go.disabled = false; }
  });
  return h('div', { class: 'cta' }, h('h3', {}, t.cta), h('p', { class: 'mut' }, t.cta_p), form);
}

const start = () => { document.body.append(host); byHash(); };
document.body ? start() : addEventListener('DOMContentLoaded', start);
})();
