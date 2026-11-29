from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from cal.core.models import Event
from cal.core.timeutil import all_day_date_range, local_datetime_to_timestamp
from cal.ui.views.timeline import (
    DAY_TOP,
    adjacent_event,
    core_layout,
    event_vertical_bounds,
    partition_events,
    query_range_for_day,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
NEW_YORK = ZoneInfo("America/New_York")
DAY = date(2026, 11, 28)


def _timed(title, start, end, *, event_id=None):
    return Event(
        title=title,
        start_ts=local_datetime_to_timestamp(start, HCM),
        end_ts=local_datetime_to_timestamp(end, HCM),
        id=event_id,
    )


def test_query_range_covers_local_and_all_day_storage():
    start, end = query_range_for_day(date(2026, 3, 8), NEW_YORK)

    assert datetime.fromtimestamp(start, UTC) == datetime(2026, 3, 8, tzinfo=UTC)
    assert datetime.fromtimestamp(end, UTC) == datetime(2026, 3, 9, 4, tzinfo=UTC)


def test_partition_events_filters_and_sorts_for_day():
    all_day_start, all_day_end = all_day_date_range(DAY, date(2026, 11, 29))
    events = [
        _timed("later", datetime(2026, 11, 28, 14), datetime(2026, 11, 28, 15),
               event_id=4),
        Event("all day", all_day_start, all_day_end, all_day=True, id=2),
        _timed("outside", datetime(2026, 11, 29, 10), datetime(2026, 11, 29, 11)),
        _timed("earlier", datetime(2026, 11, 28, 9), datetime(2026, 11, 28, 10),
               event_id=3),
    ]

    all_day, timed = partition_events(events, DAY, HCM)

    assert [event.title for event in all_day] == ["all day"]
    assert [event.title for event in timed] == ["earlier", "later"]


def test_partition_all_day_uses_utc_date_not_local_date():
    start, end = all_day_date_range(date(2026, 3, 8), date(2026, 3, 9))
    event = Event("all day", start, end, all_day=True)

    on_day, _ = partition_events([event], date(2026, 3, 8), NEW_YORK)
    previous_day, _ = partition_events([event], date(2026, 3, 7), NEW_YORK)

    assert on_day == [event]
    assert previous_day == []


def test_event_vertical_bounds_match_wall_clock_time():
    event = _timed(
        "meeting", datetime(2026, 11, 28, 9, 30), datetime(2026, 11, 28, 11))

    assert event_vertical_bounds(event, DAY, HCM, hour_height=60) == (
        DAY_TOP + 9.5 * 60,
        DAY_TOP + 11 * 60,
    )


def test_event_vertical_bounds_clip_events_at_day_edges():
    event = _timed(
        "overnight", datetime(2026, 11, 27, 23), datetime(2026, 11, 28, 1, 30))

    assert event_vertical_bounds(event, DAY, HCM, hour_height=60) == (
        DAY_TOP,
        DAY_TOP + 1.5 * 60,
    )


def test_short_event_gets_a_minimum_visible_height():
    event = _timed(
        "point", datetime(2026, 11, 28, 23, 59), datetime(2026, 11, 28, 23, 59))

    top, bottom = event_vertical_bounds(
        event, DAY, HCM, hour_height=60, min_height=20)

    assert bottom - top == 20
    assert bottom == DAY_TOP + 24 * 60


def test_event_vertical_bounds_ignore_other_days_and_all_day_events():
    outside = _timed(
        "tomorrow", datetime(2026, 11, 29, 9), datetime(2026, 11, 29, 10))
    all_day_start, all_day_end = all_day_date_range(DAY, date(2026, 11, 29))
    all_day = Event("all day", all_day_start, all_day_end, all_day=True)

    assert event_vertical_bounds(outside, DAY, HCM) is None
    assert event_vertical_bounds(all_day, DAY, HCM) is None


def test_adjacent_event_starts_at_edge_and_moves_in_order():
    first = Event("first", 1, 2, id=1)
    second = Event("second", 2, 3, id=2)
    third = Event("third", 3, 4, id=3)
    events = [first, second, third]

    assert adjacent_event(events, None, 1) is first
    assert adjacent_event(events, None, -1) is third
    assert adjacent_event(events, first, 1) is second
    assert adjacent_event(events, third, -1) is second


def test_adjacent_event_clamps_and_recovers_stale_selection():
    first = Event("first", 1, 2, id=1)
    last = Event("last", 2, 3, id=2)
    stale = Event("stale", 3, 4, id=99)

    assert adjacent_event([first, last], first, -1) is first
    assert adjacent_event([first, last], last, 1) is last
    assert adjacent_event([first, last], stale, 1) is first
    assert adjacent_event([], None, 1) is None


def test_adjacent_event_rejects_invalid_direction():
    event = Event("event", 1, 2, id=1)

    with pytest.raises(ValueError, match="direction"):
        adjacent_event([event], event, 0)


def test_core_layout_keeps_original_order():
    events = [Event("a", 0, 10), Event("b", 2, 8), Event("c", 20, 30)]
    assert core_layout(events) == [(0, 2), (1, 2), (0, 1)]
