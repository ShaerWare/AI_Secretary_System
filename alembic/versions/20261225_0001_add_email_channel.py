"""Add email_instances and email_messages (email channel).

Revision ID: 0030_email_channel
Revises: 0029_knowledge_site_feeds
Create Date: 2026-12-25
"""

from typing import Union

import sqlalchemy as sa

from alembic import op


revision: str = "0030_email_channel"
down_revision: Union[str, None] = "0029_knowledge_site_feeds"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    # create_all on startup may have made the tables already
    tables = sa.inspect(op.get_bind()).get_table_names()
    if "email_instances" not in tables:
        op.create_table(
            "email_instances",
            sa.Column("id", sa.String(50), primary_key=True),
            sa.Column("name", sa.String(100), nullable=False, unique=True, index=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default="0", index=True),
            sa.Column(
                "owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True, index=True
            ),
            sa.Column(
                "workspace_id",
                sa.Integer(),
                sa.ForeignKey("workspaces.id"),
                nullable=False,
                server_default="1",
            ),
            sa.Column("email_address", sa.String(255), nullable=False, server_default=""),
            sa.Column("display_name", sa.String(255), nullable=True),
            sa.Column("imap_host", sa.String(255), nullable=False, server_default=""),
            sa.Column("imap_port", sa.Integer(), nullable=False, server_default="993"),
            sa.Column("imap_ssl", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("imap_username", sa.String(255), nullable=True),
            sa.Column("imap_password", sa.String(500), nullable=True),
            sa.Column("imap_folder", sa.String(255), nullable=False, server_default="INBOX"),
            sa.Column("smtp_host", sa.String(255), nullable=False, server_default=""),
            sa.Column("smtp_port", sa.Integer(), nullable=False, server_default="465"),
            sa.Column("smtp_security", sa.String(20), nullable=False, server_default="ssl"),
            sa.Column("smtp_username", sa.String(255), nullable=True),
            sa.Column("smtp_password", sa.String(500), nullable=True),
            sa.Column("save_to_sent", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("poll_interval", sa.Integer(), nullable=False, server_default="60"),
            sa.Column("llm_backend", sa.String(50), nullable=False, server_default="vllm"),
            sa.Column("system_prompt", sa.Text(), nullable=True),
            sa.Column("llm_params", sa.Text(), nullable=True),
            sa.Column("rag_mode", sa.String(20), nullable=False, server_default="all"),
            sa.Column("knowledge_collection_ids", sa.Text(), nullable=True),
            sa.Column("signature", sa.Text(), nullable=True),
            sa.Column("allowed_senders", sa.Text(), nullable=True),
            sa.Column("blocked_senders", sa.Text(), nullable=True),
            sa.Column("max_replies_per_hour", sa.Integer(), nullable=False, server_default="5"),
            sa.Column("last_uid", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("uid_validity", sa.Integer(), nullable=True),
            sa.Column("last_poll_at", sa.DateTime(), nullable=True),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column("created", sa.DateTime(), nullable=True),
            sa.Column("updated", sa.DateTime(), nullable=True),
        )
    if "email_messages" not in tables:
        op.create_table(
            "email_messages",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("instance_id", sa.String(50), nullable=False, index=True),
            sa.Column("direction", sa.String(3), nullable=False),
            sa.Column("address", sa.String(255), nullable=False, index=True),
            sa.Column("subject", sa.String(500), nullable=True),
            sa.Column("message_id", sa.String(500), nullable=True, index=True),
            sa.Column("in_reply_to", sa.String(500), nullable=True),
            sa.Column("references", sa.Text(), nullable=True),
            sa.Column("imap_uid", sa.Integer(), nullable=True),
            sa.Column("session_id", sa.String(50), nullable=True, index=True),
            sa.Column("preview", sa.Text(), nullable=True),
            sa.Column("attachments", sa.Text(), nullable=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="processed"),
            sa.Column("note", sa.Text(), nullable=True),
            sa.Column("created", sa.DateTime(), nullable=True, index=True),
        )
        op.create_index(
            "ix_email_messages_thread",
            "email_messages",
            ["instance_id", "address", "direction"],
        )


def downgrade() -> None:
    op.drop_table("email_messages")
    op.drop_table("email_instances")
