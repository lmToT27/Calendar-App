"""Reliable reminder scanning, including recurrence and persisted snoozes."""
from __future__ import annotations

import logging
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from typing import Callable

from .database import Database, Reminder
from .models import Event
from .recurrence import expand_event
from .timeutil import (
    all_day_timestamp_to_date,
    local_datetime_to_timestamp,
)

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class DueReminder:
    reminder: Reminder
    event: Event
    occurrence_ts: int
    due_ts: int
    snooze_id: int | None = None


def collect_due_reminders(
    db: Database,
    now_ts: int,
    *,
    lookback_days: int = 7,
    tz: tzinfo | None = None,
) -> list[DueReminder]:
    earliest = now_ts - lookback_days * 86400
    now_day = datetime.fromtimestamp(now_ts, tz).date() if tz else datetime.fromtimestamp(now_ts).date()
    output: list[DueReminder] = []

    for event in db.all_events():
        reminders = db.reminders_for_event(event.id) if event.id is not None else []
        if not reminders:
            continue
        max_offset_days = max(reminder.offset_min for reminder in reminders) // 1440 + 2
        if event.rrule:
            occurrences = expand_event(
                event, now_day - timedelta(days=lookback_days + max_offset_days),
                now_day + timedelta(days=2), tz)
        else:
            occurrences = [event]
        for occurrence in occurrences:
            occurrence_ts = occurrence.occurrence_ts or occurrence.start_ts
            reminder_start = occurrence.start_ts
            if occurrence.all_day:
                reminder_start = local_datetime_to_timestamp(
                    datetime.combine(
                        all_day_timestamp_to_date(occurrence.start_ts),
                        datetime.min.time()),
                    tz,
                )
            for reminder in reminders:
                due_ts = reminder_start - reminder.offset_min * 60
                if earliest <= due_ts <= now_ts and not db.reminder_fired(
                    reminder.id, occurrence_ts):
                    output.append(DueReminder(
                        reminder, occurrence, occurrence_ts, due_ts))

    for row in db.due_snoozes(now_ts):
        event = db.get_event(row["event_id"])
        if event is None:
            continue
        reminder = Reminder(
            row["reminder_id"], row["event_id"], row["offset_min"])
        output.append(DueReminder(
            reminder, event, row["occurrence_ts"], row["due_ts"], row["id"]))
    output.sort(key=lambda item: (item.due_ts, item.reminder.id))
    return output


def notify_desktop(item: DueReminder) -> None:
    """Best-effort freedesktop notification; Tk popup remains authoritative."""
    when = datetime.fromtimestamp(item.event.start_ts).strftime("%d/%m %H:%M")
    try:
        subprocess.run(
            ["notify-send", "CAL", f"{when} · {item.event.title}"],
            check=False, timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        log.debug("notify-send unavailable", exc_info=True)


class ReminderService:
    def __init__(
        self,
        db: Database,
        on_due: Callable[[DueReminder], None],
        *,
        lookback_days: int = 7,
        tz: tzinfo | None = None,
    ):
        self.db = db
        self.on_due = on_due
        self.lookback_days = lookback_days
        self.tz = tz

    def poll(self, now_ts: int | None = None) -> list[DueReminder]:
        now_ts = int(time.time()) if now_ts is None else now_ts
        items = collect_due_reminders(
            self.db, now_ts, lookback_days=self.lookback_days, tz=self.tz)
        for item in items:
            if item.snooze_id is None:
                self.db.mark_reminder_fired(
                    item.reminder.id, item.occurrence_ts, now_ts)
            else:
                self.db.dismiss_snooze(item.snooze_id, now_ts)
            self.on_due(item)
        return items

    def snooze(self, item: DueReminder, minutes: int = 10) -> int:
        return self.db.add_snooze(
            item.reminder.id, item.occurrence_ts, int(time.time()) + minutes * 60)
