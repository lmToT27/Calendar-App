from datetime import date, datetime
from zoneinfo import ZoneInfo

from cal.core.database import Database
from cal.core.models import Event
from cal.core.recurrence import expand_events
from cal.core.timeutil import local_datetime_to_timestamp

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _ts(day, hour=9):
    return local_datetime_to_timestamp(
        datetime.combine(day, datetime.min.time()).replace(hour=hour), HCM)


def test_recurrence_skip_and_override_round_trip(tmp_path):
    db = Database(tmp_path / "cal.db")
    start = _ts(date(2026, 11, 23))
    event = Event("Daily", start, start + 3600, rrule="FREQ=DAILY")
    event_id = db.add_event(event)
    skipped = _ts(date(2026, 11, 24))
    overridden = _ts(date(2026, 11, 25))
    replacement = Event("Moved", overridden + 7200, overridden + 10800)
    db.set_exception(event_id, skipped, "skip")
    db.set_exception(event_id, overridden, "override", replacement)

    exceptions = db.exceptions_for_events([event_id], start, _ts(date(2026, 11, 27)))
    items = expand_events(
        [event], date(2026, 11, 23), date(2026, 11, 27), HCM, exceptions)

    assert [item.title for item in items] == ["Daily", "Moved", "Daily"]
    assert items[1].series_id == event_id
    assert items[1].occurrence_ts == overridden
    db.close()


def test_reminder_crud_and_firing_is_per_occurrence(tmp_path):
    db = Database(tmp_path / "cal.db")
    event = Event("Call", 1000, 2000)
    event_id = db.add_event(event)
    reminder_id = db.add_reminder(event_id, 10)
    assert db.reminders_for_event(event_id)[0].offset_min == 10
    assert not db.reminder_fired(reminder_id, 1000)
    db.mark_reminder_fired(reminder_id, 1000, 999)
    assert db.reminder_fired(reminder_id, 1000)
    assert not db.reminder_fired(reminder_id, 2000)
    assert db.delete_reminder(reminder_id)
    db.close()
