"""Set default booking horizon to 90 days (3 months)

Revision ID: 0003_default_horizon_90_days
Revises: 0002_service_delete_set_null
Create Date: 2026-11-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_default_horizon_90_days"
down_revision: Union[str, None] = "0002_service_delete_set_null"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "barbershops",
        "booking_horizon_days",
        existing_type=sa.SmallInteger(),
        server_default="90",
    )
    op.execute(
        "UPDATE barbershops SET booking_horizon_days = 90 WHERE booking_horizon_days = 14;"
    )


def downgrade() -> None:
    op.alter_column(
        "barbershops",
        "booking_horizon_days",
        existing_type=sa.SmallInteger(),
        server_default="14",
    )
