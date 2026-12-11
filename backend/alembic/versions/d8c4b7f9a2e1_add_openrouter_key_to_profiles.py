"""add encrypted per-user OpenRouter key

Revision ID: d8c4b7f9a2e1
Revises: c1a2b3d4e5f6
Create Date: 2026-12-06
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "d8c4b7f9a2e1"
down_revision = "c1a2b3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "user_profiles",
        sa.Column("openrouter_api_key_encrypted", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("user_profiles", "openrouter_api_key_encrypted")
