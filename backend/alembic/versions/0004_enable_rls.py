"""Enable Row Level Security on all tables (closes the Supabase Data API / PostgREST)

A API conecta como dona das tabelas (ou superuser no Docker local), que ignora RLS.
Sem policies, os papeis anon/authenticated do Supabase nao leem nem escrevem nada.

Revision ID: 0004_enable_rls
Revises: 0003_default_horizon_90_days
Create Date: 2026-12-02
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0004_enable_rls"
down_revision: Union[str, None] = "0003_default_horizon_90_days"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = (
    "barbershops",
    "users",
    "barbers",
    "services",
    "working_hours",
    "blocked_slots",
    "appointments",
    "blocked_phones",
    "alembic_version",
)


def upgrade() -> None:
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")


def downgrade() -> None:
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")
