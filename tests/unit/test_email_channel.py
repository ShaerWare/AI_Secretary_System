"""Email channel: reading letters, building replies, the whole turn.

Key properties:

1. only the new part of a letter reaches the assistant — quoted history is cut;
2. photos and documents in a letter reach the assistant (text + images);
3. auto-replies, bounces, mailing lists and our own letters get no answer —
   otherwise two autoresponders talk to each other forever;
4. the reply goes into the client's thread (In-Reply-To/References, «Re:»);
5. ``[[файл: …]]`` markers become attachments from the mailbox's library and
   never reach the client as text;
6. the same letter fetched twice is answered once.
"""

from email import policy
from email.message import EmailMessage as MimeMessage
from email.parser import BytesParser

import pytest
import pytest_asyncio
from sqlalchemy import select

import db.models  # noqa: F401  — registers every table so FKs resolve
from db.database import Base
from modules.channels.email import channel as channel_module
from modules.channels.email import files as files_module
from modules.channels.email import mailbox as mailbox_module
from modules.channels.email import service as service_module
from modules.channels.email.parser import (
    build_message,
    markdown_to_plain,
    matches_address,
    parse_email,
    reply_subject,
    strip_quoted,
)
from modules.channels.email.service import EmailInstanceService
from modules.chat import service as chat_service_module
from modules.chat.models import ChatMessage, ChatSession
from modules.core.models import Workspace


# A photo big enough not to count as a signature logo
PHOTO = b"\xff\xd8\xff\xe0" + b"\x00" * 6000


def _letter(
    text="Здравствуйте! Нужен щит учёта на 3 фазы.",
    *,
    subject="Запрос щита",
    sender="Иван Петров <ivan@client.kz>",
    message_id="<abc123@client.kz>",
    headers=None,
    html=None,
    attachments=(),
) -> bytes:
    msg = MimeMessage(policy=policy.SMTP)
    msg["From"] = sender
    msg["To"] = "sales@company.kz"
    msg["Subject"] = subject
    msg["Message-ID"] = message_id
    for k, v in (headers or {}).items():
        msg[k] = v
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    for name, ctype, data in attachments:
        maintype, subtype = ctype.split("/")
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    return msg.as_bytes()


# ─── Parsing ───────────────────────────────────────────────────


def test_plain_letter_fields():
    letter = parse_email(_letter())
    assert letter.from_addr == "ivan@client.kz"
    assert letter.from_name == "Иван Петров"
    assert letter.subject == "Запрос щита"
    assert letter.message_id == "<abc123@client.kz>"
    assert "щит учёта" in letter.text
    assert not letter.auto_reason


def test_reply_to_wins_over_from():
    letter = parse_email(_letter(headers={"Reply-To": "zakup@client.kz"}))
    assert letter.reply_address == "zakup@client.kz"


@pytest.mark.parametrize(
    "quote",
    [
        "пн, 22 дек. 2026 г. в 10:00, Секретарь <sales@company.kz>:\n> Добрый день!",
        "On Mon, Dec 22, 2026 at 10:00 AM Sales <sales@company.kz> wrote:\n> Hello",
        "-----Original Message-----\nFrom: sales@company.kz\nПрошлое письмо",
        "-------- Исходное сообщение --------\nОт: sales@company.kz",
        '22.12.2026, 10:00, "Секретарь" пишет:\n> старое',
        "\nFrom: Sales <sales@company.kz>\nSent: Monday\nSubject: Re: щит",
    ],
)
def test_quoted_history_is_cut(quote):
    new = "Да, нужен с автоматами ABB.\nСпасибо."
    assert strip_quoted(f"{new}\n\n{quote}") == new


def test_trailing_quote_lines_are_cut_but_inline_answers_kept():
    assert strip_quoted("Беру два.\n\n> Сколько нужно?\n> Цена ниже") == "Беру два."
    # Interleaved replies: the client's lines between quotes stay
    text = "> Сколько нужно?\nДва\n> Куда везти?\nАлматы"
    assert strip_quoted(text) == "Два\nАлматы"


