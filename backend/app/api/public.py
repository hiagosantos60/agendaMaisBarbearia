import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_active_barbershop_by_slug, get_client_ip
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_form_token, verify_form_token
from app.core.timezone import to_local
from app.models import Appointment, Barber, Barbershop, Service
from app.schemas.api import (
    DaySummaryOut,
    PublicAppointmentCreate,
    PublicAppointmentOut,
    PublicBarberOut,
    PublicBarbershopOut,
    PublicServiceOut,
    TimeSlotOut,
)
from app.services.antispam import (
    booking_rate_limiter,
    format_br_phone,
    verify_turnstile_token,
)
from app.services.availability import get_barber_available_days, get_barber_day_availability
from app.services.booking import BookingError, create_appointment, generate_ics_content
from app.services.telegram import (
    build_client_cancel_whatsapp_url,
    collect_notification_recipients,
    format_new_appointment_telegram_payload,
    send_notifications_with_timeout,
)

router = APIRouter(prefix="/api/public", tags=["public"])


def _to_public_appointment_out(
    appointment: Appointment, barbershop: Barbershop
) -> PublicAppointmentOut:
    local_start = to_local(appointment.starts_at, barbershop.timezone)
    return PublicAppointmentOut(
        public_token=appointment.public_token,
        barbershop_slug=barbershop.slug,
        barbershop_name=barbershop.name,
        barbershop_address=barbershop.address,
        barber_name=appointment.barber_name_snapshot,
        service_name=appointment.service_name_snapshot,
        price_cents=appointment.price_cents_snapshot,
        starts_at=appointment.starts_at,
        ends_at=appointment.ends_at,
        starts_at_local_label=local_start.strftime("%H:%M"),
        date_local_label=local_start.strftime("%d/%m/%Y"),
        customer_name=appointment.customer_name,
        customer_phone_display=format_br_phone(appointment.customer_phone),
        status=appointment.status,
        whatsapp_contact_url=build_client_cancel_whatsapp_url(appointment, barbershop),
        ics_download_url=f"/api/public/{barbershop.slug}/appointments/{appointment.public_token}/calendar.ics",
    )


@router.get("/{slug}", response_model=PublicBarbershopOut)
async def get_public_barbershop(
    barbershop: Barbershop = Depends(get_active_barbershop_by_slug),
    db: AsyncSession = Depends(get_db),
):
    barbers_result = await db.execute(
        select(Barber)
        .where(Barber.barbershop_id == barbershop.id, Barber.is_active.is_(True))
        .order_by(Barber.sort_order.asc(), Barber.name.asc())
    )
    services_result = await db.execute(
        select(Service)
        .where(Service.barbershop_id == barbershop.id, Service.is_active.is_(True))
        .order_by(Service.sort_order.asc(), Service.name.asc())
    )
    settings = get_settings()

    return PublicBarbershopOut(
        id=barbershop.id,
        slug=barbershop.slug,
        name=barbershop.name,
        whatsapp_phone=barbershop.whatsapp_phone,
        address=barbershop.address,
        timezone=barbershop.timezone,
        booking_horizon_days=barbershop.booking_horizon_days,
        barbers=[
            PublicBarberOut(id=b.id, name=b.name, sort_order=b.sort_order)
            for b in barbers_result.scalars().all()
        ],
        services=[
            PublicServiceOut(
                id=s.id,
                name=s.name,
                duration_minutes=s.duration_minutes,
                price_cents=s.price_cents,
                sort_order=s.sort_order,
            )
            for s in services_result.scalars().all()
        ],
        form_token=create_form_token(barbershop.slug),
        turnstile_site_key=settings.turnstile_site_key if settings.turnstile_enabled else "",
    )


