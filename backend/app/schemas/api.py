import uuid
from datetime import date, datetime, time
from typing import Literal
from zoneinfo import available_timezones

from pydantic import BaseModel, EmailStr, Field, field_validator

# --- Public Schemas ---


class PublicBarberOut(BaseModel):
    id: uuid.UUID
    name: str
    sort_order: int


class PublicServiceOut(BaseModel):
    id: uuid.UUID
    name: str
    duration_minutes: int
    price_cents: int
    sort_order: int


class PublicBarbershopOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    whatsapp_phone: str
    address: str | None
    timezone: str
    booking_horizon_days: int
    barbers: list[PublicBarberOut]
    services: list[PublicServiceOut]
    form_token: str
    turnstile_site_key: str


class TimeSlotOut(BaseModel):
    starts_at: datetime
    ends_at: datetime
    label: str


class DaySummaryOut(BaseModel):
    date: date
    weekday: int
    is_open: bool
    available_count: int


class PublicAppointmentCreate(BaseModel):
    barber_id: uuid.UUID
    service_id: uuid.UUID
    starts_at: datetime
    customer_name: str = Field(..., min_length=2, max_length=120)
    customer_phone: str = Field(..., min_length=8, max_length=25)
    # Camadas anti-bot
    form_token: str = Field(..., min_length=10, max_length=128)
    website: str = Field(default="", max_length=120)  # Honeypot invisivel
    turnstile_token: str | None = Field(default=None, max_length=2048)


class PublicAppointmentOut(BaseModel):
    public_token: str
    barbershop_slug: str
    barbershop_name: str
    barbershop_address: str | None
    barber_name: str
    service_name: str
    price_cents: int
    starts_at: datetime
    ends_at: datetime
    starts_at_local_label: str
    date_local_label: str
    customer_name: str
    customer_phone_display: str
    status: str
    whatsapp_contact_url: str
    ics_download_url: str


# --- Auth Schemas ---


class LoginRequest(BaseModel):
    slug: str = Field(..., min_length=2, max_length=64)
    email: EmailStr
    password: str = Field(..., min_length=4, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class AuthMeOut(BaseModel):
    user_id: uuid.UUID
    name: str
    email: str
    role: Literal["manager", "barber"]
    barbershop_id: uuid.UUID
    barbershop_slug: str
    barbershop_name: str
    barber_id: uuid.UUID | None
    barber_name: str | None


# --- Admin Schemas ---


class AdminAppointmentOut(BaseModel):
    id: uuid.UUID
    barber_id: uuid.UUID
    barber_name: str
    service_id: uuid.UUID | None
    service_name: str
    price_cents: int
    starts_at: datetime
    ends_at: datetime
    local_date: str
    local_time: str
    customer_name: str
    customer_phone: str
    customer_phone_display: str
    whatsapp_url: str
    status: Literal["confirmed", "cancelled", "completed", "no_show"]
    source: Literal["online", "manual"]
    notes: str | None
    created_at: datetime


class ManualAppointmentCreate(BaseModel):
    barber_id: uuid.UUID | None = None
    service_id: uuid.UUID
    starts_at: datetime
    customer_name: str = Field(..., min_length=2, max_length=120)
    customer_phone: str = Field(..., min_length=8, max_length=25)
    notes: str | None = Field(default=None, max_length=255)


class AppointmentStatusUpdate(BaseModel):
    status: Literal["confirmed", "cancelled", "completed", "no_show"]


class WorkingHoursDayIn(BaseModel):
    weekday: int = Field(..., ge=0, le=6)
    is_open: bool
    open_time: time
    close_time: time
    break_start: time | None = None
    break_end: time | None = None

    @field_validator("close_time")
    @classmethod
    def _validate_close_after_open(cls, value: time, info) -> time:
        open_t = info.data.get("open_time")
        if open_t is not None and value <= open_t:
            raise ValueError("Horario de fechamento deve ser maior que o de abertura.")
        return value

    @field_validator("break_end")
    @classmethod
    def _validate_break(cls, value: time | None, info) -> time | None:
        break_s = info.data.get("break_start")
        if (break_s is None) != (value is None):
            raise ValueError("Informe inicio e fim do intervalo de almoco, ou deixe ambos vazios.")
        if break_s is not None and value is not None and value <= break_s:
            raise ValueError("Fim do intervalo deve ser maior que o inicio.")
        return value


class WorkingHoursUpdateRequest(BaseModel):
    days: list[WorkingHoursDayIn] = Field(..., min_length=7, max_length=7)
    apply_to_all: bool = False


class WorkingHoursDayOut(BaseModel):
    weekday: int
    is_open: bool
    open_time: time
    close_time: time
    break_start: time | None
    break_end: time | None


class BlockedSlotCreate(BaseModel):
    scope: Literal["barber", "barbershop"] = "barber"
    barber_id: uuid.UUID | None = None
    mode: Literal["time_range", "full_day", "date_range"] = "time_range"
    start_date: date
    end_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    reason: str | None = Field(default=None, max_length=160)


class BlockedSlotOut(BaseModel):
    id: uuid.UUID
    barber_id: uuid.UUID | None
    barber_name: str | None
    is_global: bool
    starts_at: datetime
    ends_at: datetime
    all_day: bool
    local_label: str
    reason: str | None
    # Preenchido na criacao: agendamentos confirmados que continuam marcados dentro do bloqueio
    conflicting_appointments: int = 0


class AdminBarberOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID | None
    name: str
    phone: str | None
    email: str | None
    role: str | None
    is_active: bool
    sort_order: int
    telegram_connected: bool


class AdminBarberCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=25)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)


class AdminBarberUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=25)
    is_active: bool | None = None
    new_password: str | None = Field(default=None, min_length=6, max_length=128)


class AdminServiceOut(BaseModel):
    id: uuid.UUID
    name: str
    duration_minutes: int
    price_cents: int
    sort_order: int
    is_active: bool


class AdminServiceCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    duration_minutes: int = Field(..., ge=10, le=240)
    price_cents: int = Field(..., ge=0, le=500000)


class AdminServiceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    duration_minutes: int | None = Field(default=None, ge=10, le=240)
    price_cents: int | None = Field(default=None, ge=0, le=500000)
    is_active: bool | None = None


class BarbershopSettingsOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    whatsapp_phone: str
    address: str | None
    timezone: str
    slot_interval_minutes: int
    booking_horizon_days: int
    min_lead_time_minutes: int
    max_active_bookings_per_phone: int
    notify_manager_on_all_bookings: bool
    barbershop_telegram_connected: bool
    barber_telegram_connected: bool
    telegram_bot_username: str
    telegram_bot_configured: bool


class BarbershopSettingsUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    whatsapp_phone: str | None = Field(default=None, min_length=8, max_length=25)
    address: str | None = Field(default=None, max_length=255)
    slot_interval_minutes: int | None = Field(default=None, ge=10, le=60)
    booking_horizon_days: int | None = Field(default=None, ge=1, le=90)
    min_lead_time_minutes: int | None = Field(default=None, ge=0, le=720)
    max_active_bookings_per_phone: int | None = Field(default=None, ge=1, le=10)
    notify_manager_on_all_bookings: bool | None = None
    timezone: str | None = Field(default=None, max_length=64)

    @field_validator("timezone")
    @classmethod
    def _validate_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if value not in available_timezones():
            raise ValueError("Fuso horario invalido.")
        return value


class BlockedPhoneCreate(BaseModel):
    phone: str = Field(..., min_length=8, max_length=25)
    reason: str | None = Field(default=None, max_length=160)


class BlockedPhoneOut(BaseModel):
    id: uuid.UUID
    phone: str
    phone_display: str
    reason: str | None
    created_at: datetime


class TelegramTargetRequest(BaseModel):
    target: Literal["barber", "barbershop"] = "barber"
    barber_id: uuid.UUID | None = None


class TelegramManualChatIdRequest(BaseModel):
    target: Literal["barber", "barbershop"] = "barber"
    barber_id: uuid.UUID | None = None
    chat_id: str = Field(..., min_length=3, max_length=64)


class TelegramLinkOut(BaseModel):
    link_token: str
    deep_link_url: str | None
    bot_username: str
    bot_configured: bool


class MessageOut(BaseModel):
    message: str