def test_html_only_letter_drops_blockquote():
    msg = MimeMessage(policy=policy.SMTP)
    msg["From"] = "ivan@client.kz"
    msg["Subject"] = "Re: КП"
    msg.set_content(
        "<div>Согласны, <b>выставляйте</b> счёт.</div>"
        "<blockquote>Старое письмо с ценами</blockquote>",
        subtype="html",
    )
    letter = parse_email(msg.as_bytes())
    assert "выставляйте счёт" in letter.text
    assert "Старое письмо" not in letter.text


def test_attachments_and_signature_logo():
    raw = _letter(
        attachments=[
            ("смета.pdf", "application/pdf", b"%PDF-1.4 fake"),
            ("щит.jpg", "image/jpeg", PHOTO),
        ]
    )
    letter = parse_email(raw)
    names = [a.filename for a in letter.attachments]
    assert names == ["смета.pdf", "щит.jpg"]
    assert letter.attachments[1].data == PHOTO

    # an inline 200-byte logo in multipart/related is decoration, not a photo
    msg = MimeMessage(policy=policy.SMTP)
    msg["From"] = "ivan@client.kz"
    msg.set_content("Текст")
    msg.add_alternative("<p>Текст <img src='cid:logo'></p>", subtype="html")
    msg.get_payload()[1].add_related(b"\x89PNG" + b"\x00" * 200, "image", "png", cid="<logo>")
    assert parse_email(msg.as_bytes()).attachments == []


@pytest.mark.parametrize(
    ("headers", "sender"),
    [
        ({"Auto-Submitted": "auto-replied"}, "ivan@client.kz"),
        ({"Precedence": "bulk"}, "ivan@client.kz"),
        ({"List-Id": "<news.client.kz>"}, "ivan@client.kz"),
        ({"X-Autoreply": "yes"}, "ivan@client.kz"),
        ({}, "MAILER-DAEMON@mx.client.kz"),
        ({}, "no-reply@client.kz"),
        ({}, "noreply+abc@client.kz"),
    ],
)
def test_automatic_letters_are_recognised(headers, sender):
    assert parse_email(_letter(headers=headers, sender=sender)).auto_reason


def test_auto_submitted_no_is_a_person():
    assert not parse_email(_letter(headers={"Auto-Submitted": "no"})).auto_reason


# ─── Replies ───────────────────────────────────────────────────


def test_reply_subject():
    assert reply_subject("Запрос щита") == "Re: Запрос щита"
    assert reply_subject("Re: Запрос щита") == "Re: Запрос щита"
    assert reply_subject("RE[2]: x") == "RE[2]: x"
    assert reply_subject("") == "Re: ваше обращение"


def test_build_message_threads_and_attaches():
    msg = build_message(
        from_addr="sales@company.kz",
        from_name="Секретарь",
        to_addr="ivan@client.kz",
        subject="Re: Запрос щита",
        body="Добрый день!",
        in_reply_to="<abc123@client.kz>",
        references=["<first@client.kz>"],
        attachments=[("прайс.pdf", "application/pdf", b"%PDF")],
    )
    parsed = BytesParser(policy=policy.default).parsebytes(msg.as_bytes())
    assert parsed["In-Reply-To"] == "<abc123@client.kz>"
    assert parsed["References"] == "<first@client.kz> <abc123@client.kz>"
    assert parsed["Message-ID"].endswith("@company.kz>")
    assert parsed["To"] == "ivan@client.kz"
    files = list(parsed.iter_attachments())
    assert [f.get_filename() for f in files] == ["прайс.pdf"]
    assert files[0].get_content() == b"%PDF"


def test_markdown_to_plain():
    text = "## Итог\n**Щит** готов.\n- пункт\n[сайт](https://ex.kz)"
    assert markdown_to_plain(text) == "Итог\nЩит готов.\n• пункт\nсайт (https://ex.kz)"


def test_matches_address():
    assert matches_address("ivan@client.kz", ["@client.kz"])
    assert matches_address("ivan@client.kz", ["client.kz"])
    assert matches_address("Ivan@Client.kz", ["ivan@client.kz"])
    assert not matches_address("ivan@client.kz", ["petr@client.kz", "@other.kz"])


# ─── File library ──────────────────────────────────────────────


@pytest.fixture()
def library(tmp_path, monkeypatch):
    monkeypatch.setattr(files_module, "FILES_DIR", tmp_path)
    files_module.save_file("sales", "Прайс-лист 2027.pdf", b"%PDF-price")
    files_module.save_file("sales", "Карточка компании.docx", b"docx")
    return tmp_path


