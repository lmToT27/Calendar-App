"""RRULE parsing and DST-safe expansion backed by the C++ date engine."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, tzinfo

from cal import _core

from .models import Event
from .database import RecurrenceException
from .timeutil import (
    all_day_timestamp_to_date,
    all_day_date_to_timestamp,
    local_datetime_to_timestamp,
    timestamp_to_local_datetime,
)

_WEEKDAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
_FREQUENCIES = {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}


@dataclass(frozen=True)
class Rule:
    frequency: str
    interval: int = 1
    by_weekdays: tuple[int, ...] = ()
    count: int | None = None
    until: date | None = None


def parse_rrule(value: str) -> Rule:
    fields: dict[str, str] = {}
    for part in value.split(";"):
        key, separator, raw = part.partition("=")
        if not separator or not key or not raw or key in fields:
            raise ValueError(f"RRULE không hợp lệ: {value}")
        fields[key.upper()] = raw.upper()
    frequency = fields.get("FREQ", "")
    if frequency not in _FREQUENCIES:
        raise ValueError(f"Tần suất không được hỗ trợ: {frequency}")
    interval = int(fields.get("INTERVAL", "1"))
    if interval <= 0:
        raise ValueError("INTERVAL phải lớn hơn 0")
    by_weekdays = tuple(
        _WEEKDAYS[token] for token in fields.get("BYDAY", "").split(",") if token)
    count = int(fields["COUNT"]) if "COUNT" in fields else None
    if count is not None and count <= 0:
        raise ValueError("COUNT phải lớn hơn 0")
    until = None
    if "UNTIL" in fields:
        raw = fields["UNTIL"][:8]
        try:
            until = datetime.strptime(raw, "%Y%m%d").date()
        except ValueError as exc:
            raise ValueError("UNTIL phải có dạng YYYYMMDD") from exc
    return Rule(frequency, interval, by_weekdays, count, until)


def expand_event(
    event: Event,
    range_start: date,
    range_end: date,
    tz: tzinfo | None = None,
) -> list[Event]:
    """Expand one event into `[range_start, range_end)` using local wall time."""
    if range_end < range_start:
        raise ValueError("range_end must not be before range_start")
    if not event.rrule:
        return [replace(event)]
    rule = parse_rrule(event.rrule)
    if event.all_day:
        start_day = all_day_timestamp_to_date(event.start_ts)
        duration = all_day_timestamp_to_date(event.end_ts) - start_day
    else:
        original_start = timestamp_to_local_datetime(event.start_ts, tz)
        original_end = timestamp_to_local_datetime(event.end_ts, tz)
        start_day = original_start.date()
        duration = original_end - original_start

    ordinals = _core.expand_recurrence_days(
        start_day.toordinal(), range_start.toordinal(), range_end.toordinal(),
        rule.frequency, rule.interval, list(rule.by_weekdays), rule.count,
        rule.until.toordinal() if rule.until is not None else None,
    )
    occurrences: list[Event] = []
    for ordinal in ordinals:
        day = date.fromordinal(ordinal)
        if event.all_day:
            start_ts = all_day_date_to_timestamp(day)
            end_ts = all_day_date_to_timestamp(day + duration)
        else:
            start_local = datetime.combine(day, original_start.time())
            end_local = start_local + duration
            start_ts = local_datetime_to_timestamp(start_local, tz)
            end_ts = local_datetime_to_timestamp(end_local, tz)
        occurrences.append(replace(
            event,
            start_ts=start_ts,
            end_ts=end_ts,
            series_id=event.id,
            occurrence_ts=start_ts,
        ))
    return occurrences


def expand_events(
    events: list[Event],
    range_start: date,
    range_end: date,
    tz: tzinfo | None = None,
    exceptions: list[RecurrenceException] | None = None,
) -> list[Event]:
    """Expand multiple series and apply skip/override exceptions."""
    exception_map = {
        (item.event_id, item.occurrence_ts): item
        for item in (exceptions or [])
    }
    output: list[Event] = []
    for event in events:
        if not event.rrule:
            output.append(event)
            continue
        duration_days = max(1, (event.end_ts - event.start_ts + 86399) // 86400)
        occurrences = expand_event(
            event, range_start - timedelta(days=duration_days), range_end, tz)
        for occurrence in occurrences:
            key = (event.id, occurrence.occurrence_ts)
            exception = exception_map.get(key)
            if exception is None:
                output.append(occurrence)
            elif exception.kind == "override" and exception.override_event is not None:
                output.append(replace(
                    exception.override_event,
                    series_id=event.id,
                    occurrence_ts=occurrence.occurrence_ts,
                ))
    return output
