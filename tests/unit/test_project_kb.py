"""«Секретарь24» knowledge collection built from the repository, and datasets made of it."""

import json
import subprocess

import pytest

from app.services.wiki_rag_service import WikiRAGService
from auth_manager import User
from modules.knowledge import access
from modules.knowledge import project_kb_service as kb
from modules.llm import collection_dataset as ds


SOURCE = '''"""Module doc."""

import os


@decorated
def load_things(path):
    """Loads the things from disk for the index."""
    ## not a header
    return path


class Small:
    x = 1
'''


@pytest.fixture()
def repo(tmp_path):
    root = tmp_path / "repo"
    files = {
        "modules/a.py": SOURCE,
        "wiki-pages/Chat.md": "# Чат\n\n"
        + "Вступление перед разделами. " * 4
        + "\n\n## Режимы\n\nтекст",
        "wiki-pages/_Sidebar.md": "menu",
        "wiki-pages/ru-uk-rf/1.md": "закон",
        "tests/test_a.py": "x = 1",
        "CLAUDE.md": "# Map\n\n## Commands\n\nrun it",
        "site/v2/src/pages/ru/ai-kp.md": "<!--\nname: КП нейросетью\ntitle: КП: по каталогу\n"
        "description: Описание\n-->\n\nПервый абзац страницы.\n\n## Частые вопросы\n\nответ",
        "site/v2/src/pages/en/ai-kp.md": "<!--\nname: Quotes\n-->\n\ntext",
        "site/v2/ai-kp/index.html": "<main>built</main>",
        "site/v2/index.html": "<html><head><title>Секретарь24</title></head><body><nav>меню</nav>"
        "<main><h1>Локальный <em>ИИ</em></h1><section><h2>Цены</h2><table><tr><td>Установка</td>"
        "<td>5 000 ₽</td></tr></table><details><summary>Бесплатно?</summary><p>Да, MIT.</p>"
        "</details></section><script>const D={}</script></main></body></html>",
    }
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-qm", "first", "--no-verify"], check=True)
    (root / ".env").write_text("SECRET=1")  # untracked
    return root


def test_build_takes_tracked_project_files_only(repo):
    names = {d.filename for d in kb.build_documents(repo)}
    assert names == {
        "code--modules--a.py.md",
        "wiki--Chat.md",
        "docs--CLAUDE.md",
        "site--ai-kp.md",
        "site--main.md",
        "project-state.md",
    }


def test_site_pages_carry_their_address_and_text(repo):
    docs = {d.filename: d for d in kb.build_documents(repo)}
    page = docs["site--ai-kp.md"]
    assert page.title == "Страница сайта: КП нейросетью"
    assert "https://ai-sekretar24.ru/ai-kp/" in page.text and "Title: КП: по каталогу" in page.text
    assert "Первый абзац" in page.text and "## Частые вопросы" in page.text
    main = docs["site--main.md"].text
    assert "Локальный ИИ" in main and "\n## Цены\n" in main and "### Бесплатно?" in main
    assert "Установка | 5 000 ₽" in main and "Да, MIT." in main
    assert "const D" not in main and "меню" not in main


def test_python_blocks_cover_every_line_once():
    blocks = kb.python_blocks(SOURCE)
    covered = [n for _, a, b in blocks for n in range(a, b + 1)]
    assert covered == list(range(1, len(SOURCE.splitlines()) + 1))
    assert ("def load_things", 6, 10) in blocks


def test_big_class_is_split_by_methods_without_gaps():
    body = "".join(f"    def m{i}(self):\n        return {i}\n\n" for i in range(30))
    source = f"class Big:\n    y = 1\n\n{body}"
    blocks = kb.python_blocks(source)
    assert "Big.m7" in [label for label, _, _ in blocks]
    covered = [n for _, a, b in blocks for n in range(a, b + 1)]
    assert covered == list(range(1, len(source.splitlines()) + 1))


def test_code_and_wiki_intro_are_searchable(repo, tmp_path):
    out = tmp_path / "out"
    documents = kb.build_documents(repo)
    assert kb.write_documents(documents, out) == len(documents)
    assert kb.write_documents(documents, out) == 0  # nothing changed → nothing rewritten
    rag = WikiRAGService(None)
    rag.load_collection(1, [d.filename for d in documents], out)
    # plain words find the snake_case function, comment «##» did not split it
    hit = rag.retrieve("load things", collection_id=1)
    assert "def load_things (строки 6–10)" in hit and "return path" in hit
    assert "Вступление" in rag.retrieve("вступление перед разделами", collection_id=1)