def test_markers_become_attachments(library):
    text = (
        "Добрый день! Прайс во вложении.\n[[файл: Прайс-лист 2027.pdf]]\n"
        "[[file: карточка компании]]\n[[файл: нет такого.xlsx]]"
    )
    clean, files, missing = files_module.extract_attachments("sales", text)
    assert clean == "Добрый день! Прайс во вложении."
    assert [f[0] for f in files] == ["Прайс-лист 2027.pdf", "Карточка компании.docx"]
    assert files[0][1] == "application/pdf"
    assert missing == ["нет такого.xlsx"]


def test_prompt_lists_only_library_files(library):
    block = files_module.prompt_block("sales")
    assert "Прайс-лист 2027.pdf" in block and "[[файл:" in block
    assert files_module.prompt_block("empty-box") == ""


def test_library_names_cannot_escape_the_folder(library):
    saved = files_module.save_file("sales", "../../etc/passwd", b"x")
    assert saved["name"] == "passwd"
    assert (library / "sales" / "passwd").exists()


# ─── The whole turn ────────────────────────────────────────────

INSTANCE = "sales"


@pytest_asyncio.fixture()
async def env(test_engine, test_session_factory, monkeypatch, tmp_path):
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with test_session_factory() as session:
        session.add(Workspace(id=1, name="test", slug="test"))
        await session.commit()

    monkeypatch.setattr(service_module, "AsyncSessionLocal", test_session_factory)
    monkeypatch.setattr(chat_service_module, "AsyncSessionLocal", test_session_factory)
    monkeypatch.setattr(files_module, "FILES_DIR", tmp_path / "library")
    files_module.save_file(INSTANCE, "Прайс.pdf", b"%PDF-price")

    svc = EmailInstanceService()
    monkeypatch.setattr(channel_module, "email_instance_service", svc)
    await svc.create_instance(
        {
            "id": INSTANCE,
            "name": "Отдел продаж",
            "enabled": True,
            "email_address": "sales@company.kz",
            "display_name": "Компания",
            "imap_host": "imap.example",
            "smtp_host": "smtp.example",
            "imap_password": "secret",
            "signature": "Отдел продаж",
            "max_replies_per_hour": 2,
        }
    )

    sent: list = []
    prompts: list = []
    uploads: list = []

    def fake_send(cfg, msg):
        sent.append(BytesParser(policy=policy.default).parsebytes(msg.as_bytes()))

    async def fake_generate(inst, session, content, extra_data):
        prompts.append((content, extra_data))
        return "Добрый день, Иван! **Прайс** во вложении.\n[[файл: Прайс.pdf]]"

    async def fake_upload(session_id, data, content_type, name):
        uploads.append(name)
        return {
            "id": f"f{len(uploads)}",
            "filename": f"f{len(uploads)}_{name}",
            "original_name": name,
            "mime_type": content_type,
            "is_image": content_type.startswith("image/"),
            "ocr_text": "Щит ЩУ-3Ф" if content_type.startswith("image/") else "Смета: 3 позиции",
        }

    class _AutoQueue:
        async def submit(self, *args, **kwargs):
            return {"action": "send"}

    import modules.chat.image_service as image_service
    import modules.outbound.service as outbound_module

    monkeypatch.setattr(mailbox_module, "send", fake_send)
    monkeypatch.setattr(mailbox_module, "append_to_sent", lambda cfg, msg: None)
    monkeypatch.setattr(channel_module, "_generate_reply", fake_generate)
    monkeypatch.setattr(image_service, "upload_file", fake_upload)
    monkeypatch.setattr(outbound_module, "outbound_service", _AutoQueue())

    inst = await svc.get_instance(INSTANCE, include_secrets=True)
    return {
        "svc": svc,
        "inst": inst,
        "sent": sent,
        "prompts": prompts,
        "factory": test_session_factory,
    }


