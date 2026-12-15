"""adiciona role (tipo de acesso) em users

Revision ID: e5b1c7a3d902
Revises: d7a3b9e2c510
Create Date: 2026-12-15 17:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e5b1c7a3d902"
down_revision: str | Sequence[str] | None = "d7a3b9e2c510"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # server_default "admin": quem já tem login continua podendo tudo, como antes.
    op.add_column(
        "users",
        sa.Column("role", sa.String(length=20), server_default="admin", nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema.

    Atenção: os logins somente leitura voltam a poder tudo (a coluna some).
    """
    op.drop_column("users", "role")
