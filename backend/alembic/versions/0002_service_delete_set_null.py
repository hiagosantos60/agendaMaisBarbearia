"""Allow deleting services safely while preserving appointment snapshots

Revision ID: 0002_service_delete_set_null
Revises: 0001_initial_schema
Create Date: 2026-11-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_service_delete_set_null"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("appointments_service_id_fkey", "appointments", type_="foreignkey")
    op.alter_column(
        "appointments",
        "service_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=True,
    )
    op.create_foreign_key(
        "appointments_service_id_fkey",
        "appointments",
        "services",
        ["service_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("appointments_service_id_fkey", "appointments", type_="foreignkey")
    op.alter_column(
        "appointments",
        "service_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )
    op.create_foreign_key(
        "appointments_service_id_fkey",
        "appointments",
        "services",
        ["service_id"],
        ["id"],
        ondelete="RESTRICT",
    )
