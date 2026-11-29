from datetime import datetime
from zoneinfo import ZoneInfo

from cal.core.database import Database
from cal.core.models import Event
from cal.core.reminder import ReminderService, collect_due_reminders
from cal.core.timeutil import local_datetime_to_timestamp
from cal.core.timeutil import all_day_date_range
from datetime import date

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_due_reminder_is_marked_before_callback(tmp_path):
    db = Database(tmp_path / "cal.db")
    start = local_datetime_to_timestamp(datetime(2026, 11, 29, 10), HCM)
    event = Event("Call", start, start + 3600)
    event_id = db.add_event(event)
    db.add_reminder(event_id, 10)
    seen = []
    service = ReminderService(db, lambda item: seen.append(
        db.reminder_fired(item.reminder.id, item.occurrence_ts)), tz=HCM)
    service.poll(start - 5 * 60)
    assert seen == [True]
    assert collect_due_reminders(db, start, tz=HCM) == []
    db.close()


def test_recurring_reminders_fire_once_per_occurrence(tmp_path):
    db = Database(tmp_path / "cal.db")
    start = local_datetime_to_timestamp(datetime(2026, 11, 28, 9), HCM)
    event = Event("Daily", start, start + 1800, rrule="FREQ=DAILY")
    event_id = db.add_event(event)
    db.add_reminder(event_id, 0)
    fired = []
    service = ReminderService(db, fired.append, tz=HCM)
    service.poll(local_datetime_to_timestamp(datetime(2026, 11, 28, 9, 1), HCM))
    service.poll(local_datetime_to_timestamp(datetime(2026, 11, 29, 9, 1), HCM))
    assert len(fired) == 2
    assert fired[0].occurrence_ts != fired[1].occurrence_ts
    db.close()


def test_persisted_snooze_becomes_due(tmp_path):
    db = Database(tmp_path / "cal.db")
    event = Event("Call", 1000, 2000)
    event_id = db.add_event(event)
    reminder_id = db.add_reminder(event_id, 0)
    snooze_id = db.add_snooze(reminder_id, 1000, 3000)
    due = collect_due_reminders(db, 3000)
    assert any(item.snooze_id == snooze_id for item in due)
    db.close()


def test_all_day_reminder_uses_local_midnight(tmp_path):
    db = Database(tmp_path / "cal.db")
    start, end = all_day_date_range(date(2026, 11, 29), date(2026, 11, 30))
    event = Event("Holiday", start, end, all_day=True)
    event_id = db.add_event(event)
    db.add_reminder(event_id, 10)
    local_due = local_datetime_to_timestamp(datetime(2026, 11, 28, 23, 50), HCM)
    due = collect_due_reminders(db, local_due, tz=HCM)
    assert len(due) == 1
    assert due[0].due_ts == local_due
    db.close()