def test_write_documents_removes_stale(tmp_path):
    kb.write_documents([kb.KbDocument("a.md", "a", "a"), kb.KbDocument("b.md", "b", "b")], tmp_path)
    assert kb.write_documents([kb.KbDocument("a.md", "a", "a")], tmp_path) == 1
    assert [p.name for p in tmp_path.iterdir()] == ["a.md"]


@pytest.mark.parametrize(
    "collection, reason",
    [
        ({"id": 3, "slug": kb.SLUG, "owner_id": None, "base_dir": "x"}, "владельца"),
        ({"id": 3, "slug": kb.SLUG, "owner_id": 5, "base_dir": "wiki-pages"}, "migrate_project_kb"),
    ],
)
async def test_code_never_goes_to_a_shared_or_foreign_collection(
    monkeypatch, tmp_path, collection, reason
):
    from modules.knowledge.service import knowledge_collection_service as svc

    async def get_by_slug(slug):
        return collection

    monkeypatch.setattr(svc, "get_by_slug", get_by_slug)
    result = await kb.ProjectKbService(out_dir=tmp_path / "out")._sync_project()
    assert result["status"] == "error" and reason in result["reason"]
    assert not (tmp_path / "out").exists()


async def test_all_collections_of_a_bot_leave_the_code_out(monkeypatch):
    from modules.knowledge.service import knowledge_collection_service as svc

    async def get_all(enabled_only=False, workspace_id=None):
        return [
            {"id": 1, "slug": "default", "owner_id": None},
            {"id": 6, "slug": "woocommerce", "owner_id": 4},
            {"id": 33, "slug": kb.SLUG, "owner_id": 5},
        ]

    monkeypatch.setattr(svc, "get_all", get_all)
    bot = await access.scope_for(User(id=0, username="bot", role="admin"))
    admin = await access.scope_for(
        User(id=5, username="a", role="admin", permissions={"wiki": "manage"})
    )
    assert await access.visible_collection_ids(bot) == [1, 6]
    assert await access.visible_collection_ids(admin) == [1, 6, 33]


def test_page_long_line_is_indexed_to_the_end():
    from app.services.wiki_rag_service import _chunk_sections

    line = " ".join(f"Предложение номер {i} о системе." for i in range(400)) + "x" * 5000
    chunks = [body for _, body in _chunk_sections([("t", line)], 2000)]
    assert max(map(len, chunks)) <= 2000
    assert "".join("".join(chunks).split()) == "".join(line.split())


def test_arch_topics_become_sections():
    text = "# Areas\n\n**Wiki sync** (`a.py`): " + "how it works. " * 60 + "\n\n**Short** note"
    assert "## Wiki sync\n\n**Wiki sync**" in kb.render_markdown("docs/arch/x.md", text)[1]
    assert "## Short" not in kb.render_markdown("docs/arch/x.md", text)[1]


def test_migration_refuses_a_collection_attached_to_a_widget():
    import sqlite3

    from scripts import migrate_project_kb as mig

    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE widget_instances (id TEXT, knowledge_collection_ids TEXT)")
    conn.execute("INSERT INTO widget_instances VALUES ('default', '[1, 58]'), ('x', NULL)")
    mig._refuse_public_channels(conn, 33)
    with pytest.raises(RuntimeError, match="widget_instances/default"):
        mig._refuse_public_channels(conn, 58)


def test_same_passage_from_two_collections_is_shown_once(tmp_path):
    text = "# Чат\n\n## Режимы чата\n\n" + "Описание режимов чата для пользователя. " * 3
    (tmp_path / "Chat.md").write_text(text, encoding="utf-8")
    (tmp_path / "wiki--Chat.md").write_text(text, encoding="utf-8")
    rag = WikiRAGService(None)
    rag.load_collection(1, ["Chat.md"], tmp_path)
    rag.load_collection(2, ["wiki--Chat.md"], tmp_path)
    assert rag.retrieve_multi("режимы чата", [1, 2]).count("## Режимы чата") == 1


def test_bridge_searches_by_itself_only_in_the_project_collection(tmp_path):
    from types import SimpleNamespace

    from modules.chat.facade import _should_use_agentic_rag

    rag = WikiRAGService(None)
    rag.load_collection(1, [], tmp_path, slug="default")
    rag.load_collection(33, [], tmp_path, slug=kb.SLUG)
    bridge = SimpleNamespace(supports_tools=False, supports_tools_emulated=True)
    gemini = SimpleNamespace(supports_tools=False)
    local = SimpleNamespace(supports_tools=True)
    assert _should_use_agentic_rag(bridge, "selected", [1, 33], rag)
    assert not _should_use_agentic_rag(bridge, "selected", [1], rag)
    assert not _should_use_agentic_rag(bridge, "all", [1, 33], rag)
    assert not _should_use_agentic_rag(gemini, "selected", [33], rag)
    assert _should_use_agentic_rag(local, "selected", [1], rag)


