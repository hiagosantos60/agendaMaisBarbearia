"""Initial multi-tenant barbershop schema with per-barber exclusion constraint

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-11-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist;")

    op.create_table(
        "barbershops",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("whatsapp_phone", sa.String(length=20), nullable=False),
        sa.Column("address", sa.String(length=255), nullable=True),
        sa.Column(
            "timezone", sa.String(length=64), nullable=False, server_default="America/Sao_Paulo"
        ),
        sa.Column("slot_interval_minutes", sa.SmallInteger(), nullable=False, server_default="30"),
        sa.Column("booking_horizon_days", sa.SmallInteger(), nullable=False, server_default="14"),
        sa.Column("min_lead_time_minutes", sa.SmallInteger(), nullable=False, server_default="30"),
        sa.Column(
            "max_active_bookings_per_phone", sa.SmallInteger(), nullable=False, server_default="2"
        ),
        sa.Column("telegram_chat_id", sa.String(length=64), nullable=True),
        sa.Column("telegram_link_token", sa.String(length=64), nullable=True),
        sa.Column(
            "notify_manager_on_all_bookings",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("slug", name="uq_barbershops_slug"),
    )
    op.create_index("ix_barbershops_slug", "barbershops", ["slug"], unique=True)

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "barbershop_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("barbershops.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False, server_default="barber"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("role IN ('manager', 'barber')", name="ck_users_role"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index("ix_users_barbershop_id", "users", ["barbershop_id"], unique=False)
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "barbers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "barbershop_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("barbershops.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("telegram_chat_id", sa.String(length=64), nullable=True),
        sa.Column("telegram_link_token", sa.String(length=64), nullable=True),
        sa.Column("sort_order", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("user_id", name="uq_barbers_user_id"),
    )
    op.create_index("ix_barbers_barbershop_id", "barbers", ["barbershop_id"], unique=False)

    op.create_table(
        "services",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "barbershop_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("barbershops.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("duration_minutes", sa.SmallInteger(), nullable=False),
        sa.Column("price_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sort_order", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.CheckConstraint("duration_minutes > 0", name="ck_services_duration_positive"),
        sa.CheckConstraint("price_cents >= 0", name="ck_services_price_non_negative"),
    )
    op.create_index("ix_services_barbershop_id", "services", ["barbershop_id"], unique=False)

    op.create_table(
        "working_hours",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "barber_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("barbers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("weekday", sa.SmallInteger(), nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("open_time", sa.Time(), nullable=False),
        sa.Column("close_time", sa.Time(), nullable=False),
        sa.Column("break_start", sa.Time(), nullable=True),
        sa.Column("break_end", sa.Time(), nullable=True),
        sa.UniqueConstraint("barber_id", "weekday", name="uq_working_hours_barber_weekday"),
        sa.CheckConstraint("weekday >= 0 AND weekday <= 6", name="ck_working_hours_weekday"),
        sa.CheckConstraint("close_time > open_time", name="ck_working_hours_open_before_close"),
        sa.CheckConstraint(
            "(break_start IS NULL AND break_end IS NULL) OR "
            "(break_start IS NOT NULL AND break_end IS NOT NULL AND break_end > break_start)",
            name="ck_working_hours_break_valid",
        ),
    )
    op.create_index("ix_working_hours_barber_id", "working_hours", ["barber_id"], unique=False)

    op.create_table(
        "blocked_slots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "barbershop_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("barbershops.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "barber_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("barbers.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("all_day", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("reason", sa.String(length=160), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("ends_at > starts_at", name="ck_blocked_slots_ends_after_starts"),
    )
    op.create_index(
        "ix_blocked_slots_shop_range",
        "blocked_slots",
        ["barbershop_id", "starts_at", "ends_at"],
        unique=False,
    )
    op.create_index("ix_blocked_slots_barber_id", "blocked_slots", ["barber_id"], unique=False)

    op.create_table(
        "appointments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "barbershop_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("barbershops.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "barber_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("barbers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "service_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("services.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("barber_name_snapshot", sa.String(length=120), nullable=False),
        sa.Column("service_name_snapshot", sa.String(length=100), nullable=False),
        sa.Column("price_cents_snapshot", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("customer_name", sa.String(length=120), nullable=False),
        sa.Column("customer_phone", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="confirmed"),
        sa.Column("source", sa.String(length=20), nullable=False, server_default="online"),
        sa.Column("public_token", sa.String(length=64), nullable=False),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("ends_at > starts_at", name="ck_appointments_ends_after_starts"),
        sa.CheckConstraint(
            "status IN ('confirmed', 'cancelled', 'completed', 'no_show')",
            name="ck_appointments_status",
        ),
        sa.CheckConstraint("source IN ('online', 'manual')", name="ck_appointments_source"),
        sa.UniqueConstraint("public_token", name="uq_appointments_public_token"),
    )
    op.create_index("ix_appointments_public_token", "appointments", ["public_token"], unique=True)
    op.create_index(
        "ix_appointments_shop_starts", "appointments", ["barbershop_id", "starts_at"], unique=False
    )
    op.create_index(
        "ix_appointments_barber_starts", "appointments", ["barber_id", "starts_at"], unique=False
    )
    op.create_index(
        "ix_appointments_shop_phone",
        "appointments",
        ["barbershop_id", "customer_phone"],
        unique=False,
    )

    op.execute(
        """
        ALTER TABLE appointments
        ADD CONSTRAINT no_overlapping_confirmed_appointments_per_barber
        EXCLUDE USING gist (
            barber_id WITH =,
            tstzrange(starts_at, ends_at, '[)') WITH &&
        )
        WHERE (status = 'confirmed');
        """
    )

    op.create_table(
        "blocked_phones",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "barbershop_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("barbershops.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.String(length=160), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("barbershop_id", "phone", name="uq_blocked_phones_shop_phone"),
    )
    op.create_index(
        "ix_blocked_phones_barbershop_id", "blocked_phones", ["barbershop_id"], unique=False
    )


def downgrade() -> None:
    op.drop_table("blocked_phones")
    op.drop_table("appointments")
    op.drop_table("blocked_slots")
    op.drop_table("working_hours")
    op.drop_table("services")
    op.drop_table("barbers")
    op.drop_table("users")
    op.drop_table("barbershops")
