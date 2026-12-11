"""Add owner_id to knowledge_collections (shared vs private collections).

NULL = shared collection (legal/accounting codes, product docs) — every wiki
user sees it. Set = private — only the owner and wiki managers see it.

Schema only: every existing collection stays shared. Assigning owners to the
private ones is a data step done per installation with
``scripts/migrate_collection_owners.py`` (collection slugs are install-specific).

Revision ID: 0027_collection_owner
Revises: 0026_add_user_country
Create Date: 2026-12-11
"""

from typing import Union

import sqlalchemy as sa

from alembic import op


revision: str = "0027_collection_owner"
down_revision: Union[str, None] = "0026_add_user_country"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    # Plain ADD COLUMN, no batch rebuild: older installs have
    # ``base_dir DEFAULT "wiki-pages"`` (double-quoted → not a constant), which makes
    # SQLite refuse the copy of the table that batch_alter_table does.
    if op.get_bind().dialect.name == "sqlite":
        op.execute(
            "ALTER TABLE knowledge_collections ADD COLUMN owner_id INTEGER "
            "REFERENCES users(id) ON DELETE SET NULL"
        )
    else:
        op.add_column("knowledge_collections", sa.Column("owner_id", sa.Integer(), nullable=True))
        op.create_foreign_key(
            "fk_knowledge_collections_owner_id_users",
            "knowledge_collections",
            "users",
            ["owner_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_index("ix_knowledge_collections_owner_id", "knowledge_collections", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_knowledge_collections_owner_id", table_name="knowledge_collections")
    if op.get_bind().dialect.name != "sqlite":
        op.drop_constraint(
            "fk_knowledge_collections_owner_id_users", "knowledge_collections", type_="foreignkey"
        )
    op.drop_column("knowledge_collections", "owner_id")
