"""
Assign owners to private knowledge collections (needs alembic 0027_collection_owner).

A collection with owner_id NULL is shared (legal/accounting codes, product docs);
one with an owner is private — only that user and wiki managers (admins) see it.
Every collection not listed in PRIVATE stays as it is (new installs: shared).

Usage:
    python scripts/migrate_collection_owners.py --dry-run   # show what would change
    python scripts/migrate_collection_owners.py             # apply

All SQL inside migrate() runs within a single IMMEDIATE transaction.
If anything fails, the entire migration is rolled back — no partial state.
"""

import sqlite3
import sys
from pathlib import Path


DB_PATH = Path(__file__).parent.parent / "data" / "secretary.db"

# collection slug → owner username. Slugs missing on this install are skipped.
PRIVATE: dict[str, str] = {
    # StalkerElectric
    "amocrm": "stalkerelectric",
    "woocommerce": "stalkerelectric",
    "stalker-stock": "stalkerelectric",
    # Platform owner's own projects and internal architecture
    "github-shaerware-bizzio": "shaerware",
    "github-shaerware-cashsnapp-backend": "shaerware",
    "dev-architecture": "shaerware",
}

DRY_RUN = "--dry-run" in sys.argv


def migrate(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(knowledge_collections)")}
    if "owner_id" not in cols:
        raise RuntimeError("knowledge_collections.owner_id missing — run `alembic upgrade head`")

    users = dict(conn.execute("SELECT username, id FROM users WHERE username IS NOT NULL"))
    for slug, username in PRIVATE.items():
        row = conn.execute(
            "SELECT id, name, owner_id FROM knowledge_collections WHERE slug = ?", (slug,)
        ).fetchone()
        if row is None:
            print(f"  skip  {slug}: no such collection")
            continue
        if username not in users:
            raise RuntimeError(f"user {username!r} (owner of {slug}) not found")
        col_id, name, current = row
        owner_id = users[username]
        if current == owner_id:
            print(f"  same  {slug} ({name}) → {username}")
            continue
        print(f"  set   {slug} ({name}): owner {current} → {username} (id {owner_id})")
        conn.execute(
            "UPDATE knowledge_collections SET owner_id = ? WHERE id = ?", (owner_id, col_id)
        )

    shared = [
        r[0]
        for r in conn.execute(
            "SELECT slug FROM knowledge_collections WHERE owner_id IS NULL ORDER BY id"
        )
    ]
    print(f"  shared ({len(shared)}): {', '.join(shared)}")


def main() -> None:
    if not DB_PATH.exists():
        print(f"Database not found: {DB_PATH}")
        sys.exit(1)

    conn = sqlite3.connect(str(DB_PATH))
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")

    try:
        conn.execute("BEGIN IMMEDIATE")
        migrate(conn)
        if DRY_RUN:
            conn.rollback()
            print("Dry run — nothing written")
            return
        conn.commit()
        print("Migration completed successfully")
    except Exception as e:
        conn.rollback()
        print(f"Migration FAILED, rolled back: {e}")
        sys.exit(1)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
