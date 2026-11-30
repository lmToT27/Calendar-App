from datetime import date

from cal.core.models import Event
from cal.ui.ctk import ctk
from cal.ui.views.grid import CalendarGrid, events_by_day, month_range, week_range


def test_calendar_grid_preserves_customtkinter_frame_drawing_hook():
    assert CalendarGrid._draw is ctk.CTkFrame._draw


def test_week_range_is_monday_to_monday():
    assert week_range(date(2026, 11, 29)) == (
        date(2026, 11, 23), date(2026, 11, 30))


def test_month_range_covers_complete_weeks():
    start, end = month_range(date(2026, 11, 15))
    assert start == date(2026, 10, 26)
    assert end == date(2026, 12, 7)
    assert (end - start).days == 42


def test_events_by_day_includes_multiday_all_day_event():
    from cal.core.timeutil import all_day_date_range
    start, end = all_day_date_range(date(2026, 11, 28), date(2026, 11, 30))
    event = Event("Trip", start, end, all_day=True)
    grouped = events_by_day(
        [event], date(2026, 11, 27), date(2026, 12, 1))
    assert grouped[date(2026, 11, 27)] == []
    assert grouped[date(2026, 11, 28)] == [event]
    assert grouped[date(2026, 11, 29)] == [event]
