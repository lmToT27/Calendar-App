from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from cal.core.ics import events_from_ics, events_to_ics
from cal.core.models import Event
from cal.core.timeutil import all_day_date_range, local_datetime_to_timestamp

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_timed_ics_round_trip_preserves_utc_and_text():
    start = local_datetime_to_timestamp(datetime(2026, 11, 29, 9), HCM)
    source = Event("Họp, team", start, start + 3600, notes="Dòng 1\nDòng 2",
                   rrule="FREQ=WEEKLY;BYDAY=SU")
    restored = events_from_ics(events_to_ics([source]), HCM)[0]
    assert (restored.title, restored.notes, restored.start_ts, restored.end_ts) == (
        source.title, source.notes, source.start_ts, source.end_ts)
    assert restored.rrule == source.rrule


def test_all_day_ics_uses_exclusive_dtend():
    start, end = all_day_date_range(date(2026, 12, 24), date(2026, 12, 27))
    source = Event("Holiday", start, end, all_day=True)
    text = events_to_ics([source])
    assert "DTSTART;VALUE=DATE:20261224" in text
    assert "DTEND;VALUE=DATE:20261227" in text
    restored = events_from_ics(text)[0]
    assert (restored.start_ts, restored.end_ts, restored.all_day) == (start, end, True)


def test_imports_folded_lines_and_utc_time():
    text = """BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:Long \n title\nDTSTART:20261129T020000Z\nDTEND:20261129T030000Z\nEND:VEVENT\nEND:VCALENDAR\n"""
    event = events_from_ics(text)[0]
    assert event.title == "Long title"
    assert datetime.fromtimestamp(event.start_ts, UTC) == datetime(2026, 11, 29, 2, tzinfo=UTC)
