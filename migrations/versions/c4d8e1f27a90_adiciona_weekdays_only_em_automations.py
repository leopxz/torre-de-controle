"""adiciona weekdays_only em automations

Revision ID: c4d8e1f27a90
Revises: 29200db4adeb
Create Date: 2026-12-11 10:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4d8e1f27a90"
down_revision: str | Sequence[str] | None = "29200db4adeb"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # server_default: as automações que já existem recebem false (todos os dias contam).
    op.add_column(
        "automations",
        sa.Column("weekdays_only", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("automations", "weekdays_only")
