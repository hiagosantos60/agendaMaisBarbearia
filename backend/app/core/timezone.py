from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

DEFAULT_TIMEZONE = "America/Sao_Paulo"


def get_zoneinfo(tz_name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name or DEFAULT_TIMEZONE)
    except Exception:
        return ZoneInfo(DEFAULT_TIMEZONE)


def utc_now() -> datetime:
    return datetime.now(UTC)


def local_now(tz_name: str | None) -> datetime:
    return utc_now().astimezone(get_zoneinfo(tz_name))


def combine_local(day: date, clock: time, tz_name: str | None) -> datetime:
    return datetime.combine(day, clock, tzinfo=get_zoneinfo(tz_name))


def to_local(dt: datetime, tz_name: str | None) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(get_zoneinfo(tz_name))
