"""Training dataset from a knowledge collection: one question-answer pair per section.

No model is involved, so an answer never contains anything the documents don't. Prose
sections are taken as they are; code sections (project_kb_service) only when they have a
docstring — «what it is and where it lives», since raw code teaches nothing by heart.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from pathlib import Path


logger = logging.getLogger(__name__)

PREFIX = "collection-"
MAX_ANSWER_CHARS = 1600  # ≈600 tokens of Russian: fits max_seq_length=768 with the question
MIN_ANSWER_CHARS = 60
SKIP_FILES = {"project-state.md"}  # a list of commits goes stale the next day

_CODE_TITLE = re.compile(r"^(?P<path>\S+)(?: · (?P<label>.+?))? \(строки (?P<lines>\d+–\d+)\)")
_DOCSTRING = re.compile(r'"""(.+?)"""', re.DOTALL)


def dataset_name(slug: str) -> str:
    return f"{PREFIX}{slug}.jsonl"


def slug_of(name: str) -> str | None:
    """Collection slug of a dataset made here, else None."""
    if name.startswith(PREFIX) and name.endswith(".jsonl"):
        return name[len(PREFIX) : -len(".jsonl")]
    return None


def _code_pair(title: str, body: str) -> tuple[str, str] | None:
    m = _CODE_TITLE.match(title)
    doc = _DOCSTRING.search(body)
    if not m or not doc:
        return None
    path, label, lines = m["path"], m["label"], m["lines"]
    text = re.sub(r"\n[ \t]+", "\n", doc.group(1)).strip()
    if not label or label == "модуль":
        return f"Для чего нужен файл {path}?", f"{path}:\n\n{text}"
    return f"Что делает {label} и где это в коде?", f"{label} — {path}, строки {lines}.\n\n{text}"


def build_pairs(filename: str, content: str) -> list[tuple[str, str]]:
    from app.services.wiki_rag_service import WikiRAGService, _chunk_sections

    if filename in SKIP_FILES:
        return []
    h1 = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
    doc_title = h1.group(1).strip() if h1 else Path(filename).stem
    sections = WikiRAGService(None)._split_md_by_headers(content)
    pairs: list[tuple[str, str]] = []
    if filename.startswith("code--"):
        candidates = (_code_pair(title, body) for title, body in sections)
        pairs = [(q, a[:MAX_ANSWER_CHARS]) for q, a in filter(None, candidates)]
    else:
        for title, body in _chunk_sections(sections, MAX_ANSWER_CHARS):
            answer = re.sub(r"!\[[^\]]*\]\([^)]*\)|<!--.*?-->", "", body, flags=re.DOTALL).strip()
            subject = f"«{title}»" if title == doc_title else f"«{title}» ({doc_title})"
            pairs.append((f"Расскажи про {subject}", answer))
    return [(q, a) for q, a in pairs if len(a) >= MIN_ANSWER_CHARS]


def write_dataset(files: list[Path], target: Path) -> int:
    count = 0
    seen: set[str] = set()
    tmp = target.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as out:
        for path in files:
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for question, answer in build_pairs(path.name, text):
                if answer in seen:
                    continue
                seen.add(answer)
                messages = [
                    {"from": "user", "value": question},
                    {"from": "assistant", "value": answer},
                ]
                out.write(json.dumps({"messages": messages}, ensure_ascii=False) + "\n")
                count += 1
    if count:
        tmp.replace(target)
    else:
        tmp.unlink()
    return count


async def generate(collection: dict, datasets_dir: Path) -> dict:
    """(Re)build the dataset of ``collection`` from its current documents."""
    from modules.knowledge.service import knowledge_collection_service

    names = await knowledge_collection_service.get_document_filenames(collection["id"])
    base = Path(collection.get("base_dir") or "wiki-pages")
    target = datasets_dir / dataset_name(collection["slug"])
    count = await asyncio.to_thread(write_dataset, [base / n for n in sorted(names)], target)
    if not count:
        return {"status": "error", "message": "В коллекции нет текста для обучения"}
    logger.info("dataset %s: %d dialogs", target.name, count)
    return {
        "status": "ok",
        "message": f"Датасет собран: {count} диалогов",
        "dataset": target.name,
        "stats": {"total_dialogs": count, "total_messages": count * 2},
    }
