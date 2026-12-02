from datetime import UTC, date, datetime, time

from app.core.timezone import combine_local
from app.models import WorkingHours
from app.services.availability import compute_day_slots


def _make_wh(
    *,
    weekday: int = 1,
    is_open: bool = True,
    open_time: time = time(9, 0),
    close_time: time = time(18, 0),
    break_start: time | None = time(12, 0),
    break_end: time | None = time(13, 0),
) -> WorkingHours:
    return WorkingHours(
        weekday=weekday,
        is_open=is_open,
        open_time=open_time,
        close_time=close_time,
        break_start=break_start,
        break_end=break_end,
    )


def test_closed_day_returns_no_slots():
    slots = compute_day_slots(
        target_date=date(2026, 12, 6),  # Domingo
        working_hours=_make_wh(weekday=6, is_open=False),
        tz_name="America/Sao_Paulo",
        slot_interval_minutes=30,
        service_duration_minutes=30,
        min_lead_time_minutes=30,
        now_utc=datetime(2026, 12, 1, 10, 0, tzinfo=UTC),
        blocked_intervals=[],
        booked_intervals=[],
    )
    assert slots == []


def test_lunch_break_blocks_overlapping_60min_service():
    target = date(2026, 12, 2)
    slots = compute_day_slots(
        target_date=target,
        working_hours=_make_wh(open_time=time(10, 0), close_time=time(15, 0)),
        tz_name="America/Sao_Paulo",
        slot_interval_minutes=30,
        service_duration_minutes=60,
        min_lead_time_minutes=30,
        now_utc=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
        blocked_intervals=[],
        booked_intervals=[],
    )
    labels = [s.label for s in slots]
    # 11:30-12:30 e 12:00-13:00 e 12:30-13:30 cruzam almoco 12:00-13:00
    # 14:30-15:30 passa das 15:00
    assert labels == ["10:00", "10:30", "11:00", "13:00", "13:30", "14:00"]


def test_blocked_and_booked_intervals_remove_overlapping_slots():
    target = date(2026, 12, 2)
    tz = "America/Sao_Paulo"
    blocked = [(combine_local(target, time(10, 0), tz), combine_local(target, time(11, 0), tz))]
    booked = [(combine_local(target, time(13, 30), tz), combine_local(target, time(14, 30), tz))]

    slots = compute_day_slots(
        target_date=target,
        working_hours=_make_wh(open_time=time(9, 0), close_time=time(16, 0)),
        tz_name=tz,
        slot_interval_minutes=30,
        service_duration_minutes=30,
        min_lead_time_minutes=30,
        now_utc=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
        blocked_intervals=blocked,
        booked_intervals=booked,
    )
    labels = [s.label for s in slots]
    assert "09:30" in labels
    assert "10:00" not in labels
    assert "10:30" not in labels
    assert "11:00" in labels
    assert "13:30" not in labels
    assert "14:00" not in labels
    assert "14:30" in labels


def test_min_lead_time_hides_past_and_imminent_slots():
    target = date(2026, 12, 2)
    tz = "America/Sao_Paulo"
    # Agora = 10:10 local -> com lead time 30 min, minimo permitido e 10:40 -> primeiro slot 11:00
    now_local = combine_local(target, time(10, 10), tz)
    slots = compute_day_slots(
        target_date=target,
        working_hours=_make_wh(open_time=time(9, 0), close_time=time(12, 0), break_start=None, break_end=None),
        tz_name=tz,
        slot_interval_minutes=30,
        service_duration_minutes=30,
        min_lead_time_minutes=30,
        now_utc=now_local.astimezone(UTC),
        blocked_intervals=[],
        booked_intervals=[],
    )
    assert [s.label for s in slots] == ["11:00", "11:30"]
