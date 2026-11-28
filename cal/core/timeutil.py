"""Conversions between CAL's timestamps and local calendar values."""
from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta, tzinfo


def local_datetime_to_timestamp(value: datetime, tz: tzinfo | None = None) -> int:
    """Convert a local wall-clock datetime to epoch seconds.

    Naive values use the system timezone unless ``tz`` is supplied.  An aware
    value already identifies an instant, so passing ``tz`` with it is an error.
    """
    if value.tzinfo is not None:
        if tz is not None:
            raise ValueError("tz must not be supplied for an aware datetime")
        return int(value.timestamp())
    if tz is not None:
        value = value.replace(tzinfo=tz)
    return int(value.timestamp())


def timestamp_to_local_datetime(timestamp: int, tz: tzinfo | None = None) -> datetime:
    """Return a naive local wall-clock datetime for epoch ``timestamp``."""
    if tz is None:
        return datetime.fromtimestamp(timestamp)
    return datetime.fromtimestamp(timestamp, tz).replace(tzinfo=None)


def local_date_range(
    start: date,
    end: date,
    tz: tzinfo | None = None,
) -> tuple[int, int]:
    """Convert local dates to an epoch range, with ``end`` exclusive.

    Each boundary is local midnight.  The duration can therefore be 23 or 25
    hours when the timezone changes its UTC offset.
    """
    if end < start:
        raise ValueError("end date must not be before start date")
    start_local = datetime.combine(start, time.min)
    end_local = datetime.combine(end, time.min)
    return (
        local_datetime_to_timestamp(start_local, tz),
        local_datetime_to_timestamp(end_local, tz),
    )


def local_day_range(day: date, tz: tzinfo | None = None) -> tuple[int, int]:
    """Return the UTC epoch range covering one local calendar day."""
    return local_date_range(day, day + timedelta(days=1), tz)


def all_day_date_to_timestamp(day: date) -> int:
    """Encode an all-day date as midnight UTC, CAL's storage convention."""
    return int(datetime.combine(day, time.min, tzinfo=UTC).timestamp())


def all_day_date_range(start: date, end: date) -> tuple[int, int]:
    """Encode an all-day date range; ``end`` is the exclusive final date."""
    if end < start:
        raise ValueError("end date must not be before start date")
    return all_day_date_to_timestamp(start), all_day_date_to_timestamp(end)


def all_day_timestamp_to_date(timestamp: int) -> date:
    """Decode an all-day timestamp as a UTC date, never as a local instant."""
    return datetime.fromtimestamp(timestamp, UTC).date()
