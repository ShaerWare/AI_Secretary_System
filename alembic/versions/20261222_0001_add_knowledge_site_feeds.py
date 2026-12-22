"""Add knowledge_site_feeds (site knowledge feeds mirrored into collections).

Revision ID: 0029_knowledge_site_feeds
Revises: 0028_user_recovery_hash
Create Date: 2026-12-22
"""

from typing import Union

import sqlalchemy as sa

from alembic import op


revision: str = "0029_knowledge_site_feeds"
down_revision: Union[str, None] = "0028_user_recovery_hash"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    # create_all on startup may have made the table already
    if "knowledge_site_feeds" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "knowledge_site_feeds",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("url", sa.String(500), nullable=False, unique=True),
        sa.Column("token", sa.String(500), nullable=True),
        sa.Column(
            "collection_id",
            sa.Integer(),
            sa.ForeignKey("knowledge_collections.id"),
            nullable=True,
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("last_synced", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("sync_status", sa.String(20), nullable=False, server_default="idle"),
        sa.Column("document_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("content_hash", sa.String(64), nullable=True),
        sa.Column("generated_at", sa.String(64), nullable=True),
        sa.Column(
            "workspace_id",
            sa.Integer(),
            sa.ForeignKey("workspaces.id"),
            nullable=False,
            server_default="1",
        ),
        sa.Column("created", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index(
        "ix_knowledge_site_feeds_collection_id", "knowledge_site_feeds", ["collection_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_knowledge_site_feeds_collection_id", table_name="knowledge_site_feeds")
    op.drop_table("knowledge_site_feeds")