async def test_model_that_never_stops_searching_still_answers(monkeypatch):
    from types import SimpleNamespace

    from modules.chat import facade

    seen = []

    def generate(llm, messages, **kw):
        seen.append(messages[-1])
        call = {"id": "c", "function": {"name": "knowledge_search", "arguments": "{}"}}
        return {"role": "assistant", "content": None, "tool_calls": [call]}

    async def nothing(*a, **kw):
        return None

    crud = SimpleNamespace(add_message=None, get_messages_for_llm=None)

    async def add_message(sid, role, text, parent_id=None):
        return {"content": text}

    async def get_messages_for_llm(sid, prompt=None):
        return [{"role": "user", "content": "q"}]

    crud.add_message, crud.get_messages_for_llm = add_message, get_messages_for_llm
    monkeypatch.setattr(facade, "_generate", generate)
    monkeypatch.setattr(facade, "_execute_tool_call", lambda *a: ("ничего", False))
    monkeypatch.setattr(facade, "_log_llm_usage", nothing)
    service = facade.ChatServiceImpl(SimpleNamespace(wiki_rag_service=WikiRAGService(None)))
    service._crud = crud
    llm = SimpleNamespace(supports_tools=True)
    reply = await service.send_message(
        "s", "q", llm_service=llm, session_data={"id": "s"}, rag_mode="all", collection_ids=[1]
    )
    assert reply["content"] == facade._NO_ANSWER
    assert len(seen) == facade.MAX_TOOL_ITERATIONS and "Лимит вызовов" in seen[-1]["content"]


def test_dataset_from_documents(repo, tmp_path):
    out = tmp_path / "out"
    kb.write_documents(kb.build_documents(repo), out)
    target = tmp_path / ds.dataset_name("dev-architecture")
    count = ds.write_dataset(sorted(out.glob("*.md")), target)
    rows = [json.loads(line)["messages"] for line in target.read_text("utf-8").splitlines()]
    assert count == len(rows) > 0
    code = next(r for r in rows if "load_things" in r[0]["value"])
    assert "modules/a.py, строки 6–10" in code[1]["value"]
    assert "Loads the things" in code[1]["value"]
    assert ds.slug_of(target.name) == "dev-architecture"
    assert ds.slug_of("lydia_dataset_v3.jsonl") is None


async def test_training_gets_the_chosen_dataset_and_settings(monkeypatch, tmp_path):
    import finetune_manager as fm

    manager = fm.FinetuneManager(tmp_path)
    for name in ("old.jsonl", "chosen.jsonl"):
        (manager.datasets_dir / name).write_text("{}")
    (manager.finetune_dir / "train.py").write_text("")
    python = tmp_path / "venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("")
    monkeypatch.setattr(manager, "VENV_PATH", tmp_path / "venv")
    calls = []

    class Proc:
        pid = 1

        def __init__(self, cmd, **kw):
            calls.append((cmd, kw["env"]))

    monkeypatch.setattr(fm.subprocess, "Popen", Proc)
    monkeypatch.setattr(manager, "_read_training_output", lambda: None)

    monkeypatch.setattr(manager, "_gpu_free_mb", lambda: 100)
    assert "видеопамяти" in (await manager.start_training(dataset="chosen.jsonl"))["message"]
    monkeypatch.setattr(manager, "_gpu_free_mb", lambda: 11000)
    assert (await manager.start_training(dataset="../x.jsonl"))["status"] == "error"
    assert not calls

    config = fm.TrainingConfig(lora_rank=4, output_dir="../../evil")
    assert (await manager.start_training(config, dataset="chosen.jsonl"))["status"] == "ok"
    cmd, env = calls[0]
    assert cmd[cmd.index("--dataset") + 1].endswith("/chosen.jsonl")
    assert cmd[cmd.index("--output-dir") + 1] == str(manager.adapters_dir / "evil")
    assert cmd[cmd.index("--lora-rank") + 1] == "4"
    assert env["CUDA_VISIBLE_DEVICES"] == "0"


def test_finetune_routes_require_login():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from modules.llm.router_finetune import router

    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    assert client.get("/admin/finetune/adapters").status_code == 401
    assert client.post("/admin/finetune/train/start").status_code == 401
