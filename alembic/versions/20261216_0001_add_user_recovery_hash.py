"""Add users.recovery_hash (self-registration, recovery by a 12-word phrase).

Revision ID: 0028_user_recovery_hash
Revises: 0027_collection_owner
Create Date: 2026-12-16
"""

from typing import Union

import sqlalchemy as sa

from alembic import op


revision: str = "0028_user_recovery_hash"
down_revision: Union[str, None] = "0027_collection_owner"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    # Plain ADD COLUMN + a separate unique index: SQLite can't add a UNIQUE column,
    # and a batch rebuild of `users` is not worth it for a nullable field.
    op.add_column("users", sa.Column("recovery_hash", sa.String(64), nullable=True))
    op.create_index("ix_users_recovery_hash", "users", ["recovery_hash"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_recovery_hash", table_name="users")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("recovery_hash")