async def test_letter_with_photo_gets_threaded_reply_with_file(env):
    raw = _letter(
        attachments=[
            ("смета.pdf", "application/pdf", b"%PDF"),
            ("щит.jpg", "image/jpeg", PHOTO),
        ]
    )
    await channel_module.handle_incoming(env["inst"], parse_email(raw), uid=7)

    # the assistant got subject, text and both attachments
    content, extra = env["prompts"][0]
    assert "Тема: Запрос щита" in content
    assert "щит учёта" in content
    assert "Смета: 3 позиции" in content and "Щит ЩУ-3Ф" in content
    assert '"is_image": true' in extra

    # one conversation per address, like WhatsApp
    async with env["factory"]() as session:
        chat = await session.scalar(select(ChatSession))
        assert chat.source == "email"
        assert chat.source_id == f"{INSTANCE}:ivan@client.kz"
        roles = (await session.execute(select(ChatMessage.role))).scalars().all()
        assert roles == ["user"]  # the assistant message is saved by the (faked) facade

    # the reply sits in the client's thread, file attached, marker gone
    (reply,) = env["sent"]
    assert reply["To"] == "ivan@client.kz"
    assert reply["Subject"] == "Re: Запрос щита"
    assert reply["In-Reply-To"] == "<abc123@client.kz>"
    body = reply.get_body(preferencelist=("plain",)).get_content().replace("\r\n", "\n")
    assert "[[" not in body and "**" not in body
    assert "Прайс во вложении" in body
    assert body.rstrip().endswith("-- \nОтдел продаж")
    assert [a.get_filename() for a in reply.iter_attachments()] == ["Прайс.pdf"]

    log = await env["svc"].list_messages(INSTANCE)
    assert [(m["direction"], m["status"]) for m in log] == [("out", "sent"), ("in", "processed")]


async def test_request_for_offer_by_mail_starts_a_draft(env, monkeypatch):
    from modules.chat import router as chat_router
    from modules.kp.service import kp_service

    drafts = []

    async def rag(session):
        return "selected", [6]

    async def llm(backend):
        return "llm"

    monkeypatch.setattr(chat_router, "_resolve_rag_config", rag)
    monkeypatch.setattr(channel_module, "_resolve_llm", llm)
    monkeypatch.setattr(kp_service, "schedule_auto_draft", lambda *a: drafts.append(a))

    # «Смета» есть только во вложении — это не просьба
    attached = [("смета.pdf", "application/pdf", b"%PDF")]
    await channel_module.handle_incoming(env["inst"], parse_email(_letter(attachments=attached)), 1)
    assert drafts == []

    session = {"id": "s", "source": "email"}
    await channel_module._draft_kp_if_asked(env["inst"], session, "Тема\nПросим выслать КП")
    assert drafts == [(session, "Тема\nПросим выслать КП", "llm", "selected", [6])]


async def test_same_letter_twice_is_answered_once(env):
    raw = _letter()
    await channel_module.handle_incoming(env["inst"], parse_email(raw), uid=1)
    await channel_module.handle_incoming(env["inst"], parse_email(raw), uid=1)
    assert len(env["sent"]) == 1


@pytest.mark.parametrize(
    ("raw_kwargs", "reason_part"),
    [
        ({"headers": {"Auto-Submitted": "auto-replied"}}, "Auto-Submitted"),
        ({"sender": "Компания <sales@company.kz>"}, "самого ящика"),
    ],
)
async def test_silent_on_robots_and_ourselves(env, raw_kwargs, reason_part):
    await channel_module.handle_incoming(env["inst"], parse_email(_letter(**raw_kwargs)), uid=3)
    assert env["sent"] == [] and env["prompts"] == []
    (entry,) = await env["svc"].list_messages(INSTANCE)
    assert entry["status"] == "skipped" and reason_part in entry["note"]


async def test_block_and_allow_lists(env):
    await env["svc"].update_instance(INSTANCE, {"blocked_senders": ["@client.kz"]})
    inst = await env["svc"].get_instance(INSTANCE, include_secrets=True)
    await channel_module.handle_incoming(inst, parse_email(_letter()), uid=1)
    assert env["sent"] == []

    await env["svc"].update_instance(
        INSTANCE, {"blocked_senders": [], "allowed_senders": ["boss@client.kz"]}
    )
    inst = await env["svc"].get_instance(INSTANCE, include_secrets=True)
    await channel_module.handle_incoming(
        inst, parse_email(_letter(message_id="<other@client.kz>")), uid=2
    )
    assert env["sent"] == []


