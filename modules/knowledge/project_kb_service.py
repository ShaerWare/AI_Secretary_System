"""«Секретарь24» about itself: wiki, docs and source code in one knowledge collection.

The collection (slug ``dev-architecture``) is generated from the repository this
process runs from, so it always describes the code that is actually deployed:

- ``wiki--*.md``  — the user wiki (``wiki-pages/*.md``),
- ``docs--*.md``  — CLAUDE.md, docs/arch, Code-Patterns, README and other docs,
- ``site--*.md``  — Russian texts of ai-sekretar24.ru: the main page and the solution pages,
- ``code--*.md``  — source files, one section per function/class with line numbers,
- ``project-state.md`` — commit, date, recent changes.

Only files tracked by git are read (never .env, data/ or scraped news), and the
collection is always private: it holds code and server details, while client channels
use the wiki collection («default»), which this module keeps in step with the disk too.

The task does nothing on an install without a ``dev-architecture`` collection:
create it with ``scripts/migrate_project_kb.py``.
"""

from __future__ import annotations

import ast
import asyncio
import hashlib
import logging
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select

from db.database import AsyncSessionLocal
from db.retry import retry_on_busy
from modules.knowledge.access import PROJECT_KB_SLUG


logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
SLUG = PROJECT_KB_SLUG
WIKI_SLUG = "default"
OUT_DIR = Path("data/project-kb")
SOURCE_TYPE = "project"
SYNC_INTERVAL = 15 * 60

MAX_SOURCE_BYTES = 400_000
# Below WikiRAGService.MAX_SECTION_CHARS, so a block is indexed as one piece.
BLOCK_CHARS = 1700
BIG_CLASS_LINES = 60

CODE_EXT = {".py", ".vue", ".ts", ".js", ".sh", ".sql", ".yml", ".yaml", ".toml", ".service"}
# Generated, translated, third-party, demo or historical files: they are either not
# about this system or describe a state that is long gone.
EXCLUDE_PREFIXES = (
    ".claude/",
    ".github/ISSUE",
    "admin/docs/",
    "admin/public/",
    "admin/src/api/demo/",
    "docs/architecture/",
    "docs/assets/",
    "docs/digitax-",
    "docs/investment/",
    "docs/patches/",
    "docs/rag-",
    "docs/seo/",
    "docs/ADMIN_PANEL_SESSION_LOG.md",
    "docs/BOT_SYNC_ARCHITECTURE.md",
    "docs/IMPROVEMENT_PLAN.md",
    "docs/TASK_KANBAN_ROADMAP.md",
    "docs/stalker-workflow-plan.md",
    "landing/",
    "lidia-admin",
    "mobile/android/",
    "site/",
    "tax_data/",
    "tests/",
    "BACKLOG.md",
    "PROJECT_SUMMARY.md",
)
EXCLUDE_NAMES = {"i18n.ts", "package-lock.json"}
SITE_URL = "https://ai-sekretar24.ru"
# Russian only: /en/ and /kk/ are translations; /docs/ is the wiki, already collected.
SITE_MAIN = "site/v2/index.html"  # the built page: in the template the text sits in JS
SITE_PAGES = "site/v2/src/pages/ru/"
CODE_PATTERNS = "wiki-pages/dev-architecture/Code-Patterns.md"


@dataclass(frozen=True)
class KbDocument:
    filename: str
    title: str
    text: str


# ---------------------------------------------------------------- reading the repo


