"""troca weekdays_only por janela de operação

Revision ID: d7a3b9e2c510
Revises: c4d8e1f27a90
Create Date: 2026-12-14 09:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "d7a3b9e2c510"
down_revision: str | Sequence[str] | None = "c4d8e1f27a90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # server_default: as automações que já existem ficam com todos os dias, o dia inteiro.
    op.add_column(
        "automations",
        sa.Column(
            "active_days",
            postgresql.ARRAY(sa.SmallInteger()),
            server_default="{0,1,2,3,4,5,6}",
            nullable=False,
        ),
    )
    op.add_column(
        "automations",
        sa.Column("window_start", sa.Time(), server_default="00:00", nullable=False),
    )
    op.add_column("automations", sa.Column("window_end", sa.Time(), nullable=True))

    # Quem era "só dias úteis" passa a ter a janela de segunda a sexta, o dia inteiro.
    op.execute("UPDATE automations SET active_days = '{0,1,2,3,4}' WHERE weekdays_only")

    op.drop_column("automations", "weekdays_only")


def downgrade() -> None:
    """Downgrade schema.

    Atenção: os horários da janela (window_start e window_end) são perdidos. Só a regra
    "segunda a sexta" volta, como weekdays_only = true.
    """
    op.add_column(
        "automations",
        sa.Column("weekdays_only", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.execute("UPDATE automations SET weekdays_only = true WHERE active_days = '{0,1,2,3,4}'")
    op.drop_column("automations", "window_end")
    op.drop_column("automations", "window_start")
    op.drop_column("automations", "active_days")
