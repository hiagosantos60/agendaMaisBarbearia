import secrets
import uuid
from datetime import UTC, date, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AuthContext,
    get_client_ip,
    get_current_auth,
    require_manager,
    resolve_managed_barber,
)
from app.cli.seed import build_default_working_hours
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import hash_password
from app.core.timezone import combine_local, local_now, to_local
from app.models import (
    Appointment,
    Barber,
    Barbershop,
    BlockedPhone,
    BlockedSlot,
    Service,
    User,
    WorkingHours,
)
from app.schemas.api import (
    AdminAppointmentOut,
    AdminBarberCreate,
    AdminBarberOut,
    AdminBarberUpdate,
    AdminServiceCreate,
    AdminServiceOut,
    AdminServiceUpdate,
    AppointmentStatusUpdate,
    BarbershopSettingsOut,
    BarbershopSettingsUpdate,
    BlockedPhoneCreate,
    BlockedPhoneOut,
    BlockedSlotCreate,
    BlockedSlotOut,
    ManualAppointmentCreate,
    MessageOut,
    TelegramLinkOut,
    TelegramManualChatIdRequest,
    TelegramTargetRequest,
    WorkingHoursDayOut,
    WorkingHoursUpdateRequest,
)
from app.services.antispam import PhoneValidationError, format_br_phone, normalize_br_phone
from app.services.booking import BookingError, create_appointment
from app.services.telegram import (
    build_whatsapp_url,
    find_chat_id_for_link_token,
    send_telegram_message,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _to_admin_appointment_out(appointment: Appointment, barbershop: Barbershop) -> AdminAppointmentOut:
    local_start = to_local(appointment.starts_at, barbershop.timezone)
    wa_text = (
        f"Ola {appointment.customer_name}! Sobre seu horario na {barbershop.name} "
        f"em {local_start.strftime('%d/%m as %H:%M')} ({appointment.service_name_snapshot})."
    )
    return AdminAppointmentOut(
        id=appointment.id,
        barber_id=appointment.barber_id,
        barber_name=appointment.barber_name_snapshot,
        service_id=appointment.service_id,
        service_name=appointment.service_name_snapshot,
        price_cents=appointment.price_cents_snapshot,
        starts_at=appointment.starts_at,
        ends_at=appointment.ends_at,
        local_date=local_start.strftime("%Y-%m-%d"),
        local_time=local_start.strftime("%H:%M"),
        customer_name=appointment.customer_name,
        customer_phone=appointment.customer_phone,
        customer_phone_display=format_br_phone(appointment.customer_phone),
        whatsapp_url=build_whatsapp_url(appointment.customer_phone, wa_text),
        status=appointment.status,
        source=appointment.source,
        notes=appointment.notes,
        created_at=appointment.created_at,
    )


def _format_blocked_slot_label(slot: BlockedSlot, tz_name: str) -> str:
    local_start = to_local(slot.starts_at, tz_name)
    local_end = to_local(slot.ends_at, tz_name)
    if slot.all_day:
        inclusive_end = (local_end - timedelta(seconds=1)).date()
        if local_start.date() == inclusive_end:
            return f"{local_start.strftime('%d/%m/%Y')} (Dia inteiro)"
        return f"{local_start.strftime('%d/%m/%Y')} ate {inclusive_end.strftime('%d/%m/%Y')}"
    return (
        f"{local_start.strftime('%d/%m/%Y')} "
        f"das {local_start.strftime('%H:%M')} as {local_end.strftime('%H:%M')}"
    )


# --- Agenda / Agendamentos ---


@router.get("/appointments", response_model=list[AdminAppointmentOut])
async def list_appointments(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    barber_id: uuid.UUID | None = Query(default=None),
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    today = local_now(auth.barbershop.timezone).date()
    start_d = start_date or today
    end_d = end_date or (start_d + timedelta(days=6))

    range_start = combine_local(start_d, time(0, 0), auth.barbershop.timezone)
    range_end = combine_local(end_d + timedelta(days=1), time(0, 0), auth.barbershop.timezone)

    stmt = select(Appointment).where(
        Appointment.barbershop_id == auth.barbershop.id,
        Appointment.starts_at >= range_start,
        Appointment.starts_at < range_end,
    )

    if not auth.is_manager:
        if auth.barber is None:
            return []
        if barber_id is not None and barber_id != auth.barber.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Voce so pode visualizar sua propria agenda.",
            )
        stmt = stmt.where(Appointment.barber_id == auth.barber.id)
    elif barber_id is not None:
        stmt = stmt.where(Appointment.barber_id == barber_id)

    stmt = stmt.order_by(Appointment.starts_at.asc())
    appointments = (await db.execute(stmt)).scalars().all()
    return [_to_admin_appointment_out(appt, auth.barbershop) for appt in appointments]


@router.post(
    "/appointments",
    response_model=AdminAppointmentOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_manual_appointment(
    payload: ManualAppointmentCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    barber = await resolve_managed_barber(db, auth, payload.barber_id)

    service = (
        await db.execute(
            select(Service).where(
                Service.id == payload.service_id,
                Service.barbershop_id == auth.barbershop.id,
            )
        )
    ).scalar_one_or_none()
    if service is None:
        raise HTTPException(status_code=404, detail="Servico nao encontrado.")

    try:
        appointment = await create_appointment(
            db,
            barbershop=auth.barbershop,
            barber=barber,
            service=service,
            starts_at=payload.starts_at,
            customer_name=payload.customer_name,
            customer_phone_raw=payload.customer_phone,
            source="manual",
            notes=payload.notes,
        )
    except BookingError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return _to_admin_appointment_out(appointment, auth.barbershop)


@router.patch("/appointments/{appointment_id}/status", response_model=AdminAppointmentOut)
async def update_appointment_status(
    appointment_id: uuid.UUID,
    payload: AppointmentStatusUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    appointment = (
        await db.execute(
            select(Appointment).where(
                Appointment.id == appointment_id,
                Appointment.barbershop_id == auth.barbershop.id,
            )
        )
    ).scalar_one_or_none()
    if appointment is None:
        raise HTTPException(status_code=404, detail="Agendamento nao encontrado.")

    if not auth.is_manager:
        if auth.barber is None or appointment.barber_id != auth.barber.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Voce so pode alterar agendamentos da sua propria agenda.",
            )

    appointment.status = payload.status
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Nao foi possivel reativar este horario pois ja existe outro agendamento confirmado no mesmo periodo.",
        ) from exc

    await db.refresh(appointment)
    return _to_admin_appointment_out(appointment, auth.barbershop)


# --- Rotina Semanal (Working Hours) ---


@router.get("/barbers/{barber_id}/working-hours", response_model=list[WorkingHoursDayOut])
async def get_barber_working_hours(
    barber_id: uuid.UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    barber = await resolve_managed_barber(db, auth, barber_id)
    rows = (
        await db.execute(
            select(WorkingHours)
            .where(WorkingHours.barber_id == barber.id)
            .order_by(WorkingHours.weekday.asc())
        )
    ).scalars().all()

    return [
        WorkingHoursDayOut(
            weekday=r.weekday,
            is_open=r.is_open,
            open_time=r.open_time,
            close_time=r.close_time,
            break_start=r.break_start,
            break_end=r.break_end,
        )
        for r in rows
    ]


@router.put("/barbers/{barber_id}/working-hours", response_model=list[WorkingHoursDayOut])
async def update_barber_working_hours(
    barber_id: uuid.UUID,
    payload: WorkingHoursUpdateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    weekdays = {d.weekday for d in payload.days}
    if weekdays != {0, 1, 2, 3, 4, 5, 6}:
        raise HTTPException(
            status_code=422, detail="Envie todos os 7 dias da semana (0 a 6)."
        )

    barber = await resolve_managed_barber(db, auth, barber_id)

    if payload.apply_to_all and not auth.is_manager:
        raise HTTPException(
            status_code=403,
            detail="Apenas o gerente pode aplicar a rotina para todos os barbeiros.",
        )

    if payload.apply_to_all:
        target_barbers = (
            await db.execute(
                select(Barber).where(Barber.barbershop_id == auth.barbershop.id)
            )
        ).scalars().all()
    else:
        target_barbers = [barber]

    for target in target_barbers:
        existing_rows = (
            await db.execute(
                select(WorkingHours).where(WorkingHours.barber_id == target.id)
            )
        ).scalars().all()
        by_day = {r.weekday: r for r in existing_rows}

        for day_in in payload.days:
            row = by_day.get(day_in.weekday)
            if row is None:
                row = WorkingHours(
                    barber_id=target.id,
                    weekday=day_in.weekday,
                    is_open=day_in.is_open,
                    open_time=day_in.open_time,
                    close_time=day_in.close_time,
                    break_start=day_in.break_start,
                    break_end=day_in.break_end,
                )
                db.add(row)
            else:
                row.is_open = day_in.is_open
                row.open_time = day_in.open_time
                row.close_time = day_in.close_time
                row.break_start = day_in.break_start
                row.break_end = day_in.break_end

    await db.commit()

    updated = (
        await db.execute(
            select(WorkingHours)
            .where(WorkingHours.barber_id == barber.id)
            .order_by(WorkingHours.weekday.asc())
        )
    ).scalars().all()
    return [
        WorkingHoursDayOut(
            weekday=r.weekday,
            is_open=r.is_open,
            open_time=r.open_time,
            close_time=r.close_time,
            break_start=r.break_start,
            break_end=r.break_end,
        )
        for r in updated
    ]


# --- Bloqueios de Horarios, Dias e Feriados ---


@router.get("/blocked-slots", response_model=list[BlockedSlotOut])
async def list_blocked_slots(
    barber_id: uuid.UUID | None = Query(default=None),
    include_past: bool = Query(default=False),
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(BlockedSlot).where(BlockedSlot.barbershop_id == auth.barbershop.id)

    if not include_past:
        now_dt = local_now(auth.barbershop.timezone).astimezone(UTC)
        stmt = stmt.where(BlockedSlot.ends_at >= now_dt)

    if not auth.is_manager:
        if auth.barber is None:
            return []
        stmt = stmt.where(
            or_(BlockedSlot.barber_id == auth.barber.id, BlockedSlot.barber_id.is_(None))
        )
    elif barber_id is not None:
        stmt = stmt.where(
            or_(BlockedSlot.barber_id == barber_id, BlockedSlot.barber_id.is_(None))
        )

    stmt = stmt.order_by(BlockedSlot.starts_at.asc())
    slots = (await db.execute(stmt)).scalars().all()

    barbers_map = {
        b.id: b.name
        for b in (
            await db.execute(select(Barber).where(Barber.barbershop_id == auth.barbershop.id))
        )
        .scalars()
        .all()
    }

    return [
        BlockedSlotOut(
            id=s.id,
            barber_id=s.barber_id,
            barber_name=barbers_map.get(s.barber_id) if s.barber_id else None,
            is_global=s.barber_id is None,
            starts_at=s.starts_at,
            ends_at=s.ends_at,
            all_day=s.all_day,
            local_label=_format_blocked_slot_label(s, auth.barbershop.timezone),
            reason=s.reason,
        )
        for s in slots
    ]


@router.post("/blocked-slots", response_model=BlockedSlotOut, status_code=status.HTTP_201_CREATED)
async def create_blocked_slot(
    payload: BlockedSlotCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    target_barber: Barber | None = None
    if payload.scope == "barbershop":
        if not auth.is_manager:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Apenas o gerente pode bloquear a barbearia inteira (feriados globais).",
            )
    else:
        target_barber = await resolve_managed_barber(db, auth, payload.barber_id)

    tz_name = auth.barbershop.timezone
    if payload.mode == "time_range":
        if payload.start_time is None or payload.end_time is None:
            raise HTTPException(
                status_code=422, detail="Informe horario de inicio e fim para o bloqueio."
            )
        if payload.end_time <= payload.start_time:
            raise HTTPException(
                status_code=422, detail="Horario final deve ser maior que o horario inicial."
            )
        starts_dt = combine_local(payload.start_date, payload.start_time, tz_name)
        ends_dt = combine_local(payload.start_date, payload.end_time, tz_name)
        all_day = False
    elif payload.mode == "full_day":
        starts_dt = combine_local(payload.start_date, time(0, 0), tz_name)
        ends_dt = combine_local(payload.start_date + timedelta(days=1), time(0, 0), tz_name)
        all_day = True
    else:
        end_d = payload.end_date or payload.start_date
        if end_d < payload.start_date:
            raise HTTPException(
                status_code=422, detail="Data final deve ser igual ou posterior a data inicial."
            )
        starts_dt = combine_local(payload.start_date, time(0, 0), tz_name)
        ends_dt = combine_local(end_d + timedelta(days=1), time(0, 0), tz_name)
        all_day = True

    slot = BlockedSlot(
        barbershop_id=auth.barbershop.id,
        barber_id=target_barber.id if target_barber else None,
        starts_at=starts_dt.astimezone(UTC),
        ends_at=ends_dt.astimezone(UTC),
        all_day=all_day,
        reason=(payload.reason or "").strip() or None,
    )
    db.add(slot)
    await db.commit()
    await db.refresh(slot)

    conflict_stmt = select(func.count(Appointment.id)).where(
        Appointment.barbershop_id == auth.barbershop.id,
        Appointment.status == "confirmed",
        Appointment.starts_at < slot.ends_at,
        Appointment.ends_at > slot.starts_at,
    )
    if target_barber is not None:
        conflict_stmt = conflict_stmt.where(Appointment.barber_id == target_barber.id)
    conflicting = (await db.execute(conflict_stmt)).scalar_one()

    return BlockedSlotOut(
        id=slot.id,
        barber_id=slot.barber_id,
        barber_name=target_barber.name if target_barber else None,
        is_global=slot.barber_id is None,
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        all_day=slot.all_day,
        local_label=_format_blocked_slot_label(slot, tz_name),
        reason=slot.reason,
        conflicting_appointments=conflicting,
    )


@router.delete("/blocked-slots/{slot_id}", response_model=MessageOut)
async def delete_blocked_slot(
    slot_id: uuid.UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    slot = (
        await db.execute(
            select(BlockedSlot).where(
                BlockedSlot.id == slot_id,
                BlockedSlot.barbershop_id == auth.barbershop.id,
            )
        )
    ).scalar_one_or_none()
    if slot is None:
        raise HTTPException(status_code=404, detail="Bloqueio nao encontrado.")

    if not auth.is_manager:
        if auth.barber is None or slot.barber_id != auth.barber.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Voce so pode remover seus proprios bloqueios.",
            )

    await db.delete(slot)
    await db.commit()
    return MessageOut(message="Bloqueio removido.")


# --- Gestao de Barbeiros e Logins ---


@router.get("/barbers", response_model=list[AdminBarberOut])
async def list_barbers(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    if not auth.is_manager:
        if auth.barber is None:
            return []
        return [
            AdminBarberOut(
                id=auth.barber.id,
                user_id=auth.user.id,
                name=auth.barber.name,
                phone=auth.barber.phone,
                email=auth.user.email,
                role=auth.user.role,
                is_active=auth.barber.is_active,
                sort_order=auth.barber.sort_order,
                telegram_connected=bool(auth.barber.telegram_chat_id),
            )
        ]

    barbers = (
        await db.execute(
            select(Barber)
            .where(Barber.barbershop_id == auth.barbershop.id)
            .order_by(Barber.sort_order.asc(), Barber.name.asc())
        )
    ).scalars().all()
    users_map = {
        u.id: u
        for u in (
            await db.execute(select(User).where(User.barbershop_id == auth.barbershop.id))
        )
        .scalars()
        .all()
    }

    return [
        AdminBarberOut(
            id=b.id,
            user_id=b.user_id,
            name=b.name,
            phone=b.phone,
            email=users_map[b.user_id].email if b.user_id in users_map else None,
            role=users_map[b.user_id].role if b.user_id in users_map else None,
            is_active=b.is_active,
            sort_order=b.sort_order,
            telegram_connected=bool(b.telegram_chat_id),
        )
        for b in barbers
    ]


@router.post("/barbers", response_model=AdminBarberOut, status_code=status.HTTP_201_CREATED)
async def create_barber(
    payload: AdminBarberCreate,
    auth: AuthContext = Depends(require_manager),
    db: AsyncSession = Depends(get_db),
):
    email = payload.email.strip().lower()
    existing_email = (
        await db.execute(select(User.id).where(User.email == email))
    ).scalar_one_or_none()
    if existing_email is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ja existe uma conta cadastrada com este e-mail.",
        )

    phone_norm: str | None = None
    if payload.phone and payload.phone.strip():
        try:
            phone_norm = normalize_br_phone(payload.phone, require_mobile=False)
        except PhoneValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    user = User(
        barbershop_id=auth.barbershop.id,
        name=payload.name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role="barber",
    )
    db.add(user)
    await db.flush()

    existing_count = len(
        (
            await db.execute(select(Barber.id).where(Barber.barbershop_id == auth.barbershop.id))
        ).all()
    )
    barber = Barber(
        barbershop_id=auth.barbershop.id,
        user_id=user.id,
        name=payload.name.strip(),
        phone=phone_norm,
        sort_order=existing_count,
    )
    db.add(barber)
    await db.flush()
    db.add_all(build_default_working_hours(barber.id))
    await db.commit()
    await db.refresh(barber)

    return AdminBarberOut(
        id=barber.id,
        user_id=user.id,
        name=barber.name,
        phone=barber.phone,
        email=user.email,
        role=user.role,
        is_active=barber.is_active,
        sort_order=barber.sort_order,
        telegram_connected=False,
    )


@router.patch("/barbers/{barber_id}", response_model=AdminBarberOut)
async def update_barber(
    barber_id: uuid.UUID,
    payload: AdminBarberUpdate,
    auth: AuthContext = Depends(require_manager),
    db: AsyncSession = Depends(get_db),
):
    barber = (
        await db.execute(
            select(Barber).where(
                Barber.id == barber_id,
                Barber.barbershop_id == auth.barbershop.id,
            )
        )
    ).scalar_one_or_none()
    if barber is None:
        raise HTTPException(status_code=404, detail="Barbeiro nao encontrado.")

    linked_user: User | None = None
    if barber.user_id:
        linked_user = (
            await db.execute(select(User).where(User.id == barber.user_id))
        ).scalar_one_or_none()

    if payload.name is not None:
        barber.name = payload.name.strip()
        if linked_user is not None:
            linked_user.name = barber.name

    if payload.phone is not None:
        if payload.phone.strip():
            try:
                barber.phone = normalize_br_phone(payload.phone, require_mobile=False)
            except PhoneValidationError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        else:
            barber.phone = None

    if payload.is_active is not None:
        barber.is_active = payload.is_active
        if linked_user is not None and linked_user.role == "barber":
            linked_user.is_active = payload.is_active

    if payload.new_password is not None and linked_user is not None:
        linked_user.password_hash = hash_password(payload.new_password)

    await db.commit()
    await db.refresh(barber)

    return AdminBarberOut(
        id=barber.id,
        user_id=barber.user_id,
        name=barber.name,
        phone=barber.phone,
        email=linked_user.email if linked_user else None,
        role=linked_user.role if linked_user else None,
        is_active=barber.is_active,
        sort_order=barber.sort_order,
        telegram_connected=bool(barber.telegram_chat_id),
    )


# --- Servicos ---


@router.get("/services", response_model=list[AdminServiceOut])
async def list_services(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    services = (
        await db.execute(
            select(Service)
            .where(Service.barbershop_id == auth.barbershop.id)
            .order_by(Service.sort_order.asc(), Service.name.asc())
        )
    ).scalars().all()
    return [
        AdminServiceOut(
            id=s.id,
            name=s.name,
            duration_minutes=s.duration_minutes,
            price_cents=s.price_cents,
            sort_order=s.sort_order,
            is_active=s.is_active,
        )
        for s in services
    ]


@router.post("/services", response_model=AdminServiceOut, status_code=status.HTTP_201_CREATED)
async def create_service(
    payload: AdminServiceCreate,
    auth: AuthContext = Depends(require_manager),
    db: AsyncSession = Depends(get_db),
):
    count = len(
        (
            await db.execute(select(Service.id).where(Service.barbershop_id == auth.barbershop.id))
        ).all()
    )
    service = Service(
        barbershop_id=auth.barbershop.id,
        name=payload.name.strip(),
        duration_minutes=payload.duration_minutes,
        price_cents=payload.price_cents,
        sort_order=count,
    )
    db.add(service)
    await db.commit()
    await db.refresh(service)
    return AdminServiceOut(
        id=service.id,
        name=service.name,
        duration_minutes=service.duration_minutes,
        price_cents=service.price_cents,
        sort_order=service.sort_order,
        is_active=service.is_active,
    )


@router.patch("/services/{service_id}", response_model=AdminServiceOut)
async def update_service(
    service_id: uuid.UUID,
    payload: AdminServiceUpdate,
    auth: AuthContext = Depends(require_manager),
    db: AsyncSession = Depends(get_db),
):
    service = (
        await db.execute(
            select(Service).where(
                Service.id == service_id,
                Service.barbershop_id == auth.barbershop.id,
            )
        )
    ).scalar_one_or_none()
    if service is None:
        raise HTTPException(status_code=404, detail="Servico nao encontrado.")

    if payload.name is not None:
        service.name = payload.name.strip()
    if payload.duration_minutes is not None:
        service.duration_minutes = payload.duration_minutes
    if payload.price_cents is not None:
        service.price_cents = payload.price_cents
    if payload.is_active is not None:
        service.is_active = payload.is_active

    await db.commit()
    await db.refresh(service)
    return AdminServiceOut(
        id=service.id,
        name=service.name,
        duration_minutes=service.duration_minutes,
        price_cents=service.price_cents,
        sort_order=service.sort_order,
        is_active=service.is_active,
    )


@router.delete("/services/{service_id}", response_model=MessageOut)
async def delete_service(
    service_id: uuid.UUID,
    auth: AuthContext = Depends(require_manager),
    db: AsyncSession = Depends(get_db),
):
    service = (
        await db.execute(
            select(Service).where(
                Service.id == service_id,
                Service.barbershop_id == auth.barbershop.id,
            )
        )
    ).scalar_one_or_none()
    if service is None:
        raise HTTPException(status_code=404, detail="Servico nao encontrado.")

    await db.delete(service)
    await db.commit()
    return MessageOut(message="Servico removido com sucesso.")


# --- Configuracoes da Barbearia ---


@router.get("/settings", response_model=BarbershopSettingsOut)
async def get_settings_endpoint(auth: AuthContext = Depends(get_current_auth)):
    settings = get_settings()
    shop = auth.barbershop
    return BarbershopSettingsOut(
        id=shop.id,
        slug=shop.slug,
        name=shop.name,
        whatsapp_phone=shop.whatsapp_phone,
        address=shop.address,
        timezone=shop.timezone,
        slot_interval_minutes=shop.slot_interval_minutes,
        booking_horizon_days=shop.booking_horizon_days,
        min_lead_time_minutes=shop.min_lead_time_minutes,
        max_active_bookings_per_phone=shop.max_active_bookings_per_phone,
        notify_manager_on_all_bookings=shop.notify_manager_on_all_bookings,
        barbershop_telegram_connected=bool(shop.telegram_chat_id),
        barber_telegram_connected=bool(auth.barber and auth.barber.telegram_chat_id),
        telegram_bot_username=settings.telegram_bot_username,
        telegram_bot_configured=bool(settings.telegram_bot_token),
    )


@router.patch("/settings", response_model=BarbershopSettingsOut)
async def update_settings_endpoint(
    payload: BarbershopSettingsUpdate,
    auth: AuthContext = Depends(require_manager),
    db: AsyncSession = Depends(get_db),
):
    shop = auth.barbershop
    if payload.name is not None:
        shop.name = payload.name.strip()
    if payload.whatsapp_phone is not None:
        try:
            shop.whatsapp_phone = normalize_br_phone(payload.whatsapp_phone, require_mobile=False)
        except PhoneValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if payload.address is not None:
        shop.address = payload.address.strip() or None
    if payload.slot_interval_minutes is not None:
        shop.slot_interval_minutes = payload.slot_interval_minutes
    if payload.booking_horizon_days is not None:
        shop.booking_horizon_days = payload.booking_horizon_days
    if payload.min_lead_time_minutes is not None:
        shop.min_lead_time_minutes = payload.min_lead_time_minutes
    if payload.max_active_bookings_per_phone is not None:
        shop.max_active_bookings_per_phone = payload.max_active_bookings_per_phone
    if payload.notify_manager_on_all_bookings is not None:
        shop.notify_manager_on_all_bookings = payload.notify_manager_on_all_bookings
    if payload.timezone is not None:
        shop.timezone = payload.timezone

    await db.commit()
    await db.refresh(shop)
    return await get_settings_endpoint(auth)


# --- Blacklist de Telefones Abusivos ---


@router.get("/blocked-phones", response_model=list[BlockedPhoneOut])
async def list_blocked_phones(
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(BlockedPhone)
            .where(BlockedPhone.barbershop_id == auth.barbershop.id)
            .order_by(BlockedPhone.created_at.desc())
        )
    ).scalars().all()
    return [
        BlockedPhoneOut(
            id=r.id,
            phone=r.phone,
            phone_display=format_br_phone(r.phone),
            reason=r.reason,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/blocked-phones", response_model=BlockedPhoneOut, status_code=status.HTTP_201_CREATED)
async def create_blocked_phone(
    payload: BlockedPhoneCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    try:
        normalized = normalize_br_phone(payload.phone, require_mobile=False)
    except PhoneValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    existing = (
        await db.execute(
            select(BlockedPhone).where(
                BlockedPhone.barbershop_id == auth.barbershop.id,
                BlockedPhone.phone == normalized,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return BlockedPhoneOut(
            id=existing.id,
            phone=existing.phone,
            phone_display=format_br_phone(existing.phone),
            reason=existing.reason,
            created_at=existing.created_at,
        )

    entry = BlockedPhone(
        barbershop_id=auth.barbershop.id,
        phone=normalized,
        reason=(payload.reason or "").strip() or None,
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return BlockedPhoneOut(
        id=entry.id,
        phone=entry.phone,
        phone_display=format_br_phone(entry.phone),
        reason=entry.reason,
        created_at=entry.created_at,
    )


@router.delete("/blocked-phones/{entry_id}", response_model=MessageOut)
async def delete_blocked_phone(
    entry_id: uuid.UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    entry = (
        await db.execute(
            select(BlockedPhone).where(
                BlockedPhone.id == entry_id,
                BlockedPhone.barbershop_id == auth.barbershop.id,
            )
        )
    ).scalar_one_or_none()
    if entry is None:
        raise HTTPException(status_code=404, detail="Telefone nao encontrado na lista.")
    await db.delete(entry)
    await db.commit()
    return MessageOut(message="Telefone desbloqueado.")


# --- Telegram Bot (Vinculo + Teste) ---


async def _resolve_telegram_entity(
    db: AsyncSession, auth: AuthContext, target: str, barber_id: uuid.UUID | None
) -> tuple[Barbershop | Barber, str]:
    if target == "barbershop":
        if not auth.is_manager:
            raise HTTPException(
                status_code=403,
                detail="Apenas o gerente pode configurar o Telegram geral da barbearia.",
            )
        return auth.barbershop, f"Barbearia {auth.barbershop.name}"

    barber = await resolve_managed_barber(db, auth, barber_id)
    return barber, f"Barbeiro {barber.name}"


@router.post("/telegram/link-token", response_model=TelegramLinkOut)
async def generate_telegram_link_token(
    payload: TelegramTargetRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    entity, _ = await _resolve_telegram_entity(db, auth, payload.target, payload.barber_id)
    token = secrets.token_hex(6)
    entity.telegram_link_token = token
    await db.commit()

    settings = get_settings()
    username = settings.telegram_bot_username.lstrip("@")
    deep_link = f"https://t.me/{username}?start={token}" if username else None
    return TelegramLinkOut(
        link_token=token,
        deep_link_url=deep_link,
        bot_username=username,
        bot_configured=bool(settings.telegram_bot_token),
    )


@router.post("/telegram/verify", response_model=MessageOut)
async def verify_telegram_link(
    payload: TelegramTargetRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    entity, label = await _resolve_telegram_entity(db, auth, payload.target, payload.barber_id)
    if not entity.telegram_link_token:
        # Com o webhook ativo, o vinculo acontece no instante do /start e o token e limpo
        if entity.telegram_chat_id:
            return MessageOut(message="Telegram vinculado com sucesso!")
        raise HTTPException(
            status_code=400, detail="Gere primeiro o link de conexao com o Telegram."
        )

    chat_id = await find_chat_id_for_link_token(entity.telegram_link_token)
    if not chat_id:
        raise HTTPException(
            status_code=404,
            detail="Ainda nao recebemos o comando /start no bot. Abra o link no Telegram, toque em Iniciar e clique aqui novamente.",
        )

    entity.telegram_chat_id = chat_id
    entity.telegram_link_token = None
    await db.commit()

    await send_telegram_message(
        chat_id,
        f"✅ <b>Telegram conectado com sucesso!</b>\nVoce recebera aqui os avisos de agendamento ({label}).",
    )
    return MessageOut(message="Telegram vinculado com sucesso!")


@router.post("/telegram/manual-chat-id", response_model=MessageOut)
async def set_telegram_manual_chat_id(
    payload: TelegramManualChatIdRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    entity, _ = await _resolve_telegram_entity(db, auth, payload.target, payload.barber_id)
    entity.telegram_chat_id = payload.chat_id.strip()
    entity.telegram_link_token = None
    await db.commit()
    return MessageOut(message="Chat ID salvo com sucesso.")


@router.post("/telegram/test", response_model=MessageOut)
async def test_telegram_notification(
    payload: TelegramTargetRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
):
    entity, label = await _resolve_telegram_entity(db, auth, payload.target, payload.barber_id)
    if not entity.telegram_chat_id:
        raise HTTPException(
            status_code=400, detail="Telegram ainda nao conectado para este perfil."
        )

    ok, msg = await send_telegram_message(
        entity.telegram_chat_id,
        f"💈 <b>Notificacao de teste ({label})</b>\nSeu Telegram esta pronto para receber novos agendamentos!",
    )
    if not ok:
        raise HTTPException(status_code=502, detail=msg)
    return MessageOut(message=msg)


# --- Diagnostico de deploy ---


@router.get("/diagnostics/client-ip")
async def diagnostics_client_ip(request: Request, auth: AuthContext = Depends(require_manager)):
    """Mostra ao gerente o proprio IP como o servidor enxerga (para calibrar CLIENT_IP_HEADER/TRUSTED_PROXY_HOPS)."""
    settings = get_settings()
    return {
        "resolved_client_ip": get_client_ip(request),
        "client_ip_header_setting": settings.client_ip_header,
        "trusted_proxy_hops_setting": settings.trusted_proxy_hops,
        "direct_peer": request.client.host if request.client else None,
        "headers": {
            name: request.headers.get(name)
            for name in ("x-forwarded-for", "fastly-client-ip", "x-fah-client-ip", "x-real-ip")
        },
    }
