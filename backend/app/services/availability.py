from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timezone import combine_local, get_zoneinfo, utc_now
from app.models import Appointment, Barber, Barbershop, BlockedSlot, Service, WorkingHours


@dataclass(frozen=True)
class TimeSlot:
    starts_at: datetime
    ends_at: datetime
    label: str


@dataclass(frozen=True)
class DayAvailabilitySummary:
    day: date
    weekday: int
    is_open: bool
    available_count: int


def _intervals_overlap(start_a: datetime, end_a: datetime, start_b: datetime, end_b: datetime) -> bool:
    return start_a < end_b and end_a > start_b


def compute_day_slots(
    *,
    target_date: date,
    working_hours: WorkingHours | None,
    tz_name: str,
    slot_interval_minutes: int,
    service_duration_minutes: int,
    min_lead_time_minutes: int,
    now_utc: datetime,
    blocked_intervals: Sequence[tuple[datetime, datetime]],
    booked_intervals: Sequence[tuple[datetime, datetime]],
) -> list[TimeSlot]:
    """Calcula os horarios disponiveis para um barbeiro em um dia especifico."""
    if working_hours is None or not working_hours.is_open:
        return []

    tz = get_zoneinfo(tz_name)
    now_local = now_utc.astimezone(tz)
    earliest_allowed = now_local + timedelta(minutes=min_lead_time_minutes)

    open_dt = combine_local(target_date, working_hours.open_time, tz_name)
    close_dt = combine_local(target_date, working_hours.close_time, tz_name)

    break_window: tuple[datetime, datetime] | None = None
    if working_hours.break_start and working_hours.break_end:
        break_window = (
            combine_local(target_date, working_hours.break_start, tz_name),
            combine_local(target_date, working_hours.break_end, tz_name),
        )

    step = timedelta(minutes=max(5, slot_interval_minutes))
    duration = timedelta(minutes=max(5, service_duration_minutes))

    slots: list[TimeSlot] = []
    cursor = open_dt

    while cursor + duration <= close_dt:
        slot_start = cursor
        slot_end = cursor + duration
        cursor += step

        if slot_start < earliest_allowed:
            continue

        if break_window and _intervals_overlap(
            slot_start, slot_end, break_window[0], break_window[1]
        ):
            continue

        if any(
            _intervals_overlap(slot_start, slot_end, b_start.astimezone(tz), b_end.astimezone(tz))
            for b_start, b_end in blocked_intervals
        ):
            continue

        if any(
            _intervals_overlap(slot_start, slot_end, a_start.astimezone(tz), a_end.astimezone(tz))
            for a_start, a_end in booked_intervals
        ):
            continue

        slots.append(
            TimeSlot(
                starts_at=slot_start,
                ends_at=slot_end,
                label=slot_start.strftime("%H:%M"),
            )
        )

    return slots


async def get_barber_day_availability(
    db: AsyncSession,
    *,
    barbershop: Barbershop,
    barber: Barber,
    service: Service,
    target_date: date,
    now_utc: datetime | None = None,
) -> list[TimeSlot]:
    current_utc = now_utc or utc_now()
    tz_name = barbershop.timezone

    day_start = combine_local(target_date, time(0, 0), tz_name)
    day_end = combine_local(target_date + timedelta(days=1), time(0, 0), tz_name)

    wh_result = await db.execute(
        select(WorkingHours).where(
            WorkingHours.barber_id == barber.id,
            WorkingHours.weekday == target_date.weekday(),
        )
    )
    working_hours = wh_result.scalar_one_or_none()
    if working_hours is None or not working_hours.is_open:
        return []

    blocked_result = await db.execute(
        select(BlockedSlot.starts_at, BlockedSlot.ends_at).where(
            BlockedSlot.barbershop_id == barbershop.id,
            or_(BlockedSlot.barber_id == barber.id, BlockedSlot.barber_id.is_(None)),
            BlockedSlot.starts_at < day_end,
            BlockedSlot.ends_at > day_start,
        )
    )
    blocked_intervals = [(row[0], row[1]) for row in blocked_result.all()]

    booked_result = await db.execute(
        select(Appointment.starts_at, Appointment.ends_at).where(
            Appointment.barber_id == barber.id,
            Appointment.status == "confirmed",
            Appointment.starts_at < day_end,
            Appointment.ends_at > day_start,
        )
    )
    booked_intervals = [(row[0], row[1]) for row in booked_result.all()]

    return compute_day_slots(
        target_date=target_date,
        working_hours=working_hours,
        tz_name=tz_name,
        slot_interval_minutes=barbershop.slot_interval_minutes,
        service_duration_minutes=service.duration_minutes,
        min_lead_time_minutes=barbershop.min_lead_time_minutes,
        now_utc=current_utc,
        blocked_intervals=blocked_intervals,
        booked_intervals=booked_intervals,
    )


async def get_barber_available_days(
    db: AsyncSession,
    *,
    barbershop: Barbershop,
    barber: Barber,
    service: Service,
    now_utc: datetime | None = None,
) -> list[DayAvailabilitySummary]:
    current_utc = now_utc or utc_now()
    tz_name = barbershop.timezone
    tz = get_zoneinfo(tz_name)
    today_local = current_utc.astimezone(tz).date()
    horizon_days = max(1, barbershop.booking_horizon_days)

    range_start = combine_local(today_local, time(0, 0), tz_name)
    range_end = combine_local(today_local + timedelta(days=horizon_days + 1), time(0, 0), tz_name)

    wh_result = await db.execute(
        select(WorkingHours).where(WorkingHours.barber_id == barber.id)
    )
    wh_by_weekday = {wh.weekday: wh for wh in wh_result.scalars().all()}

    blocked_result = await db.execute(
        select(BlockedSlot.starts_at, BlockedSlot.ends_at).where(
            BlockedSlot.barbershop_id == barbershop.id,
            or_(BlockedSlot.barber_id == barber.id, BlockedSlot.barber_id.is_(None)),
            BlockedSlot.starts_at < range_end,
            BlockedSlot.ends_at > range_start,
        )
    )
    blocked_intervals = [(row[0], row[1]) for row in blocked_result.all()]

    booked_result = await db.execute(
        select(Appointment.starts_at, Appointment.ends_at).where(
            and_(
                Appointment.barber_id == barber.id,
                Appointment.status == "confirmed",
                Appointment.starts_at < range_end,
                Appointment.ends_at > range_start,
            )
        )
    )
    booked_intervals = [(row[0], row[1]) for row in booked_result.all()]

    summaries: list[DayAvailabilitySummary] = []
    for offset in range(horizon_days + 1):
        day = today_local + timedelta(days=offset)
        wh = wh_by_weekday.get(day.weekday())
        slots = compute_day_slots(
            target_date=day,
            working_hours=wh,
            tz_name=tz_name,
            slot_interval_minutes=barbershop.slot_interval_minutes,
            service_duration_minutes=service.duration_minutes,
            min_lead_time_minutes=barbershop.min_lead_time_minutes,
            now_utc=current_utc,
            blocked_intervals=blocked_intervals,
            booked_intervals=booked_intervals,
        )
        summaries.append(
            DayAvailabilitySummary(
                day=day,
                weekday=day.weekday(),
                is_open=bool(wh and wh.is_open),
                available_count=len(slots),
            )
        )

    return summaries