def _git(root: Path, *args: str) -> str:
    # safe.directory: production runs the service as another user than the checkout owner.
    result = subprocess.run(
        ["git", "-c", "safe.directory=*", "-c", "core.quotePath=false", "-C", str(root), *args],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return result.stdout


def tracked_files(root: Path) -> list[str]:
    return [p for p in _git(root, "ls-files", "-z").split("\0") if p]


def classify(path: str) -> Optional[str]:
    """``wiki`` | ``docs`` | ``site`` | ``code`` | None (not part of the collection)."""
    if path == CODE_PATTERNS:
        return "docs"
    p = Path(path)
    if path == SITE_MAIN or (path.startswith(SITE_PAGES) and p.suffix == ".md"):
        return "site"
    if path.startswith("wiki-pages/"):
        is_page = len(p.parts) == 2 and p.suffix == ".md" and not p.name.startswith("_")
        return "wiki" if is_page else None
    if path.startswith(EXCLUDE_PREFIXES) or p.name in EXCLUDE_NAMES:
        return None
    if p.suffix == ".md":
        return "docs"
    return "code" if p.suffix in CODE_EXT else None


# ---------------------------------------------------------------- rendering


def split_words(identifier: str) -> str:
    """«wiki_rag/loadCollection.py» → «wiki rag load collection py».

    The index keeps ``load_collection`` as one token; without the split words a plain
    question about "load collection" never reaches the function.
    """
    spaced = re.sub(r"(?<=[a-zа-я0-9])(?=[A-ZА-Я])", " ", identifier)
    return " ".join(w.lower() for w in re.split(r"[^A-Za-zА-Яа-яЁё0-9]+", spaced) if w)


def _code_section(path: str, label: str, start: int, end: int, lines: list[str]) -> str:
    # A leading space keeps «## …» comments from being parsed as markdown headers.
    body = "\n".join(f" {ln}" if ln.startswith("##") else ln for ln in lines[start - 1 : end])
    name = f"{path} · {label}" if label else path
    return (
        f"## {name} (строки {start}–{end})\n\n"
        f"Файл {path}: {split_words(f'{path} {label}')}\n\n{body.strip(chr(10))}\n"
    )


def _node_start(node: Any) -> int:
    decorators = getattr(node, "decorator_list", None) or []
    return min([node.lineno, *(d.lineno for d in decorators)])


def python_blocks(source: str) -> list[tuple[str, int, int]]:
    """(label, first line, last line) of the module head, functions, classes, methods."""
    tree = ast.parse(source)
    total = len(source.splitlines())
    defs = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    blocks: list[tuple[str, int, int]] = []
    pos = 1  # first line not covered yet

    def gap(upto: int, label: str) -> None:
        if upto >= pos:
            blocks.append((label, pos, upto))

    for node in tree.body:
        if not isinstance(node, defs):
            continue
        start, end = _node_start(node), node.end_lineno or node.lineno
        gap(start - 1, "модуль")
        pos = start
        if isinstance(node, ast.ClassDef) and end - start > BIG_CLASS_LINES:
            for item in node.body:
                if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                gap(_node_start(item) - 1, f"class {node.name}")
                item_end = item.end_lineno or item.lineno
                blocks.append((f"{node.name}.{item.name}", _node_start(item), item_end))
                pos = item_end + 1
            gap(end, f"class {node.name}")
        else:
            kind = "class" if isinstance(node, ast.ClassDef) else "def"
            blocks.append((f"{kind} {node.name}", start, end))
        pos = end + 1
    gap(total, "модуль")
    return blocks


_TOP_LEVEL = re.compile(
    r"^(export |async |function |const |class |interface |type |<\w|\w+\(\) *\{)"
)


def text_blocks(lines: list[str]) -> list[tuple[str, int, int]]:
    """Blocks of up to BLOCK_CHARS, preferably cut before a top-level declaration."""
    blocks: list[tuple[str, int, int]] = []
    start, size = 1, 0
    for n, line in enumerate(lines, 1):
        at_declaration = size > BLOCK_CHARS // 2 and _TOP_LEVEL.match(line)
        if n > start and (size + len(line) > BLOCK_CHARS or at_declaration):
            blocks.append(("", start, n - 1))
            start, size = n, 0
        size += len(line) + 1
    if lines:
        blocks.append(("", start, len(lines)))
    return blocks


def render_code(path: str, source: str) -> str:
    lines = source.splitlines()
    blocks: list[tuple[str, int, int]] = []
    if path.endswith(".py"):
        try:
            blocks = python_blocks(source)
        except (SyntaxError, ValueError):
            blocks = []
    blocks = blocks or text_blocks(lines)
    sections = [
        _code_section(path, label, start, end, lines)
        for label, start, end in blocks
        if any(ln.strip() for ln in lines[start - 1 : end])
    ]
    return f"# {path}\n\n" + "\n".join(sections)


_BOLD_TOPIC = re.compile(r"^\*\*(?P<title>[^*\n]{3,120})\*\*(?=.{400})", re.MULTILINE)


def render_markdown(path: str, text: str) -> tuple[str, str]:
    """(title, text). Text between the H1 and the first ## gets a header of its own:
    the indexer drops anything that precedes the first section."""
    if path.startswith("docs/arch/"):
        # There a topic is a page-long paragraph opening with **Its name**: make the name
        # a header, so the search ranks the topic by it instead of «… (продолжение 7)».
        text = _BOLD_TOPIC.sub(lambda m: f"## {m['title'].strip(' .:')}\n\n{m[0]}", text)
    h1 = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
    title = h1.group(1).strip() if h1 else Path(path).stem.replace("-", " ")
    first = re.search(r"^#{2,3}\s+", text, re.MULTILINE)
    if first:
        body_start = h1.end() if h1 and h1.end() < first.start() else 0
        if len(text[body_start : first.start()].strip()) >= 50:
            text = f"{text[:body_start]}\n\n## {title}\n\n{text[body_start:].lstrip()}"
    if not h1:
        text = f"# {title}\n\n{text}"
    return title, text


_FRONT = re.compile(r"\A\s*<!--\n(?P<meta>.*?)-->\s*", re.DOTALL)


def _site_document(path: str, url: str, name: str, title: str, desc: str, body: str) -> str:
    return (
        f"# Страница сайта: {name}\n\n## Страница сайта {url} — {name}\n\n"
        f"Адрес: {SITE_URL}{url}\nИсходник: {path}\nTitle: {title}\nDescription: {desc}\n\n"
        f"{body.strip()}\n"
    )


def render_site_page(path: str, text: str) -> tuple[str, str]:
    """A solution page: its front-matter comment becomes the first section with the URL."""
    front = _FRONT.match(text)
    meta = {}
    for line in front["meta"].splitlines() if front else []:
        key, sep, value = line.partition(":")
        if sep:
            meta[key.strip()] = value.strip()
    slug = Path(path).stem
    name = meta.get("name") or slug
    body = text[front.end() :] if front else text
    return f"Страница сайта: {name}", _site_document(
        path, f"/{slug}/", name, meta.get("title", ""), meta.get("description", ""), body
    )


def render_site_main(raw: str) -> tuple[str, str]:
    """The prerendered main page as markdown: headings, list items, table rows, FAQ."""
    import lxml.html

    doc = lxml.html.fromstring(raw)
    title = " ".join(doc.xpath("//title/text()")).strip()
    desc = " ".join(doc.xpath('//meta[@name="description"]/@content')).strip()
    root = (doc.xpath("//main") or [doc])[0]
    for el in root.xpath(".//script|.//style|.//svg|.//template|.//noscript|.//form"):
        el.drop_tree()
    marks = {"h1": "", "h2": "## ", "h3": "### ", "summary": "### ", "li": "- "}
    blocks = {*marks, "p", "div", "tr", "section", "article", "details", "figure", "pre", "br"}
    for el in list(root.iter()):
        if el.tag in blocks:
            el.text = f"\n{marks.get(el.tag, '')}{(el.text or '').lstrip()}"
            # into the last child's tail, or after the text when there are no children
            if len(el):
                el[-1].tail = (el[-1].tail or "") + "\n"
            else:
                el.text += "\n"
        elif el.tag in ("td", "th"):
            el.tail = " | " + (el.tail or "").strip()
        elif el.tag in ("a", "span", "small", "b") and not (el.tail or "").strip():
            el.tail = " " + (el.tail or "")
    lines = (re.sub(r"\s+", " ", ln).strip(" |") for ln in root.text_content().splitlines())
    body = "\n".join(f"\n{ln}\n" if ln.startswith("#") else ln for ln in lines if ln)
    name = "Главная страница"
    return f"Страница сайта: {name}", _site_document(SITE_MAIN, "/", name, title, desc, body)


def _state_document(root: Path, counts: dict[str, int]) -> KbDocument:
    head = _git(root, "log", "-1", "--date=short", "--format=%h от %cd").strip()
    recent = _git(root, "log", "-60", "--no-merges", "--date=short", "--format=- %cd %h %s").strip()
    title = "Секретарь24: версия базы знаний и последние изменения"
    text = (
        f"# {title}\n\n"
        "## Версия кода, по которой собрана коллекция\n\n"
        f"Коммит {head}. Документов: вики — {counts['wiki']}, документация — {counts['docs']}, "
        f"страницы сайта — {counts['site']}, файлов кода — {counts['code']}.\n\n"
        "## Как и как часто обновляется коллекция «Секретарь24» и вики\n\n"
        "Автоматически из репозитория: фоновая задача project-kb-sync, каждые "
        f"{SYNC_INTERVAL // 60} минут (modules/knowledge/project_kb_service.py). Сразу — кнопка "
        "«Обновить вики и код» в админке: Обучение → Cloud AI → Коллекции.\n\n"
        f"## Последние изменения (что нового в проекте)\n\n{recent}\n"
    )
    return KbDocument("project-state.md", title, text)


def build_documents(root: Path = REPO_ROOT) -> list[KbDocument]:
    documents: list[KbDocument] = []
    counts = {"wiki": 0, "docs": 0, "site": 0, "code": 0}
    for path in tracked_files(root):
        kind = classify(path)
        source = root / path
        if not kind or not source.is_file() or source.stat().st_size > MAX_SOURCE_BYTES:
            continue
        raw = source.read_text(encoding="utf-8", errors="replace")
        if not raw.strip():
            continue
        if kind == "code":
            title, text = path, render_code(path, raw)
        elif path == SITE_MAIN:
            title, text = render_site_main(raw)
        elif kind == "site":
            title, text = render_site_page(path, raw)
        else:
            title, text = render_markdown(path, raw)
        short = path.removeprefix("wiki-pages/").replace("/", "--").removesuffix(".md")
        if kind == "site":
            short = "main" if path == SITE_MAIN else Path(path).stem
        documents.append(KbDocument(f"{kind}--{short}.md", title, text))
        counts[kind] += 1
    if documents:
        documents.append(_state_document(root, counts))
    return documents


# ---------------------------------------------------------------- database


def _sections(text: str) -> int:
    return len(re.findall(r"^#{2,3}\s+.+$", text, re.MULTILINE))


@retry_on_busy()
async def _apply_rows(
    collection_id: int, workspace_id: int, documents: list[KbDocument], source_type: str
) -> int:
    """Make rows of ``source_type`` equal ``documents``; returns the number of changes.

    Rows of other source types (files a person uploaded) are never touched.
    """
    from modules.knowledge.models import KnowledgeDocument

    wanted = {d.filename: d for d in documents}
    changes = 0
    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                select(KnowledgeDocument).where(KnowledgeDocument.collection_id == collection_id)
            )
        ).scalars()
        present: set[str] = set()
        for row in rows:
            doc = wanted.get(row.filename)
            if doc is None:
                if row.source_type == source_type:
                    await session.delete(row)
                    changes += 1
                continue
            present.add(row.filename)
            new = (doc.title[:500], len(doc.text.encode("utf-8")), _sections(doc.text))
            if (row.title, row.file_size_bytes, row.section_count) != new:
                row.title, row.file_size_bytes, row.section_count = new
                changes += 1
        # filename is unique across ALL collections: a page someone filed elsewhere stays there.
        taken = set(
            (
                await session.execute(
                    select(KnowledgeDocument.filename).where(
                        KnowledgeDocument.collection_id.is_distinct_from(collection_id)
                    )
                )
            ).scalars()
        )
        for name, doc in wanted.items():
            if name in present or name in taken:
                continue
            session.add(
                KnowledgeDocument(
                    filename=name,
                    title=doc.title[:500],
                    source_type=source_type,
                    file_size_bytes=len(doc.text.encode("utf-8")),
                    section_count=_sections(doc.text),
                    collection_id=collection_id,
                    workspace_id=workspace_id,
                )
            )
            changes += 1
        await session.commit()
    return changes


