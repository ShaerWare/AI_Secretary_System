"""
One collection about «Секретарь24»: wiki + docs + code (modules/knowledge/project_kb_service.py).

- collection ``dev-architecture`` (created if missing) gets the new name and base_dir;
- the GitHub snapshot of the same repository (``github-shaerware-ai-secretary-system``) is
  removed with its documents, and every reference to it now points at the collection above;
- the documents themselves are filled in by the ``project-kb-sync`` task (every 15 minutes).

The collection holds source code and server details, so it must have an owner (private).

Usage:
    python scripts/migrate_project_kb.py --dry-run [--owner USERNAME]
    python scripts/migrate_project_kb.py [--owner USERNAME]

All SQL inside migrate() runs within a single IMMEDIATE transaction.
If anything fails, the entire migration is rolled back — no partial state.
"""

import argparse
import json
import sqlite3
import sys
from pathlib import Path


DB_PATH = Path(__file__).parent.parent / "data" / "secretary.db"

SLUG = "dev-architecture"
OLD_SLUG = "github-shaerware-ai-secretary-system"
NAME = "Секретарь24 — вики, документация и код"
DESCRIPTION = (
    "Всё о проекте в одной коллекции: вики, CLAUDE.md, docs/arch и исходный код. "
    "Собирается автоматически из репозитория, вручную не править."
)
BASE_DIR = "data/project-kb"
CLIENT_CHANNELS = ("widget_instances", "bot_instances", "whatsapp_instances", "email_instances")


def _owner_id(conn: sqlite3.Connection, username: str | None) -> int:
    if username:
        row = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    else:
        row = conn.execute(
            "SELECT id FROM users WHERE role = 'admin' ORDER BY username = 'shaerware' DESC, id"
        ).fetchone()
    if row is None:
        raise RuntimeError("owner not found: pass --owner USERNAME")
    return row[0]


def _tables_with(conn: sqlite3.Connection, column: str) -> list[str]:
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    return [
        t for t in tables if column in {r[1] for r in conn.execute(f'PRAGMA table_info("{t}")')}
    ]


def _repoint(conn: sqlite3.Connection, old: int, new: int) -> None:
    for table in _tables_with(conn, "knowledge_collection_ids"):
        rows = conn.execute(
            f'SELECT rowid, knowledge_collection_ids FROM "{table}" '
            "WHERE knowledge_collection_ids IS NOT NULL"
        ).fetchall()
        for rowid, raw in rows:
            try:
                ids = json.loads(raw)
            except (TypeError, ValueError):
                continue
            if not isinstance(ids, list) or old not in ids:
                continue
            fixed = list(dict.fromkeys(new if i == old else i for i in ids))
            print(f"  {table} #{rowid}: {ids} → {fixed}")
            conn.execute(
                f'UPDATE "{table}" SET knowledge_collection_ids = ? WHERE rowid = ?',
                (json.dumps(fixed), rowid),
            )
    for table in _tables_with(conn, "knowledge_collection_id"):
        n = conn.execute(
            f'UPDATE "{table}" SET knowledge_collection_id = ? WHERE knowledge_collection_id = ?',
            (new, old),
        ).rowcount
        if n:
            print(f"  {table}: {n} rows re-pointed")


def _refuse_public_channels(conn: sqlite3.Connection, collection_id: int) -> None:
    """A widget answers with the collections it is configured with, private or not."""
    found = []
    for table in CLIENT_CHANNELS:
        if table not in _tables_with(conn, "knowledge_collection_ids"):
            continue
        for rowid, raw in conn.execute(
            f'SELECT id, knowledge_collection_ids FROM "{table}" '
            "WHERE knowledge_collection_ids IS NOT NULL"
        ):
            if collection_id in json.loads(raw or "[]"):
                found.append(f"{table}/{rowid}")
    if found:
        raise RuntimeError(
            f"collection {collection_id} would put the source code into client channels: "
            f"{', '.join(found)}. Detach it from them first."
        )


def migrate(conn: sqlite3.Connection, owner: str | None) -> None:
    row = conn.execute(
        "SELECT id, owner_id FROM knowledge_collections WHERE slug = ?", (SLUG,)
    ).fetchone()
    if row is None:
        new_id = conn.execute(
            "INSERT INTO knowledge_collections"
            "(name, slug, description, enabled, base_dir, workspace_id, owner_id) "
            "VALUES (?, ?, ?, 1, ?, 1, ?)",
            (NAME, SLUG, DESCRIPTION, BASE_DIR, _owner_id(conn, owner)),
        ).lastrowid
        print(f"  created collection {new_id}")
    else:
        new_id, current_owner = row
        owner_id = _owner_id(conn, owner) if owner or current_owner is None else current_owner
        conn.execute(
            "UPDATE knowledge_collections SET name = ?, description = ?, base_dir = ?, "
            "owner_id = ?, enabled = 1, updated = CURRENT_TIMESTAMP WHERE id = ?",
            (NAME, DESCRIPTION, BASE_DIR, owner_id, new_id),
        )
        # Rows of the former bootstrap script; the task writes its own.
        n = conn.execute(
            "DELETE FROM knowledge_documents WHERE collection_id = ? "
            "AND source_type = 'dev-architecture'",
            (new_id,),
        ).rowcount
        print(f"  collection {new_id}: owner {owner_id}, removed {n} old document rows")

    old = conn.execute(
        "SELECT id FROM knowledge_collections WHERE slug = ?", (OLD_SLUG,)
    ).fetchone()
    if old is None:
        _refuse_public_channels(conn, new_id)
        print("  no GitHub snapshot of the project, nothing to merge")
        return
    old_id = old[0]
    _repoint(conn, old_id, new_id)
    _refuse_public_channels(conn, new_id)
    docs = conn.execute(
        "DELETE FROM knowledge_documents WHERE collection_id = ?", (old_id,)
    ).rowcount
    projects = conn.execute(
        "DELETE FROM github_repo_projects WHERE collection_id = ?", (old_id,)
    ).rowcount
    conn.execute("DELETE FROM knowledge_collections WHERE id = ?", (old_id,))
    print(f"  removed collection {old_id}: {docs} documents, {projects} GitHub project")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--owner", help="username of the collection owner (default: an admin)")
    args = parser.parse_args()
    if not DB_PATH.exists():
        print(f"Database not found: {DB_PATH}")
        sys.exit(1)

    conn = sqlite3.connect(str(DB_PATH), isolation_level=None)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    try:
        conn.execute("BEGIN IMMEDIATE")
        migrate(conn, args.owner)
        conn.execute("ROLLBACK" if args.dry_run else "COMMIT")
        print("Dry run, nothing saved" if args.dry_run else "Migration complete")
    except Exception as e:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        print(f"Migration failed, rolled back: {e}")
        sys.exit(1)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
