"""Minimal, dependency-free iCalendar import/export for CAL events."""
from __future__ import annotations

from datetime import UTC, datetime, tzinfo
from pathlib import Path
from uuid import uuid4

from .models import Event
from .timeutil import (
    all_day_date_to_timestamp,
    all_day_timestamp_to_date,
    local_datetime_to_timestamp,
)


class ICSError(ValueError):
    pass


def _escape(value: str) -> str:
    return (value.replace("\\", "\\\\").replace("\n", "\\n")
            .replace(",", "\\,").replace(";", "\\;"))


def _unescape(value: str) -> str:
    output: list[str] = []
    escaped = False
    for character in value:
        if escaped:
            output.append("\n" if character in {"n", "N"} else character)
            escaped = False
        elif character == "\\":
            escaped = True
        else:
            output.append(character)
    if escaped:
        output.append("\\")
    return "".join(output)


def events_to_ics(events: list[Event]) -> str:
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//CAL//Calendar App//VI",
        "CALSCALE:GREGORIAN",
    ]
    for event in events:
        lines.extend(["BEGIN:VEVENT", f"UID:{event.id or uuid4()}@cal.local"])
        lines.append(f"SUMMARY:{_escape(event.title)}")
        if event.notes:
            lines.append(f"DESCRIPTION:{_escape(event.notes)}")
        if event.all_day:
            lines.append(f"DTSTART;VALUE=DATE:{all_day_timestamp_to_date(event.start_ts):%Y%m%d}")
            lines.append(f"DTEND;VALUE=DATE:{all_day_timestamp_to_date(event.end_ts):%Y%m%d}")
        else:
            start = datetime.fromtimestamp(event.start_ts, UTC)
            end = datetime.fromtimestamp(event.end_ts, UTC)
            lines.append(f"DTSTART:{start:%Y%m%dT%H%M%SZ}")
            lines.append(f"DTEND:{end:%Y%m%dT%H%M%SZ}")
        if event.rrule:
            lines.append(f"RRULE:{event.rrule}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def write_ics(path: Path, events: list[Event]) -> None:
    path.write_text(events_to_ics(events), encoding="utf-8", newline="")


def _unfold(text: str) -> list[str]:
    output: list[str] = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line.startswith((" ", "\t")) and output:
            output[-1] += line[1:]
        else:
            output.append(line)
    return output


def _parse_datetime(name: str, params: str, value: str, tz: tzinfo | None) -> tuple[int, bool]:
    if "VALUE=DATE" in params.upper() or (len(value) == 8 and "T" not in value):
        try:
            return all_day_date_to_timestamp(datetime.strptime(value[:8], "%Y%m%d").date()), True
        except ValueError as exc:
            raise ICSError(f"{name} không hợp lệ: {value}") from exc
    try:
        if value.endswith("Z"):
            parsed = datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
            return int(parsed.timestamp()), False
        parsed = datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
        return local_datetime_to_timestamp(parsed, tz), False
    except ValueError as exc:
        raise ICSError(f"{name} không hợp lệ: {value}") from exc


def events_from_ics(text: str, tz: tzinfo | None = None) -> list[Event]:
    events: list[Event] = []
    current: dict[str, tuple[str, str]] | None = None
    for line in _unfold(text):
        if line == "BEGIN:VEVENT":
            current = {}
            continue
        if line == "END:VEVENT":
            if current is None:
                continue
            if "DTSTART" not in current:
                raise ICSError("VEVENT thiếu DTSTART")
            start_params, start_value = current["DTSTART"]
            start_ts, all_day = _parse_datetime("DTSTART", start_params, start_value, tz)
            if "DTEND" in current:
                end_params, end_value = current["DTEND"]
                end_ts, end_all_day = _parse_datetime("DTEND", end_params, end_value, tz)
                if end_all_day != all_day:
                    raise ICSError("DTSTART và DTEND khác kiểu")
            else:
                end_ts = start_ts + (86400 if all_day else 3600)
            if end_ts < start_ts:
                raise ICSError("DTEND trước DTSTART")
            events.append(Event(
                title=_unescape(current.get("SUMMARY", ("", "(Không tiêu đề)"))[1]),
                start_ts=start_ts,
                end_ts=end_ts,
                all_day=all_day,
                notes=_unescape(current.get("DESCRIPTION", ("", ""))[1]),
                rrule=current.get("RRULE", ("", None))[1],
            ))
            current = None
            continue
        if current is None or ":" not in line:
            continue
        left, value = line.split(":", 1)
        name, separator, params = left.partition(";")
        name = name.upper()
        if name in {"SUMMARY", "DESCRIPTION", "DTSTART", "DTEND", "RRULE"}:
            current[name] = (params if separator else "", value)
    return events


def read_ics(path: Path, tz: tzinfo | None = None) -> list[Event]:
    return events_from_ics(path.read_text(encoding="utf-8-sig"), tz)