@router.get("/{slug}/available-days", response_model=list[DaySummaryOut])
async def get_public_available_days(
    barber_id: uuid.UUID = Query(...),
    service_id: uuid.UUID = Query(...),
    barbershop: Barbershop = Depends(get_active_barbershop_by_slug),
    db: AsyncSession = Depends(get_db),
):
    barber = (
        await db.execute(
            select(Barber).where(
                Barber.id == barber_id,
                Barber.barbershop_id == barbershop.id,
                Barber.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if barber is None:
        raise HTTPException(status_code=404, detail="Barbeiro nao encontrado.")

    service = (
        await db.execute(
            select(Service).where(
                Service.id == service_id,
                Service.barbershop_id == barbershop.id,
                Service.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if service is None:
        raise HTTPException(status_code=404, detail="Servico nao encontrado.")

    summaries = await get_barber_available_days(
        db, barbershop=barbershop, barber=barber, service=service
    )
    return [
        DaySummaryOut(
            date=item.day,
            weekday=item.weekday,
            is_open=item.is_open,
            available_count=item.available_count,
        )
        for item in summaries
    ]


@router.get("/{slug}/availability", response_model=list[TimeSlotOut])
async def get_public_availability(
    barber_id: uuid.UUID = Query(...),
    service_id: uuid.UUID = Query(...),
    target_date: date = Query(..., alias="date"),
    barbershop: Barbershop = Depends(get_active_barbershop_by_slug),
    db: AsyncSession = Depends(get_db),
):
    barber = (
        await db.execute(
            select(Barber).where(
                Barber.id == barber_id,
                Barber.barbershop_id == barbershop.id,
                Barber.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if barber is None:
        raise HTTPException(status_code=404, detail="Barbeiro nao encontrado.")

    service = (
        await db.execute(
            select(Service).where(
                Service.id == service_id,
                Service.barbershop_id == barbershop.id,
                Service.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if service is None:
        raise HTTPException(status_code=404, detail="Servico nao encontrado.")

    slots = await get_barber_day_availability(
        db,
        barbershop=barbershop,
        barber=barber,
        service=service,
        target_date=target_date,
    )
    return [
        TimeSlotOut(starts_at=s.starts_at, ends_at=s.ends_at, label=s.label)
        for s in slots
    ]


@router.post(
    "/{slug}/appointments",
    response_model=PublicAppointmentOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_public_appointment(
    payload: PublicAppointmentCreate,
    request: Request,
    barbershop: Barbershop = Depends(get_active_barbershop_by_slug),
    db: AsyncSession = Depends(get_db),
):
    # Camada 1: Honeypot invisivel
    if payload.website.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nao foi possivel validar sua solicitacao.",
        )

    # Camada 2: Token assinado + tempo minimo de preenchimento humano
    token_ok, token_error = verify_form_token(payload.form_token, barbershop.slug)
    if not token_ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=token_error)

    # Camada 3: Rate limit por IP (conta apenas agendamentos concluidos, ver registro abaixo)
    client_ip = get_client_ip(request)
    allowed, rate_error = booking_rate_limiter.is_allowed(barbershop.slug, client_ip)
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=rate_error)

    # Camada 4: Cloudflare Turnstile (quando configurado em producao)
    if not await verify_turnstile_token(payload.turnstile_token, client_ip):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Falha na verificacao anti-bot. Tente confirmar novamente.",
        )

    barber = (
        await db.execute(
            select(Barber).where(
                Barber.id == payload.barber_id,
                Barber.barbershop_id == barbershop.id,
                Barber.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if barber is None:
        raise HTTPException(status_code=404, detail="Barbeiro nao encontrado.")

    service = (
        await db.execute(
            select(Service).where(
                Service.id == payload.service_id,
                Service.barbershop_id == barbershop.id,
                Service.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if service is None:
        raise HTTPException(status_code=404, detail="Servico nao encontrado.")

    # Camada 5: Telefone BR estrito, blacklist, limite por telefone e ExclusionConstraint
    try:
        appointment = await create_appointment(
            db,
            barbershop=barbershop,
            barber=barber,
            service=service,
            starts_at=payload.starts_at,
            customer_name=payload.customer_name,
            customer_phone_raw=payload.customer_phone,
            source="online",
        )
    except BookingError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    # So agendamentos concluidos gastam a cota do IP (erro de digitacao ou 409 nao bloqueiam o cliente)
    booking_rate_limiter.record(barbershop.slug, client_ip)

    # Envio dentro da requisicao: no Cloud Run a CPU e cortada depois que a resposta sai
    recipients = collect_notification_recipients(barbershop, barber)
    if recipients:
        tg_text, wa_url = format_new_appointment_telegram_payload(appointment, barbershop)
        await send_notifications_with_timeout(recipients, tg_text, wa_url)

    return _to_public_appointment_out(appointment, barbershop)


@router.get("/{slug}/appointments/{public_token}", response_model=PublicAppointmentOut)
async def get_public_appointment(
    public_token: str,
    barbershop: Barbershop = Depends(get_active_barbershop_by_slug),
    db: AsyncSession = Depends(get_db),
):
    appointment = (
        await db.execute(
            select(Appointment).where(
                Appointment.public_token == public_token,
                Appointment.barbershop_id == barbershop.id,
            )
        )
    ).scalar_one_or_none()
    if appointment is None:
        raise HTTPException(status_code=404, detail="Agendamento nao encontrado.")

    return _to_public_appointment_out(appointment, barbershop)


@router.get("/{slug}/appointments/{public_token}/calendar.ics")
async def download_appointment_ics(
    public_token: str,
    barbershop: Barbershop = Depends(get_active_barbershop_by_slug),
    db: AsyncSession = Depends(get_db),
):
    appointment = (
        await db.execute(
            select(Appointment).where(
                Appointment.public_token == public_token,
                Appointment.barbershop_id == barbershop.id,
            )
        )
    ).scalar_one_or_none()
    if appointment is None:
        raise HTTPException(status_code=404, detail="Agendamento nao encontrado.")

    ics = generate_ics_content(appointment, barbershop)
    return Response(
        content=ics,
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="agendamento-{barbershop.slug}.ics"'
        },
    )