def write_documents(documents: list[KbDocument], out_dir: Path) -> int:
    """Bring ``out_dir`` to exactly ``documents``; returns the number of changed files."""
    out_dir.mkdir(parents=True, exist_ok=True)
    wanted = {d.filename for d in documents}
    changed = 0
    for old in out_dir.glob("*.md"):
        if old.name not in wanted:
            old.unlink()
            changed += 1
    for doc in documents:
        target = out_dir / doc.filename
        data = doc.text.encode("utf-8")
        if target.is_file() and target.read_bytes() == data:
            continue
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(target)
        changed += 1
    return changed


# ---------------------------------------------------------------- sync


def _wiki_documents(root: Path) -> list[KbDocument]:
    out = []
    for path in tracked_files(root):
        if classify(path) == "wiki" and (root / path).is_file():
            text = (root / path).read_text(encoding="utf-8", errors="replace")
            h1 = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
            name = Path(path).name
            title = h1.group(1).strip() if h1 else Path(path).stem.replace("-", " ")
            out.append(KbDocument(name, title, text))
    return out


def _digest(documents: list[KbDocument]) -> str:
    h = hashlib.sha256()
    for doc in documents:
        h.update(doc.filename.encode())
        h.update(hashlib.sha256(doc.text.encode("utf-8")).digest())
    return h.hexdigest()


