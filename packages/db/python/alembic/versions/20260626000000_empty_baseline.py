"""empty baseline

Revision ID: 20260626000000
Revises:
Create Date: 2026-06-26 00:00:00.000000

Prisma owns the initial schema. Alembic starts with an empty baseline and is reserved
for additive Python-side migrations if a future service needs them.
"""

from __future__ import annotations

from collections.abc import Sequence

revision: str = "20260626000000"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
