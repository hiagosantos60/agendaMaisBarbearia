import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, SmallInteger, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Barbershop(Base):
    __tablename__ = "barbershops"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    whatsapp_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="America/Sao_Paulo")
    slot_interval_minutes: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=30)
    booking_horizon_days: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=90)
    min_lead_time_minutes: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=30)
    max_active_bookings_per_phone: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=2
    )
    telegram_chat_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    telegram_link_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notify_manager_on_all_bookings: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    users = relationship("User", back_populates="barbershop", cascade="all, delete-orphan")
    barbers = relationship("Barber", back_populates="barbershop", cascade="all, delete-orphan")
    services = relationship("Service", back_populates="barbershop", cascade="all, delete-orphan")
    blocked_slots = relationship(
        "BlockedSlot", back_populates="barbershop", cascade="all, delete-orphan"
    )
    appointments = relationship(
        "Appointment", back_populates="barbershop", cascade="all, delete-orphan"
    )
    blocked_phones = relationship(
        "BlockedPhone", back_populates="barbershop", cascade="all, delete-orphan"
    )
