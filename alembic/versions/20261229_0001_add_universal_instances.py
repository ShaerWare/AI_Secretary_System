"""Add universal_instances (bots/widgets/mailboxes kept on both machines).

Revision ID: 0031_universal_instances
Revises: 0030_email_channel
Create Date: 2026-12-29
"""

from typing import Union

import sqlalchemy as sa

from alembic import op


revision: str = "0031_universal_instances"
down_revision: Union[str, None] = "0030_email_channel"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    # create_all on startup may have made the table already
    if "universal_instances" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "universal_instances",
        sa.Column("kind", sa.String(20), primary_key=True),
        sa.Column("instance_id", sa.String(50), primary_key=True),
        sa.Column("state", sa.String(20), nullable=False, server_default="active"),
        sa.Column("base_hash", sa.String(64), nullable=True),
        sa.Column("missing_collections", sa.Text(), nullable=True),
        sa.Column("warnings", sa.Text(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("synced_at", sa.DateTime(), nullable=True),
        sa.Column("created", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("universal_instances")
