"""Files the assistant may attach to its letters.

Each mailbox has a small library (price list, company card, presentation…) in
``data/email_files/<instance_id>/``. The assistant sees the list in its prompt
and asks for a file with a marker ``[[файл: имя]]`` anywhere in the reply; the
sender cuts the markers out and attaches the files. A marker survives the
approval queue untouched, so a manager sees — and may edit — what goes out.
"""

import mimetypes
import re
from pathlib import Path


FILES_DIR = Path("data/email_files")
MAX_FILE_SIZE = 20 * 1024 * 1024  # most mail servers refuse letters over ~25 MB
MAX_ATTACHMENTS = 5

MARKER_RE = re.compile(
    r"\[\[\s*(?:файл|file|вложение|attach(?:ment)?)\s*:\s*([^\]\n]+?)\s*\]\]", re.IGNORECASE
)


def _dir(instance_id: str) -> Path:
    safe = re.sub(r"[^\w.\-]", "_", instance_id)
    return FILES_DIR / safe


def safe_filename(name: str) -> str:
    name = (name or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    name = re.sub(r"[\x00-\x1f<>:\"|?*]", "", name).strip(". ")
    return name[:150] or "file"


def list_files(instance_id: str) -> list[dict]:
    folder = _dir(instance_id)
    if not folder.is_dir():
        return []
    files = []
    for path in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if path.is_file():
            files.append({"name": path.name, "size": path.stat().st_size})
    return files


def save_file(instance_id: str, name: str, data: bytes) -> dict:
    if len(data) > MAX_FILE_SIZE:
        raise ValueError(f"Файл больше {MAX_FILE_SIZE // (1024 * 1024)} МБ")
    folder = _dir(instance_id)
    folder.mkdir(parents=True, exist_ok=True)
    filename = safe_filename(name)
    (folder / filename).write_bytes(data)
    return {"name": filename, "size": len(data)}


def delete_file(instance_id: str, name: str) -> bool:
    path = _dir(instance_id) / safe_filename(name)
    if path.is_file():
        path.unlink()
        return True
    return False


def delete_all(instance_id: str) -> None:
    folder = _dir(instance_id)
    if folder.is_dir():
        for path in folder.iterdir():
            if path.is_file():
                path.unlink()
        folder.rmdir()


def _resolve(instance_id: str, wanted: str) -> Path | None:
    """Exact name, then case-insensitive, then the name without extension."""
    folder = _dir(instance_id)
    if not folder.is_dir():
        return None
    wanted = wanted.strip().strip("«»\"'")
    candidates = [p for p in folder.iterdir() if p.is_file()]
    for match in (
        lambda p: p.name == wanted,
        lambda p: p.name.lower() == wanted.lower(),
        lambda p: p.stem.lower() == wanted.lower(),
    ):
        for path in candidates:
            if match(path):
                return path
    return None


def extract_attachments(
    instance_id: str, text: str
) -> tuple[str, list[tuple[str, str, bytes]], list[str]]:
    """Cut the markers out of ``text``.

    Returns (clean text, [(filename, content_type, data)], names not found).
    """
    names: list[str] = []
    for m in MARKER_RE.finditer(text or ""):
        name = m.group(1).strip()
        if name and name not in names:
            names.append(name)
    clean = MARKER_RE.sub("", text or "")
    clean = re.sub(r"[ \t]+\n", "\n", clean)
    clean = re.sub(r"\n{3,}", "\n\n", clean).strip()

    files: list[tuple[str, str, bytes]] = []
    missing: list[str] = []
    for name in names[:MAX_ATTACHMENTS]:
        path = _resolve(instance_id, name)
        if not path:
            missing.append(name)
            continue
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        files.append((path.name, ctype, path.read_bytes()))
    missing.extend(names[MAX_ATTACHMENTS:])
    return clean, files, missing


def prompt_block(instance_id: str) -> str:
    """What the assistant is told about the files it can attach."""
    files = list_files(instance_id)
    if not files:
        return ""
    listing = "\n".join(f"- {f['name']}" for f in files)
    return (
        "Ты можешь приложить к письму файлы из этого списка (и только из него):\n"
        f"{listing}\n"
        "Чтобы приложить файл, напиши в ответе отдельной строкой [[файл: точное имя файла]]. "
        "Прикладывай файл только когда клиент о нём просит или он явно нужен для ответа; "
        "не придумывай файлов, которых нет в списке."
    )
