"""Add site_visits and site_own_addresses (cookie-free counter of the public site).

Revision ID: 0032_site_visits
Revises: 0031_universal_instances
Create Date: 2027-01-02
"""

from typing import Union

import sqlalchemy as sa

from alembic import op


revision: str = "0032_site_visits"
down_revision: Union[str, None] = "0031_universal_instances"
branch_labels: Union[str, None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    # create_all on startup may have made the tables already
    existing = sa.inspect(op.get_bind()).get_table_names()
    if "site_visits" not in existing:
        op.create_table(
            "site_visits",
            sa.Column("view_id", sa.String(40), primary_key=True),
            sa.Column("day", sa.String(10), nullable=False),
            sa.Column("ts", sa.DateTime(), nullable=False),
            sa.Column("visitor", sa.String(24), nullable=False),
            sa.Column("ip_key", sa.String(24), nullable=False),
            sa.Column("path", sa.String(200), nullable=False),
            sa.Column("source", sa.String(100), nullable=False),
            sa.Column("device", sa.String(10), nullable=False),
            sa.Column("seconds", sa.Integer(), nullable=False),
            sa.Column("acted", sa.Boolean(), nullable=False),
            sa.Column("bot", sa.Boolean(), nullable=False),
            sa.Column("from_log", sa.Boolean(), nullable=False),
        )
        op.create_index("ix_site_visits_day_visitor", "site_visits", ["day", "visitor"])
    if "site_own_addresses" not in existing:
        op.create_table(
            "site_own_addresses",
            sa.Column("day", sa.String(10), primary_key=True),
            sa.Column("ip_key", sa.String(24), primary_key=True),
        )


def downgrade() -> None:
    op.drop_table("site_own_addresses")
    op.drop_table("site_visits")