class ProjectKbService:
    def __init__(self, root: Path = REPO_ROOT, out_dir: Path = OUT_DIR) -> None:
        self.root = root
        self.out_dir = out_dir
        self._lock = asyncio.Lock()
        # What the in-memory index was last built from. Nothing after a restart: startup has
        # just indexed the same files, so the first sync re-indexes only if it changed them
        # (rebuilding the Vector Search group on every start is heavy for a small server).
        self._indexed: dict[str, str] = {}

    async def sync(self) -> dict:
        """Refresh the wiki collection and, where it exists, the project collection."""
        async with self._lock:
            try:
                wiki = await self._sync_wiki()
                project = await self._sync_project()
            except (subprocess.SubprocessError, FileNotFoundError) as e:
                # Docker image without .git: nothing to build from, keep what is there.
                logger.warning("project-kb: git is not available, skipped: %s", e)
                return {"status": "skipped", "reason": "git недоступен"}
        return {"status": "ok", "wiki": wiki, "project": project}

    async def _sync_wiki(self) -> dict:
        from modules.knowledge.service import knowledge_collection_service

        collection = await knowledge_collection_service.get_by_slug(WIKI_SLUG)
        documents = await asyncio.to_thread(_wiki_documents, self.root)
        if not collection or not documents:
            return {"status": "absent"}
        changes = await _apply_rows(
            collection["id"], collection.get("workspace_id") or 1, documents, "wiki"
        )
        base_dir = Path(collection.get("base_dir") or "wiki-pages")
        await self._reindex_if_changed(collection, base_dir, documents, changes)
        return {"documents": len(documents), "changed": changes}

    async def _sync_project(self) -> dict:
        from modules.knowledge.service import knowledge_collection_service

        collection = await knowledge_collection_service.get_by_slug(SLUG)
        if not collection:
            return {"status": "absent"}
        if collection.get("owner_id") is None:
            # Shared = readable by every user and public widget; this one holds the code.
            logger.error("project-kb: collection %s has no owner, not filling it", SLUG)
            return {"status": "error", "reason": "у коллекции нет владельца"}
        if Path(collection.get("base_dir") or "") != self.out_dir:
            return {"status": "error", "reason": "запустите scripts/migrate_project_kb.py"}
        documents = await asyncio.to_thread(build_documents, self.root)
        if not documents:
            return {"status": "error", "reason": "репозиторий пуст"}
        changed = await asyncio.to_thread(write_documents, documents, self.out_dir)
        rows = await _apply_rows(
            collection["id"], collection.get("workspace_id") or 1, documents, SOURCE_TYPE
        )
        await self._reindex_if_changed(collection, self.out_dir, documents, changed + rows)
        if changed:
            logger.info("project-kb: %d documents, %d changed", len(documents), changed)
        return {"documents": len(documents), "changed": changed}

    async def _reindex_if_changed(
        self, collection: dict, base_dir: Path, documents: list[KbDocument], changes: int
    ) -> None:
        from modules.knowledge.site_feed_service import _reindex

        digest = await asyncio.to_thread(_digest, documents)
        slug = collection["slug"]
        known = self._indexed.get(slug)
        if known == digest or (known is None and not changes):
            self._indexed[slug] = digest
            return
        await _reindex(collection["id"], base_dir, slug)
        self._indexed[slug] = digest


project_kb_service = ProjectKbService()


async def sync_project_kb() -> None:
    """Periodic task body (`project-kb-sync`)."""
    await project_kb_service.sync()
