from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from cal.core.models import Event
from cal.core.recurrence import expand_event, parse_rrule
from cal.core.timeutil import local_datetime_to_timestamp, timestamp_to_local_datetime

NY = ZoneInfo("America/New_York")


def _event(start, end, rule):
    return Event(
        "meeting", local_datetime_to_timestamp(start, NY),
        local_datetime_to_timestamp(end, NY), rrule=rule, id=7)


def test_parse_rrule():
    rule = parse_rrule("FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,FR;COUNT=5")
    assert (rule.frequency, rule.interval, rule.by_weekdays, rule.count) == (
        "WEEKLY", 2, (0, 4), 5)


@pytest.mark.parametrize("value", ["", "FREQ=SECONDLY", "FREQ=DAILY;INTERVAL=0"])
def test_rejects_invalid_rule(value):
    with pytest.raises(ValueError):
        parse_rrule(value)


def test_daily_recurrence_preserves_wall_clock_across_dst():
    event = _event(
        datetime(2026, 3, 7, 9), datetime(2026, 3, 7, 10),
        "FREQ=DAILY;COUNT=3")
    occurrences = expand_event(event, date(2026, 3, 7), date(2026, 3, 11), NY)
    starts = [timestamp_to_local_datetime(item.start_ts, NY) for item in occurrences]
    assert starts == [
        datetime(2026, 3, 7, 9), datetime(2026, 3, 8, 9),
        datetime(2026, 3, 9, 9)]
    assert occurrences[1].start_ts - occurrences[0].start_ts == 23 * 3600


def test_weekly_byday_and_until_are_inclusive():
    event = _event(
        datetime(2026, 11, 23, 9), datetime(2026, 11, 23, 10),
        "FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20261202")
    items = expand_event(event, date(2026, 11, 23), date(2026, 12, 10), NY)
    assert [timestamp_to_local_datetime(item.start_ts, NY).date() for item in items] == [
        date(2026, 11, 23), date(2026, 11, 25), date(2026, 11, 30), date(2026, 12, 2)]


def test_monthly_skips_months_without_start_day():
    event = _event(
        datetime(2026, 1, 31, 9), datetime(2026, 1, 31, 10),
        "FREQ=MONTHLY;COUNT=3")
    items = expand_event(event, date(2026, 1, 1), date(2026, 6, 1), NY)
    assert [timestamp_to_local_datetime(item.start_ts, NY).date() for item in items] == [
        date(2026, 1, 31), date(2026, 3, 31), date(2026, 5, 31)]