async def test_reply_limit_per_hour_breaks_loops(env):
    for i in range(4):
        raw = _letter(message_id=f"<m{i}@client.kz>")
        await channel_module.handle_incoming(env["inst"], parse_email(raw), uid=i)
    assert len(env["sent"]) == 2  # max_replies_per_hour=2
    log = await env["svc"].list_messages(INSTANCE)
    assert any("лимит" in (m["note"] or "") for m in log)


async def test_passwords_are_never_returned_and_kept_on_empty_update(env):
    public = await env["svc"].get_instance(INSTANCE)
    assert "imap_password" not in public and public["imap_password_masked"].startswith("***")
    await env["svc"].update_instance(INSTANCE, {"imap_password": "", "name": "Продажи"})
    full = await env["svc"].get_instance(INSTANCE, include_secrets=True)
    assert full["imap_password"] == "secret" and full["name"] == "Продажи"


async def test_changing_the_mailbox_restarts_the_uid_counter(env):
    await env["svc"].save_poll_state(INSTANCE, last_uid=500, uid_validity=1)
    await env["svc"].update_instance(INSTANCE, {"imap_folder": "Заявки"})
    full = await env["svc"].get_instance(INSTANCE, include_secrets=True)
    assert full["last_uid"] == 0 and full["uid_validity"] is None


# ─── IMAP polling ──────────────────────────────────────────────


class _FakeImap:
    def __init__(self, uids, validity=1):
        self.uids = uids
        self.validity = validity
        self.fetched: list[int] = []

    def select(self, folder):
        return "OK", [str(len(self.uids)).encode()]

    def response(self, code):
        return code, [str(self.validity).encode()]

    def uid(self, command, *args):
        if command == "SEARCH":
            criteria = args[-1]
            if criteria == "ALL":
                found = self.uids
            else:  # "UID n:*" — a real server always returns the last message too
                start = int(criteria.split()[1].split(":")[0])
                found = [u for u in self.uids if u >= start] or self.uids[-1:]
            return "OK", [" ".join(map(str, found)).encode()]
        uid = int(args[0])
        if args[1] == "(RFC822.SIZE)":
            return "OK", [f"1 (UID {uid} RFC822.SIZE 100)".encode()]
        self.fetched.append(uid)
        return "OK", [
            (f"1 (UID {uid} RFC822 {{5}}".encode(), _letter(message_id=f"<{uid}@x>")),
            b")",
        ]

    def logout(self):
        pass


def test_first_poll_skips_the_mailbox_history(monkeypatch):
    fake = _FakeImap([3, 8, 15])
    monkeypatch.setattr(mailbox_module, "_imap_login", lambda cfg: fake)
    result = mailbox_module.fetch_new({}, last_uid=0, uid_validity=None)
    assert result.initialized and result.messages == [] and result.last_uid == 15
    assert fake.fetched == []


def test_poll_returns_only_new_letters(monkeypatch):
    fake = _FakeImap([3, 8, 15])
    monkeypatch.setattr(mailbox_module, "_imap_login", lambda cfg: fake)
    result = mailbox_module.fetch_new({}, last_uid=8, uid_validity=1)
    assert [uid for uid, _ in result.messages] == [15] and result.last_uid == 15
    assert parse_email(result.messages[0][1]).message_id == "<15@x>"

    # nothing new: "UID 16:*" still answers with the last message — ignored
    result = mailbox_module.fetch_new({}, last_uid=15, uid_validity=1)
    assert result.messages == [] and result.last_uid == 15


def test_rebuilt_folder_restarts_without_answering_old_mail(monkeypatch):
    fake = _FakeImap([1, 2], validity=99)
    monkeypatch.setattr(mailbox_module, "_imap_login", lambda cfg: fake)
    result = mailbox_module.fetch_new({}, last_uid=500, uid_validity=1)
    assert result.initialized and result.uid_validity == 99 and result.last_uid == 2


def test_cyrillic_folder_names_are_encoded():
    assert mailbox_module.encode_folder("Отправленные") == "&BB4EQgQ,BEAEMAQyBDsENQQ9BD0ESwQ1-"
    assert mailbox_module.encode_folder("INBOX") == "INBOX"
    assert mailbox_module.encode_folder("R&D") == "R&-D"
    assert mailbox_module._quote_folder("Заявки").startswith('"&')
