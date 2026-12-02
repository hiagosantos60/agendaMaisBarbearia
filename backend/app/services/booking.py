import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timezone import get_zoneinfo, to_local, utc_now
from app.models import Appointment, Barber, Barbershop, BlockedPhone, Service
from app.services.antispam import PhoneValidationError, normalize_br_phone
from app.services.availability import get_barber_day_availability


class BookingError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class BookingConflictError(BookingError):
    def __init__(
        self, message: str = "Este horario acabou de ser reservado. Escolha outro horario."
    ) -> None:
        super().__init__(message, status_code=409)


async def create_appointment(
    db: AsyncSession,
    *,
    barbershop: Barbershop,
    barber: Barber,
    service: Service,
    starts_at: datetime,
    customer_name: str,
    customer_phone_raw: str,
    source: str = "online",
    notes: str | None = None,
    now_utc: datetime | None = None,
) -> Appointment:
    current_utc = now_utc or utc_now()
    tz = get_zoneinfo(barbershop.timezone)

    clean_name = " ".join((customer_name or "").strip().split())
    if len(clean_name) < 2:
        raise BookingError("Informe um nome valido (minimo 2 caracteres).", status_code=422)

    try:
        normalized_phone = normalize_br_phone(
            customer_phone_raw, require_mobile=(source == "online")
        )
    except PhoneValidationError as exc:
        raise BookingError(str(exc), status_code=422) from exc

    if starts_at.tzinfo is None:
        starts_local = starts_at.replace(tzinfo=tz)
    else:
        starts_local = starts_at.astimezone(tz)

    ends_local = starts_local + timedelta(minutes=service.duration_minutes)

    if source == "online":
        if not barbershop.is_active:
            raise BookingError("Esta barbearia esta temporariamente indisponivel.", status_code=403)
        if not barber.is_active or barber.barbershop_id != barbershop.id:
            raise BookingError("Barbeiro indisponivel para agendamento.", status_code=404)
        if not service.is_active or service.barbershop_id != barbershop.id:
            raise BookingError("Servico indisponivel para agendamento.", status_code=404)

        blocked_phone = await db.execute(
            select(BlockedPhone.id).where(
                BlockedPhone.barbershop_id == barbershop.id,
                BlockedPhone.phone == normalized_phone,
            )
        )
        if blocked_phone.scalar_one_or_none() is not None:
            raise BookingError(
                "Nao foi possivel concluir o agendamento online para este telefone. Entre em contato pelo WhatsApp da barbearia.",
                status_code=403,
            )

        today_local = current_utc.astimezone(tz).date()
        max_date = today_local + timedelta(days=barbershop.booking_horizon_days)
        target_date = starts_local.date()
        if target_date < today_local or target_date > max_date:
            raise BookingError(
                f"Escolha uma data entre hoje e os proximos {barbershop.booking_horizon_days} dias.",
                status_code=400,
            )

        active_count_result = await db.execute(
            select(func.count(Appointment.id)).where(
                Appointment.barbershop_id == barbershop.id,
                Appointment.customer_phone == normalized_phone,
                Appointment.status == "confirmed",
                Appointment.starts_at >= current_utc,
            )
        )
        active_count = active_count_result.scalar_one()
        if active_count >= barbershop.max_active_bookings_per_phone:
            raise BookingError(
                f"Este telefone ja possui {active_count} agendamento(s) ativo(s). Para remarcar ou agendar mais horarios, fale pelo WhatsApp da barbearia.",
                status_code=429,
            )

        available_slots = await get_barber_day_availability(
            db,
            barbershop=barbershop,
            barber=barber,
            service=service,
            target_date=target_date,
            now_utc=current_utc,
        )
        requested_utc = starts_local.astimezone(UTC)
        if not any(slot.starts_at.astimezone(UTC) == requested_utc for slot in available_slots):
            raise BookingConflictError(
                "Este horario nao esta mais disponivel para este barbeiro. Escolha outro horario."
            )
    else:
        if barber.barbershop_id != barbershop.id:
            raise BookingError("Barbeiro nao pertence a esta barbearia.", status_code=404)
        if service.barbershop_id != barbershop.id:
            raise BookingError("Servico nao pertence a esta barbearia.", status_code=404)

    appointment = Appointment(
        barbershop_id=barbershop.id,
        barber_id=barber.id,
        service_id=service.id,
        barber_name_snapshot=barber.name,
        service_name_snapshot=service.name,
        price_cents_snapshot=service.price_cents,
        starts_at=starts_local.astimezone(UTC),
        ends_at=ends_local.astimezone(UTC),
        customer_name=clean_name,
        customer_phone=normalized_phone,
        status="confirmed",
        source=source,
        public_token=secrets.token_urlsafe(24),
        notes=(notes or "").strip() or None,
    )
    db.add(appointment)

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise BookingConflictError() from exc

    await db.refresh(appointment)
    return appointment


def generate_ics_content(appointment: Appointment, barbershop: Barbershop) -> str:
    """Gera arquivo .ics padrao RFC 5545 para o cliente adicionar o horario na agenda do celular."""
    start_utc = appointment.starts_at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    end_utc = appointment.ends_at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    stamp_utc = utc_now().strftime("%Y%m%dT%H%M%SZ")
    local_start = to_local(appointment.starts_at, barbershop.timezone)

    def _escape(value: str) -> str:
        return value.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")

    summary = _escape(f"{appointment.service_name_snapshot} - {barbershop.name}")
    description = _escape(
        f"Agendamento confirmado com {appointment.barber_name_snapshot} em {barbershop.name} "
        f"no dia {local_start.strftime('%d/%m/%Y as %H:%M')}."
    )
    location = _escape(barbershop.address or barbershop.name)

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//AgendaBarbearia//PT-BR",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{appointment.id}@agendabarbearia",
        f"DTSTAMP:{stamp_utc}",
        f"DTSTART:{start_utc}",
        f"DTEND:{end_utc}",
        f"SUMMARY:{summary}",
        f"DESCRIPTION:{description}",
        f"LOCATION:{location}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"
