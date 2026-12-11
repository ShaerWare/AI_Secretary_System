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
    with op.batch_alter_table("knowledge_collections") as batch:
        batch.add_column(sa.Column("owner_id", sa.Integer(), nullable=True))
        batch.create_index("ix_knowledge_collections_owner_id", ["owner_id"])
        batch.create_foreign_key(
            "fk_knowledge_collections_owner_id_users",
            "users",
            ["owner_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("knowledge_collections") as batch:
        batch.drop_constraint("fk_knowledge_collections_owner_id_users", type_="foreignkey")
        batch.drop_index("ix_knowledge_collections_owner_id")
        batch.drop_column("owner_id")
